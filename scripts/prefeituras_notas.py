#!/usr/bin/env python3
"""
Cofre Aberto MS — Notas fiscais das liquidações das prefeituras Fiorilli, por fornecedor (13/12/2026, pedido do dono,
a partir de Aral Moreira).

O portal Fiorilli SCPI publica, nos Dados Abertos (VersaoJson/Despesas), as notas fiscais vinculadas a cada liquidação:
Listagem=NotasEmpenhoLiquidacao_PorNumeroEmpenho (número, data e valor da nota; às vezes chave de acesso da NF-e e link).
As liquidações de um empenho vêm de Listagem=EmpenhosDespesas_Liquidado_PorNumeroEmpenho. Não há listagem de todas as
notas de uma vez: é empenho a empenho, liquidação a liquidação — por isso a coleta é ligada por prefeitura na config
("notasFiscais": true em config/prefeituras_ms.json) e roda em paralelo; as demais prefeituras entram quando o tempo
de coleta de cada portal for medido.

Regras:
  - só empenho com liquidado > 0 é consultado; empenho sem liquidação não tem nota para mostrar;
  - fornecedor como o portal publica, sem CPF: CPF colado no nome (MEI) é removido e o documento de pessoa física fica
    mascarado como o portal publica; CNPJ de empresa fica;
  - nota de empenho de pessoal/diárias (elementos 04, 11, 14, 16) não traz o nome da pessoa: o site não publica nome
    de servidor (mesma regra da folha e das diárias das prefeituras);
  - conferência um a um: soma das notas × soma das liquidações do empenho e × liquidado do empenho na listagem geral;
    divergência fica registrada com os números, sem dizer qual está certo; liquidação sem nota vinculada conta como
    cobertura menor, não como erro — folha, encargos, diárias, sentenças e transferências normalmente não têm nota.
"""

import re
from concurrent.futures import ThreadPoolExecutor

ELEMENTOS_SEM_NOME = {"04", "11", "14", "16"}  # contratação temporária, vencimentos, diárias, outras variáveis de pessoal
CPF_COLADO = re.compile(r"([ \t\-–]{1,4})(\d{11})(?![\d/])")
CPF_TXT = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")


def limpar_fornecedor(nome, elemento=None):
    """Nome do fornecedor sem CPF; em empenho de pessoal/diárias, sem o nome da pessoa."""
    if str(elemento or "") in ELEMENTOS_SEM_NOME:
        return "Pessoa física (nome não publicado: despesa de pessoal/diária)"
    n = CPF_COLADO.sub("", nome or "").strip(" -–")
    n = CPF_TXT.sub("[CPF omitido]", n)
    return n or None


def url_liquidacoes(base, ano, empresa, empenho, tipo):
    return (f"{base}/VersaoJson/Despesas/?ConectarExercicio={ano}"
            f"&Listagem=EmpenhosDespesas_Liquidado_PorNumeroEmpenho&intNumeroEmpenho={empenho}&strTipoEmpenho={tipo}"
            f"&DiaInicioPeriodo=01&MesInicialPeriodo=01&DiaFinalPeriodo=31&MesFinalPeriodo=12&Ano={ano}&Empresa={empresa}"
            "&IDButton=lnkDespesasPor_NotaEmpenho&bolMostrarFornecedor=True&MostraDadosConsolidado=False")


def url_notas(base, ano, empresa, empenho, tipo, liquidacao):
    return (f"{base}/VersaoJson/Despesas/?ConectarExercicio={ano}"
            f"&Listagem=NotasEmpenhoLiquidacao_PorNumeroEmpenho&intNumeroEmpenho={empenho}&strTipoEmpenho={tipo}"
            f"&Empresa={empresa}&strNumeroLiquidacao={liquidacao}")


def _notas_do_empenho(base, ano, ent, reg, get_json, valor, data_iso, natureza):
    """(notas, conferência do empenho) — reg é a linha bruta do empenho na listagem geral do portal."""
    empresa, empenho, tipo = ent["codigo"], str(reg.get("CODIGO") or "").strip(), (reg.get("TPEM") or "OR").strip()
    nat = natureza(reg)
    elemento = nat[4:6] if nat else None
    fornecedor = limpar_fornecedor((reg.get("NOMEFOR") or "").strip(), elemento)
    documento = (reg.get("CPFFORMATADO") or "").strip() or None
    if documento and elemento in ELEMENTOS_SEM_NOME:
        documento = None
    liquidado = valor(reg.get("LIQUIDADO"))
    conf = {"entidade": ent["nome"], "entidadeCodigo": empresa, "empenho": empenho, "tipo": tipo, "fornecedor": fornecedor,
            "liquidadoListagem": round(liquidado, 2), "liquidacoes": 0, "somaLiquidacoes": 0.0,
            "notas": 0, "somaNotas": 0.0, "erro": None}
    notas = []
    try:
        liqs = get_json(url_liquidacoes(base, ano, empresa, empenho, tipo), tentativas=2, timeout=90)
    except Exception as e:
        conf["erro"] = f"liquidações não lidas ({type(e).__name__})"
        return notas, conf
    conf["liquidacoes"] = len(liqs)
    conf["somaLiquidacoes"] = round(sum(valor(l.get("VALOR")) for l in liqs), 2)
    for l in liqs:
        num_liq = str(l.get("LIQ") or "").strip()
        if not num_liq:
            continue
        try:
            regs = get_json(url_notas(base, ano, empresa, empenho, tipo, num_liq), tentativas=2, timeout=90)
        except Exception as e:
            conf["erro"] = f"notas da liquidação {num_liq} não lidas ({type(e).__name__})"
            continue
        for n in regs:
            nota = {"entidade": ent["nome"], "entidadeCodigo": empresa, "fornecedor": fornecedor, "documento": documento,
                    "nota": str(n.get("NOTA") or "").strip() or None, "data": data_iso(n.get("DTLAN")),
                    "valor": round(valor(n.get("VALOR")), 2), "empenho": empenho, "tipoEmpenho": tipo,
                    "liquidacao": num_liq, "natureza": nat}
            chave = str(n.get("NFE_CHAVE_ACESSO") or "").strip()
            link = str(n.get("LINK_NF") or "").strip()
            if chave:
                nota["chaveAcesso"] = chave
            if link:
                nota["linkNota"] = link
            notas.append(nota)
    conf["notas"] = len(notas)
    conf["somaNotas"] = round(sum(n["valor"] for n in notas), 2)
    return notas, conf


def coletar_notas(base, ano, entidades, get_json, valor, data_iso, natureza, paralelo=12, log=None):
    """entidades: [{codigo, nome, registros}] com as linhas brutas de empenho de cada entidade do Executivo.
    Devolve o bloco "notasFiscais" gravado em dados/prefeituras/<cidade>.json."""
    tarefas = []
    for ent in entidades:
        for reg in ent["registros"]:
            if valor(reg.get("LIQUIDADO")) > 0:
                tarefas.append((ent, reg))
    notas, confs = [], []
    with ThreadPoolExecutor(max_workers=paralelo) as ex:
        for ns, cf in ex.map(lambda t: _notas_do_empenho(base, ano, t[0], t[1], get_json, valor, data_iso, natureza), tarefas):
            notas.extend(ns)
            confs.append(cf)
    notas.sort(key=lambda n: (n["data"] or "", n["fornecedor"] or "", n["nota"] or ""), reverse=True)

    por_entidade = []
    for ent in entidades:
        cs = [c for c in confs if c["entidade"] == ent["nome"]]
        por_entidade.append({
            "codigo": ent["codigo"], "nome": ent["nome"], "empenhos": len(ent["registros"]),
            "empenhosLiquidados": len(cs), "empenhosComNota": sum(1 for c in cs if c["notas"]),
            "liquidado": round(sum(valor(r.get("LIQUIDADO")) for r in ent["registros"]), 2),
            "pago": round(sum(valor(r.get("PAGO")) for r in ent["registros"]), 2),
            "notas": sum(c["notas"] for c in cs), "totalNotas": round(sum(c["somaNotas"] for c in cs), 2)})

    divergencias = []
    for c in confs:
        if c["erro"]:
            divergencias.append({**c, "motivo": c["erro"]})
        elif c["notas"] and abs(c["somaNotas"] - c["somaLiquidacoes"]) >= 0.005:
            divergencias.append({**c, "motivo": "a soma das notas difere da soma das liquidações do empenho"})
        elif abs(c["somaLiquidacoes"] - c["liquidadoListagem"]) >= 0.005:
            divergencias.append({**c, "motivo": "a soma das liquidações difere do liquidado do empenho na listagem geral"})
    divergencias.sort(key=lambda c: -abs(c["somaNotas"] - c["somaLiquidacoes"]))

    total_notas = round(sum(n["valor"] for n in notas), 2)
    liquidado_total = round(sum(e["liquidado"] for e in por_entidade), 2)
    pago_total = round(sum(e["pago"] for e in por_entidade), 2)
    bloco = {
        "ano": ano, "quantidade": len(notas), "total": total_notas,
        "fonte": "Portal de transparência da prefeitura (Fiorilli) — Dados Abertos: notas fiscais da liquidação, empenho a empenho",
        "portalBase": base,
        "entidades": por_entidade,
        "cobertura": {
            "empenhosLiquidadosConsultados": len(confs),
            "empenhosComNota": sum(1 for c in confs if c["notas"]),
            "liquidacoesConsultadas": sum(c["liquidacoes"] for c in confs),
            "liquidadoEntidades": liquidado_total, "pagoEntidades": pago_total,
            "notasSobreLiquidado": round(total_notas / liquidado_total, 4) if liquidado_total else None,
            "notasSobrePago": round(total_notas / pago_total, 4) if pago_total else None},
        "divergencias": divergencias,
        "lista": notas,
    }
    if log:
        log(f"notas fiscais: {len(notas)} notas, R$ {total_notas:,.2f}, {len(divergencias)} divergência(s) de conferência")
    return bloco


def por_fornecedor(notas):
    """[(fornecedor, documento, quantidade, total, [notas])] do maior total para o menor."""
    agg = {}
    for n in notas or []:
        k = (n.get("fornecedor") or "—", n.get("documento"))
        a = agg.setdefault(k, [])
        a.append(n)
    out = [(f, doc, len(ns), round(sum(n["valor"] for n in ns), 2),
            sorted(ns, key=lambda n: n["data"] or "", reverse=True)) for (f, doc), ns in agg.items()]
    return sorted(out, key=lambda t: -t[3])
