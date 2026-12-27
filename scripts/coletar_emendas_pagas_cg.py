#!/usr/bin/env python3
"""Pago das emendas impositivas da LOA 2026 dos vereadores de Campo Grande (aprovado pelo dono em 26/12/2026).

1. Baixa a exportação das despesas do ano no SIG-Transparência da Prefeitura (a mesma do coletor principal).
2. Lê a página de cada empenho pago com recursos de "EMENDAS IMPOSITIVAS" (1 acesso a cada 6 s, sem paralelo).
3. Casamento seguro: o histórico do empenho cita o número da emenda e a Lei nº 7.565/2025 (LOA 2026) ou uma lei que a altera.
   Empenho de emenda de anos anteriores (LOA 2025/2024) ou sem o número fica de fora; a emenda fica "ainda sem empenho localizado".
4. Grava dados/emendas_vereadores_cg_pagas.json com empenhado, liquidado e pago da página de cada empenho.

Beneficiário só é gravado quando é CNPJ válido de 14 dígitos que não seja CPF completado com zeros; nunca nome de pessoa física.
Uso: python3 scripts/coletar_emendas_pagas_cg.py [--ano 2026]
"""
import argparse
import collections
import html
import json
import re
import sys
import time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from datas_cg import hoje  # noqa: E402  data de Campo Grande, não a do sistema

ROOT = Path(__file__).resolve().parent.parent
SAIDA = ROOT / "dados" / "emendas_vereadores_cg_pagas.json"
BASE = "https://sig-transparencia.campogrande.ms.gov.br/despesas"
UA = {"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)"}
PAUSA = 6
LEIS = {"7.565": "2026", "7.596": "2026", "7.616": "2026", "7.649": "2026", "7.710": "2026",              # LOA 2026 e alterações
        "7.367": "2025", "7.395": "2025", "7.439": "2025", "7.518": "2025", "7.658": "2025", "7.722": "2025",  # LOA 2025 e alterações
        "7.288": "2024"}


def brl(s):
    return float(str(s).replace("R$", "").replace(".", "").replace(",", ".").strip() or 0)


def cnpj_publico(c):
    c = re.sub(r"\D", "", c or "")
    if len(c) != 14 or c.startswith("000"):  # CPF completado com zeros não é empresa
        return ""
    return c


def baixar_exportacao(s, ano):
    r = s.get(f"{BASE}/consulta", timeout=90); r.raise_for_status()
    tok = re.search(r'name="_token" value="([^"]+)"', r.text).group(1)
    time.sleep(PAUSA)
    fim = hoje().isoformat() if ano == hoje().year else f"{ano}-12-31"
    r = s.post(f"{BASE}/consulta", timeout=900, data={"_token": tok, "page": "1", "orderColumn": "dataempenho", "orderDirection": "DESC",
               "download": "json", "periodo-inicio": f"{ano}-01-01", "periodo-fim": fim, "orgao": "", "fornecedor": "", "cpf_cnpj": "", "categoria": ""})
    r.raise_for_status()
    return r.json()


def ler_detalhe(texto):
    t = re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", "", texto, flags=re.S)
    x = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", t)))
    x = re.sub(r"(\s*\|\s*)+", " | ", x)
    g = lambda rot: (re.search(r"\| " + re.escape(rot) + r" \| ([^|]*) \|", x) or [None, ""])[1].strip()
    d = {"empenho": g("Número do Empenho"), "data": g("Data"), "beneficiario": g("Beneficiário"), "cnpj": cnpj_publico(g("CPF/CNPJ")), "fonte": g("Fonte")}
    m = re.search(r"Histórico \| Item \| Quantidade \| Valor Unitário \| Unidade \| Valor Total \| (.*?) \| Valores Detalhados", x)
    hist = (m.group(1) if m else "").upper()
    m = re.search(r"Saldo a Pagar \| \*\* \| " + r" \| ".join([r"(R\$ [\d.,]+)"] * 7), x)
    if m:
        v = [brl(z) for z in m.groups()]
        d.update(empenhado=v[4], liquidado=v[5], pago=v[6])
    loa = re.search(r"LOA (20\d\d)", hist)
    achadas = [LEIS[l] for l in re.findall(r"7\.\d{3}", hist) if l in LEIS]
    d["loa"] = loa.group(1) if loa else (max(achadas) if achadas else "")
    m = re.search(r"EMENDA (?:PARLAMENTAR )?(?:IMPOSITIVA )?N[º°O]?\.?\s*(\d{1,4})(?:\s*-\s*([A-Z])(?![A-Z]))?(?!\d)", hist)
    d["emenda"] = (m.group(1) + (f"-{m.group(2)}" if m.group(2) else "")) if m else ""  # 105-A, 173-A (Lei 7.710/2026) não viram 105/173
    if not d["cnpj"]:
        d["beneficiario"] = ""  # pessoa física: nunca gravar nome nem número
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ano", type=int, default=2026)
    a = ap.parse_args()
    em = json.loads((ROOT / "dados" / "emendas_vereadores_cg.json").read_text(encoding="utf-8"))["itens"]
    s = requests.Session(); s.headers.update(UA)
    linhas = baixar_exportacao(s, a.ano)
    alvo = [x for x in linhas if "EMENDAS IMPOSITIVAS" in (x.get("fonte") or "").upper()]
    print(f"exportação {a.ano}: {len(linhas)} empenhos; {len(alvo)} com recursos de emendas impositivas", flush=True)
    det = []
    for x in alvo:
        time.sleep(PAUSA)
        try:
            r = s.get(f"{BASE}/detalhe/{x['ano']}/{x['uge']}/{x['num']}", timeout=60)
            if r.status_code == 200:
                d = ler_detalhe(r.text)
                d["url"] = f"{BASE}/detalhe/{x['ano']}/{x['uge']}/{x['num']}"
                det.append(d)
        except requests.RequestException as e:
            print("falha no detalhe", x.get("uge"), x.get("num"), type(e).__name__, flush=True)
    if len(det) < len(alvo):
        print(f"⚠️ {len(alvo) - len(det)} detalhes não lidos: arquivo anterior mantido", flush=True)
        return 1
    por_num = collections.defaultdict(list)
    for d in det:
        if d["loa"] == "2026" and d["emenda"]:
            por_num[d["emenda"]].append({k: d.get(k) for k in ("empenho", "url", "data", "beneficiario", "cnpj", "empenhado", "liquidado", "pago", "fonte")})
    itens = {}
    for it in em:
        emps = por_num.get(str(it["numero"]), [])
        if emps:
            tot = {k: round(sum(e_[k] or 0 for e_ in emps), 2) for k in ("empenhado", "liquidado", "pago")}
            ok = tot["empenhado"] <= float(it["valor"]) + 0.005
            itens[str(it["numero"])] = {"status": "confere" if ok else "nao_verificado", "empenhos": emps, **tot,
                                        "motivo": "" if ok else "empenhado maior que o valor da emenda (divergência)"}
        else:
            itens[str(it["numero"])] = {"status": "sem_empenho", "empenhos": [], "motivo": "ainda sem empenho localizado"}
    anterior = {}
    if SAIDA.exists():
        anterior = (json.loads(SAIDA.read_text(encoding="utf-8")).get("varredura") or {})
    out = {"geradoEm": hoje().isoformat(), "dataDosDados": hoje().isoformat(),
           "fonte": "SIG-Transparência da Prefeitura de Campo Grande: exportação das despesas do ano e página de cada empenho (histórico)",
           "regra": "Empenho localizado: o histórico cita o número da emenda e a Lei nº 7.565/2025 (LOA 2026) ou lei que a altera.",
           "varredura": {"empenhosFonteEmendasImpositivas": len(alvo),
                         "porLei": dict(collections.Counter(d["loa"] or "sem lei" for d in det)),
                         "detalhesLidos": len(det), "subvencoesLidas": 0,
                         "empenhosLoa2026ComNumero": sum(len(v) for v in por_num.values())},
           "itens": itens}
    if anterior.get("subvencoesLidas"):
        out["varredura"]["subvencoesLidasEm"] = anterior.get("subvencoesLidasEm") or "2026-12-26"
    SAIDA.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    c = collections.Counter(v["status"] for v in itens.values())
    print(f"✅ emendas da LOA 2026: {c.get('confere', 0)} com empenho localizado, {c.get('sem_empenho', 0)} ainda sem empenho localizado", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
