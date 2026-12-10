"""Cofre Aberto MS — limites constitucionais das câmaras municipais do interior (dados/camaras_limites.json).

Aprovado pelo dono em 10/12/2026 (regras na seção 3.0 do ICP_DOCUMENTACAO.md). Para cada câmara com dados no site:

1. Gasto total × art. 29-A (exercício fechado de 2025): limite = % da população × receita-base de 2024 do município
   (regra estrita da Constituição: tributos — natureza de receita 1.1 — mais as transferências dos arts. 153, §5º, 158 e
   159: FPM, ITR, IOF-ouro, ICMS, IPVA, IPI-exportação e CIDE). Gasto = empenhado de 2025 do Poder Legislativo
   (poder 20231 na MSC do SICONFI), sem inativos e pensionistas (3.1.90.01 e 3.1.90.03).
   Faixas: até 100 mil hab. 7%; até 300 mil 6%; até 500 mil 5%; até 3 milhões 4,5%; até 8 milhões 4%; acima 3,5%.
2. Folha × 70% do repasse (art. 29-A, § 1º), 2025: folha = 3.1.90.04 + 3.1.90.11 + 3.1.90.16 (sem encargos patronais);
   repasse = transferências financeiras recebidas pela câmara (4.5.1.1 da MSC patrimonial).
3. Subsídio do vereador × art. 29, VI: % do subsídio do deputado estadual de MS pela faixa de população.
4. Número de vereadores (eleitos em 2024, TSE) × art. 29, IV.

Nos itens 3 e 4 a população de referência é a que valia quando o número de vagas e o subsídio da legislatura foram
fixados; o site não confirma qual delas a lei municipal usou, então compara com o Censo 2022 e com a última estimativa
anterior a ele (2021): dentro pelas duas, confere; fora pelas duas, sinal de atenção; dentro por uma e fora pela outra,
"não verificado", com os dois números. Dado que falta: "não verificado" com o motivo.

O SICONFI de 2025 (exercício fechado) fica guardado no próprio arquivo e só é lido de novo se faltar.
Uso: python3 scripts/limites_camaras.py
"""
import json, sys, time, unicodedata
from collections import Counter, defaultdict
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from datas_cg import hoje  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
SAIDA = DADOS / "camaras_limites.json"
API = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt"
EMP = ("6221301", "6221302", "6221303", "6221304")
BASE = ("11", "171151", "171152", "171153", "172150", "172151", "172152", "172153")
ANO_FECHADO = 2025


def brl(v):
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def sa(t):
    return unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower().strip()


def pct_29a(p):
    for lim, pc in ((100000, 7.0), (300000, 6.0), (500000, 5.0), (3000000, 4.5), (8000000, 4.0)):
        if p <= lim:
            return pc
    return 3.5


def pct_vi(p):
    for lim, pc in ((10000, 20), (50000, 30), (100000, 40), (300000, 50), (500000, 60)):
        if p <= lim:
            return pc
    return 75


def max_iv(p):
    for lim, n in ((15000, 9), (30000, 11), (50000, 13), (80000, 15), (120000, 17), (160000, 19), (300000, 21), (450000, 23),
                   (600000, 25), (750000, 27), (900000, 29), (1050000, 31), (1200000, 33), (1350000, 35), (1500000, 37)):
        if p <= lim:
            return n
    return 39


def msc(ep, ib, ano, classe, tv):
    itens, off = [], 0
    while True:
        for t in range(4):
            try:
                r = requests.get(f"{API}/{ep}", params={"id_ente": ib, "an_referencia": ano, "me_referencia": 12, "co_tipo_matriz": "MSCC",
                                                        "classe_conta": classe, "id_tv": tv, "offset": off}, timeout=(10, 180))
                r.raise_for_status()
                j = r.json()
                break
            except Exception:
                if t == 3:
                    raise
                time.sleep(5 * (t + 1))
        itens += j.get("items") or []
        if not j.get("hasMore"):
            return itens
        off += len(j.get("items") or [])


def siconfi(ib):
    r24 = msc("msc_orcamentaria", ib, ANO_FECHADO - 1, 6, "ending_balance")
    base = sum(i["valor"] for i in r24 if i["conta_contabil"] == "621200000" and i["natureza_conta"] == "C"
               and str(i.get("natureza_receita") or "").startswith(BASE))
    # compensação financeira pelo uso de recursos hídricos (cota federal 1.7.1.2.50 e estadual 1.7.2.2.50): fora da regra
    # estrita; mostrada à parte quando muda o resultado (decisão do dono, 10/12/2026 — caso de Selvíria)
    hid = sum(i["valor"] for i in r24 if i["conta_contabil"] == "621200000" and i["natureza_conta"] == "C"
              and str(i.get("natureza_receita") or "").startswith(("171250", "172250")))
    o25 = msc("msc_orcamentaria", ib, ANO_FECHADO, 6, "ending_balance")
    nd = defaultdict(float)
    for i in o25:
        if str(i["poder_orgao"]) == "20231" and str(i["conta_contabil"])[:7] in EMP and i["natureza_conta"] == "C":
            nd[str(i["natureza_despesa"])[:6]] += i["valor"]
    p25 = msc("msc_patrimonial", ib, ANO_FECHADO, 4, "ending_balance")
    rep = sum(i["valor"] for i in p25 if str(i["poder_orgao"]) == "20231" and str(i["conta_contabil"]).startswith("4511") and i["natureza_conta"] == "C")
    inat = nd.get("319001", 0) + nd.get("319003", 0)
    if not nd or not base:
        return None
    return {"receitaBase": round(base, 2), "compensacaoHidrica": round(hid, 2), "despesa": round(sum(nd.values()) - inat, 2), "inativos": round(inat, 2),
            "folha": round(nd.get("319004", 0) + nd.get("319011", 0) + nd.get("319016", 0), 2), "repasse": round(rep, 2),
            "fonteUrl": f"{API}/msc_orcamentaria?id_ente={ib}&an_referencia={ANO_FECHADO}&me_referencia=12&co_tipo_matriz=MSCC&classe_conta=6&id_tv=ending_balance"}


def dupla(dentro_censo, dentro_est):
    if dentro_censo is None or dentro_est is None:
        return "nao_verificado"
    if dentro_censo and dentro_est:
        return "confere"
    if not dentro_censo and not dentro_est:
        return "sinal"
    return "nao_verificado"


def main():
    pop = json.load(open(ROOT / "config" / "populacao_ibge_ms.json", encoding="utf-8"))["municipios"]
    por_nome = {sa(v["nome"]): (k, v) for k, v in pop.items()}
    tse = {sa(k): len(v.get("eleitos") or []) for k, v in json.load(open(ROOT / "config" / "vereadores_tse_2024_ms.json", encoding="utf-8"))["municipios"].items()}
    dep = float(json.load(open(DADOS / "deputados_estaduais_ms.json", encoding="utf-8"))["vereadores"][0]["salarioBase"])
    ant = json.load(open(SAIDA, encoding="utf-8")) if SAIDA.exists() else {}
    cache = {k: v.get("siconfi2025") for k, v in (ant.get("camaras") or {}).items() if v.get("siconfi2025")}
    out = {}
    # 10/12/2026 (camada básica, pedido do dono): todas as câmaras do interior, não só as com portal coletado. Sem portal
    # coletado, o subsídio fica "não verificado"; o resto sai só de SICONFI, IBGE e TSE.
    import re as _re
    slug = lambda t: _re.sub(r"[^a-z0-9]+", "-", sa(t)).strip("-")
    camaras = {arq.stem: json.load(open(arq, encoding="utf-8")) for arq in sorted((DADOS / "camaras").glob("*.json"))}
    lista = sorted({slug(v["nome"]): v["nome"] for v in pop.values() if sa(v["nome"]) != "campo grande"}.items())
    for sl, nome_pop in lista:
        d = camaras.get(sl) or {"cidade": nome_pop, "semPortal": True}
        nome = d.get("cidade") or nome_pop
        if sa(nome) not in por_nome:
            continue
        ib, p = por_nome[sa(nome)]
        c22, e21 = p["censo2022"], p["estimativa2021"]
        r = {"cidade": nome, "ibge": ib, "populacao": {"censo2022": c22, "estimativa2021": e21, "estimativa2024": p["estimativa2024"]}}
        # 1 e 2: SICONFI 2025
        s = cache.get(sl)
        if not s:
            try:
                s = siconfi(ib)
            except Exception as ex:
                print(f"  ⚠️ {nome}: SICONFI não respondeu ({type(ex).__name__})", flush=True)
                s = None
        # 10/12/2026: coerência da declaração da câmara. Câmara não gasta muito além do que recebe; se a MSC não traz o
        # repasse ou a despesa passa dele em mais de 10%, a declaração está incoerente (ex.: despesa de outro órgão lançada
        # no Poder Legislativo, ou repasse incompleto) e os dois limites ficam "não verificado", com os números à vista.
        incoerente = None
        if s and (not s.get("repasse") or s["despesa"] > s["repasse"] * 1.10):
            incoerente = ("a declaração ao Tesouro não traz o repasse recebido pela câmara" if not s.get("repasse") else
                          f"na declaração ao Tesouro, a despesa empenhada da câmara em {ANO_FECHADO} ({brl(s['despesa'])}) passa do repasse recebido "
                          f"({brl(s['repasse'])}) em mais de 10%, o que indica lançamento incompleto ou de outro órgão")
            if not s.get("repasse"):
                incoerente += f" e a despesa lançada no Poder Legislativo é de {brl(s['despesa'])}"
        if s and incoerente:
            r["siconfi2025"] = s
            r["art29A"] = {"resultado": "nao_verificado", "motivo": incoerente}
            r["art29A1"] = {"resultado": "nao_verificado", "motivo": incoerente}
        elif s:
            r["siconfi2025"] = s
            pc = pct_29a(c22)
            lim = round(s["receitaBase"] * pc / 100, 2)
            r["art29A"] = {"ano": ANO_FECHADO, "percentual": pc, "limite": lim, "despesa": s["despesa"],
                           "usoPercentual": round(s["despesa"] / lim * 100, 1) if lim else None,
                           "resultado": "sinal" if s["despesa"] > lim + 0.005 else "confere"}
            if r["art29A"]["resultado"] == "sinal" and s.get("repasse"):
                r["art29A"]["baseImplicitaNoRepasse"] = round(s["repasse"] / pc * 100, 2)  # a base que o repasse feito supõe
            if r["art29A"]["resultado"] == "sinal" and s.get("compensacaoHidrica"):
                # as duas contas aparecem, sem dizer qual está certa (decisão do dono, 10/12/2026)
                lim_h = round((s["receitaBase"] + s["compensacaoHidrica"]) * pc / 100, 2)
                r["art29A"]["comCompensacaoHidrica"] = {"compensacaoHidrica": s["compensacaoHidrica"], "limite": lim_h,
                                                        "dentro": s["despesa"] <= lim_h + 0.005}
            if s["repasse"]:
                r["art29A1"] = {"ano": ANO_FECHADO, "folha": s["folha"], "repasse": s["repasse"], "limite": round(s["repasse"] * 0.7, 2),
                                "usoPercentual": round(s["folha"] / s["repasse"] * 100, 1),
                                "resultado": "sinal" if s["folha"] > s["repasse"] * 0.7 + 0.005 else "confere"}
            else:
                r["art29A1"] = {"resultado": "nao_verificado", "motivo": "a declaração ao Tesouro (MSC) não traz o repasse recebido pela câmara"}
        else:
            motivo = "a declaração ao Tesouro (MSC de dezembro de 2025) não respondeu ou não traz a despesa da câmara"
            r["art29A"] = {"resultado": "nao_verificado", "motivo": motivo}
            r["art29A1"] = {"resultado": "nao_verificado", "motivo": motivo}
        # 3: subsídio (só com valor majoritário na folha mais recente)
        ver = [v for v in d.get("vereadores") or [] if not v.get("exVereador")]
        conf = [round(float(v["subsidioMensal"]), 2) for v in ver if v.get("subsidioMensal") and v.get("referenciaFolha") and not v.get("naoVerificadoSubsidio")]
        lim_c, lim_e = round(dep * pct_vi(c22) / 100, 2), round(dep * pct_vi(e21) / 100, 2)
        vi = {"deputadoEstadual": dep, "percentualCenso": pct_vi(c22), "percentualEstimativa": pct_vi(e21), "limiteCenso": lim_c, "limiteEstimativa": lim_e}
        if d.get("semPortal"):
            vi.update(resultado="nao_verificado", motivo="o site ainda não coleta a folha desta câmara (portal de transparência não coletado)")
        elif "subsidio" in (d.get("naoVerificado") or {}) or not conf:
            vi.update(resultado="nao_verificado", motivo="a folha publicada pela câmara não traz o subsídio dos vereadores nesta coleta")
        else:
            v, n = Counter(conf).most_common(1)[0]
            if n * 2 <= len(conf):
                vi.update(resultado="nao_verificado", motivo="a folha mais recente traz valores diferentes entre os vereadores, sem dizer o motivo (13º, férias, Mesa Diretora)")
            else:
                vi.update(subsidio=v, referencia=(ver[0].get("referenciaFolha") if ver else None),
                          resultado=dupla(v <= lim_c + 0.005, v <= lim_e + 0.005))
        r["art29VI"] = vi
        # 4: número de vereadores
        n = tse.get(sa(nome))
        if n:
            r["art29IV"] = {"vagas": n, "maxCenso": max_iv(c22), "maxEstimativa": max_iv(e21),
                            "resultado": dupla(n <= max_iv(c22), n <= max_iv(e21))}
        else:
            r["art29IV"] = {"resultado": "nao_verificado", "motivo": "o número de eleitos em 2024 não está na lista do TSE usada pelo site"}
        out[sl] = r
    json.dump({"geradoEm": hoje().isoformat(), "ano": ANO_FECHADO, "camaras": out}, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sinais = [(sl, k) for sl, r in out.items() for k in ("art29A", "art29A1", "art29VI", "art29IV") if (r.get(k) or {}).get("resultado") == "sinal"]
    print(f"✅ limites constitucionais: {len(out)} câmaras · sinais de atenção: {sinais}")


if __name__ == "__main__":
    sys.exit(main())
