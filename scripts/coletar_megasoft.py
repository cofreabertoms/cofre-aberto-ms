#!/usr/bin/env python3
"""Cofre Aberto MS — coletor Megasoft (expansão do interior, 14/12/2026).

Portal público <sub>.megasofttransparencia.com.br, sem login: o token público do portal
vem de /api/configuracao/carregamento-inicial (mesmo fluxo da página; nunca gravado nem
impresso). Entidade confirmada pelo título/cidade/UF dessa resposta antes de qualquer
leitura. Empenhos com natureza na lista; folha/diárias com nome de servidor — nome só de
prefeito/vice e de vereador confirmado pelo TSE 2024, resto agregado. CPF filtrado na
coleta (contratos trazem CPF completo).

Uso: python3 scripts/coletar_megasoft.py prefeitura|camara "Anastácio" [...]
"""
import json, re, sys
from collections import defaultdict
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coletar_betha as cb  # noqa: E402
import vereadores_tse as vtse  # noqa: E402
import primeiro_escalao as pe  # noqa: E402
from coletar_betha import (ANO, ELEMENTO, ELEMENTOS_SEM_DESCRICAO, MESES, _agora_local_cg,  # noqa: E402
                           anterior, documento, gravar, limpa_nome, limpa_texto, log, norm, valor)

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "megasoft_portais.json"


def portais(tipo=None, cidade=None):
    d = json.load(open(CONFIG, encoding="utf-8"))["portais"]
    return [c for c in d if (not tipo or c["tipo"] == tipo)
            and (not cidade or norm(c["cidade"]) == norm(cidade))]


class Megasoft:
    def __init__(self, sub):
        self.base = f"https://{sub}.megasofttransparencia.com.br"
        self.s = requests.Session()
        r = self.s.get(self.base + "/api/configuracao/carregamento-inicial", timeout=60)
        r.raise_for_status()
        self.cfg_portal = r.json()
        self.s.headers["Authorization"] = "Bearer " + str(self.cfg_portal.get("tokenPortal") or "")
        self.s.headers["cliente-integrado"] = "megasoft-portal-da-transparencia"

    def paginado(self, rota, post=False, **params):
        regs, pagina = [], 1
        while True:
            if post:
                r = self.s.post(self.base + rota, json={**params, "pagina": pagina,
                                                        "tamanhoDaPagina": 2000}, timeout=120)
            else:
                r = self.s.get(self.base + rota, params={**params, "pagina": pagina,
                                                         "tamanhoDaPagina": 2000}, timeout=120)
            r.raise_for_status()
            j = r.json()
            lote = j.get("registros") or []
            regs += lote
            if len(regs) >= (j.get("total") or 0) or not lote:
                return regs
            pagina += 1


def abrir(cfg):
    m = Megasoft(cfg["subdominio"])
    titulo = m.cfg_portal.get("tituloDoTopo") or ""
    cidade_uf = norm(m.cfg_portal.get("cidade"))
    ok_nome = cb.entidade_e_prefeitura(titulo, cfg["cidade"]) if cfg["tipo"] == "prefeitura" \
        else cb.entidade_e_camara(titulo, cfg["cidade"]) or \
        norm(titulo) in ("CAMARA MUNICIPAL DE", "CAMARA MUNICIPAL")  # título truncado + cidade/UF
    if not ok_nome or norm(cfg["cidade"]) not in cidade_uf or (m.cfg_portal.get("uf") or "") != "MS":
        raise ValueError(f"entidade não confirmada no portal Megasoft: {titulo!r} "
                         f"({m.cfg_portal.get('cidade')}/{m.cfg_portal.get('uf')}) — nada lido")
    return m, titulo


def data_iso(x):
    mt = re.match(r"(\d{2})/(\d{2})/(\d{4})", x or "")
    return f"{mt.group(3)}-{mt.group(2)}-{mt.group(1)}" if mt else None


def empenhos(m):
    return m.paginado("/api/receitas-e-despesas/empenho/paginado",
                      dataInicial=f"01/01/{ANO}", dataFinal=f"31/12/{ANO}")


def natureza(r):
    nat = re.sub(r"\D", "", str(r.get("codigoDoElemento") or ""))[:6]
    return nat if len(nat) == 6 else None


def orgao_de(r):
    return re.sub(r"^\d+\s*-\s*", "", r.get("codigoENomeDoOrgao") or "").strip()


def item_prefeitura(r):
    nat = natureza(r)
    el = nat[4:6] if nat else None
    doc = (r.get("cnpjENomeDoFornecedor") or "").split("/")[0]
    return {"data": data_iso(r.get("data")), "empenho": str(r.get("numeroDoTcm") or "") or None,
            "natureza": nat, "fornecedor": limpa_nome(r.get("nomeDoFornecedor")),
            "documento": documento(doc),
            "empenhado": round((valor(r.get("valorTotalDoEmpenho")) or 0)
                               - (valor(r.get("valorDaAnulacaoDoEmpenho")) or 0), 2),
            "liquidado": round((valor(r.get("valorTotalDaLiquidacao")) or 0)
                               - (valor(r.get("valorDaAnulacaoDaLiquidacao")) or 0), 2),
            "pago": round((valor(r.get("valorTotalDoPagamento")) or 0)
                          - (valor(r.get("valorAnulacaoDoPagamento")) or 0), 2),
            "descricao": None if el in ELEMENTOS_SEM_DESCRICAO else limpa_texto(r.get("historico"))}


def contratos(m, orgao_principal=None):
    regs = m.paginado("/api/contratos-convenios-e-licitacoes/contrato/paginado",
                      post=True, ano=ANO)
    if orgao_principal:
        regs = [c for c in regs if norm(c.get("nomeDoOrgao")) == norm(orgao_principal)]
    lista = [{"numero": c.get("numero"), "assinatura": data_iso(c.get("data")),
              "contratado": limpa_nome(c.get("nomeDoFornecedor")),
              "documento": documento(c.get("cpfOuCnpjDoFornecedor")),
              "objeto": limpa_texto(c.get("objeto"), 220),
              "valorFinal": valor(c.get("valor")), "situacao": c.get("situacao")}
             for c in regs]
    lista.sort(key=lambda x: x.get("assinatura") or "", reverse=True)
    return {"ano": ANO, "quantidade": len(lista), "lista": lista} if lista else None


def coletar_prefeitura(cfg):
    cidade = cfg["cidade"]
    log(f"Coletando Prefeitura de {cidade} (Megasoft)…")
    m, titulo = abrir(cfg)
    avisos, nao_verificado = [], {}
    regs = empenhos(m)
    principal = [r for r in regs if cb.entidade_e_prefeitura(orgao_de(r), cidade)]
    if not principal:
        raise ValueError("nenhum empenho da entidade principal nos registros — nada gravado")
    nome_principal = orgao_de(principal[0])
    ant = anterior("prefeitura", cidade)
    lista = [item_prefeitura(r) for r in principal]
    ant_n = (ant.get("despesas") or {}).get("empenhos") or 0
    if ant_n and len(lista) < ant_n:
        raise ValueError(f"a fonte devolveu {len(lista)} empenhos, menos que os {ant_n} da "
                         "coleta anterior — dado anterior mantido")
    lista.sort(key=lambda x: (x.get("data") or "", x.get("empenho") or ""), reverse=True)
    despesas = {"totalEmpenhado": round(sum(x["empenhado"] or 0 for x in lista), 2),
                "totalLiquidado": round(sum(x["liquidado"] or 0 for x in lista), 2),
                "totalPago": round(sum(x["pago"] or 0 for x in lista), 2),
                "empenhos": len(lista), "empenhadoPorNaturezaMes": cb.por_natureza_mes(lista),
                "lista": lista}
    outras_ent = {}
    for rot, filtro in (("rpps", lambda o: cb.e_rpps(o)),
                        ("outras", lambda o: not cb.e_rpps(o))):
        grupo = [r for r in regs if orgao_de(r) != nome_principal
                 and not cb.entidade_e_camara(orgao_de(r), cidade) and filtro(orgao_de(r))]
        if grupo:
            itens = [item_prefeitura(r) for r in grupo]
            outras_ent[rot] = {"nome": "Previdência própria do município (entidades do portal)"
                               if rot == "rpps" else
                               "Fundos e demais entidades do Executivo (entidades do portal)",
                               "entidades": sorted({orgao_de(r) for r in grupo}),
                               "empenhos": len(itens),
                               "empenhadoPorNaturezaMes": cb.por_natureza_mes(itens)}

    diar = []
    try:
        for r in m.paginado("/api/orgaos-e-servidores/diaria/paginado",
                            dataInicial=f"01/01/{ANO}", dataFinal=f"31/12/{ANO}"):
            diar.append({"data": data_iso(r.get("dataDaSaida")), "favorecido": None,
                         "cargo": None, "valor": valor(r.get("valorDaDiaria"))})
    except Exception as e:
        avisos.append(f"diárias: a consulta não respondeu ({type(e).__name__})")
    diar.sort(key=lambda x: x.get("data") or "", reverse=True)
    if not diar:
        nao_verificado["diarias"] = (f"não verificado: a consulta de diárias do portal não "
                                     f"devolveu diárias de {ANO} nesta coleta")

    folha = {"porMes": {}, "mesesSemPublicacao": [], "primeiroEscalao": {}}
    agora = _agora_local_cg()
    for mes in range(1, agora.month + 1):
        try:
            pessoas = m.paginado("/api/orgaos-e-servidores/servidor/paginado", ano=ANO, mes=mes)
        except Exception:
            pessoas = []
        pessoas = [s for s in pessoas if valor(s.get("proventos")) is not None]
        if len(pessoas) < 100:
            folha["mesesSemPublicacao"].append(mes)
            continue
        folha["porMes"][str(mes)] = {
            "servidores": len(pessoas),
            "proventos": round(sum(valor(s.get("proventos")) or 0 for s in pessoas), 2),
            "descontos": round(sum(valor(s.get("descontos")) or 0 for s in pessoas), 2),
            "liquido": round(sum(valor(s.get("totalLiquido")) or 0 for s in pessoas), 2)}
        pv = [s for s in pessoas if pe.eh_primeiro_escalao(s.get("cargo"))]
        if pv:
            folha["primeiroEscalao"][str(mes)] = pe.ordenar([
                pe.item(limpa_nome(s.get("nome")), s.get("cargo"), valor(s.get("proventos")),
                        valor(s.get("descontos")), valor(s.get("totalLiquido")),
                        s.get("departamento") or s.get("orgao"), s)
                for s in pv if limpa_nome(s.get("nome"))])
        folha["competenciaMaisRecente"] = f"{ANO}-{mes:02d}"
        por_orgao = defaultdict(lambda: {"servidores": 0, "liquido": 0.0})
        for s in pessoas:
            c = por_orgao[s.get("departamento") or "departamento não informado"]
            c["servidores"] += 1
            c["liquido"] = round(c["liquido"] + (valor(s.get("totalLiquido")) or 0), 2)
        folha["porOrgao"] = dict(sorted(por_orgao.items(), key=lambda kv: -kv[1]["liquido"]))
    if not folha["porMes"]:
        nao_verificado["folha"] = ("não verificado: a folha de pagamento do portal não devolveu "
                                   "servidores com proventos nas competências de 2026 nesta coleta")

    contr = None
    try:
        contr = contratos(m, nome_principal)
    except Exception as e:
        avisos.append(f"contratos: a consulta não respondeu ({type(e).__name__})")

    agora_s = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    folha["prefeitoVice"] = pe.prefeito_vice(folha.get("primeiroEscalao"))
    dados = {"cidade": cidade, "ibge": str(cfg["ibge"]), "ultimaAtualizacao": agora_s,
             "sistema": "Megasoft",
             "fonte": f"Portal de transparência da prefeitura (Megasoft) — {agora_s[:10]}",
             "portalOficial": m.base + "/",
             "codigoEntidade": nome_principal, "entidadeNosRegistros": [nome_principal],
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
    log(f"Coletando Câmara Municipal de {cidade} (Megasoft)…")
    m, titulo = abrir(cfg)
    avisos, nao_verificado = [], {}
    regs = [r for r in empenhos(m) if cb.entidade_e_camara(orgao_de(r), cidade)]
    if not regs:
        raise ValueError(f"nenhum empenho de {ANO} da câmara nos registros — nada gravado")
    ant = anterior("camara", cidade)
    ant_n = (ant.get("despesasInstitucionais") or {}).get("totalNotas") or 0
    if ant_n and len(regs) < ant_n:
        raise ValueError(f"a fonte devolveu {len(regs)} empenhos, menos que os {ant_n} da "
                         "coleta anterior — dado anterior mantido")
    despesas = []
    for r in regs:
        nat = natureza(r)
        el = nat[4:6] if nat else None
        pago = round((valor(r.get("valorTotalDoPagamento")) or 0)
                     - (valor(r.get("valorAnulacaoDoPagamento")) or 0), 2)
        empenhado = round((valor(r.get("valorTotalDoEmpenho")) or 0)
                          - (valor(r.get("valorDaAnulacaoDoEmpenho")) or 0), 2)
        doc = (r.get("cnpjENomeDoFornecedor") or "").split("/")[0]
        despesas.append({"data": data_iso(r.get("data")),
                         "fornecedor": limpa_nome(r.get("nomeDoFornecedor")),
                         "cnpj": documento(doc),
                         "categoria": ELEMENTO.get(el, f"Elemento {el}" if el else "Outros"),
                         "valor": pago if pago else empenhado,
                         "descricao": None if el in ELEMENTOS_SEM_DESCRICAO
                         else limpa_texto(r.get("historico")),
                         "empenho": str(r.get("numeroDoTcm") or "") or None,
                         "elemento": el, "natureza": nat, "pago": pago, "empenhado": empenhado})
    despesas.sort(key=lambda x: -(x.get("valor") or 0))
    por_categoria = defaultdict(float)
    for x in despesas:
        por_categoria[x["categoria"]] = round(por_categoria[x["categoria"]] + (x["valor"] or 0), 2)
    inst = {"totalGeral": round(sum(x["valor"] or 0 for x in despesas), 2),
            "totalNotas": len(despesas), "entidadeNosRegistros": [orgao_de(regs[0])],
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
            pessoas = m.paginado("/api/orgaos-e-servidores/servidor/paginado", ano=ANO, mes=mes)
        except Exception as e:
            avisos.append(f"folha da câmara: a consulta não respondeu ({type(e).__name__})")
            break
        pessoas = [s for s in pessoas if valor(s.get("proventos")) is not None]
        if len(pessoas) < 5:
            continue
        por_cargo = defaultdict(lambda: {"servidores": 0, "proventos": 0.0})
        for s in pessoas:
            cargo = (s.get("cargo") or "cargo não informado").strip().upper()
            c = por_cargo[cargo]
            c["servidores"] += 1
            c["proventos"] = round(c["proventos"] + (valor(s.get("proventos")) or 0), 2)
            if "VEREADOR" in cargo:
                v = _ver(s.get("nome"))
                v["subsidioMensal"] = valor(s.get("proventos"))
                v["descontos"] = valor(s.get("descontos"))
                v["referenciaFolha"] = f"{MESES[mes - 1]}/{ANO}"
        folha = {"competencia": f"{ANO}-{mes:02d}", "servidores": len(pessoas),
                 "proventos": round(sum(c["proventos"] for c in por_cargo.values()), 2),
                 "porCargo": dict(sorted(por_cargo.items(), key=lambda kv: -kv[1]["proventos"]))}
        break
    if not folha:
        nao_verificado["subsidio"] = ("não verificado: a folha de pagamento da câmara não "
                                      "devolveu servidores com proventos nas competências "
                                      "recentes do portal")

    diarias_outros = {"pessoas": 0, "diarias": 0, "total": 0.0}
    nomes_outros = set()
    try:
        for r in m.paginado("/api/orgaos-e-servidores/diaria/paginado",
                            dataInicial=f"01/01/{ANO}", dataFinal=f"31/12/{ANO}"):
            nome = limpa_nome(r.get("nomeDoFuncionario"))
            val = valor(r.get("valorDaDiaria")) or 0
            if nome and vtse.situacao_tse(nome, cidade):
                v = _ver(nome)
                v.setdefault("diarias", []).append(
                    {"data": data_iso(r.get("dataDaSaida")), "valor": val,
                     "descricao": limpa_texto(
                         f"{r.get('destino') or ''} — {r.get('motivoDaViagem') or ''}", 220)})
                v[f"totalDiarias{ANO}"] = round(v.get(f"totalDiarias{ANO}", 0) + val, 2)
                v[f"numDiarias{ANO}"] = v.get(f"numDiarias{ANO}", 0) + 1
            else:
                diarias_outros["diarias"] += 1
                diarias_outros["total"] = round(diarias_outros["total"] + val, 2)
                if nome:
                    nomes_outros.add(norm(nome))
    except Exception as e:
        avisos.append(f"diárias: a consulta não respondeu ({type(e).__name__})")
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
        contr = contratos(m)
    except Exception as e:
        avisos.append(f"contratos: a consulta não respondeu ({type(e).__name__})")

    agora_s = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    dados = {"cidade": cidade, "ibge": str(cfg["ibge"]), "ultimaAtualizacao": agora_s,
             "sistema": "Megasoft",
             "fonte": f"Portal de transparência da câmara (Megasoft) — {agora_s[:10]}",
             "portalOficial": ant.get("portalOficial") or m.base + "/",
             "portalTransparencia": m.base + "/",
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
        raise ValueError(f"sem portal Megasoft confirmado para {tipo} de {cidade}")
    return coletar_prefeitura(cfgs[0]) if tipo == "prefeitura" else coletar_camara(cfgs[0])


if __name__ == "__main__":
    tipo = sys.argv[1]
    for cidade in sys.argv[2:]:
        coletar(tipo, cidade)
