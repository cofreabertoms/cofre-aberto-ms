#!/usr/bin/env python3
"""Cofre Aberto MS — Planos de Contratações Anuais (PCA) de órgãos de MS no PNCP.

15/12/2026 (aprovado pelo dono): o que os órgãos de MS planejam comprar no ano
seguinte, item a item, antes de gastar. Fonte: PNCP, consulta de PCA por órgão
(/api/consulta/v1/pca/usuario), só para CNPJs de órgãos de MS já conhecidos e
confirmados nas nossas bases (prefeituras e câmaras com IBGE iniciado em 50,
órgãos estaduais que já publicam compras no PNCP e estatais cadastradas) —
nenhuma consulta a órgão de outro estado.

Plano não é gasto: valor estimado do plano não é empenho nem pagamento, e a
página diz isso. Item com valor impossível (total de R$ 100 milhões ou mais, ou
unitário de R$ 10 milhões ou mais) fica na soma para bater com o PNCP, marcado
como sinal de atenção de provável erro de digitação, com o peso dele no total
do órgão declarado. Órgão cuja consulta não respondeu ou não trouxe plano fica
"não verificado" com o motivo — nunca como "não planeja comprar nada".
Ligação futura plano × contrato só por chave exata do PNCP.

Rodízio com limite de tempo: consulta primeiro quem nunca foi consultado e
depois quem foi consultado há mais tempo; o resto fica para a próxima coleta,
com o dado anterior preservado. Consultas pelo limite adaptativo do PNCP
(scripts/pncp_limite.py). Gera dados/pca_ms.json; cache em dados/pca_ms_cache.json.
Uso: python3 scripts/coletar_pca_ms.py [--minutos N] [--so CNPJ,CNPJ]
"""
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora_local as _agora_local_cg  # noqa: E402
import pncp_limite as pl  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
SAIDA, CACHE = DADOS / "pca_ms.json", DADOS / "pca_ms_cache.json"
API = "https://pncp.gov.br/api/consulta/v1/pca/usuario"
H = {"User-Agent": "Mozilla/5.0 (CofreAbertoMS; +https://cofreabertoms.com.br)"}
HOJE = _hoje_cg()
# de setembro em diante o plano que interessa é o do ano seguinte
ANO_ALVO = HOJE.year + 1 if HOJE.month >= 9 else HOJE.year
TETO_ITEM, TETO_UNITARIO = 100_000_000, 10_000_000


def _jload(p, padrao=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {} if padrao is None else padrao


def _dig(t):
    return re.sub(r"\D", "", str(t or ""))


def orgaos_ms():
    """{cnpj: {nome, tipo, cidade, ibge}} — só órgãos de MS já confirmados nas bases do site."""
    out = {}
    for e in _jload(ROOT / "config" / "municipios_diag.json").get("entes") or []:
        ibge = str(e.get("ibge") or "")
        if not ibge.startswith("50"):
            continue  # trava só-MS: município de outro estado nunca entra
        out[_dig(e["cnpj"])] = {"nome": f"Prefeitura de {e['municipio']}", "tipo": "prefeitura",
                                "cidade": e["municipio"], "ibge": ibge}
    for reg in (_jload(DADOS / "pncp_entes.json").get("municipios") or {}).values():
        ibge = str(reg.get("ibge") or "")
        cam = reg.get("camara") or {}
        if ibge.startswith("50") and cam.get("cnpj"):
            out[_dig(cam["cnpj"])] = {"nome": f"Câmara de {reg['cidade']}", "tipo": "camara",
                                      "cidade": reg["cidade"], "ibge": ibge}
    # órgãos estaduais: CNPJs que já publicaram compras de esfera estadual de MS no PNCP
    for c in _jload(DADOS / "governo_ms_licitacoes.json").get("compras") or []:
        cnpj = _dig((c.get("id") or "").split("-")[0])
        if len(cnpj) == 14 and cnpj not in out:
            out[cnpj] = {"nome": (c.get("orgao") or cnpj).title(), "tipo": "estadual",
                         "cidade": "Campo Grande", "ibge": "5002704"}
    for est in (_jload(DADOS / "pncp_estatais.json").get("estatais") or {}).values():
        if est.get("cnpj"):
            out[_dig(est["cnpj"])] = {"nome": est.get("nome") or est.get("sigla"), "tipo": "estadual",
                                      "cidade": "Campo Grande", "ibge": "5002704"}
    return out


def _primeiro(d, chaves):
    for k in chaves:
        if isinstance(d, dict) and d.get(k) not in (None, ""):
            return d[k]
    return None


def normalizar_item(it, total_orgao=None):
    """Item do PCA nos nomes que a página usa, aceitando os nomes de campo da API de consulta."""
    qtd = _primeiro(it, ("quantidadeEstimada", "quantidade", "qtdEstimada"))
    unit = _primeiro(it, ("valorUnitarioEstimado", "valorUnitario", "precoUnitarioEstimado"))
    total = _primeiro(it, ("valorTotalEstimado", "valorTotal", "valorEstimado"))
    if total is None and qtd is not None and unit is not None:
        total = float(qtd) * float(unit)
    total = round(float(total), 2) if total is not None else None
    unit = round(float(unit), 2) if unit is not None else None
    sinal = bool((total or 0) >= TETO_ITEM or (unit or 0) >= TETO_UNITARIO)
    return {"numero": _primeiro(it, ("numeroItem", "numero", "item")),
            "descricao": re.sub(r"\s+", " ", str(_primeiro(
                it, ("descricao", "descricaoItem", "objeto", "nome")) or "")).strip()[:300],
            "classificacao": _primeiro(it, ("nomeClassificacaoCatalogo", "classificacaoCatalogo",
                                            "nomeClassificacaoSuperior", "classificacaoSuperior")),
            "quantidade": qtd, "unidade": _primeiro(it, ("unidadeFornecimento", "unidadeMedida", "unidade")),
            "valorUnitario": unit, "valorTotal": total,
            "dataDesejada": str(_primeiro(it, ("dataDesejada", "dataPrevista", "dataContratacao")) or "")[:10] or None,
            "sinalDigitacao": sinal,
            "pesoNoOrgao": round(total / total_orgao * 100, 1) if sinal and total and total_orgao else None}


def consultar(cnpj, ano):
    """Planos do órgão no ano: (lista de registros, erro). Erro != sem plano."""
    registros, erro = [], None
    for classif in ("01", "02"):  # 01 material, 02 serviço
        pag = 1
        while True:
            try:
                r = pl.requisitar(API, params={"anoPca": ano, "cnpjOrgao": cnpj,
                                               "codigoClassificacaoSuperior": classif,
                                               "pagina": pag, "tamanhoPagina": 500},
                                  headers=H, timeout=60)
            except Exception as e:  # rede/timeout: motivo registrado, dado anterior preservado
                erro = f"a consulta ao PNCP não respondeu ({type(e).__name__})"
                break
            if r.status_code == 204:
                break
            if r.status_code == 429:
                erro = "o PNCP limitou as consultas (429) nesta coleta"
                break
            if r.status_code != 200:
                erro = f"o PNCP respondeu HTTP {r.status_code} na consulta do plano"
                break
            try:
                d = r.json()
            except ValueError:
                erro = "o PNCP devolveu resposta ilegível na consulta do plano"
                break
            registros += d.get("data") or []
            if pag >= (d.get("totalPaginas") or 1):
                break
            pag += 1
        if erro:
            break
    return registros, erro


def montar_orgao(cnpj, info, registros, erro, anterior):
    """Bloco gravado de um órgão. Sem plano confirmado = não verificado com motivo."""
    itens, ids = [], []
    for reg in registros or []:
        ano_reg = _primeiro(reg, ("anoPca", "ano"))
        if ano_reg is not None and int(ano_reg) != ANO_ALVO:
            continue
        idp = _primeiro(reg, ("idPcaPncp", "numeroControlePNCP", "id"))
        if idp:
            ids.append(str(idp))
        for it in reg.get("itens") or []:
            itens.append(it)
    if erro and anterior and anterior.get("itens"):
        return {**anterior, "erro": erro, "consultadoEm": HOJE.isoformat()}
    if not itens:
        return {**info, "cnpj": cnpj, "ano": ANO_ALVO, "itens": [], "totalPlanejado": None,
                "naoVerificado": erro or "nenhum plano de contratações do órgão foi localizado no PNCP "
                                          "para o ano — não verificado se o órgão não publicou ou se "
                                          "publicou fora do PNCP",
                "consultadoEm": HOJE.isoformat()}
    norm = [normalizar_item(it) for it in itens]
    # mesmo item pode vir nas duas classificações: chave exata número+descrição+valor
    vistos, unicos = set(), []
    for it in norm:
        k = (it["numero"], it["descricao"], it["valorTotal"])
        if k not in vistos:
            vistos.add(k)
            unicos.append(it)
    total = round(sum(it["valorTotal"] or 0 for it in unicos), 2)
    for it in unicos:
        if it["sinalDigitacao"] and it["valorTotal"] and total:
            it["pesoNoOrgao"] = round(it["valorTotal"] / total * 100, 1)
    unicos.sort(key=lambda x: -(x["valorTotal"] or 0))
    return {**info, "cnpj": cnpj, "ano": ANO_ALVO, "itens": unicos, "totalPlanejado": total,
            "itensComSinal": sum(1 for it in unicos if it["sinalDigitacao"]),
            "valorComSinal": round(sum(it["valorTotal"] or 0 for it in unicos if it["sinalDigitacao"]), 2),
            "idsPncp": sorted(set(ids)), "link": "https://pncp.gov.br/",
            "naoVerificado": None, "erro": erro, "consultadoEm": HOJE.isoformat()}


def main(args):
    minutos = float(args[args.index("--minutos") + 1]) if "--minutos" in args else 10
    so = {_dig(x) for x in args[args.index("--so") + 1].split(",")} if "--so" in args else set()
    orgaos = orgaos_ms()
    cache = _jload(CACHE)
    anterior = {o["cnpj"]: o for o in _jload(SAIDA).get("orgaos") or []}
    ordem = sorted(orgaos, key=lambda c: (cache.get(c) or {}).get("consultadoEm") or "")
    inicio, consultados, com_plano = time.time(), 0, 0
    for cnpj in ordem:
        if so and cnpj not in so:
            continue
        if (time.time() - inicio) / 60 > minutos:
            print(f"⏸ tempo esgotado ({minutos:g} min): {len(ordem) - consultados} órgãos ficam para a próxima coleta")
            break
        registros, erro = consultar(cnpj, ANO_ALVO)
        bloco = montar_orgao(cnpj, orgaos[cnpj], registros, erro, anterior.get(cnpj))
        cache[cnpj] = bloco
        consultados += 1
        com_plano += bool(bloco.get("itens"))
        if erro and "429" in erro:
            print("⚠️ PNCP limitou as consultas (429) — rodízio para aqui, dado anterior preservado")
            break
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    lista = []
    for cnpj, info in orgaos.items():
        bloco = cache.get(cnpj) or anterior.get(cnpj)
        if bloco and bloco.get("ano") == ANO_ALVO:
            lista.append(bloco)
        else:
            lista.append({**info, "cnpj": cnpj, "ano": ANO_ALVO, "itens": [], "totalPlanejado": None,
                          "naoVerificado": "órgão ainda não consultado no PNCP nesta base — "
                                            "a consulta entra no rodízio da coleta diária",
                          "consultadoEm": None})
    lista.sort(key=lambda o: -(o.get("totalPlanejado") or 0))
    com = [o for o in lista if o.get("itens")]
    saida = {"ano": ANO_ALVO, "ultimaAtualizacao": _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S"),
             "fonte": "Portal Nacional de Contratações Públicas (PNCP) — Planos de Contratações Anuais (PCA) "
                      "dos órgãos de MS, consulta por órgão",
             "fonteUrl": "https://pncp.gov.br/",
             "orgaosConsultados": len(lista), "orgaosComPlano": len(com),
             "totalPlanejado": round(sum(o["totalPlanejado"] or 0 for o in com), 2),
             "totalItens": sum(len(o["itens"]) for o in com),
             "itensComSinal": sum(o.get("itensComSinal") or 0 for o in com),
             "valorComSinal": round(sum(o.get("valorComSinal") or 0 for o in com), 2),
             "orgaos": lista}
    SAIDA.write_text(json.dumps(saida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("  " + pl.resumo())
    print(f"✅ pca_ms.json — {len(com)} de {len(lista)} órgãos de MS com plano {ANO_ALVO} "
          f"({saida['totalItens']} itens, R$ {saida['totalPlanejado']:,.2f} planejados; "
          f"{consultados} consultados nesta coleta)")


if __name__ == "__main__":
    main(sys.argv[1:])
