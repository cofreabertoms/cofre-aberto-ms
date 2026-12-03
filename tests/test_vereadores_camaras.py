#!/usr/bin/env python3
"""Cofre Aberto MS — todo "vereador" das páginas de câmara é vereador de verdade (regra do dono, 03/12/2026).

Falha se algum vereador de qualquer câmara (dados/camaras/*.json) não for confirmado pelo TSE 2024 (eleito ou suplente,
config/vereadores_tse_2024_ms.json) com evidência de exercício (folha, diárias ou cadastro da câmara), salvo ex-vereador
com mandato encerrado registrado com data, motivo e fonte (config/vereadores_mandato_encerrado.json); ou se a mesma
pessoa aparecer duas vezes. Foi o erro da prévia de
Amambai (uma empresa de passagens como "vereador") e das páginas de Jardim e Corumbá (motoristas e servidores com o
cargo "vereador" no portal de diárias). Também confere a comparação de nomes (abreviação, sobrenome cortado, nome de
urna) e que a regra não aceita nome de outro município. Sem rede.
Uso: python3 tests/test_vereadores_camaras.py
"""
import glob, json, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import vereadores_tse as vt  # noqa: E402

erros, ok = [], 0


def check(c, msg):
    global ok
    if c:
        ok += 1
    else:
        erros.append(msg); print("❌ " + msg)


# ── comparação de nomes (casos reais) ──
check(vt.situacao_tse("MARCEL DANGELIS F. SILVA", "Chapadão do Sul") == "eleito", "abreviação e apóstrofo (Chapadão do Sul)")
check(vt.situacao_tse("ADAVILTON JOARILDO DE SOUZA", "Sidrolândia") == "eleito", "último sobrenome cortado (Sidrolândia)")
check(vt.situacao_tse("Dill do Povo", "Dourados") == "eleito", "nome de urna com grafia próxima (Dourados)")
check(vt.situacao_tse("FERNANDO BARBOSA MARTINS", "Costa Rica") == "eleito", "Costa Rica: Fernando Barbosa Martins eleito em 2024")
check(vt.situacao_tse("INSTITUTO MORENTE DE GESTAO E TURISMO LTDA", "Amambai") is None, "empresa não é vereador (Amambai)")
check(vt.situacao_tse("HELIO DINIZ CHECHI", "Jardim") is None, "motorista não é vereador (Jardim)")
check(vt.situacao_tse("ROZENIR PEREIRA LINS", "Ribas do Rio Pardo") == "eleito", "sobrenome a mais no fim (Ribas do Rio Pardo)")
check(not vt.e_vereador({"nome": "FULANO DE TAL", "subsidioMensal": 17300.0}, "Jardim"), "subsídio sem o TSE não basta")
check(not vt.e_vereador({"nome": "FERNANDO BARBOSA MARTINS"}, "Costa Rica"), "TSE sem evidência de exercício não basta")
ficam, outros = vt.separar([{"nome": "HELIO DINIZ CHECHI", "totalDiarias2026": 100.0, "numDiarias2026": 2, "diarias": [{"valor": 100.0}]},
                            {"nome": "FERNANDO BARBOSA MARTINS", "subsidioMensal": 0.0, "referenciaFolha": "Folha Mensal - Outubro"}],
                           "Costa Rica", 2026)
check([v["nome"] for v in ficam] == ["FERNANDO BARBOSA MARTINS"] and ficam[0]["fonteVereador"] == "TSE 2024: eleito"
      and ficam[0].get("naoVerificadoSubsidio") == "não verificado: subsídio R$ 0,00 na folha de outubro, motivo não informado pela fonte",
      "separar: TSE + folha com subsídio zero fica, com o motivo")
check(outros["pessoas"] == 1 and outros["total"] == 100.0 and outros["diarias"] == 2, "separar: os demais só somados")
ficam, outros = vt.separar([{"nome": "FERNANDO LUCAS DE SOUZA JURADO", "subsidioMensal": 17300.0, "referenciaFolha": "x"},
                            {"nome": "FERNANDO LUCAS SOUZA JURADO", "diarias": [{"valor": 10.0}], "totalDiarias2026": 10.0, "numDiarias2026": 1}],
                           "Três Lagoas", 2026)
check(len(ficam) == 1 and ficam[0]["subsidioMensal"] == 17300.0 and ficam[0]["totalDiarias2026"] == 10.0, "separar: mesma pessoa vira um registro")
ficam, outros = vt.separar([{"nome": "AGNALDO DOS SANTOS SOUZA", "subsidioMensal": 10882.9, "referenciaFolha": "x"}], "Iguatemi", 2026)
check(ficam and ficam[0].get("exVereador", {}).get("fonte", "").startswith("http") and ficam[0]["cargo"] == "Ex-vereador(a)",
      "separar: mandato encerrado com fonte fica como ex-vereador")
check(all(r["data"] and r["motivo"] and r["fonte"].startswith("http") for r in vt.encerrados()) and len(vt.encerrados()) >= 2,
      "mandatos encerrados com data, motivo e fonte")

# ── não aceita eleito de outro município ──
m = json.load(open(RAIZ / "config" / "vereadores_tse_2024_ms.json", encoding="utf-8"))["municipios"]
check(len(m) >= 79 and all(x["eleitos"] for x in m.values()), "lista do TSE 2024 com todos os municípios")
check(vt.situacao_tse(m["Corumbá"]["eleitos"][0]["nome"], "Jardim") is None, "eleito de Corumbá não vale em Jardim")
check(all(set(c) <= {"nome", "urna", "partido"} for x in m.values() for g in x.values() for c in g), "lista só com nome, urna e partido")

# ── páginas publicadas ──
for f in sorted(glob.glob(str(RAIZ / "dados" / "camaras" / "*.json"))):
    d = json.load(open(f, encoding="utf-8"))
    cid = d.get("cidade")
    check(vt.tem_lista(cid), f"{cid}: município na lista do TSE 2024")
    cands = []
    for v in d.get("vereadores") or []:
        check(vt.e_vereador(v, cid), f"{cid}: \"{v.get('nome')}\" está como vereador sem confirmação do TSE 2024 com exercício"
                                     " (nem mandato encerrado registrado)")
        c = vt.candidato_tse(v.get("nome"), cid)[1]
        cands.append(vt.norm(c["nome"]) if c else vt.norm(v.get("nome")))
    check(len(cands) == len(set(cands)), f"{cid}: a mesma pessoa aparece duas vezes na lista de vereadores")

print(f"{'✅' if not erros else '❌'} {ok} checagens OK · {len(erros)} erros")
sys.exit(1 if erros else 0)
