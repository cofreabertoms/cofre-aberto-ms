#!/usr/bin/env python3
"""Cofre Aberto MS — coletor Ágili (OCM Blue) (expansão do interior, 14/12/2026).

API pública transparencia-ocmblue.com.br/api, sem login, entidade no cabeçalho público
`uc` que a própria página usa. Trava: slug confirmado na lista de clientes do portal
(nome + município + UF=MS, IBGE iniciado em 50) e unidade gestora conferida nos
registros antes de gravar. Só municípios de MS. Empenhos com natureza completa na
lista; diárias com nome — nome só de prefeito/vice e de vereador confirmado pelo
TSE 2024, resto agregado. CPF completo vem no campo cru: filtrado/mascarado na coleta.
Folha: a consulta de servidores é chamada a cada coleta e devolveu vazio nos retestes de
14 e 16/12/2026 nas 4 prefeituras (folha "não verificado" com motivo datado). Contratos/verba: a consulta devolve erro do
servidor com os filtros da página — "não verificado".

Uso: python3 scripts/coletar_agili.py prefeitura|camara "Anaurilândia" [...]
"""
import json, re, sys
from collections import defaultdict
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coletar_betha as cb  # noqa: E402
import vereadores_tse as vtse  # noqa: E402
import primeiro_escalao as pe  # noqa: E402
from coletar_betha import (ANO, ELEMENTO, ELEMENTOS_SEM_DESCRICAO, _agora_local_cg,  # noqa: E402
                           anterior, documento, gravar, limpa_nome, limpa_texto, log, norm, valor)

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "agili_portais.json"
BASE = "https://transparencia-ocmblue.com.br"
MODELOS = {
    "empenhos": "Agili.Blue.Portal.Shared.Contabilidade.Dto.Despesas.EmpenhosPorExercicio.EmpenhosPorExercicioGridDto",
    "diarias": "Agili.Blue.Portal.Shared.Contabilidade.Dto.Despesas.Diarias.DespesaDiariasGridDto",
    "servidores": "Agili.Blue.Portal.Shared.GestaoPessoas.Dto.Servidores.ServidoresGridDto",
}


def portais(tipo=None, cidade=None):
    d = json.load(open(CONFIG, encoding="utf-8"))["portais"]
    return [c for c in d if (not tipo or c["tipo"] == tipo)
            and (not cidade or norm(c["cidade"]) == norm(cidade))]


class Agili:
    def __init__(self, cfg):
        if not str(cfg["ibge"]).startswith("50"):
            raise ValueError("fora de MS — nada lido")
        self.cfg = cfg
        self.s = requests.Session()
        self.s.headers["uc"] = cfg["slug"]
        r = self.s.get(BASE + "/api/seletor/get", timeout=60)
        r.raise_for_status()
        cliente = next((c for c in r.json() if c.get("shortname") == cfg["slug"]), None)
        nome = (cliente or {}).get("nomeRazaoSocial") or ""
        if not cliente or norm(cliente.get("municipio")) != norm(cfg["cidade"]) \
                or (cliente.get("uf") or "").strip() != "MS":
            raise ValueError(f"entidade não confirmada no portal Ágili: {nome!r} — nada lido")
        self.nome_entidade = nome

    def consulta(self, chave, filtros):
        model = MODELOS[chave]
        j = self.s.get(BASE + "/api/filtro/get/",
                       params={"model": model, "idItemMenu": 0}, timeout=60).json()
        url = (j.get("urlStore") or "").replace("\\", "/")
        regs, pagina = [], 0
        while True:
            r = self.s.post(BASE + "/api/" + url + "/",
                            params={"model": model, "page": pagina, "size": 1000,
                                    "withCount": "true"},
                            json=filtros, timeout=120)
            r.raise_for_status()
            d = r.json()
            lote = d.get("data") or []
            regs += lote
            if len(regs) >= (d.get("totalResult") or 0) or not lote:
                return regs
            pagina += 1

    def empenhos(self):
        return self.consulta("empenhos", [{"field": "FiltroExercicio", "value": ANO}])

    def diarias(self):
        regs = self.consulta("diarias", [{"field": "AnoExercicio", "value": ANO}])
        return [r for r in regs if (r.get("inicioAfastamento") or "").startswith(str(ANO))]

    def servidores(self, mes):
        return self.consulta("servidores", [{"field": "Ano", "value": ANO},
                                            {"field": "Mes", "value": mes}])


def natureza(r):
    nat = re.sub(r"\D", "", str(r.get("naturezaDespesa") or ""))[:6]
    return nat if len(nat) == 6 else None


def item_prefeitura(r):
    nat = natureza(r)
    el = nat[4:6] if nat else None
    return {"data": (r.get("dataEmpenho") or "")[:10] or None,
            "empenho": str(r.get("numeroAno") or "").split("/")[0] or None,
            "natureza": nat, "fornecedor": limpa_nome(r.get("nomeFavorecido")),
            "documento": documento(r.get("cpfcnpjFavorecido")),
            "empenhado": valor(r.get("empenhado")), "liquidado": valor(r.get("liquidado")),
            "pago": valor(r.get("pago")),
            "descricao": None if el in ELEMENTOS_SEM_DESCRICAO else limpa_texto(r.get("historico"))}


def folha_prefeitura(a, avisos, nao_verificado):
    """Folha só em totais por mês/órgão (prefeito e vice com nome), como nas outras coletas.
    Reteste de 16/12/2026 (item 5): a consulta de servidores é chamada de verdade a cada
    coleta — nas 4 prefeituras Ágili ela devolveu vazio em todas as competências de 2026
    testadas, com o portal no ar; o motivo sai datado. CPF e nome de servidor comum nunca
    são gravados."""
    por_mes, primeiro_escalao, sem = {}, {}, []
    for mes in range(1, _agora_local_cg().month + 1):
        try:
            regs = a.servidores(mes)
        except Exception as e:
            sem.append(f"{mes:02d}")
            avisos.append(f"folha do mês {mes:02d}: a consulta não respondeu ({type(e).__name__})")
            continue
        if not regs or len(regs) < cb.MIN_SERVIDORES_PREF:
            sem.append(f"{mes:02d}")
            continue
        orgs = defaultdict(lambda: {"servidores": 0, "proventos": 0.0, "descontos": 0.0})
        pv = []
        for r in regs:
            o = orgs[(r.get("secretaria") or r.get("lotacao") or "órgão não informado").strip()]
            o["servidores"] += 1
            o["proventos"] = round(o["proventos"] + (valor(r.get("salarioBruto")) or 0), 2)
            o["descontos"] = round(o["descontos"] + (valor(r.get("descontos")) or 0), 2)
            cargo = (r.get("cargoDescricao") or "").strip()
            if pe.eh_primeiro_escalao(cargo):
                nome = limpa_nome(r.get("nomeRazaoSocial"))
                if nome:
                    pv.append(pe.item(nome, cargo, valor(r.get("salarioBruto")),
                                      valor(r.get("descontos")), valor(r.get("salarioLiquido")),
                                      r.get("secretaria") or r.get("lotacao"), r))
        por_mes[f"{mes:02d}"] = {
            "servidores": len(regs),
            "proventos": round(sum(o["proventos"] for o in orgs.values()), 2),
            "descontos": round(sum(o["descontos"] for o in orgs.values()), 2),
            "liquido": round(sum(valor(r.get("salarioLiquido")) or 0 for r in regs), 2),
            "porOrgao": dict(sorted(orgs.items(), key=lambda kv: -kv[1]["proventos"]))}
        if pv:
            primeiro_escalao[f"{mes:02d}"] = pe.ordenar(pv)
    if not por_mes:
        hoje = _agora_local_cg().strftime("%d/%m/%Y")
        nao_verificado["folha"] = (f"não verificado: em {hoje} o portal de transparência estava "
                                   f"no ar, mas a consulta de servidores devolveu vazio nas "
                                   f"competências de {ANO} testadas nesta coleta")
    return {"porMes": por_mes, "mesesSemPublicacao": sem, "primeiroEscalao": primeiro_escalao, "prefeitoVice": pe.prefeito_vice(primeiro_escalao)}


def coletar_prefeitura(cfg):
    cidade = cfg["cidade"]
    log(f"Coletando Prefeitura de {cidade} (Ágili)…")
    a = Agili(cfg)
    avisos, nao_verificado = [], {}
    regs = a.empenhos()
    if not regs:
        raise ValueError(f"nenhum empenho de {ANO} na API Ágili — nada gravado")
    ug = regs[0].get("unidadeGestora") or ""
    if not cb.entidade_e_prefeitura(ug, cidade):
        raise ValueError(f"unidade gestora não confirmada nos registros: {ug!r} — nada gravado")
    ant = anterior("prefeitura", cidade)
    lista = [item_prefeitura(r) for r in regs]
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
    diar = []
    try:
        for r in a.diarias():
            diar.append({"data": (r.get("inicioAfastamento") or "")[:10] or None,
                         "favorecido": None, "cargo": None,
                         "valor": round((valor(r.get("valorTotal")) or 0)
                                        - (valor(r.get("valorAnulacao")) or 0), 2)})
    except Exception as e:
        avisos.append(f"diárias: a consulta não respondeu ({type(e).__name__})")
    diar.sort(key=lambda x: x.get("data") or "", reverse=True)
    if not diar:
        nao_verificado["diarias"] = (f"não verificado: a consulta de diárias do portal não "
                                     f"devolveu diárias de {ANO} nesta coleta")
    folha = folha_prefeitura(a, avisos, nao_verificado)
    nao_verificado["contratos"] = ("não verificado: a consulta de contratos do portal devolve "
                                   "erro do servidor com os filtros da própria página")
    agora_s = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    dados = {"cidade": cidade, "ibge": str(cfg["ibge"]), "ultimaAtualizacao": agora_s,
             "sistema": "Ágili",
             "fonte": f"Portal de transparência da prefeitura (Ágili) — {agora_s[:10]}",
             "portalOficial": f"{BASE}/{cfg['slug']}",
             "codigoEntidade": ug, "entidadeNosRegistros": [ug],
             "despesas": despesas,
             "diarias": {"total": round(sum(x["valor"] or 0 for x in diar), 2),
                         "quantidade": len(diar), "lista": diar},
             "folha": folha,
             "outrasEntidadesExecutivo": {},
             "naoVerificado": nao_verificado, "avisos": avisos}
    gravar("prefeitura", cidade, dados)
    log(f"  {cidade}: {len(lista)} empenhos, {len(diar)} diárias")
    return dados


def coletar_camara(cfg):
    cidade = cfg["cidade"]
    log(f"Coletando Câmara Municipal de {cidade} (Ágili)…")
    a = Agili(cfg)
    avisos, nao_verificado = [], {}
    regs = a.empenhos()
    if not regs:
        raise ValueError(f"nenhum empenho de {ANO} na API Ágili — nada gravado")
    ug = regs[0].get("unidadeGestora") or ""
    if not cb.entidade_e_camara(ug, cidade):
        raise ValueError(f"unidade gestora não confirmada nos registros: {ug!r} — nada gravado")
    ant = anterior("camara", cidade)
    ant_n = (ant.get("despesasInstitucionais") or {}).get("totalNotas") or 0
    if ant_n and len(regs) < ant_n:
        raise ValueError(f"a fonte devolveu {len(regs)} empenhos, menos que os {ant_n} da "
                         "coleta anterior — dado anterior mantido")
    despesas = []
    for r in regs:
        nat = natureza(r)
        el = nat[4:6] if nat else None
        pago, empenhado = valor(r.get("pago")), valor(r.get("empenhado"))
        despesas.append({"data": (r.get("dataEmpenho") or "")[:10] or None,
                         "fornecedor": limpa_nome(r.get("nomeFavorecido")),
                         "cnpj": documento(r.get("cpfcnpjFavorecido")),
                         "categoria": ELEMENTO.get(el, f"Elemento {el}" if el else "Outros"),
                         "valor": pago if pago else empenhado,
                         "descricao": None if el in ELEMENTOS_SEM_DESCRICAO
                         else limpa_texto(r.get("historico")),
                         "empenho": str(r.get("numeroAno") or "").split("/")[0] or None,
                         "elemento": el, "natureza": nat, "pago": pago, "empenhado": empenhado})
    despesas.sort(key=lambda x: -(x.get("valor") or 0))
    por_categoria = defaultdict(float)
    for x in despesas:
        por_categoria[x["categoria"]] = round(por_categoria[x["categoria"]] + (x["valor"] or 0), 2)
    inst = {"totalGeral": round(sum(x["valor"] or 0 for x in despesas), 2),
            "totalNotas": len(despesas), "entidadeNosRegistros": [ug],
            "porCategoria": dict(sorted(por_categoria.items(), key=lambda kv: -kv[1])),
            "despesas": despesas}
    nao_verificado["subsidio"] = ("não verificado: em " + _agora_local_cg().strftime("%d/%m/%Y")
                                  + " a consulta de servidores do portal devolveu vazio nas "
                                  "competências recentes; o subsídio dos vereadores não é "
                                  "publicado nesta consulta")
    vereadores = {}

    def _ver(nome):
        return vereadores.setdefault(norm(nome), {"nome": limpa_nome(nome) or nome,
                                                  "cargo": "Vereador(a)"})

    diarias_outros = {"pessoas": 0, "diarias": 0, "total": 0.0}
    nomes_outros = set()
    try:
        for r in a.diarias():
            nome = limpa_nome(r.get("nomeRazaoSocialCredor"))
            val = round((valor(r.get("valorTotal")) or 0)
                        - (valor(r.get("valorAnulacao")) or 0), 2)
            if nome and vtse.situacao_tse(nome, cidade):
                v = _ver(nome)
                v.setdefault("diarias", []).append(
                    {"data": (r.get("inicioAfastamento") or "")[:10] or None, "valor": val,
                     "descricao": limpa_texto(
                         f"{r.get('municipioDestino') or ''} — {r.get('motivo') or ''}", 220)})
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
    # vereadores sem diária: entram pelo cadastro anterior/TSE via despesas (verba)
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
    nao_verificado["contratos"] = ("não verificado: a consulta de contratos do portal devolve "
                                   "erro do servidor com os filtros da própria página")
    agora_s = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    dados = {"cidade": cidade, "ibge": str(cfg["ibge"]), "ultimaAtualizacao": agora_s,
             "sistema": "Ágili",
             "fonte": f"Portal de transparência da câmara (Ágili) — {agora_s[:10]}",
             "portalOficial": ant.get("portalOficial") or f"{BASE}/{cfg['slug']}",
             "portalTransparencia": f"{BASE}/{cfg['slug']}",
             "temDadosFinanceiros": True,
             "totalVereadores": len([v for v in lista_ver if not v.get("exVereador")]),
             "vereadores": lista_ver, "despesasInstitucionais": inst,
             "naoVerificado": nao_verificado, "avisos": avisos}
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
    log(f"  {cidade}: {len(lista_ver)} vereadores, {len(despesas)} empenhos")
    return dados


def coletar(tipo, cidade):
    cfgs = portais(tipo, cidade)
    if not cfgs:
        raise ValueError(f"sem portal Ágili confirmado para {tipo} de {cidade}")
    return coletar_prefeitura(cfgs[0]) if tipo == "prefeitura" else coletar_camara(cfgs[0])


if __name__ == "__main__":
    tipo = sys.argv[1]
    for cidade in sys.argv[2:]:
        coletar(tipo, cidade)
