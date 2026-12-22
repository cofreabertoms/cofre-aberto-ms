"""Alertas de contrato do interior (13/12/2026, item 10 aprovado pelo dono): critérios objetivos,
sinal de atenção, A2 só com ressalva e coleta completa, sem CPF."""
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


d = json.load(open(ROOT / "dados" / "alertas_contratos_interior.json", encoding="utf-8"))
check(d["nota"].startswith("Sinais de atenção") and "irregularidade" in d["nota"],
      "linguagem de sinal de atenção, sem conclusão")
check(all(x["valor"] >= 50_000 for x in d["a1"]["itens"]), "A1 só contrato de R$ 50 mil ou mais")
check(all("DISPENSA" in x["modalidade"].upper() or "INEXIG" in x["modalidade"].upper()
          for x in d["a3camara"]["itens"]), "A3 câmara só dispensa/inexigibilidade do PNCP")
check("citado na descrição" in d["criterios"]["a3prefeitura"],
      "A3 prefeitura rotulado como citado na descrição")
check(all(x["percentual"] >= 15 for x in d["a5"]["itens"]), "A5 só concentração de 15% ou mais")
check(all(x["empenhado"] >= 100_000 and (x["data"] or "") <= f"{d['ano']}-08-31"
          for x in d["a6"]["itens"]), "A6 só empenho antigo de R$ 100 mil ou mais")
check("outros contratos" in d["a2"]["ressalva"] and "não é o pago deste contrato" in d["a2"]["ressalva"],
      "A2 com a ressalva obrigatória")
check(all(x["pago"] > x["totalContratos"] for x in d["a2"]["itens"]), "A2 pago acima dos contratos guardados")
check(all(x["empenhos"] >= 3 and x["pago"] >= 50_000 for x in d.get("a7", {}).get("itens", [])),
      "A7 só dispensa repetida 3+ somando R$ 50 mil ou mais")
check(all(x["empenhos"] >= 3 and x["empenhado"] >= 100_000 for x in d.get("a8", {}).get("itens", [])),
      "A8 só janela de 30 dias com 3+ empenhos somando R$ 100 mil ou mais")
check(all(x["idadeDias"] <= 365 and x["pago"] >= 100_000 for x in d.get("a10", {}).get("itens", [])),
      "A10 só empresa aberta há 12 meses ou menos com R$ 100 mil ou mais pagos")
check(all(x["percentual"] >= 25 for x in d.get("a12", {}).get("itens", [])),
      "A12 só aditivo com percentual citado de 25% ou mais")
txt = json.dumps(d, ensure_ascii=False)
check(not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", txt), "sem CPF formatado no arquivo de alertas")
check("fraude" not in txt.lower(), "nunca a palavra fraude")
html = (ROOT / "alertas-de-contratos-ms" / "index.html").read_text(encoding="utf-8")
check("url=/pente-fino/" in html, "página antiga redireciona para Sinais de alerta (18/12/2026)")
pf = (ROOT / "pente-fino" / "como-funciona" / "index.html").read_text(encoding="utf-8")
check("sinal de atenção, nunca" in pf and "Não acusa" in pf,
      "frase padrão de sinal de atenção na página Sinais de alerta")

if erros:
    print(f"\n❌ {len(erros)} falha(s)")
    sys.exit(1)
print("\n✅ alertas do interior ok")
