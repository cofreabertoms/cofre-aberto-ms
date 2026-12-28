#!/usr/bin/env python3
"""Supersalários do TJMS pela folha do próprio tribunal (Anexo I da Res. CNJ 215; aprovado pelo dono em 28/12/2026)."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
erros, oks = [], 0


def ok(c, m):
    global oks
    if c:
        oks += 1
    else:
        erros.append(m)


d = json.load(open(ROOT / "dados/tjms_folha_primaria.json", encoding="utf-8"))
mg = d["magistrados"]
ok(len(mg) > 150, "poucos magistrados na folha primária")
ok(all(re.match(r"^(Desembargador|Juiz de Direito)", x["cargo"]) for x in mg), "só magistrados ativos entram")
ok(not re.search(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}", json.dumps(d, ensure_ascii=False)) and "matricula" not in json.dumps(mg), "CPF ou matrícula no arquivo")
cols = ["remuneracaoParadigma", "vantagensPessoais", "subsidioFuncao", "indenizacoes", "vantagensEventuais", "gratificacoes"]
ok(all(abs(sum(x[c] for c in cols) - x["totalCreditos"]) < 0.05 for x in mg), "rendimentos não fecham com o total de créditos")
ok(all(abs(x["totalCreditos"] - x["totalDebitos"] - x["rendimentoLiquido"]) < 0.05 for x in mg), "créditos − débitos ≠ líquido")
ss = json.load(open(ROOT / "dados/supersalarios.json", encoding="utf-8"))
o = next((x for x in ss["orgaos"] if x["orgao"].startswith("TJMS")), {})
if "Anexo I" in (o.get("fonte") or ""):
    ok(o.get("mes") == d["mes"] and o.get("pessoas") == len(mg), "TJMS nos supersalários não bate com a folha primária")
    ok(set((o.get("composicaoMedia") or {})) == {"fixo", "indenizacoes", "eventuais"}, "falta o fixo × eventuais")
    tj = [p for p in ss["ranking"] if p.get("orgaoId") == "tjms"]
    ok(all(abs(p["base"] + p["outras"] - p["bruto"]) < 0.05 for p in tj), "base + outras ≠ bruto no ranking do TJMS")
    ok(all("diarias" not in p or p["bruto"] < p["bruto"] + p["diarias"] for p in tj), "diárias dentro do bruto")
    pg = (ROOT / "supersalarios-ms/index.html").read_text(encoding="utf-8")
    ok("natureza de cada pagamento não é informada pela fonte" in pg and "Eventuais do mês" in pg, "página sem o fixo × eventuais e a nota da natureza")
vf = (ROOT / "scripts/validar_fontes.py").read_text(encoding="utf-8")
ok("não relida fora do Brasil" in vf, "conferência do TJMS não fica não verificado")
if erros:
    print("\n".join("❌ " + e for e in erros)); print(f"❌ TJMS primária: {oks} OK · {len(erros)} erro(s)"); sys.exit(1)
print(f"✅ supersalários do TJMS pela folha primária: {oks} checagens OK")
