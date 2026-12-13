"""Advocacia/consultoria/assessoria no interior (13/12/2026, item 11 aprovado pelo dono):
classificação pelo nome, dois totais, sem CPF, números recalculados dos dados coletados."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from gerar_advocacia_consultoria import classifica  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


check(classifica("FULANO ADVOGADOS ASSOCIADOS") == "advocacia", "advogados no nome")
check(classifica("X CONSULTORIA E ASSESSORIA LTDA") == "consultoria", "consultoria antes de assessoria")
check(classifica("Y ASSESSORIA LTDA") == "assessoria", "assessoria")
check(classifica("PESSOAL ASSESSORIA JURÍDICA") is None, "pseudo-fornecedor de folha fora")
check(classifica("CONSTRUTORA Z LTDA") is None, "fora dos grupos")
d = json.load(open(ROOT / "dados" / "advocacia_consultoria_interior.json", encoding="utf-8"))
soma = round(sum(v["pago"] for v in d["grupos"].values()), 2)
check(soma == d["totalPago"], "total é a soma dos três grupos")
check(all(v["pagoNomeServico"] <= v["pago"] + 0.005 for v in d["grupos"].values()),
      "nome+serviço nunca passa do total só pelo nome")
check(all(len(x["cnpj"]) == 14 for x in d["ranking"]), "ranking só com CNPJ")
txt = json.dumps(d, ensure_ascii=False)
check(not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", txt), "sem CPF formatado")
html = (ROOT / "advocacia-e-consultoria-ms" / "index.html").read_text(encoding="utf-8")
check("Critério de classificação" in html and "nome+serviço" in html,
      "critério e os dois totais na página")

if erros:
    print(f"\n❌ {len(erros)} falha(s)")
    sys.exit(1)
print("\n✅ advocacia/consultoria ok")
