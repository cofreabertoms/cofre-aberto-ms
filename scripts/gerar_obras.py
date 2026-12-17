#!/usr/bin/env python3
"""
Cofre Aberto MS — obras atrasadas e paradas do Governo do Estado de MS

A partir dos contratos de obras do Portal da Transparência do Estado (dados/governo_ms_contratos.json, coletado por
coletar_contratos_governo.py), classifica cada obra ainda não concluída:

  vencida      o prazo atual (já com os aditivos) terminou há mais de 30 dias e a obra não chegou a 90% executada
  lenta        dentro do prazo, mas o % executado está 50 pontos ou mais atrás do tempo já decorrido
  paralisada   teve dias de paralisação registrados no contrato
  dobrada      os dias aditados passam do prazo inicial (o prazo mais que dobrou)

O "% executado" e as datas são os que o Estado publica; o portal não diz se a obra está parada HOJE, só quantos
dias ela ficou paralisada no total.

Gera dados/obras.json.
"""

import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora as _agora_cg, agora_local as _agora_local_cg  # noqa: E402,F401 — datas em Campo Grande
import json
from datetime import date, datetime
from pathlib import Path

DADOS = Path(__file__).parent.parent / "dados"
HOJE = _hoje_cg()
ABERTAS = {"Em Execução", "Em Aberto", "Expirado"}


def obras_prefeitura():
    """Contratos de obra da Prefeitura de Campo Grande (portal de contratos: situação, vigência, aditivos e valor pago).
    A Prefeitura não publica o % executado; os sinais usam o que ela publica:
      paralisada   o próprio portal marca o contrato como PARALISADO
      vencida      a vigência terminou há mais de 30 dias, o contrato não foi encerrado e menos de 90% do valor foi pago
      dobrada      o valor total, com aditivos, é o dobro ou mais do valor original
      aditivos     5 ou mais termos aditivos"""
    try:
        a = json.load(open(DADOS / "prefeitura_aditivos.json", encoding="utf-8"))
    except Exception:
        return None
    out = []
    for reg, v in (a.get("contratos") or {}).items():
        if "OBRA" not in (v.get("tipo") or "").upper():
            continue
        vt, vc, pg = v.get("valorTotal") or 0, v.get("valorContrato") or 0, v.get("pago") or 0
        fim = date.fromisoformat(v["fim"]) if v.get("fim") else None
        sit = (v.get("situacao") or "").upper()
        n_ad = len(v.get("aditivos") or [])
        marcas = []
        if sit == "PARALISADO":
            marcas.append("paralisada")
        if fim and (HOJE - fim).days > 30 and vt and pg < 0.9 * vt and "ENCERRADO" not in sit:
            marcas.append("vencida")
        if vc and vt >= 2 * vc:
            marcas.append("dobrada")
        if n_ad >= 5:
            marcas.append("aditivos")
        out.append({"registro": reg, "processo": v.get("processo"), "orgao": v.get("orgao"), "fornecedor": v.get("fornecedor"),
                    "objeto": (v.get("objeto") or "")[:300], "situacao": sit.title(), "inicio": v.get("inicio"), "fim": v.get("fim"),
                    "valorOriginal": round(vc, 2), "valorTotal": round(vt, 2), "pago": round(pg, 2), "aditivos": n_ad,
                    "pctPago": round(pg / vt * 100, 1) if vt else None, "diasVencida": (HOJE - fim).days if fim and fim < HOJE else 0,
                    "marcas": marcas, "link": f"https://sig-transparencia.campogrande.ms.gov.br/contratos/detalhe/{reg}"})
    out.sort(key=lambda o: (not o["marcas"], -(o["valorTotal"] or 0)))
    resumo = {m: {"obras": sum(1 for o in out if m in o["marcas"]), "valor": round(sum(o["valorTotal"] for o in out if m in o["marcas"]), 2)}
              for m in ("paralisada", "vencida", "dobrada", "aditivos")}
    com = [o for o in out if o["marcas"]]
    return {"coleta": a.get("ultimaAtualizacao"), "fonte": "Portal da Transparência da Prefeitura de Campo Grande — contratos (situação, vigência, aditivos e pagamentos)",
            "total": {"obras": len(out), "valor": round(sum(o["valorTotal"] for o in out), 2)},
            "comProblema": {"obras": len(com), "valor": round(sum(o["valorTotal"] for o in com), 2)}, "resumo": resumo, "obras": out}


def eh_obra_interior(objeto):
    """O objeto do contrato PNCP é execução de obra? (correção de erro nosso,
    17/12/2026: o filtro anterior aceitava qualquer objeto contendo OBRA,
    CONSTRUCAO, ASFALT etc. em qualquer ponto — pegava assessoria tributária
    que cita obra, aquisição de emulsão asfáltica, equipamento para a
    Secretaria de Obras. Na auditoria, 58 dos 290 com sinal, R$ 69,24 mi,
    não eram obra.)

    Regra restrita, para o sinal não virar achado nosso contra o órgão:
    - fora, mesmo citando obra: assessoria/consultoria, jurídico,
      gerenciamento de insumos/frota, elaboração de projeto, aquisição de
      bem/material, locação e serviço continuado (limpeza, coleta, transporte
      escolar) — salvo contratação integrada ou obra cuja execução o objeto
      afirma e a aquisição/projeto é acessório dela;
    - dentro só com execução afirmada no objeto: execução de obra,
      construção de, pavimentação, reforma/ampliação de, drenagem,
      implantação de infraestrutura/iluminação, conclusão/término da obra.
    Contrato de manutenção continuada, sinalização ou PPP de iluminação fica
    fora: sem execução de obra afirmada, não entra nem no total."""
    import re, unicodedata
    o = unicodedata.normalize("NFKD", objeto or "").encode("ascii", "ignore").decode().upper()
    execucao_obra = re.search(
        r"EXECUCAO (DE|DA|DAS|DO|DOS) (OBRAS?|CONSTRUCAO|PAVIMENTACAO|REFORMA|"
        r"DRENAGEM|RECAPEAMENTO|AMPLIACAO|INFRAESTRUTURA)", o)
    # objeto principal é aquisição/locação: fora mesmo se cita a obra alheia
    if re.match(r"\W*(AQUISICAO|COMPRA|LOCACAO DE)\b", o):
        return False
    # (padrão, acessório?) — acessório só exclui se a execução da obra não
    # estiver afirmada: integrada (projeto + construção) e aquisição/
    # fornecimento dentro da obra continuam obra. Assessoria de fiscalização
    # da execução das obras, jurídico e limpeza excluem sempre.
    exclui = (
        (r"\bASSESSORIA\b|\bCONSULTORIA\b|AUDITORIA FISCAL|ASSESSORAMENTO|COMPLIANCE", False),
        (r"SERVICOS JURIDICOS|ASSESSORIA JURIDICA|\bADVOCACIA\b", False),
        (r"GERENCIAMENTO (INFORMATIZADO|DE DESPESA|DE INSUMOS|DE FROTA|E CONTROLE)|GESTAO DA FROTA", False),
        (r"ELABORACAO (DE|DO|DOS) (PROJETOS?|ESTUDOS?)\b|ESTUDO DE VIABILIDADE|ANTEPROJETO", True),
        (r"\bAQUISICAO\b", True),
        (r"\bLOCACAO DE\b", True),
        (r"MATERIA(IS|L) (DE|PARA) CONSTRUCAO|INSUMOS DE CONSTRUCAO|EMULSAO ASFALTICA|"
         r"MASSA ASFALTICA|CONCRETO USINADO", True),
        (r"SERVICOS (CONTINUADOS )?DE LIMPEZA|LIMPEZA URBANA|COLETA (E TRANSPORTE )?DE RESIDUOS|"
         r"TRANSPORTE ESCOLAR|MANUTENCAO PREDIAL|MANUTENCAO (PREVENTIVA|CORRETIVA) EM EQUIPAMENTOS", False),
        (r"FORNECIMENTO DE (COMBUSTIVEL|MATERIAIS|INSUMOS|MISTURA|ESTRUTURA|PLANTAS)", True),
    )
    for padrao, acessorio in exclui:
        if re.search(padrao, o):
            if acessorio and (execucao_obra or re.search(r"E CONSTRUCAO DE|CONTRATACAO INTEGRADA", o)):
                continue
            return False
    return bool(re.search(
        r"EXECUCAO (DE|DA|DAS|DO|DOS) (OBRAS?|PAVIMENTACAO|REFORMA|CONSTRUCAO|DRENAGEM|"
        r"RECAPEAMENTO|AMPLIACAO|INFRAESTRUTURA|SERVICOS DE ENGENHARIA|SERVICOS DE ILUMINACAO)"
        r"|\bCONSTRUCAO (DE|DA|DO|DAS|DOS)\b|\bRECONSTRUCAO (DE|DA|DO)\b"
        r"|\bPAVIMENTACAO\b|\bRECAPEAMENTO\b|\bASFALTAMENTO\b|RESTAURACAO (DE|DO|DA) PAVIMENTO"
        r"|\bREFORMA (DE|DA|DO|E)\b|\bAMPLIACAO (DE|DA|DO|E)\b|\bREVITALIZACAO (DE|DA|DO)\b"
        r"|\bOBRAS? (DE|CIVIL)\b|TERMINO DA OBRA|SALDO REMANESCENTE DE OBRA|ETAPA DAS OBRAS|"
        r"CONTINUIDADE NA EXECUCAO DA OBRA"
        r"|\bDRENAGEM\b|\bTERRAPL[AE]NAGEM\b"
        r"|CONCLUSAO (DA|DE) (OBRA|CONSTRUCAO)"
        # implantação só física: sistema web, internet e monitoramento ficam fora
        r"|\bIMPLANTACAO (DE|DA|DO) (INFRAESTRUTURA|SISTEMA DE ABASTECIMENTO|SISTEMAS DE GERACAO|"
        r"CENTRAL|ORLA|PRACA|REDE|ILUMINACAO|UMA AREA|UM POSTO|REVESTIMENTO|NOVA PASSAGEM)\b"
        r"|IMPLANTACAO E COMPLEMENTACAO|EXECUCAO DA IMPLANTACAO|IMPLANTACAO.*ILUMINACAO PUBLICA"
        r"|\bEDIFICACAO\b|RECOMPOSICAO DE REVESTIMENTO|CASCALHAMENTO"
        r"|SERVICOS DE ENGENHARIA (PARA (CONSTRUCAO|PAVIMENTACAO|REVITALIZACAO|RECOMPOSICAO)|VISANDO|-)"
        r"|MODERNIZACAO (DA|DE) ILUMINACAO|EXECUCAO.*ILUMINACAO PUBLICA", o))


def obras_interior():
    """Obras das prefeituras do interior a partir dos contratos PNCP já coletados
    (aprovado pelo dono em 17/12/2026). O PNCP coletado NÃO traz vigência,
    situação nem % executado: situação da obra é "não verificado" e nunca se
    afirma obra parada. Sinal único, com o que a fonte sustenta:
      antiga-sem-empenho  contrato de obra assinado há mais de 365 dias e nenhum
                          empenho de 2026 ao fornecedor naquela prefeitura
                          (pode ter terminado, ser pago por fundo ou lacuna nossa)"""
    import glob, re
    try:
        pncp = json.load(open(DADOS / "pncp_entes.json", encoding="utf-8"))
    except Exception:
        return None
    empenhos = {}  # (cidade, cnpj) -> [datas 2026]
    cidades_com_lista = set()
    for f in glob.glob(str(DADOS / "prefeituras" / "*.json")):
        d = json.load(open(f, encoding="utf-8"))
        lista = (d.get("despesas") or {}).get("lista") or []
        if lista:
            cidades_com_lista.add(d.get("cidade"))
        for e in lista:
            doc = re.sub(r"\D", "", e.get("documento") or e.get("cnpj") or "")
            if len(doc) == 14 and str(e.get("data") or "").startswith("2026"):
                empenhos.setdefault((d.get("cidade"), doc), []).append(e.get("data"))
    out, cidades = [], set()
    for ibge, m in (pncp.get("municipios") or {}).items():
        if not str(ibge).startswith("50") or ibge == "5002704":
            continue
        pref = m.get("prefeitura") or {}
        for c in pref.get("contratos") or []:
            if not eh_obra_interior(c.get("objeto")):
                continue
            cidades.add(m.get("cidade"))
            ass = date.fromisoformat(c["assinatura"]) if c.get("assinatura") else None
            marcas = []
            if ass and (HOJE - ass).days > 365 and m.get("cidade") in cidades_com_lista \
                    and not empenhos.get((m.get("cidade"), c.get("cnpjFornecedor"))):
                marcas.append("antiga-sem-empenho")
            out.append({"cidade": m.get("cidade"), "ibge": ibge, "numero": c.get("numero"),
                        "objeto": (c.get("objeto") or "")[:300], "fornecedor": c.get("fornecedor"),
                        "cnpj": c.get("cnpjFornecedor"), "valor": round(c.get("valor") or 0, 2),
                        "assinatura": c.get("assinatura"), "tipo": c.get("tipo"),
                        "link": c.get("link"), "marcas": marcas,
                        "naoVerificado": "situação, vigência e % executado não vêm no contrato PNCP coletado"})
    out.sort(key=lambda o: (not o["marcas"], -(o["valor"] or 0)))
    com = [o for o in out if o["marcas"]]
    por_cidade = {}
    for o in com:
        a = por_cidade.setdefault(o["cidade"], {"nome": o["cidade"], "obras": 0, "valor": 0.0})
        a["obras"] += 1; a["valor"] += o["valor"]
    return {"coleta": pncp.get("geradoEm"),
            "fonte": "PNCP — contratos das prefeituras do interior já coletados, cruzados com empenhos de 2026 dos portais municipais",
            "nota": "Situação, vigência e % executado não vêm no PNCP coletado: não verificado, nunca afirmado obra parada. "
                    "Só entra contrato cujo objeto é execução de obra (construção, pavimentação, reforma, drenagem); "
                    "assessoria, aquisição de material, elaboração de projeto, locação e gerenciamento ficam fora, "
                    "mesmo citando obra no objeto. "
                    "Sinal = contrato de obra com mais de 365 dias e nenhum empenho de 2026 ao fornecedor na cidade "
                    "(pode ter terminado, ser pago por fundo municipal ou ser lacuna nossa).",
            "total": {"obras": len(out), "valor": round(sum(o["valor"] for o in out), 2), "cidades": len(cidades)},
            "comProblema": {"obras": len(com), "valor": round(sum(o["valor"] for o in com), 2)},
            "cobertura": {"prefeiturasComContratoPncp": len(cidades),
                          "prefeiturasComEmpenhos": len(cidades_com_lista)},
            "porCidade": sorted(por_cidade.values(), key=lambda a: -a["obras"])[:30],
            "obras": out[:400]}


def main():
    try:
        g = json.load(open(DADOS / "governo_ms_contratos.json", encoding="utf-8"))
    except Exception as e:
        print(f"⚠️ sem contratos do Estado: {e}")
        return
    # a mesma obra pode vir com dois órgãos (ex.: AGESUL executa e FUNDERSUL financia): uma linha, os dois nomes
    unicas = {}
    for o in g.get("obras") or []:
        k = (o.get("numero"), o.get("processo"), o.get("cnpj"))
        if k in unicas:
            if o.get("orgao") and o["orgao"] not in unicas[k]["orgao"].split(" / "):
                unicas[k]["orgao"] += " / " + o["orgao"]
            continue
        unicas[k] = {**o, "orgao": o.get("orgao") or "—"}
    obras = []
    for o in unicas.values():
        ini = date.fromisoformat(o["inicio"]) if o.get("inicio") else None
        fim = date.fromisoformat(o["fim"]) if o.get("fim") else None
        ex = float(o.get("executado") or 0)
        prazo, adit, par = float(o.get("prazoInicial") or 0), float(o.get("diasAditados") or 0), float(o.get("diasParalisados") or 0)
        aberta = o.get("situacao") in ABERTAS and ex < 100
        tempo = None
        if ini and fim and fim > ini:
            tempo = round(min(1, max(0, (HOJE - ini).days / (fim - ini).days)) * 100, 1)
        marcas = []
        if aberta:
            if fim and (HOJE - fim).days > 30 and ex < 90:
                marcas.append("vencida")
            elif tempo is not None and fim and fim >= HOJE and (fim - ini).days > 60 and tempo - ex >= 50:
                marcas.append("lenta")
            if par > 0:
                marcas.append("paralisada")
            if prazo and adit > prazo:
                marcas.append("dobrada")
        obras.append({**{c: o.get(c) for c in ("numero", "processo", "orgao", "fornecedor", "cnpj", "objeto", "valor", "situacao", "inicio", "fim", "municipios")},
                      "prazoInicial": prazo, "diasAditados": adit, "diasParalisados": par, "executado": ex, "tempoDecorrido": tempo,
                      "diasVencida": (HOJE - fim).days if fim and fim < HOJE and aberta else 0, "aberta": aberta, "marcas": marcas})
    abertas = [o for o in obras if o["aberta"]]
    probl = [o for o in abertas if o["marcas"]]

    def soma(lst):
        return {"obras": len(lst), "valor": round(sum(o["valor"] or 0 for o in lst), 2)}

    def agrupa(campo):
        out = {}
        for o in probl:
            chaves = [m.strip() for m in (o[campo] or "—").split(",")] if campo == "municipios" else \
                (o[campo] or "—").split(" / ") if campo == "orgao" else [o[campo] or "—"]
            for k in chaves:
                a = out.setdefault(k, {"nome": k, "obras": 0, "valor": 0.0, "vencidas": 0, "paralisadas": 0})
                a["obras"] += 1
                a["valor"] += o["valor"] or 0
                a["vencidas"] += "vencida" in o["marcas"]
                a["paralisadas"] += "paralisada" in o["marcas"]
        return sorted(({**a, "valor": round(a["valor"], 2)} for a in out.values()), key=lambda a: (-a["obras"], -a["valor"]))

    pref = obras_prefeitura()
    (DADOS / "obras.json").write_text(json.dumps({
        "geradoEm": _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S"), "coleta": g.get("ultimaAtualizacao"),
        "fonte": "Portal da Transparência do Estado de MS — contratos de obras (transpcontrato/ContratosEkronos)",
        "total": soma(obras), "abertas": soma(abertas),
        "resumo": {m: soma([o for o in abertas if m in o["marcas"]]) for m in ("vencida", "lenta", "paralisada", "dobrada")},
        "comProblema": soma(probl),
        "porEmpresa": agrupa("fornecedor")[:60], "porOrgao": agrupa("orgao"), "porCidade": agrupa("municipios")[:60],
        "obras": sorted(abertas, key=lambda o: (not o["marcas"], -(o["valor"] or 0))), "prefeitura": pref, "interior": obras_interior()}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    r = {m: sum(1 for o in abertas if m in o["marcas"]) for m in ("vencida", "lenta", "paralisada", "dobrada")}
    print(f"✅ obras.json — {len(obras)} obras, {len(abertas)} em andamento, {len(probl)} com sinal: {r}")


if __name__ == "__main__":
    main()
