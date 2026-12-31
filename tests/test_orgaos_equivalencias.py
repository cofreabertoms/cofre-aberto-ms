#!/usr/bin/env python3
"""Transição 2027, item 4 (aprovado pelo dono em 31/12/2026): tabela de equivalência de órgãos do Governo do Estado.
A tabela publicada começa vazia; os casos abaixo são fictícios e existem só neste teste."""
import json, sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import orgaos_equivalencias as oe  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)

doc = oe.carregar()
check(doc["equivalencias"] == [] and {"de", "para", "desde", "motivo", "fonte"} <= set(doc["esquema"]),
      "a tabela publicada começa vazia, com o esquema descrito")
t0 = oe.Tabela(doc)
check(t0.canonico(290101) == 290101 and t0.serie({2026: [{"codigo": 290101, "pago": 10}], 2027: [{"codigo": 290101, "pago": 5}]}) == {"290101": {2026: 10.0, 2027: 5.0}},
      "tabela vazia = identidade (nenhum número muda)")

fict = {"equivalencias": [
    {"de": [{"codigo": 111}], "para": [{"codigo": 211}], "desde": "2027-01-01", "motivo": "troca de nome", "fonte": "Decreto fictício"},
    {"de": [{"codigo": 112}, {"codigo": 113}], "para": [{"codigo": 212}], "desde": "2027-01-01", "motivo": "fusão", "fonte": "Decreto fictício"},
    {"de": [{"codigo": 114}], "para": [{"codigo": 214}, {"codigo": 215}], "desde": "2027-01-01", "motivo": "desmembramento", "fonte": "Decreto fictício"},
    {"de": [{"codigo": 211}], "para": [{"codigo": 311}], "desde": "2028-01-01", "motivo": "troca de código", "fonte": "Decreto fictício"}]}
t = oe.Tabela(fict)
check(t.canonico(111) == 311 and t.canonico(111, date(2027, 6, 1)) == 211 and t.canonico(111, date(2026, 12, 31)) == 111,
      "troca de nome/código encadeada e respeitando a data de vigência")
check(t.casa(112, 212) and t.casa(113, 212) and not t.casa(112, 999), "fusão: os dois antigos casam com o novo; órgão fora da tabela não casa")
s = t.serie({2026: [{"codigo": 112, "pago": 10}, {"codigo": 113, "pago": 5}, {"codigo": 114, "pago": 7}, {"codigo": 999, "pago": 1}],
             2027: [{"codigo": 212, "pago": 20}, {"codigo": 214, "pago": 3}, {"codigo": 215, "pago": 4}]})
check(s["212"] == {2026: 15.0, 2027: 20.0}, "fusão: a série do órgão novo soma os antigos")
check(s["114"] == {2026: 7.0} and s["214"] == {2027: 3.0} and s["215"] == {2027: 4.0} and t.desmembrado(114) == [214, 215],
      "desmembramento: não soma nem divide; só liga para consulta")
check(s["999"] == {2026: 1.0}, "órgão fora da tabela fica separado (nunca somado)")
av = t.avisos([{"codigo": 111}, {"codigo": 112}], [{"codigo": 211}, {"codigo": 212}, {"codigo": 777, "orgao": "SECRETARIA NOVA FICTÍCIA"}], date(2027, 1, 1))
check(av == ["órgão novo — série começa em 01/01/2027: SECRETARIA NOVA FICTÍCIA"], f"órgão novo sem equivalência vira aviso, não erro ({av})")
for ruim, motivo in (({"equivalencias": [{"de": [{"codigo": 1}], "para": [{"codigo": 2}], "desde": "2027-01-01", "motivo": "achismo", "fonte": "x"}]}, "motivo"),
                     ({"equivalencias": [{"de": [{"codigo": 1}], "para": [{"codigo": 2}], "desde": "2027-01-01", "motivo": "fusão", "fonte": "x"}]}, "fusão 1→1"),
                     ({"equivalencias": [{"de": [{"codigo": 1}], "para": [{"codigo": 2}], "desde": "2027-01-01", "motivo": "troca de nome"}]}, "sem fonte"),
                     ({"equivalencias": [{"de": [{"codigo": 1}], "para": [{"codigo": 2}], "desde": "01/01/2027", "motivo": "troca de nome", "fonte": "x"}]}, "data")):
    try:
        oe.validar(ruim); check(False, f"esquema inválido aceito ({motivo})")
    except oe.EsquemaInvalido:
        check(True, "")
pub = (ROOT / "config/orgaos_equivalencias.json").read_text(encoding="utf-8")
check("fictício" not in pub.lower() and "fict" not in json.dumps(doc["equivalencias"]).lower(), "nenhum caso fictício na tabela publicada")

for m in erros:
    print("✗", m)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
