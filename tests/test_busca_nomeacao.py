#!/usr/bin/env python3
"""Busca de nomeação com tolerância a erro de grafia (pedido do dono em 28/12/2026). Nomes fictícios."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import busca_nomeacao as b  # noqa: E402

erros = []
ok = lambda c, m: c or erros.append(m)
ok(b.casa_nome("Ozirval Tenkler Bastos", "OZIVERVAL TENKLER BASTOS"), "uma letra a mais no prenome")
ok(b.casa_nome("Mirella Xandra Coutinho Prado", "MIRELA XANDRA COUTINHO PRADO"), "letra dobrada a menos")
ok(b.casa_nome("Ozirval Tenkler Bastos", "Ozirval Tenkler de Bastos"), "partícula não conta")
ok(not b.casa_nome("Ozirval Tenkler Bastos", "Osvaldo Tenkler Bastos"), "prenome diferente não casa")
ok(not b.casa_nome("Mirella Xandra Coutinho Prado", "Mirella Xandra Ortega Lima"), "sobrenomes diferentes não casam")
ok(not b.casa_nome("Ozirval Tenkler Bastos", "Ozirval Bastos"), "quantidade de nomes diferente não casa")
txt = ("DECRETO n. 1.234 ... nomear OZIVERVAL TENKLER BASTOS, para exercer o cargo em comissão de Assistente "
       "Parlamentar VI, símbolo AP 111, a partir de 1º de julho de 2026.")
a = b.achar_no_texto("Ozirval Tenkler Bastos", txt, "Assistente Parlamentar VI")
ok(len(a) == 1 and not a[0]["exata"], "acha no texto com a grafia errada e o cargo perto")
ok(not b.achar_no_texto("Ozirval Tenkler Bastos", txt, "Procurador Municipal"), "cargo diferente não conta")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pf_nepotismo as n  # noqa: E402
nm = n.data_nomeacao({"OZIVERVAL TENKLER BASTOS": ("2026-07-01", "DIOGRANDE")}, "OZIRVAL TENKLER BASTOS")
ok(nm and "aproximada" in nm[1], "piloto usa a data da nomeação com grafia aproximada")
if erros:
    print("❌ busca de nomeação:", *erros, sep="\n  - ")
    sys.exit(1)
print("✅ busca de nomeação com tolerância de grafia: 9 checagens OK")
