#!/usr/bin/env python3
"""Cofre Aberto MS — coletor Elotech (Oxy) (expansão do interior, 14/12/2026).

API pública <cidade>.oxy.elotech.com.br/portaltransparencia-api, sem login, com os
cabeçalhos públicos entidade/exercicio que a própria página usa. Entidade confirmada
pelo nome/cidade/UF em /api/entidades/lista antes de qualquer leitura. A lista de
empenhos não traz natureza: o detalhe de cada empenho traz (elemento completo), com
cache da coleta anterior. Folha/diárias com nome de servidor — nome só de prefeito/vice
e de vereador confirmado pelo TSE 2024, resto agregado. CPF filtrado na coleta.

Uso: python3 scripts/coletar_elotech.py prefeitura|camara "Naviraí"
"""
import json, re, sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coletar_betha as cb  # noqa: E402
import vereadores_tse as vtse  # noqa: E402
import primeiro_escalao as pe  # noqa: E402
from coletar_betha import (ANO, ELEMENTO, ELEMENTOS_SEM_DESCRICAO, MESES, _agora_local_cg,  # noqa: E402
                           anterior, documento, gravar, limpa_nome, limpa_texto, log, norm, valor)

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "elotech_portais.json"


def portais(tipo=None, cidade=None):
    d = json.load(open(CONFIG, encoding="utf-8"))["portais"]
    return [c for c in d if (not tipo or c["tipo"] == tipo)
            and (not cidade or norm(c["cidade"]) == norm(cidade))]


class Elotech:
    def __init__(self, cfg):
        self.base = f"https://{cfg['subdominio']}.oxy.elotech.com.br/portaltransparencia-api"
        self.entidade = cfg["entidade"]
        self.s = requests.Session()
        r = self.s.get(self.base + "/api/entidades/lista", timeout=60)
        r.raise_for_status()
        ents = r.json()
        ent = next((e for e in ents if str(e.get("id")) == str(self.entidade)), None)
        nome = (ent or {}).get("nome") or ""
        ok = cb.entidade_e_prefeitura(nome, cfg["cidade"]) if cfg["tipo"] == "prefeitura" \
            else cb.entidade_e_camara(nome, cfg["cidade"])
        if not ent or not ok or norm(ent.get("cidade")) != norm(cfg["cidade"]) \
                or (ent.get("uf") or "") != "MS":
            raise ValueError(f"entidade não confirmada na API Elotech: {nome!r} — nada lido")
        self.nome_entidade = nome
        self.todas = ents
        self.s.headers.update({"entidade": str(self.entidade), "exercicio": str(ANO)})

    def paginado(self, rota, **params):
        regs, pagina = [], 0
        while True:
            r = self.s.get(self.base + rota, params={**params, "page": pagina, "size": 100},
                           timeout=120)
            r.raise_for_status()
            j = r.json()
            lote = j.get("content") or []
            regs += lote
            if len(regs) >= (j.get("totalElements") or 0) or not lote:
                return regs
            pagina += 1

    def empenhos(self, entidade=None):
        ent = entidade or self.entidade
        return self.paginado("/empenhos/lista",
                             search=f"id.entidade=={ent} and id.exercicio=={ANO}")

    def natureza_detalhe(self, empenho, entidade=None):
        ent = entidade or self.entidade
        s = requests.Session()
        s.headers.update({"entidade": str(ent), "exercicio": str(ANO)})
        try:
            r = s.get(self.base + "/empenhos/detalhe",
                      params={"entidade": ent, "exercicio": ANO, "empenho": empenho}, timeout=60)
            el = (r.json() or {}).get("elemento") or ""
        except Exception:
            return None
        nat = re.sub(r"\D", "", el)[:6]
        return nat if len(nat) == 6 else None


def com_natureza(e, regs, cache, entidade=None, limite=100):
    # detalhe é lento no servidor (~2s): busca no máximo `limite` naturezas por rodada;
    # o cache da coleta anterior completa o resto nas rodadas seguintes
    faltam = [r for r in regs if str(r.get("empenho")) not in cache][:limite]
    if faltam:
        with ThreadPoolExecutor(max_workers=8) as ex:
            nats = list(ex.map(lambda r: e.natureza_detalhe(r.get("empenho"), entidade), faltam))
        for r, nat in zip(faltam, nats):
            if nat:
                cache[str(r.get("empenho"))] = nat
    return cache


def fornecedor(r):
    nome = r.get("nome") or ""
    m = re.match(r"^([\d./-]{14,18})\s*-\s*(.+)$", nome)
    if m:
        return limpa_nome(m.group(2)), documento(m.group(1))
    return limpa_nome(nome), None


def item_prefeitura(r, nat):
    el = nat[4:6] if nat else None
    nome, doc = fornecedor(r)
    return {"data": (r.get("data") or "")[:10] or None,
            "empenho": str(r.get("empenho") or "") or None, "natureza": nat,
            "fornecedor": nome, "documento": doc,
            "empenhado": round((valor(r.get("valorEmpenhado")) or 0)
                               - (valor(r.get("valorAnulado")) or 0), 2),
            "liquidado": valor(r.get("valorLiquidado")), "pago": valor(r.get("valorPago")),
            "descricao": None if el in ELEMENTOS_SEM_DESCRICAO else limpa_texto(r.get("historico"))}


def contratos(e):
    regs = [c for c in e.paginado("/api/contratos")
            if str(c.get("entidade")) == str(e.entidade)]
    lista = [{"numero": c.get("displayContrato") or c.get("numeroContrato"),
              "assinatura": (c.get("inicioVigencia") or "")[:10] or None,
              "contratado": limpa_nome(c.get("nome")),
              "documento": documento(c.get("cnpjCpf")),
              "objeto": limpa_texto(c.get("objeto"), 220),
              "valorFinal": round((valor(c.get("valorContratado")) or 0)
                                  + (valor(c.get("valorAditivo")) or 0), 2),
              "situacao": c.get("situacao")} for c in regs]
    lista = [c for c in lista if (c.get("assinatura") or "").startswith(str(ANO))]
    lista.sort(key=lambda x: x.get("assinatura") or "", reverse=True)
    return {"ano": ANO, "quantidade": len(lista), "lista": lista} if lista else None


def coletar_prefeitura(cfg):
    cidade = cfg["cidade"]
    log(f"Coletando Prefeitura de {cidade} (Elotech)…")
    e = Elotech(cfg)
    avisos, nao_verificado = [], {}
    ant = anterior("prefeitura", cidade)
    cache = {str(x.get("empenho")): x["natureza"]
             for x in (ant.get("despesas") or {}).get("lista") or [] if x.get("natureza")}
    regs = e.empenhos()
    if not regs:
        raise ValueError(f"nenhum empenho de {ANO} na API Elotech — nada gravado")
    ant_n = (ant.get("despesas") or {}).get("empenhos") or 0
    if ant_n and len(regs) < ant_n:
        raise ValueError(f"a fonte devolveu {len(regs)} empenhos, menos que os {ant_n} da "
                         "coleta anterior — dado anterior mantido")
    com_natureza(e, regs, cache)
    lista = [item_prefeitura(r, cache.get(str(r.get("empenho")))) for r in regs]
    sem_nat = sum(1 for x in lista if not x["natureza"])
    if sem_nat:
        avisos.append(f"{sem_nat} empenho(s) sem a natureza de despesa no detalhe da fonte "
                      "(entram sem natureza, fora da conferência por natureza com o Tesouro)")
    lista.sort(key=lambda x: (x.get("data") or "", x.get("empenho") or ""), reverse=True)
    despesas = {"totalEmpenhado": round(sum(x["empenhado"] or 0 for x in lista), 2),
                "totalLiquidado": round(sum(x["liquidado"] or 0 for x in lista), 2),
                "totalPago": round(sum(x["pago"] or 0 for x in lista), 2),
                "empenhos": len(lista), "empenhadoPorNaturezaMes": cb.por_natureza_mes(lista),
                "lista": lista}

    # fundos e demais entidades do Executivo: só totais por natureza/mês
    outras_ent = {}
    for rot, filtro in (("rpps", lambda n: cb.e_rpps(n)), ("outras", lambda n: not cb.e_rpps(n))):
        grupo = [ent for ent in e.todas if str(ent.get("id")) != str(e.entidade)
                 and not cb.entidade_e_camara(ent.get("nome") or "", cidade)
                 and filtro(ent.get("nome") or "")]
        itens, nomes = [], []
        for ent in grupo:
            regs_u = e.empenhos(ent["id"])
            if not regs_u:
                continue
            cache_u = com_natureza(e, regs_u, {})
            itens += [item_prefeitura(r, cache_u.get(str(r.get("empenho")))) for r in regs_u]
            nomes.append(ent["nome"])
        if itens:
            outras_ent[rot] = {"nome": "Previdência própria do município (entidades do portal)"
                               if rot == "rpps" else
                               "Fundos e demais entidades do Executivo (entidades do portal)",
                               "entidades": nomes, "empenhos": len(itens),
                               "empenhadoPorNaturezaMes": cb.por_natureza_mes(itens)}

    diar = []
    try:
        for r in e.paginado("/api/diarias"):
            diar.append({"data": (r.get("dataSaida") or "")[:10] or None,
                         "favorecido": None, "cargo": None,
                         "valor": valor(r.get("valorDiarias"))})
    except Exception as ex:
        avisos.append(f"diárias: a consulta não respondeu ({type(ex).__name__})")
    diar.sort(key=lambda x: x.get("data") or "", reverse=True)
    if not diar:
        nao_verificado["diarias"] = (f"não verificado: a consulta de diárias do portal não "
                                     f"devolveu diárias de {ANO} nesta coleta")

    ant_folha = ant.get("folha") or {}
    folha = {"porMes": dict(ant_folha.get("porMes") or {}), "mesesSemPublicacao": [],
             "primeiroEscalao": dict(ant_folha.get("primeiroEscalao") or ant_folha.get("prefeitoVice") or {})}
    if ant_folha.get("competenciaMaisRecente"):
        folha["competenciaMaisRecente"] = ant_folha["competenciaMaisRecente"]
    agora = _agora_local_cg()
    for mes in sorted({agora.month, max(1, agora.month - 1)}):
        try:
            pessoas = e.paginado("/api/servidores", mesCompetencia=mes)
        except Exception:
            pessoas = []
        pessoas = [s for s in pessoas if valor(s.get("remuneracao")) is not None]
        if len(pessoas) < 100:
            if str(mes) not in folha["porMes"]:
                folha["mesesSemPublicacao"].append(mes)
            continue
        total = round(sum(valor(s.get("remuneracao")) or 0 for s in pessoas), 2)
        folha["porMes"][str(mes)] = {"servidores": len(pessoas), "proventos": total,
                                     "descontos": None, "liquido": None}
        pv = [s for s in pessoas if pe.eh_primeiro_escalao(s.get("descricaoCargo"))]
        if pv:
            folha["primeiroEscalao"][str(mes)] = pe.ordenar([
                pe.item(limpa_nome(s.get("nome")), s.get("descricaoCargo"),
                        valor(s.get("remuneracao")), None, None,
                        s.get("orgao") or s.get("lotacao") or s.get("departamento"), s)
                for s in pv if limpa_nome(s.get("nome"))])
        folha["competenciaMaisRecente"] = f"{ANO}-{mes:02d}"
    if not folha["porMes"]:
        nao_verificado["folha"] = ("não verificado: a folha de pagamento do portal não devolveu "
                                   "servidores com remuneração nas competências de 2026 nesta coleta")
    else:
        avisos.append("a folha do portal publica só a remuneração total por pessoa; "
                      "descontos e líquido ficam sem valor nesta coleta")

    contr = None
    try:
        contr = contratos(e)
    except Exception as ex:
        avisos.append(f"contratos: a consulta não respondeu ({type(ex).__name__})")

    agora_s = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    folha["prefeitoVice"] = pe.prefeito_vice(folha.get("primeiroEscalao"))
    dados = {"cidade": cidade, "ibge": str(cfg["ibge"]), "ultimaAtualizacao": agora_s,
             "sistema": "Elotech",
             "fonte": f"Portal de transparência da prefeitura (Elotech) — {agora_s[:10]}",
             "portalOficial": f"https://{cfg['subdominio']}.oxy.elotech.com.br/portaltransparencia/{e.entidade}/",
             "codigoEntidade": e.nome_entidade, "entidadeNosRegistros": [e.nome_entidade],
             "despesas": despesas,
             "diarias": {"total": round(sum(x["valor"] or 0 for x in diar), 2),
                         "quantidade": len(diar), "lista": diar},
             "folha": folha, "outrasEntidadesExecutivo": outras_ent,
             "naoVerificado": nao_verificado, "avisos": avisos}
    if contr:
        dados["contratos"] = contr
    gravar("prefeitura", cidade, dados)
    log(f"  {cidade}: {len(lista)} empenhos, {len(diar)} diárias, folha {len(folha['porMes'])} "
        f"meses, {(contr or {}).get('quantidade', 0)} contratos")
    return dados


def coletar_camara(cfg):
    cidade = cfg["cidade"]
    log(f"Coletando Câmara Municipal de {cidade} (Elotech)…")
    e = Elotech(cfg)
    avisos, nao_verificado = [], {}
    ant = anterior("camara", cidade)
    cache = {str(x.get("empenho")): x["natureza"]
             for x in (ant.get("despesasInstitucionais") or {}).get("despesas") or []
             if x.get("natureza")}
    regs = e.empenhos()
    if not regs:
        raise ValueError(f"nenhum empenho de {ANO} na API Elotech — nada gravado")
    ant_n = (ant.get("despesasInstitucionais") or {}).get("totalNotas") or 0
    if ant_n and len(regs) < ant_n:
        raise ValueError(f"a fonte devolveu {len(regs)} empenhos, menos que os {ant_n} da "
                         "coleta anterior — dado anterior mantido")
    com_natureza(e, regs, cache)
    despesas = []
    for r in regs:
        nat = cache.get(str(r.get("empenho")))
        el = nat[4:6] if nat else None
        nome, doc = fornecedor(r)
        pago, empenhado = valor(r.get("valorPago")), round(
            (valor(r.get("valorEmpenhado")) or 0) - (valor(r.get("valorAnulado")) or 0), 2)
        despesas.append({"data": (r.get("data") or "")[:10] or None, "fornecedor": nome,
                         "cnpj": doc,
                         "categoria": ELEMENTO.get(el, f"Elemento {el}" if el else "Outros"),
                         "valor": pago if pago else empenhado,
                         "descricao": None if el in ELEMENTOS_SEM_DESCRICAO
                         else limpa_texto(r.get("historico")),
                         "empenho": str(r.get("empenho") or "") or None,
                         "elemento": el, "natureza": nat, "pago": pago, "empenhado": empenhado})
    despesas.sort(key=lambda x: -(x.get("valor") or 0))
    por_categoria = defaultdict(float)
    for x in despesas:
        por_categoria[x["categoria"]] = round(por_categoria[x["categoria"]] + (x["valor"] or 0), 2)
    inst = {"totalGeral": round(sum(x["valor"] or 0 for x in despesas), 2),
            "totalNotas": len(despesas), "entidadeNosRegistros": [e.nome_entidade],
            "porCategoria": dict(sorted(por_categoria.items(), key=lambda kv: -kv[1])),
            "despesas": despesas}

    vereadores = {}

    def _ver(nome):
        return vereadores.setdefault(norm(nome), {"nome": limpa_nome(nome) or nome,
                                                  "cargo": "Vereador(a)"})

    folha = None
    agora = _agora_local_cg()
    for recuo in range(4):
        mes = agora.month - recuo
        if mes < 1:
            break
        try:
            pessoas = e.paginado("/api/servidores", mesCompetencia=mes)
        except Exception as ex:
            avisos.append(f"folha da câmara: a consulta não respondeu ({type(ex).__name__})")
            break
        pessoas = [s for s in pessoas if valor(s.get("remuneracao")) is not None]
        if len(pessoas) < 5:
            continue
        por_cargo = defaultdict(lambda: {"servidores": 0, "proventos": 0.0})
        for s in pessoas:
            cargo = (s.get("descricaoCargo") or "cargo não informado").strip().upper()
            c = por_cargo[cargo]
            c["servidores"] += 1
            c["proventos"] = round(c["proventos"] + (valor(s.get("remuneracao")) or 0), 2)
            if "VEREADOR" in cargo:
                v = _ver(s.get("nome"))
                v["subsidioMensal"] = valor(s.get("remuneracao"))
                v["descontos"] = None
                v["referenciaFolha"] = f"{MESES[mes - 1]}/{ANO}"
        folha = {"competencia": f"{ANO}-{mes:02d}", "servidores": len(pessoas),
                 "proventos": round(sum(c["proventos"] for c in por_cargo.values()), 2),
                 "porCargo": dict(sorted(por_cargo.items(), key=lambda kv: -kv[1]["proventos"]))}
        break
    if not folha:
        nao_verificado["subsidio"] = ("não verificado: a folha de pagamento da câmara não "
                                      "devolveu servidores com remuneração nas competências "
                                      "recentes do portal")

    diarias_outros = {"pessoas": 0, "diarias": 0, "total": 0.0}
    nomes_outros = set()
    try:
        for r in e.paginado("/api/diarias"):
            nome = limpa_nome(r.get("nome"))
            val = valor(r.get("valorDiarias")) or 0
            if nome and vtse.situacao_tse(nome, cidade):
                v = _ver(nome)
                v.setdefault("diarias", []).append(
                    {"data": (r.get("dataSaida") or "")[:10] or None, "valor": val,
                     "descricao": limpa_texto(
                         f"{r.get('destino') or ''} — {r.get('motivo') or ''}", 220)})
                v[f"totalDiarias{ANO}"] = round(v.get(f"totalDiarias{ANO}", 0) + val, 2)
                v[f"numDiarias{ANO}"] = v.get(f"numDiarias{ANO}", 0) + 1
            else:
                diarias_outros["diarias"] += 1
                diarias_outros["total"] = round(diarias_outros["total"] + val, 2)
                if nome:
                    nomes_outros.add(norm(nome))
    except Exception as ex:
        avisos.append(f"diárias: a consulta não respondeu ({type(ex).__name__})")
    diarias_outros["pessoas"] = len(nomes_outros)

    ficam, outros = vtse.separar(vereadores.values(), cidade, ANO)
    if outros is None:
        avisos.append("município sem lista do TSE 2024 — vereadores não conferidos")
        outros = {"pessoas": 0, "diarias": 0, "total": 0.0}
    else:
        # 25/12/2026 (erro nosso, privacidade 2b aprovada pelo dono em 25/12/2026): o log do Actions é público —
        # nome de quem não é vereador confirmado não vai para o log, só a contagem.
        _nomes_fora = outros.pop("nomes", [])
        if _nomes_fora:
            log(f"  ℹ️ {cidade}: {len(_nomes_fora)} pessoa(s) não confirmada(s) pelo TSE 2024 — não entram como vereador (nomes fora do log)")
        outros.pop("juntados", None)
    diarias_nao_ver = {"pessoas": diarias_outros["pessoas"] + outros.get("pessoas", 0),
                       "diarias": diarias_outros["diarias"] + outros.get("diarias", 0),
                       "total": round(diarias_outros["total"] + outros.get("total", 0), 2)}
    for v in ficam:
        if v.get("diarias"):
            v["diarias"].sort(key=lambda x: x.get("data") or "", reverse=True)
    lista_ver = sorted(ficam, key=lambda v: v["nome"])

    import camaras_verba as cvb
    if cvb.verba_por_vereador({"vereadores": lista_ver, "despesasInstitucionais": inst}):
        nao_verificado["notasFiscais"] = "não verificado: " + cvb.TEXTO_NOTAS
    else:
        nao_verificado["verbaIndenizatoria"] = cvb.TEXTO_SEM
        nao_verificado["notasFiscais"] = "não verificado: " + cvb.TEXTO_NOTAS_SEM_VERBA

    contr = None
    try:
        contr = contratos(e)
    except Exception as ex:
        avisos.append(f"contratos: a consulta não respondeu ({type(ex).__name__})")

    agora_s = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    dados = {"cidade": cidade, "ibge": str(cfg["ibge"]), "ultimaAtualizacao": agora_s,
             "sistema": "Elotech",
             "fonte": f"Portal de transparência da câmara (Elotech) — {agora_s[:10]}",
             "portalOficial": ant.get("portalOficial") or
             f"https://{cfg['subdominio']}.oxy.elotech.com.br/portaltransparencia/{e.entidade}/",
             "portalTransparencia":
             f"https://{cfg['subdominio']}.oxy.elotech.com.br/portaltransparencia/{e.entidade}/",
             "temDadosFinanceiros": True,
             "totalVereadores": len([v for v in lista_ver if not v.get("exVereador")]),
             "vereadores": lista_ver, "despesasInstitucionais": inst,
             "naoVerificado": nao_verificado, "avisos": avisos}
    if folha:
        dados["folhaCamara"] = folha
    if contr:
        dados["contratos"] = contr
    if diarias_nao_ver["diarias"]:
        dados["diariasNaoVereadores"] = diarias_nao_ver
    cad = {norm(v.get("nomeCompleto") or v.get("nome")): v for v in ant.get("vereadores") or []}
    cad.update({norm(v.get("nome")): v for v in ant.get("vereadores") or []})
    for v in lista_ver:
        c = cad.get(norm(v["nome"]))
        if c:
            for k in ("partido", "foto", "urlPerfil", "email", "telefone", "nomeCompleto"):
                if c.get(k) and not v.get(k):
                    v[k] = c[k]
    gravar("camara", cidade, dados)
    log(f"  {cidade}: {len(lista_ver)} vereadores, {len(despesas)} empenhos, "
        f"{(contr or {}).get('quantidade', 0)} contratos")
    return dados


def coletar(tipo, cidade):
    cfgs = portais(tipo, cidade)
    if not cfgs:
        raise ValueError(f"sem portal Elotech confirmado para {tipo} de {cidade}")
    return coletar_prefeitura(cfgs[0]) if tipo == "prefeitura" else coletar_camara(cfgs[0])


if __name__ == "__main__":
    tipo = sys.argv[1]
    for cidade in sys.argv[2:]:
        coletar(tipo, cidade)
