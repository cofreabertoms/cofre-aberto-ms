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
# 26/12/2026 (correção aprovada pelo dono em 26/12/2026): entidade relida célula a célula; tabela neutra das entidades
assert all(r.get("destino") and r.get("entidade") for r in itens), "emenda sem destino ou entidade"
e105 = next(r for r in itens if str(r["numero"]) == "105")
assert e105["entidade"] == "Associação Beneficente Casa Rosa" and e105["vereador"] == "Fabio Rocha" and abs(e105["valor"] - 800046.10) < 0.01, e105
cr = [r for r in itens if r["entidade"] == "Associação Beneficente Casa Rosa"]
assert len(cr) == 13 and len({r["vereador"] for r in cr}) == 12 and abs(sum(r["valor"] for r in cr) - 3140046.10) < 0.01, (len(cr), sum(r["valor"] for r in cr))
assert sum(1 for r in itens if "Esquadrão da Juventude" in r["entidade"]) == 9
ce = d["correcaoEntidades"]
assert ce["itensCorrigidos"] == sum(1 for r in itens if r.get("correcao")) and ce["ate"] == "2027-03-26"
top = bev.ranking_entidades(1)[0]
assert top[0] == "Associação Beneficente Casa Rosa", top[0]
hub = (ROOT / "camara-municipal/campo-grande/index.html").read_text(encoding="utf-8")
geral = (ROOT / "emendas-vereadores-campo-grande/index.html").read_text(encoding="utf-8")
fr = (ROOT / "vereador/fabio-rocha/index.html").read_text(encoding="utf-8")
for nome, t in (("hub", hub), ("página geral", geral)):
    assert "Entidades que mais receberam emendas (LOA 2026)" in t and "Associação Beneficente Casa Rosa" in t, nome
    assert "sinal de atenção" not in t.split("Entidades que mais receberam emendas")[1][:4000].lower(), nome + ": tabela neutra com sinal"
assert "Correção em 26/12/2026:" in geral and "Correção em 26/12/2026:" in fr, "nota de correção ausente"
assert "Corrigido em 26/12/2026: a entidade" in fr and "Associação Beneficente Casa Rosa" in fr
print("test_emendas_vereadores_cg OK", len(itens), d["totalIndicado"], "| entidades corrigidas:", ce["itensCorrigidos"])
