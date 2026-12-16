#!/usr/bin/env python3
"""Emendas impositivas dos vereadores de CG: cota fecha, pago não verificado, sem CPF."""
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import bloco_emendas_vereadores as bev  # noqa: E402

d = json.load(open(ROOT / "dados" / "emendas_vereadores_cg.json", encoding="utf-8"))
itens = d["itens"]
assert len(itens) == 320, len(itens)
assert abs(sum(r["valor"] for r in itens) - d["totalIndicado"]) < 0.01
tot = collections.Counter()
for r in itens:
    tot[r["vereador"]] += r["valor"]
    assert r["pago"] is None and "Não verificado" in r["pagoMotivo"]
    assert r["fonte"]
assert len(tot) == 29, len(tot)
for v, t in tot.items():
    assert 830000 <= t <= 830267.87, (v, t)
saude = sum(r["valor"] for r in itens if "SAUDE" in bev._norm(r.get("area")))
assert saude / d["totalIndicado"] > 0.5, saude
assert d["ano2027"]["status"] == "não verificado"
pc = d["pagoCobertura"]
assert pc["fecharam"] == 0 and pc["de"] == 320
mon = pc["monitoramentoPrefeitura15_12_2026"]["2026"]["municipalImpositiva"]
assert mon["linhas"] == 118 and mon["codigos"] == 26, mon
assert abs(mon["pagoSomaLinhas"] - 1710000.0) < 0.01
texto = json.dumps(d, ensure_ascii=False)
assert not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", texto), "CPF na base"
assert "Emendas impositivas municipais de 2026" in bev.bloco("Ana Portela")
assert bev.bloco("Nome Que Nao Existe") == ""
print("test_emendas_vereadores_cg OK", len(itens), d["totalIndicado"])
