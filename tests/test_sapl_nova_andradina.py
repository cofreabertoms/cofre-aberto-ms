"""SAPL Nova Andradina (13/12/2026, item 8 aprovado pelo dono): legislativo sem
financeiro, 13 mandatos atuais = TSE 2024, divergências visíveis, sem mudar nota."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


d = json.load(open(ROOT / "dados" / "camaras" / "nova-andradina.json", encoding="utf-8"))
ver = d["vereadores"]
check(len(ver) == 13 and d["totalVereadores"] == 13, "13 vereadores (mandatos atuais)")
check(all(v["tse2024"] in ("eleito", "suplente") for v in ver), "todos confirmados no TSE 2024")
check(all(v["mandatoInicio"] == "2025-01-01" and v["mandatoFim"] == "2028-12-31" for v in ver),
      "mandato 01/01/2025–31/12/2028 (16ª legislatura)")
check(d["temDadosFinanceiros"] is False and "não verificado" in d["notaFinanceiro"],
      "financeiro não verificado, sem valor publicado")
check(not any(k in v for v in ver for k in ("subsidioMensal", "totalDiarias2026")),
      "nenhum financeiro por vereador")
leg = d["legislativo"]
check(leg["legislatura"] == 16, "16ª legislatura")
check(leg["materiasTotal"] >= 5428 and leg["sessoesTotal"] >= 250,
      "matérias ≥ 5.428 e sessões ≥ 250 (conferido em 13/12/2026)")
check(any("WILLIAN DA SILVA MORAES" in x and "WILLIAN MORAES" in x for x in leg["divergencias"]),
      "divergência de nome do Willian visível")
check(any("Problema na fonte" in x and "QUEMUEL" in x for x in leg["problemaNaFonte"]),
      "Quemuel duplicado = problema na fonte")
check(sum(1 for v in ver if "Quemuel" in v["nome"]) == 1, "Quemuel entra uma vez só")
cfg = json.load(open(ROOT / "config" / "camaras_ms.json", encoding="utf-8"))["camaras"]
na = next(c for c in cfg if c["cidade"] == "Nova Andradina")
check(na.get("dadosUrl") == "dados/camaras/nova-andradina.json", "config aponta para os dados")
html = (ROOT / "camara-municipal" / "nova-andradina" / "index.html").read_text(encoding="utf-8")
check("Legislativo (SAPL)" in html and "Divergência visível" in html
      and "Problema na fonte" in html, "página mostra legislativo e divergências")
check("coletar_camara_nova_andradina" in
      (ROOT / "scripts" / "coletar_dados.py").read_text(encoding="utf-8"),
      "coletor na coleta diária")
sys.exit(1 if erros else 0)
