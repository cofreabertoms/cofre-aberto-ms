"""Cofre Aberto MS — camada básica de câmaras e prefeituras dos 79 municípios (dados/camada_basica.json).

Pedido do dono em 10/12/2026: nenhuma página de câmara ou prefeitura sem dados. Só fontes nacionais que cobrem todas
as cidades:
- TSE (eleições de 2024): vereadores eleitos, com partido, e número de vagas; prefeito e vice eleitos.
- SICONFI (Tesouro Nacional):
  · MSC orçamentária: despesa empenhada total e com pessoal (natureza 3.1) do Legislativo (poder 20231) e do Executivo
    (poder 10131), em 2025 e nos últimos 12 meses (acumulado de 2026 até o último mês entregue + 2025 depois desse mês);
  · MSC patrimonial: repasse recebido pela câmara (transferências financeiras recebidas, 4.5.1.1), 2025 e 12 meses;
  · RGF, Anexo 1: despesa total com pessoal (DTP) dos últimos 12 meses e % da receita corrente líquida, de cada Poder,
    no último período entregue.
- Limites da Constituição só com SICONFI + IBGE (art. 29-A e folha × 70% do repasse), com o critério de
  scripts/limites_camaras.py (seção 3.0, 10/12/2026).
Nível de conferência: totais declarados pelo próprio município ao Tesouro (não é conferência registro a registro).
Nada de nome de servidor: só vereadores, prefeito e vice (agentes políticos), como o TSE publica, sem CPF.

Cache: o resultado de cada município fica no próprio arquivo, com o mês de referência; só é lido de novo quando o
SICONFI tiver mês novo (ou com --tudo).
Uso: python3 scripts/camada_basica.py [--tudo] [--so cidade1,cidade2]
"""
import json, sys, time, unicodedata
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import limites_camaras as lc  # noqa: E402
from datas_cg import hoje, agora_local  # noqa: E402
import requests  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SAIDA = ROOT / "dados" / "camada_basica.json"
API = lc.API
LEG, EXE = "20231", "10131"


def sa(t):
    return unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower().strip()


def msc(ep, ib, ano, mes, classe):
    itens, off = [], 0
    while True:
        j = None
        for t in range(4):
            try:
                r = requests.get(f"{API}/{ep}", params={"id_ente": ib, "an_referencia": ano, "me_referencia": mes, "co_tipo_matriz": "MSCC",
                                                        "classe_conta": classe, "id_tv": "ending_balance", "offset": off}, timeout=(10, 240))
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


LIQ = ("6221303", "6221304")  # liquidado a pagar + pago = despesa liquidada


def despesas(itens):
    """{poder: {"total": x, "pessoal": y}} da despesa LIQUIDADA acumulada (classe 6). Liquidada, não empenhada: o empenho
    por estimativa do começo do ano (folha, contratos do ano inteiro) inflaria a janela de 12 meses."""
    out = defaultdict(lambda: {"total": 0.0, "pessoal": 0.0})
    for i in itens:
        if str(i.get("conta_contabil"))[:7] in LIQ and i.get("natureza_conta") == "C":
            p, nd, v = str(i.get("poder_orgao")), str(i.get("natureza_despesa") or ""), float(i.get("valor") or 0)
            out[p]["total"] += v
            if nd.startswith("31"):
                out[p]["pessoal"] += v
    return out


def repasse(itens):
    return sum(float(i.get("valor") or 0) for i in itens if str(i.get("poder_orgao")) == LEG and str(i.get("conta_contabil")).startswith("4511")
               and i.get("natureza_conta") == "C")


def ultimo_mes(ib, ano, ate):
    for m in range(ate, 0, -1):
        it = msc("msc_orcamentaria", ib, ano, m, 6)
        if any(str(i.get("conta_contabil"))[:7] in LIQ for i in it):
            return m, it
    return None, []


def rgf(ib, poder, ano):
    """DTP dos últimos 12 meses e % da RCL no último período entregue do ano (quadrimestral ou semestral)."""
    # 11/12/2026: municípios com menos de 50 mil habitantes entregam o "RGF Simplificado" (semestral); antes só o completo era lido
    for tipo, per, n in (("RGF", "Q", 3), ("RGF Simplificado", "S", 2), ("RGF", "S", 2), ("RGF", "Q", 2), ("RGF Simplificado", "S", 1),
                         ("RGF", "S", 1), ("RGF", "Q", 1)):
        try:
            r = requests.get(f"{API}/rgf", params={"an_exercicio": ano, "in_periodicidade": per, "nr_periodo": n, "co_tipo_demonstrativo": tipo,
                                                   "co_poder": poder, "id_ente": ib}, timeout=(10, 120))
            it = r.json().get("items") or [] if r.ok else []
        except Exception:
            it = []
        # 15/12/2026: consórcio com o mesmo id_ente entrega RGF completo e sequestrava a
        # consulta (Antônio João: DespesaComPessoalTotalConsorcio, sem coluna Valor/RCL,
        # retornava null sem tentar o simplificado da prefeitura). Só a conta exata vale.
        dtp = [i for i in it if i.get("anexo") == "RGF-Anexo 01" and i.get("cod_conta") == "DespesaComPessoalTotal"]
        if dtp:
            val = next((i["valor"] for i in dtp if (i.get("coluna") or "").strip().lower() == "valor"), None)
            pct = next((i["valor"] for i in dtp if "RCL" in (i.get("coluna") or "") and "Ajustada" in (i.get("coluna") or "")), None) \
                or next((i["valor"] for i in dtp if "RCL" in (i.get("coluna") or "")), None)
            if val is None or pct is None:
                continue
            return {"ano": ano, "periodo": f"{n}º {'quadrimestre' if per == 'Q' else 'semestre'}", "dtp12m": val, "percentualRCL": pct,
                    "tipo": tipo, "fonteUrl": f"{API}/rgf?an_exercicio={ano}&in_periodicidade={per}&nr_periodo={n}&co_tipo_demonstrativo={tipo.replace(' ', '%20')}&co_poder={poder}&id_ente={ib}"}
    return None


def municipio(ib, nome, ano_atual, mes_max):
    """Tudo do SICONFI para um município."""
    m, o26 = ultimo_mes(ib, ano_atual, mes_max)
    o25 = msc("msc_orcamentaria", ib, ano_atual - 1, 12, 6)
    d25 = despesas(o25)
    res = {"cidade": nome, "ibge": ib, "mesReferencia": f"{m:02d}/{ano_atual}" if m else None}
    p25 = msc("msc_patrimonial", ib, ano_atual - 1, 12, 4)
    rep25 = repasse(p25)
    # 10/12/2026: "últimos 12 meses" por diferença de meses da MSC deu número incoerente (Naviraí: pessoal de R$ 247,7 mi
    # contra R$ 196,6 mi do RGF do mesmo período); por isso: ano fechado de 2025, 2026 acumulado até o último mês entregue
    # e os 12 meses só pelo RGF (Anexo 1), que é o número oficial de 12 meses.
    acum = None
    if m:
        d26 = despesas(o26)
        p26 = msc("msc_patrimonial", ib, ano_atual, m, 4)
        acum = {"ate": f"{m:02d}/{ano_atual}", "camara": {k: round(v, 2) for k, v in d26[LEG].items()},
                "prefeitura": {k: round(v, 2) for k, v in d26[EXE].items()}, "repasseCamara": round(repasse(p26), 2)}
    res["ano2025"] = {"camara": {k: round(v, 2) for k, v in d25[LEG].items()}, "prefeitura": {k: round(v, 2) for k, v in d25[EXE].items()},
                      "repasseCamara": round(rep25, 2)}
    # 14/12/2026 (Bloco 3): histórico municipal 2023–2025 comparável, mesma MSC de dezembro;
    # ano sem entrega no SICONFI fica "não verificado" com o motivo, nunca zero disfarçado
    historico = {str(ano_atual - 1): res["ano2025"]}
    for ano_hist in (ano_atual - 3, ano_atual - 2):
        try:
            dh = despesas(msc("msc_orcamentaria", ib, ano_hist, 12, 6))
            reph = repasse(msc("msc_patrimonial", ib, ano_hist, 12, 4))
            bloco = {"camara": {k: round(v, 2) for k, v in dh[LEG].items()},
                     "prefeitura": {k: round(v, 2) for k, v in dh[EXE].items()},
                     "repasseCamara": round(reph, 2)}
            if not bloco["camara"]["total"] and not bloco["prefeitura"]["total"]:
                bloco["naoVerificado"] = f"o município não entregou a MSC de dezembro de {ano_hist} ao SICONFI"
            historico[str(ano_hist)] = bloco
        except Exception as ex:
            historico[str(ano_hist)] = {"naoVerificado": f"consulta ao SICONFI falhou ({type(ex).__name__})"}
    res["historico"] = dict(sorted(historico.items()))
    res["ano2026"] = acum
    res["rgf"] = {"camara": rgf(ib, "L", ano_atual) or rgf(ib, "L", ano_atual - 1), "prefeitura": rgf(ib, "E", ano_atual) or rgf(ib, "E", ano_atual - 1)}
    res["fonteMsc"] = f"{API}/msc_orcamentaria?id_ente={ib}&an_referencia={ano_atual - 1}&me_referencia=12&co_tipo_matriz=MSCC&classe_conta=6&id_tv=ending_balance"
    return res


def main(args):
    tudo = "--tudo" in args
    so = set()
    if "--so" in args:
        so = {sa(x) for x in args[args.index("--so") + 1].split(",")}
    pop = json.load(open(ROOT / "config" / "populacao_ibge_ms.json", encoding="utf-8"))["municipios"]
    ver = json.load(open(ROOT / "config" / "vereadores_tse_2024_ms.json", encoding="utf-8"))["municipios"]
    pre = json.load(open(ROOT / "config" / "prefeitos_tse_2024_ms.json", encoding="utf-8"))["municipios"]
    ver_n, pre_n = {sa(k): v for k, v in ver.items()}, {sa(k): v for k, v in pre.items()}
    lim = (json.load(open(ROOT / "dados" / "camaras_limites.json", encoding="utf-8")).get("camaras") or {}) if (ROOT / "dados" / "camaras_limites.json").exists() else {}
    ant = json.load(open(SAIDA, encoding="utf-8")).get("municipios", {}) if SAIDA.exists() else {}
    h = hoje()
    ano, mes_max = h.year, max(h.month - 1, 1)
    alvo = [(k, v) for k, v in pop.items() if not so or sa(v["nome"]) in so]

    def um(kv):
        ib, p = kv
        a = ant.get(ib)
        # o SICONFI muda no máximo uma vez por mês: relê cada município a cada 7 dias (ou com --tudo)
        if a and not tudo and (a.get("siconfi") or {}).get("mesReferencia") and a.get("siconfiLidoEm") and \
                (a.get("siconfi") or {}).get("historico") and \
                (h - __import__("datetime").date.fromisoformat(a["siconfiLidoEm"])).days < 7:
            return ib, a.get("siconfi"), "cache"
        try:
            return ib, municipio(ib, p["nome"], ano, mes_max), None
        except Exception as ex:
            return ib, (a or {}).get("siconfi"), f"{type(ex).__name__}: {str(ex)[:120]}"

    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(um, alvo))
    out = dict(ant)
    for ib, sic, erro in res:
        p = pop[ib]
        nome = p["nome"]
        v = ver_n.get(sa(nome)) or {}
        r = {"cidade": nome, "ibge": ib, "populacao": p, "verificadoEm": h.isoformat(),
             "tse": {"vagas": len(v.get("eleitos") or []), "eleitos": v.get("eleitos") or [], "prefeito": (pre_n.get(sa(nome)) or {}).get("prefeito"),
                     "vice": (pre_n.get(sa(nome)) or {}).get("vice"), "eleicao": (pre_n.get(sa(nome)) or {}).get("eleicao"),
                     "dataEleicao": (pre_n.get(sa(nome)) or {}).get("data")},
             "siconfi": sic}
        if erro == "cache":
            r["siconfiLidoEm"] = (ant.get(ib) or {}).get("siconfiLidoEm")
        elif erro:
            r["erroSiconfi"] = erro
            r["siconfiLidoEm"] = (ant.get(ib) or {}).get("siconfiLidoEm")
        else:
            r["siconfiLidoEm"] = h.isoformat()
        # limites (art. 29-A e folha × 70%): mesmo critério de limites_camaras.py; aproveita o que já foi calculado
        sl = None
        for s_, l_ in lim.items():
            if l_.get("ibge") == ib:
                sl = s_
        if sl:
            r["limites"] = {k: lim[sl].get(k) for k in ("art29A", "art29A1")}
        out[ib] = r
    json.dump({"geradoEm": agora_local().strftime("%Y-%m-%dT%H:%M:%S"), "fontes": {"tse": "https://cdn.tse.jus.br/estatistica/sead/odsele/consulta_cand/consulta_cand_2024.zip",
                                                     "siconfi": API, "ibge": "config/populacao_ibge_ms.json"},
               "municipios": dict(sorted(out.items()))}, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    erros = [(out[ib]["cidade"], e) for ib, _, e in res if e and e != "cache"]
    print(f"✅ camada básica: {len(out)} municípios ({sum(1 for _, _, e in res if e != 'cache')} lidos agora no SICONFI); erros: {erros[:5]}")


if __name__ == "__main__":
    main(sys.argv[1:])
