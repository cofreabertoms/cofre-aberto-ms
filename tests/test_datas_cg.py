#!/usr/bin/env python3
"""Datas no dia de Campo Grande, não em UTC (03/12/2026: a nota de correção da ALEMS publicada às 23h35 de 03/12 saiu como
04/12, válida até 04/03/2027). Simula uma nota gerada às 23h de Campo Grande — já é o dia seguinte em UTC — e confere a data,
o fim dos 90 dias e se a nota aparece ou não, pelo mesmo código que monta as páginas."""
import json, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import datas_cg as dc  # noqa: E402
import gerar_paginas_parlamentares as gp  # noqa: E402

erros, oks = [], 0


def check(nome, ok, det=""):
    global oks
    if ok:
        oks += 1
    else:
        erros.append(f"{nome} — {det}")


as23 = datetime(2026, 12, 4, 3, 0, tzinfo=timezone.utc)   # 03/12/2026 23h00 em Campo Grande (UTC-4)
as0030 = datetime(2026, 12, 4, 4, 30, tzinfo=timezone.utc)  # 04/12/2026 00h30 em Campo Grande
check("23h de Campo Grande = dia 03/12", dc.hoje(as23).isoformat() == "2026-12-03", dc.hoje(as23))
check("nota às 23h: 03/12/2026, válida até 03/03/2027 (90 dias)", dc.datas_nota(as23) == ("2026-12-03", "2027-03-03"), dc.datas_nota(as23))
check("00h30 de Campo Grande = dia 04/12", dc.hoje(as0030).isoformat() == "2026-12-04", dc.hoje(as0030))
check("hora sem fuso é tratada como UTC", dc.hoje(datetime(2026, 12, 4, 3, 0)).isoformat() == "2026-12-03")
check("HOJE das páginas é o dia de Campo Grande", gp.HOJE == dc.hoje(), f"{gp.HOJE} x {dc.hoje()}")

# nota de correção gerada às 23h: aparece até o último dia (03/03/2027) e some no dia seguinte, no dia de Campo Grande
data, ate = dc.datas_nota(as23)
with tempfile.TemporaryDirectory() as tmp:
    cfg = Path(tmp) / "correcoes.json"
    cfg.write_text(json.dumps({"correcoes": [{"grupo": "estadual", "nome": "Teste", "data": data, "ate": ate, "de": 10, "para": 9, "texto": "t"}]}),
                   encoding="utf-8")
    gp.CORRECOES = cfg
    p = {"grupo": "estadual", "nome": "Teste"}
    html = gp.nota_correcao(p, dc.hoje(as23))
    check("nota mostra 'Correção em 03/12/2026'", "Correção em 03/12/2026" in html, html[:120])
    ult = dc.hoje(datetime(2027, 3, 4, 3, 59, tzinfo=timezone.utc))   # 03/03/2027 23h59 em Campo Grande
    dep = dc.hoje(datetime(2027, 3, 4, 4, 1, tzinfo=timezone.utc))    # 04/03/2027 00h01 em Campo Grande
    check("nota ainda aparece em 03/03/2027 às 23h59", bool(gp.nota_correcao(p, ult)), ult)
    check("nota some em 04/03/2027 às 00h01", not gp.nota_correcao(p, dep), dep)

# nota da ALEMS no painel (escrita à mão em 03/12/2026): data e fim no dia de Campo Grande
t = (ROOT / "cofre-aberto-ms.html").read_text(encoding="utf-8")
check("painel: nota da ALEMS com 03/12/2026 e fim em 03/03/2027 (Campo Grande)",
      "Correção em 03/12/2026: este número era R$ 869.366,00" in t and 'new Date("2027-03-03T23:59:59-04:00")' in t)

for x in erros:
    print("❌", x)
print(f"{'✅' if not erros else '❌'} datas em Campo Grande: {oks} conferências OK · {len(erros)} erro(s)")
sys.exit(1 if erros else 0)
