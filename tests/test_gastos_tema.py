"""Gastos por tema pelo CNAE principal (15/12/2026, aprovado pelo dono):
um tema por fornecedor, sem dupla contagem, cobertura declarada, sem CPF."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from gerar_gastos_tema import classifica  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


check(classifica("6201501") == "software_tecnologia", "software pelo CNAE 62")
check(classifica("4731800") == "combustivel", "combustível antes de comércio amplo")
check(classifica("7711000") == "locacao_veiculos", "locação de veículos pelo CNAE 771")
check(classifica("8121400") == "limpeza_vigilancia", "limpeza pelo CNAE 81")
check(classifica("8599604") == "treinamentos", "treinamento pelo CNAE 85")
check(classifica("5611201") == "alimentacao", "alimentação pelo CNAE 56")
check(classifica("8411600") is None, "administração pública fora dos temas")
check(classifica("") is None and classifica(None) is None, "sem CNAE fora dos temas (não verificado)")

d = json.load(open(ROOT / "dados" / "gastos_tema.json", encoding="utf-8"))
soma = round(sum(v["pago"] for v in d["temas"].values()), 2)
check(abs(soma - d["totalEmTemas"]) < 0.01, "total é a soma dos temas, sem dupla contagem")
cnpjs = [x["cnpj"] for lista in d["porTema"].values() for x in lista]
check(len(cnpjs) == len(set(cnpjs)), "nenhum CNPJ em dois temas no ranking")
for u, cov in d["cobertura"].items():
    check(cov["pagoEmTema"] <= cov["pagoComCnae"] + 0.01 <= cov["pagoRecorte"] + 0.02,
          f"cobertura coerente em {u}")
    check(abs(cov["pagoComCnae"] + cov["pagoSemCnae"] - cov["pagoRecorte"]) < 0.02,
          f"com CNAE + sem CNAE fecha o recorte em {u}")
txt = json.dumps(d, ensure_ascii=False)
check(not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", txt), "sem CPF formatado")
html = (ROOT / "gastos-por-tema-ms" / "index.html").read_text(encoding="utf-8")
check("não verificado" in html and "Regra de classificação" in html and "Cobertura" in html,
      "página mostra regra, cobertura e não verificado")

if erros:
    print(f"\n❌ {len(erros)} falha(s)")
    sys.exit(1)
print("\n✅ gastos por tema ok")
