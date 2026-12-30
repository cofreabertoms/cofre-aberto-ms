#!/usr/bin/env python3
"""Método 3 das nomeações cruzadas (30/12/2026): comissionado doador de campanha (dados fictícios)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pf_doacoes_cruzadas as D  # noqa: E402
import pf_socios_cruzados as P  # noqa: E402

n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        raise SystemExit(f"❌ {m}")
    n_ok += 1


cands = {"vereador|Zeca": {"nome": "JOSE ZQ VEREADOR", "urna": "Zeca", "cargo": "Vereador", "ano": 2024,
                           "doacoes": [(D.nome("ANA ZQDOA"), 500.0, [2024], "111222"), (D.nome("BIA ZQDOB"), 100.0, [2024], None)]},
         "vereador|Lulu": {"nome": "LUIZA ZQ OUTRA", "urna": "Lulu", "cargo": "Vereador", "ano": 2024,
                           "doacoes": [(D.nome("CAIO ZQDOC"), 50.0, [2024], None)]},
         "estadual|Dep": {"nome": "DEP ZQ ESTADUAL", "urna": "Dep", "cargo": "Deputado Estadual", "ano": 2022,
                          "doacoes": [(D.nome("CAIO ZQDOC"), 30.0, [2022], None), (D.nome("DUDA HOMON"), 10.0, [2022], "000111"),
                                      (D.nome("DUDA HOMON"), 10.0, [2022], "000222")]},
         "executivo|Governador(a) de MS": {"nome": "GOV ZQ", "urna": "Gov", "cargo": "Governador", "ano": 2022,
                                           "doacoes": [(D.nome("EVA ZQDOE"), 70.0, [2022], "333444")]}}
D.candidatos = lambda cofre=None: cands
com = {"camara_cg": [{"nome": "Ana Zqdoa", "cargo": "Assistente — gabinete de Zeca"}, {"nome": "Bia Zqdob", "cargo": "Assessor — gabinete de Zeca"},
                     {"nome": "Caio Zqdoc", "cargo": "Assessor — gabinete de Zeca"}, {"nome": "Duda Homon", "cargo": "Assessor — gabinete de Lulu"}],
       "governo_ms": [{"nome": "Eva Zqdoe", "cargo": "CCA-15", "_cpf6": "333444"}, {"nome": "Fabi Zqdof", "cargo": "CCA-15", "_cpf6": "999999"}]}
ag = {"camara_cg": [{"nome": "Jose Zq Vereador"}, {"nome": "Luiza Zq Outra"}], "alems": [{"nome": "Dep Zq Estadual"}]}
rot = {"camara_cg": "Câmara CG", "governo_ms": "Governo de MS", "alems": "ALEMS"}
casos, agreg, n = D.casar(com, ag, rot, [("camara_cg", "alems")], rodadas=50)
by = {c["comissionado"]: c for c in casos}
ok(by["Ana Zqdoa"]["a"] and by["Bia Zqdob"]["a"], "(a) doou ao vereador do próprio gabinete")
ok(by["Caio Zqdoc"]["b"] and by["Caio Zqdoc"]["c"] and not by["Caio Zqdoc"]["a"], "(b) outro vereador da Câmara e (c) deputado do outro lado do par")
ok("Duda Homon" not in by and n["naoVerificadoHomonimo"] == 1, "doador com 2 CPFs parciais fica não verificado")
ok(by["Eva Zqdoe"]["a"] and by["Eva Zqdoe"]["casamento"].startswith("forte"), "Executivo estadual: governador é o chefe (casamento forte)")
g = {x["unidade"]: x for x in agreg}
ok(g["gabinete de Zeca"]["doadoresAoChefe"] == 2 and g["gabinete de Zeca"]["comissionados"] == 3, "agregado por gabinete")
ok(g["Governo de MS"]["percentual"] == 50.0, "percentual de doadores do próprio chefe no órgão")
txt = json.dumps({"casos": casos, "agregado": agreg}, ensure_ascii=False)
ok(P.sem_digitos(txt) and "111222" not in txt and "333444" not in txt, "saída sem dígitos de CPF")
print(f"✅ método 3 (comissionado doador de campanha): {n_ok} checagens OK")
