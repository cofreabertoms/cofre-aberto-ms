#!/usr/bin/env python3
"""Selo e cartões de sinais por parlamentar (15/12/2026): contagem bate com
dados/auditoria.json, forte destacado, sem sinal = sem selo e sem bloco."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import bloco_sinais as bs

falhas = []


def ok(cond, msg):
    if not cond:
        falhas.append(msg)


ok(len(bs.do_parlamentar("Nelsinho Trad")) == 5, "Nelsinho Trad deveria ter 5 sinais")
ok("5 sinais de atenção" in bs.selo("Nelsinho Trad"), "selo do Nelsinho sem a contagem")
ok(len(bs.do_parlamentar("Jamilson Name")) == 7, "Jamilson Name deveria ter 7 sinais")
ok("1 forte" in bs.selo("Jamilson Name"), "selo do Jamilson sem destaque de forte")
bloco = bs.bloco("Jamilson Name")
ok(bloco.count("cartao-sinal") == 7, "bloco do Jamilson deveria ter 7 cartões")
ok("não é acusação" in bloco and "Explicação inocente" in bloco, "bloco sem aviso/explicação inocente")
ok("aba=auditoria" in bloco, "cartão sem link do detalhe na Auditoria")
ok(bs.selo("Nome Que Não Existe") == "" and bs.bloco("Nome Que Não Existe") == "",
   "sem sinal deveria ser sem selo e sem bloco")

if falhas:
    print("❌ " + "; ".join(falhas))
    sys.exit(1)
print("✅ selo e cartões de sinais por parlamentar")
