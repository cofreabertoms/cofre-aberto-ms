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
check(not re.search(r"\*{3}\.\d{3}\.\d{3}-\*{2}", txt), "sem CPF mascarado no nome dos credores (MEI, 17/12/2026)")

# 16/12/2026 (decisão do dono): pessoa física só agregada numa linha; empresas com nome e CNPJ
sys.path.insert(0, str(ROOT / "scripts"))
from anonimizar_servidores import credor_pessoa_fisica, TIPO_PF, n_credores_governo  # noqa: E402
credj = json.load(open(ROOT / "dados" / "governo_ms_credores.json", encoding="utf-8"))
check(not [c for c in cred if credor_pessoa_fisica(c[0], c[1])], "nenhum credor pessoa física com nome na lista completa")
for arq in ("governo_ms.json", "painel/governo_ms.json"):
    gg = json.load(open(ROOT / "dados" / arq, encoding="utf-8"))
    check(not [x for x in gg.get("credores") or [] if credor_pessoa_fisica(x.get("cnpj"), x.get("credor"))],
          f"nenhum credor pessoa física com nome em dados/{arq}")
pfa = [c for c in cred if len(c) > 4 and c[4] == TIPO_PF]
if credj.get("pessoasFisicas"):
    pf = credj["pessoasFisicas"]
    check(len(pfa) == 1 and abs(pfa[0][2] - pf["pago"]) < 0.01 and pf["credores"] > 0,
          "uma linha agregada \"Pessoas físicas\" com a soma do pago")
    check(n_credores_governo(credj) == len(cred) - 1 + pf["credores"], "contagem conta cada pessoa física")
csvp = ROOT / "dados" / "csv" / "governo_ms_credores.csv"
if csvp.exists():
    check(not re.search(r"(?m)^\"?\*{3}\.\d{3}\.\d{3}-\*{2}", csvp.read_text(encoding="utf-8")),
          "planilha de credores sem pessoa física com CPF mascarado")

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
