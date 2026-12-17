#!/usr/bin/env python3
"""Servidores por cargo da Câmara CG: agregado fecha com a folha e não traz nome."""
import json
from pathlib import Path
ROOT = Path(__file__).parent.parent
d = json.load(open(ROOT / "dados" / "camara_municipal.json", encoding="utf-8"))
agg = d.get("servidoresPorCargo") or {}
lista = agg.get("lista") or []
assert lista, "servidoresPorCargo ausente"
assert sum(x["quantidade"] for x in lista) == agg["servidores"], "quantidades não fecham"
assert len(lista) == agg["cargos"], "número de cargos não fecha"
assert abs(sum(x["totalBruto"] for x in lista) - agg["totalBruto"]) < 0.05, "soma bruta não fecha"
for x in lista:
    assert "nome" not in x, "agregado por cargo não pode trazer nome"
    assert abs(x["mediaBruta"] - x["totalBruto"] / x["quantidade"]) < 0.02
html = (ROOT / "orgao" / "camara-campo-grande" / "index.html").read_text(encoding="utf-8")
assert "Servidores por cargo" in html and lista[0]["cargo"] in html, "bloco de cargos fora da página"
print(f"✅ cargos Câmara CG: {agg['servidores']} servidores, {agg['cargos']} cargos, referência {agg['referencia']}")
