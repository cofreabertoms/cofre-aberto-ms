#!/usr/bin/env python3
"""Blocos novos da Câmara CG (19/12/2026): não verificado visível, sem CPF, concentração."""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import gerar_paginas_parlamentares as g

falhas = []
def ok(cond, msg):
    if not cond:
        falhas.append(msg)

p = {"grupo": "vereador", "nome": "Maicon Nogueira"}
html = g.bloco_camara_cg(p)
for trecho in ["Diárias", "Presença e votos: não verificado", "Trabalho legislativo",
               "Mesa Diretora, comissões e licenças: não verificado",
               "Pago das emendas: não verificado", "LAI pronta", "legis.camara.ms.gov.br"]:
    ok(trecho in html, f"bloco sem '{trecho}'")
ok(not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", html), "CPF no bloco")
cam = json.loads((ROOT / "dados/camara_municipal.json").read_text(encoding="utf-8"))
ok("Epaminondas" in cam["presidencia"]["presidente"], "presidente errado")
ele = json.loads((ROOT / "dados/eleicoes.json").read_text(encoding="utf-8"))
com_bens = [x for x in ele["atuais"] if x["chave"].startswith("vereador|")
            and any(s.get("bens") for s in x.get("patrimonio") or [])]
ok(len(com_bens) >= 20, f"bens itemizados só em {len(com_bens)} vereadores")
for x in com_bens:
    for s in x["patrimonio"]:
        if s.get("bens"):
            ok(abs(sum(b["valor"] for b in s["bens"]) - s["patrimonio"]) < 0.02,
               f"soma dos bens diverge: {x['nome']} {s['ano']}")
print("FALHAS:", falhas if falhas else "nenhuma")
sys.exit(1 if falhas else 0)
