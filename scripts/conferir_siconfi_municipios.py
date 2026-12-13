#!/usr/bin/env python3
"""
Cofre Aberto MS — conferência independente de câmaras e prefeituras do interior com o SICONFI (Tesouro Nacional).

O que compara (03/12/2026, opção A aprovada pelo dono):
  - MSC orçamentária (matriz de saldos contábeis que o município declara ao Tesouro todo mês): EMPENHADO acumulado do ano
    por natureza de despesa (categoria + grupo + modalidade + elemento, 6 dígitos), até o último mês entregue, contra a
    soma dos empenhos coletados no portal da entidade com data de emissão até esse mês. Câmara = poder/órgão 20231;
    prefeitura = Executivo (10131), que no SICONFI inclui os fundos (saúde, assistência, FUNDEB…): o lado do site soma a
    prefeitura e os fundos do mesmo portal (só totais por natureza; aprovado pelo dono em 03/12/2026, sem página própria).
    O regime próprio de previdência (RPPS) é outro código (10132) e é conferido à parte ("rpps:<cidade>").
  - Liquidado e pago NÃO são comparados no meio do ano: o portal traz os valores até hoje e a MSC só até o mês entregue.
  - É conferência de TOTAIS (por natureza), não de registro: indicador à parte. Diferença é divergência (sem tolerância,
    além de meio centavo de arredondamento).
  - Natureza que só existe de um lado também é divergência (o lado sem valor conta como zero).

Grava dados/siconfi_conferencia.json (câmaras; com --prefeituras sozinho, dados/siconfi_conferencia_prefeituras.json): {entidade: {mesReferencia, naturezas: [{natureza, site, siconfi, diferenca}],
resultado: confere|diverge|nao_verificado, motivo}}. Sem dados pessoais (só somas por natureza).

Uso: python3 scripts/conferir_siconfi_municipios.py [--camaras] [--prefeituras]
"""

import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora as _agora_cg, agora_local as _agora_local_cg  # noqa: E402,F401 — datas em Campo Grande
import json, sys, time, unicodedata, re
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
API = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt"
CONTAS_EMPENHADO = ("6221301", "6221302", "6221303", "6221304")  # a liquidar, em liquidação, liquidado a pagar, pago
PODER = {"camara": ("20231",), "prefeitura": ("10131",), "rpps": ("10132",)}
# 03/12/2026: "PREV" em qualquer parte (ITAPREV, PREVISCA, "INSTITUTO PREV."), menos "PREVENÇÃO" — antes, nomes abreviados
# (Aparecida do Taboado, Itaporã) não eram reconhecidos e as aposentadorias entravam no Executivo
RPPS = re.compile(r"PREV(?!EN)|APOSENT|PENS(AO|OES)|\bRPPS\b")


def e_rpps(nome):
    return bool(RPPS.search(norm(nome)))


def norm(t):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper()).strip()


def ibge_por_cidade():
    try:
        return {norm(m["nome"]): m["codigo"] for m in json.load(open(DADOS / "ibge_ms.json", encoding="utf-8"))["municipios"]}
    except Exception:
        return {}


def msc(ibge, ano, mes):
    itens, offset = [], 0
    while True:
        r = requests.get(f"{API}/msc_orcamentaria", params={"id_ente": ibge, "an_referencia": ano, "me_referencia": mes, "co_tipo_matriz": "MSCC",
                                                              "classe_conta": 6, "id_tv": "ending_balance", "offset": offset}, timeout=(10, 120))
        r.raise_for_status()
        j = r.json()
        itens += j.get("items") or []
        if not j.get("hasMore"):
            return itens
        offset += len(j.get("items") or [])


def empenhado_msc(itens, poderes):
    s = defaultdict(float)
    for i in itens:
        if str(i.get("poder_orgao")) in poderes and str(i.get("conta_contabil"))[:7] in CONTAS_EMPENHADO and i.get("natureza_conta") == "C":
            s[str(i.get("natureza_despesa"))[:6]] += float(i.get("valor") or 0)
    return s


def ultimo_mes(ibge, ano, ate):
    """Último mês com MSC entregue (com saldo de empenho no poder pedido): tenta de 'ate' para trás."""
    for m in range(ate, 0, -1):
        try:
            it = msc(ibge, ano, m)
        except Exception:
            continue
        if it:
            return m, it
    return None, []


def site_ate_mes(tipo, d, ano, mes):
    """Empenhado do portal por natureza, emitido no ano conferido até o mês (inclusive).

    13/12/2026 (correção de erro nosso): o filtro da câmara olhava só o mês, sem o ano — um empenho de
    outro ano que ficasse no arquivo (ex.: na virada do ano) entraria na soma do ano conferido. Hoje não
    muda número nenhum (todas as despesas coletadas são de 2026). Nas prefeituras a soma guardada já é
    por mês do ano corrente (empenhadoPorNaturezaMes), sem data por empenho para filtrar.
    """
    s = defaultdict(float)
    if tipo == "camara":
        for x in ((d.get("despesasInstitucionais") or {}).get("despesas") or []):
            if x.get("natureza") and x.get("data") and int(x["data"][:4]) == ano and int(x["data"][5:7]) <= mes and x.get("empenhado") is not None:
                s[x["natureza"]] += x["empenhado"]
    else:
        fontes = [] if tipo == "rpps" else [(d.get("despesas") or {}).get("empenhadoPorNaturezaMes") or {}]
        for o in (d.get("outrasEntidadesExecutivo") or {}).values():
            if e_rpps(o.get("nome")) == (tipo == "rpps"):
                fontes.append(o.get("empenhadoPorNaturezaMes") or {})
        for pnm in fontes:
            for nat, ms in pnm.items():
                s[nat] += sum(v for m, v in ms.items() if int(m) <= mes)
    return s


def composicao(tipo, d):
    """Entidades do portal somadas do lado do site (nomes como o portal publica)."""
    out = [] if tipo == "rpps" else (d.get("entidadeNosRegistros") or [])[:1]
    return out + [o.get("nome") for o in (d.get("outrasEntidadesExecutivo") or {}).values() if e_rpps(o.get("nome")) == (tipo == "rpps")]


def conferir(tipo, cidade, d, ibge, ano, mes_max, cache):
    if tipo == "camara" and not any(x.get("natureza") for x in ((d.get("despesasInstitucionais") or {}).get("despesas") or [])):
        return {"resultado": "nao_verificado", "motivo": "a coleta desta câmara ainda não tem a natureza de despesa de cada empenho"}
    av = [a for a in d.get("avisos") or [] if "outras entidades" in a]
    if tipo != "camara" and av:
        # 03/12/2026: o motivo repete o aviso da coleta (tempo, código com erro ou entidade da consolidada não lida, com o nome)
        return {"resultado": "nao_verificado", "motivo": "fundos do Executivo não lidos por completo no portal nesta coleta: " + " | ".join(av)}
    if ibge not in cache:
        cache[ibge] = ultimo_mes(ibge, ano, mes_max)
    mes, itens = cache[ibge]
    if not mes:
        return {"resultado": "nao_verificado", "motivo": f"o município não entregou a MSC de {ano} ao Tesouro (ou o SICONFI não respondeu)"}
    fonte = empenhado_msc(itens, PODER[tipo])
    if not fonte:
        return {"resultado": "nao_verificado", "mesReferencia": f"{mes:02d}/{ano}",
                "motivo": "a MSC entregue ao Tesouro não traz empenho deste poder (a entidade não declarou separadamente)"}
    site = site_ate_mes(tipo, d, ano, mes)
    nats = []
    for k in sorted(set(site) | set(fonte)):
        a, b = round(site.get(k, 0), 2), round(fonte.get(k, 0), 2)
        if a == 0 and b == 0:
            continue
        nats.append({"natureza": k, "site": a, "siconfi": b, "diferenca": round(a - b, 2)})
    div = [n for n in nats if abs(n["diferenca"]) >= 0.005]
    ts, tf = round(sum(site.values()), 2), round(sum(fonte.values()), 2)
    return {"resultado": "diverge" if div else "confere", "mesReferencia": f"{mes:02d}/{ano}",
            "totalSite": ts, "totalSiconfi": tf, "diferencaTotal": round(ts - tf, 2),
            **({"entidadesSomadas": composicao(tipo, d)} if tipo != "camara" else {}),
            "naturezas": nats, "naturezasConferidas": len(nats) - len(div), "naturezasDivergentes": len(div),
            "fonteUrl": f"{API}/msc_orcamentaria?id_ente={ibge}&an_referencia={ano}&me_referencia={mes}&co_tipo_matriz=MSCC&classe_conta=6&id_tv=ending_balance"}


def main(tipos):
    agora = _agora_local_cg()
    ano, mes_max = agora.year, max(1, agora.month - 1)
    ib, cache, out = ibge_por_cidade(), {}, {}
    pastas = {"camara": "camaras", "prefeitura": "prefeituras"}
    for tipo in tipos:
        for p in sorted((DADOS / pastas[tipo]).glob("*.json")):
            d = json.load(open(p, encoding="utf-8"))
            cidade = d.get("cidade") or p.stem
            ibge = d.get("ibge") or ib.get(norm(cidade))
            chave = f"{tipo}:{p.stem}"
            if not ibge:
                out[chave] = {"cidade": cidade, "tipo": tipo, "resultado": "nao_verificado", "motivo": "código IBGE do município não encontrado"}
                continue
            try:
                r = conferir(tipo, cidade, d, ibge, ano, mes_max, cache)
            except Exception as e:
                r = {"resultado": "nao_verificado", "motivo": f"o SICONFI não respondeu ({type(e).__name__})"}
            out[chave] = {"cidade": cidade, "tipo": tipo, "ibge": ibge, "coletaDoSite": d.get("ultimaAtualizacao"), **r}
            if tipo == "prefeitura" and any(e_rpps(o.get("nome")) for o in (d.get("outrasEntidadesExecutivo") or {}).values()):
                try:
                    rr = conferir("rpps", cidade, d, ibge, ano, mes_max, cache)
                except Exception as e:
                    rr = {"resultado": "nao_verificado", "motivo": f"o SICONFI não respondeu ({type(e).__name__})"}
                out[f"rpps:{p.stem}"] = {"cidade": cidade, "tipo": "rpps", "ibge": ibge, "coletaDoSite": d.get("ultimaAtualizacao"), **rr}
                print(f"rpps {cidade}: {rr['resultado']}" + (f" — site {rr.get('totalSite'):,.2f} × SICONFI {rr.get('totalSiconfi'):,.2f}" if rr.get("naturezas") is not None else f" — {rr.get('motivo')}"), flush=True)
            print(f"{tipo} {cidade}: {r['resultado']}" + (f" — {r.get('mesReferencia')}: site {r.get('totalSite'):,.2f} × SICONFI {r.get('totalSiconfi'):,.2f}; "
                                                         f"{r.get('naturezasConferidas')} naturezas batem, {r.get('naturezasDivergentes')} divergem"
                                                         if r.get("naturezas") is not None else f" — {r.get('motivo')}"), flush=True)
            time.sleep(0.3)
    # 03/12/2026: prefeituras em arquivo próprio — cada job do robô entrega o seu (câmaras e prefeituras rodam em paralelo e
    # o artefato baixado por último apagaria o resultado do outro)
    arq = "siconfi_conferencia.json" if "camara" in tipos else "siconfi_conferencia_prefeituras.json"
    (DADOS / arq).write_text(json.dumps({"geradoEm": agora.strftime("%Y-%m-%dT%H:%M:%S"),
                                                               "metodo": "MSC orçamentária (SICONFI): empenhado acumulado por natureza de despesa (6 dígitos) até o último mês entregue, contra a soma dos empenhos do portal emitidos até o mesmo mês",
                                                               "entidades": out}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    a = set(sys.argv[1:])
    main([t for t, f in (("camara", "--camaras"), ("prefeitura", "--prefeituras")) if not a or f in a])
