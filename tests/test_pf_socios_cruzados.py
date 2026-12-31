#!/usr/bin/env python3
"""Método 2 das nomeações cruzadas (30/12/2026): casamento sócio × comissionado/agente e pagamentos (dados fictícios)."""
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pf_socios_cruzados as P  # noqa: E402

ok_n = 0


def ok(c, m):
    global ok_n
    if not c:
        raise SystemExit(f"❌ {m}")
    ok_n += 1


ok(P.cpf6("***.123.456-**") == "123456" and P.cpf6("12345678901") == "456789" and P.cpf6(None) is None, "6 dígitos do meio")
ok(P.regra_sem_cpf("FULANO ZQ 12345678901") == "FULANO ZQ", "razão de MEI sem CPF")
socios = [("11111111000111", "ANA ZQWX LIMA", "111222", "Sócio-Administrador", "2020-01-01"),
          ("22222222000122", "BETO ZQWY", None, "Sócio", "2021-05-01"),
          ("33333333000133", "CARLA ZQWZ", "999888", "Sócio", "2019-01-01"),
          ("44444444000144", "DANI HOMON", "000111", "Sócio", None), ("55555555000155", "DANI HOMON", "000222", "Sócio", None)]
P.socios = lambda cofre: (socios, {"11111111000111": {"razao": "ANA LTDA", "situacao": "ATIVA"}})
pg = defaultdict(list)
for c, o, v in (("11111111000111", "est_DETRAN", 1000), ("11111111000111", "alems", 50), ("22222222000122", "camara_cg", 70),
                ("33333333000133", "governo_ms", 9), ("44444444000144", "alems", 5)):
    pg[c].append({"orgao": o, "tipo": "contrato", "valor": v, "data": "2026-05-01", "detalhe": None})
P.pagamentos = lambda f: pg
com = {"est_DETRAN": [{"nome": "Ana Zqwx Lima", "cargo": "CCA-13", "_cpf6": "111222"},
                      {"nome": "Carla Zqwz", "cargo": "CCA-15", "_cpf6": "000000"}],
       "camara_cg": [{"nome": "Beto Zqwy", "cargo": "Assessor"}, {"nome": "Dani Homon", "cargo": "Assessor"}]}
ag = {"alems": [{"nome": "Dep Zq", "cargo": "Deputado"}]}
rot = {"est_DETRAN": "Detran-MS", "alems": "ALEMS", "camara_cg": "Câmara CG", "governo_ms": "Governo de MS"}
casos, n = P.casar(com, ag, {}, rot, lambda s: "governo_ms", [("est_DETRAN", "alems")])
ok(n["casos"] == 2 and n["casamentoForte"] == 1 and n["casamentoSoNome"] == 1, f"casamentos esperados: {n}")
ok(n["semCasamentoCpfDiferente"] == 1, "mesmo nome com CPF diferente não casa")
ok(n["naoVerificadoHomonimo"] == 1, "nome com 2 CPFs entre os sócios fica não verificado")
a = next(c for c in casos if c["socio"]["orgao"] == "Detran-MS")
ok(a["destaqueProprioOrgao"] and a["destaqueOutroLado"] and a["pagamentos"][0]["valor"] == 1000, "destaques (a) próprio órgão e (b) outro lado")
b = next(c for c in casos if c["socio"]["orgao"] == "Câmara CG")
ok(b["destaqueProprioOrgao"] and not b["destaqueOutroLado"], "empresa paga pelo próprio órgão")
import json  # noqa: E402
txt = json.dumps({"casos": casos}, ensure_ascii=False)
ok(P.sem_digitos(txt) and "111222" not in txt, "saída sem dígitos de CPF")
try:
    P.sem_digitos(txt + ' "x": "123.456.789-01"')
    ok(False, "CPF passou pela trava")
except SystemExit:
    ok(True, "trava de CPF")
ok(P.sem_digitos('{"cnpj": "12345678000190"}'), "CNPJ não confunde a trava")
# método 1: sócios em comum (Receita em fluxo, dígitos só em memória)
com1 = {"est_DETRAN": [{"nome": "Ana Zq", "_cpf6": "111222"}], "camara_cg": [{"nome": "Beto Zw"}]}
ag1 = {"alems": [{"nome": "Dep Zx", "_cpf6": "333444"}], "governo_ms": [{"nome": "Sec Zy"}]}
linhas = [["11111111", "2", "ANA ZQ", "***111222**", "49", "20200101", "", "", "", "", "5"],
          ["11111111", "2", "DEP ZX", "***333444**", "22", "20190101", "", "", "", "", "6"],
          ["22222222", "2", "BETO ZW", "***555666**", "49", "2021", "", "", "", "", "4"],
          ["22222222", "2", "SEC ZY", "***777888**", "49", "2021", "", "", "", "", "4"],
          ["33333333", "2", "BETO ZW", "***999000**", "49", "2021", "", "", "", "", "4"],
          ["44444444", "2", "ANA ZQ", "***000000**", "49", "2021", "", "", "", "", "4"]]
c1, p1, n1 = P.metodo1(com1, ag1, {"est_DETRAN": "Detran", "alems": "ALEMS", "camara_cg": "Câmara CG", "governo_ms": "Gov"},
                       arquivos=[0], leitor=lambda k: linhas, rodadas=20)
ok(n1["casos"] == 1 and c1[0]["pares"] == ["Detran × ALEMS"] and c1[0]["socios"][0]["casamento"].startswith("forte"),
   "método 1: comissionado e agente de outro órgão na mesma empresa (casamento por CPF parcial)")
ok(n1["naoVerificadoHomonimo"] == 1, "método 1: pessoa sem CPF cujo nome tem 2 CPFs na Receita fica não verificada (conta pessoas)")
txt1 = json.dumps({"casos": c1, "pares": p1}, ensure_ascii=False)
ok(P.sem_digitos(txt1) and "111222" not in txt1 and "333444" not in txt1, "método 1: saída sem dígitos")
# 31/12/2026 (dono): limpar duplicados e "vínculo por cargo" do método 2
def _caso(nome, cnpj, papel, qual, forte=False):
    return {"empresa": {"cnpj": cnpj}, "socio": {"nome": nome, "papel": papel, "orgao": "Imasul", "cargo": "DIR", "qualificacaoNaEmpresa": qual},
            "casamento": "forte: nome completo + 6 dígitos do CPF" if forte else "só nome completo", "pagamentos": [],
            "destaqueProprioOrgao": False, "destaqueOutroLado": False}
cache_t = {"1": {"natureza": "Sociedade de Economia Mista", "razao": "COMPANHIA FICTICIA S/A"},
           "2": {"natureza": "Associação Privada", "razao": "ASSOCIACAO BRASILEIRA DE COHABS FICTICIA"},
           "3": {"natureza": "Sociedade Empresária Limitada", "razao": "LOJA FICTICIA LTDA"},
           "4": {"natureza": "Cooperativa", "razao": "COOPERATIVA FICTICIA"}}
lc, cargo_t, dup_t = P.limpar_casos([_caso("Ana Zuvenko", "1", "comissionado", "Conselheiro de Administração"),
                                     _caso("Ana Zuvenko", "1", "agente", "Conselheiro de Administração", True),
                                     _caso("Rui Kvaltrin", "2", "agente", "Presidente"),
                                     _caso("Eva Mirtelli", "3", "comissionado", "Sócio-Administrador"),
                                     _caso("Eva Mirtelli", "3", "agente", "Sócio-Administrador"),
                                     _caso("Ivo Draskovan", "4", "comissionado", "Diretor")], cache_t)
ok(dup_t == 2 and len(cargo_t) == 2 and {c["empresa"]["cnpj"] for c in lc} == {"3", "4"},
   f"método 2: duplicados juntados e vínculo por cargo separado ({dup_t}, {len(cargo_t)}, {[c['empresa']['cnpj'] for c in lc]})")
ok(next(c for c in lc if c["empresa"]["cnpj"] == "3")["socio"]["papel"] == "agente e comissionado", "método 2: papéis somados no duplicado")
ok(cargo_t[0]["casamento"].startswith("forte"), "método 2: o duplicado guarda o casamento mais forte")
ok(P.vinculo_por_cargo(cache_t["1"], "Sócio") is None, "método 2: sócio de estatal sem cargo de representação não é vínculo por cargo")
print(f"✅ métodos 1 e 2 (sócios em comum e empresa paga por órgão): {ok_n} checagens OK")
