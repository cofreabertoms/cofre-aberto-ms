#!/usr/bin/env python3
"""Obras do interior: sinal sem afirmar parada, cobertura declarada."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
d = json.loads((ROOT / "dados" / "obras.json").read_text(encoding="utf-8"))
i = d.get("interior") or {}
falhas = []
if not i.get("total", {}).get("obras"):
    falhas.append("obras.json sem interior")
if "não verificado" not in (i.get("nota") or ""):
    falhas.append("nota do interior sem não verificado")
for o in i.get("obras") or []:
    if o.get("marcas") and o["marcas"] != ["antiga-sem-empenho"]:
        falhas.append(f"marca inesperada no interior: {o['marcas']}")
        break
    if str(o.get("ibge") or "")[:2] != "50":
        falhas.append("obra do interior fora de MS")
        break
pagina = (ROOT / "obras-atrasadas-ms" / "index.html").read_text(encoding="utf-8")
if "Prefeituras do interior" not in pagina:
    falhas.append("página de obras sem seção do interior")
if falhas:
    print("❌ obras interior:", "; ".join(falhas)); sys.exit(1)
print(f"✅ obras interior: {i['total']['obras']} contratos, {i['comProblema']['obras']} com sinal")
