"""Governo de MS completo (15/12/2026, pedido do dono): 66 órgãos, mês a mês,
busca na lista completa de credores com a divergência 25.478 × 25.266 explicada,
função e natureza do SICONFI estadual, diárias e licitações com cobertura."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


g = json.load(open(ROOT / "dados" / "governo_ms.json", encoding="utf-8"))
check(len(g["orgaos"]) == 66, "66 órgãos na base")
check(abs(sum(o["pago"] for o in g["orgaos"]) - g["totais"]["pago"]) < 0.01,
      "soma do pago dos órgãos fecha o total")
check(abs(sum(g["meses"][str(g["ano"])]) - g["totais"]["pago"]) < 0.01,
      "pago mês a mês fecha o total")
cred = json.load(open(ROOT / "dados" / "governo_ms_credores.json", encoding="utf-8"))["credores"]
check(all(c[2] or c[3] for c in cred), "lista de credores só com pago ou empenhado maior que zero")
check(g["totalCredores"] >= len(cred), "contagem bruta do portal não é menor que a lista")
txt = json.dumps(cred, ensure_ascii=False)
check(not re.search(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)", txt), "sem CPF formatado nos credores")

sic = json.load(open(ROOT / "dados" / "siconfi_estado.json", encoding="utf-8"))
if sic.get("funcoes"):
    check(abs(sum(f["empenhado"] for f in sic["funcoes"]) - sic["totais"]["empenhado"]) < 0.05,
          "funções do SICONFI somam o empenhado declarado")
    check(abs(sum(n["empenhado"] for n in sic["naturezas"]) - sic["totais"]["empenhado"]) < 0.05,
          "naturezas da MSC somam o empenhado declarado")
    check(sic["mesReferencia"].endswith(f"/{sic['ano']}"), "período do SICONFI declarado")
else:
    check(bool(sic.get("naoVerificado")), "sem SICONFI, motivo de não verificado gravado")

lic = json.load(open(ROOT / "dados" / "governo_ms_licitacoes.json", encoding="utf-8"))
check(lic["total"] == len(lic["compras"]), "licitações: total fecha as compras coletadas")

html = (ROOT / "governo-ms" / "index.html").read_text(encoding="utf-8")
for trecho in ("Todos os órgãos", "Pago mês a mês", "busca na lista completa de credores",
               "Nota de correção e divergência explicada", "Despesa por área e por natureza",
               "Diárias e viagens", "Licitações e compras no PNCP", "Cobertura declarada",
               "não verificado", "gv-cred-q", "gv-lic-q"):
    check(trecho in html, f"página mostra: {trecho}")
check(html.count("<tr>") > 66 + 40, "tabela de órgãos e de diárias por órgão na página")

if erros:
    print(f"\n❌ {len(erros)} falha(s)")
    sys.exit(1)
print("\n✅ página do Governo de MS ok")
