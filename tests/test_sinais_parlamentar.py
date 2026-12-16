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


# 16/12/2026: a contagem acompanha os dados do dia (antes era um número fixo, que quebrava quando a auditoria mudava);
# o que se confere é a coerência: selo, lista e cartões com o mesmo número, e o forte destacado quando existe
for nome in ("Nelsinho Trad", "Jamilson Name"):
    n = len(bs.do_parlamentar(nome))
    ok(n >= 1, f"{nome} deveria ter sinais de atenção na auditoria do dia")
    if n:
        ok(f"{n} sina" in bs.selo(nome), f"selo de {nome} sem a contagem ({n})")
        ok(bs.bloco(nome).count("cartao-sinal") == n, f"bloco de {nome} deveria ter {n} cartões")
fortes = sum(1 for x in bs.do_parlamentar("Jamilson Name") if "forte" in str(x).lower())
ok(not fortes or f"{fortes} forte" in bs.selo("Jamilson Name"), "selo do Jamilson sem destaque de forte")
bloco = bs.bloco("Jamilson Name")
ok("não é acusação" in bloco and "Explicação inocente" in bloco, "bloco sem aviso/explicação inocente")
ok("aba=auditoria" in bloco, "cartão sem link do detalhe na Auditoria")
ok(bs.selo("Nome Que Não Existe") == "" and bs.bloco("Nome Que Não Existe") == "",
   "sem sinal deveria ser sem selo e sem bloco")

if falhas:
    print("❌ " + "; ".join(falhas))
    sys.exit(1)
print("✅ selo e cartões de sinais por parlamentar")
