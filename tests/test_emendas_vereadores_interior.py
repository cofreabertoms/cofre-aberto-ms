#!/usr/bin/env python3
"""Emendas dos vereadores do interior: contagens, totais e não verificado."""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
d = json.loads((ROOT/"dados"/"emendas_vereadores_interior.json").read_text(encoding="utf-8"))
cidades = {c["slug"]: c for c in d["cidades"]}
falhas = []
def ok(cond, msg):
    if not cond: falhas.append(msg)
cor = cidades.get("corumba") or {}
ok(len(cor.get("itens") or []) == 119, "Corumbá: 119 itens")
tot = sum(r["valor"] for r in cor["itens"] if r.get("valor") is not None)
ok(abs(tot - 3190392.48) < 0.01, f"Corumbá total conhecido {tot}")
ok(sum(1 for r in cor["itens"] if r.get("valor") is None) == 1, "Corumbá: 1 sem valor")
sid = cidades.get("sidrolandia")
if sid:
    ok(len(sid["itens"]) == 139, "Sidrolândia: 139 itens")
    ok(sum(1 for r in sid["itens"] if r.get("valor") is not None) == 22, "Sidrolândia: 22 com valor")
for slug in ("dourados", "ponta-pora", "tres-lagoas"):
    if slug in cidades:
        ok(not cidades[slug]["itens"], f"{slug}: sem itens inventados")
        ok("não verificado" in cidades[slug]["nota"].lower() or "2027" in cidades[slug]["nota"], f"{slug}: motivo declarado")
for c in d["cidades"]:
    ok(str(c.get("ibge","")).startswith("50"), f"{c['cidade']}: IBGE MS")
    for r in c["itens"]:
        ok(bool(r.get("fonte")), f"{c['cidade']} item {r.get('numero')} sem fonte")
        if r.get("pago") is None:
            ok(bool(r.get("pagoMotivo")), f"{c['cidade']} item {r.get('numero')} pago sem motivo")
tri = (d.get("triagem") or {}).get("cidades") or []
ok(len(tri) == 78, f"triagem: 78 câmaras, veio {len(tri)}")
ok(len({r["ibge"] for r in tri}) == 78, "triagem: IBGE único")
for r in tri:
    ok(str(r["ibge"]).startswith("50"), f"triagem {r['cidade']}: IBGE MS")
    ok(r["classe"] in {"coletado", "coletado_parcial", "fonte_pronta", "fonte_dificil",
                       "sem_previsao", "nao_verificado", "estreia_2027"},
       f"triagem {r['cidade']}: classe válida")
    if r["classe"] == "sem_previsao":
        ok(bool(r.get("nota")), f"triagem {r['cidade']}: sem previsão exige nota da leitura da LO")
texto = json.dumps(d, ensure_ascii=False)
ok(not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", texto), "CPF formatado na base")
pag = ROOT/"emendas-vereadores-interior"/"index.html"
ok(pag.exists() and "Corumbá" in pag.read_text(encoding="utf-8"), "página de cobertura com Corumbá")
if falhas:
    print("FALHAS:", *falhas, sep="\n- "); sys.exit(1)
print("emendas interior OK:", [(c["cidade"], len(c["itens"])) for c in d["cidades"]])
