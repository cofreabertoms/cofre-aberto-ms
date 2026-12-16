#!/usr/bin/env python3
"""Concentração de fornecedor na cota (decisão do dono, 15/12/2026): faixa por Casa
sobre o valor das notas lidas do ano — 40% para senadores, federais e estaduais;
50% para vereadores de Campo Grande (Ato 028 é assessoria técnica por desenho).
Casos sintéticos, sem rede; a ressalva do Ato 028 só aparece no cartão do vereador.
Uso: python3 tests/test_fornecedor_concentrado.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import bloco_sinais as bs
import gerar_auditoria as ga

falhas = []


def ok(cond, msg):
    if not cond:
        falhas.append(msg)


def nota(p, grupo, forn, cnpj, valor):
    return {"p": p, "grupo": grupo, "rotulo": grupo, "url": f"/{p}/",
            "forn": forn, "cnpj": cnpj, "valor": float(valor)}


def caso(p, grupo, maior, resto=100):
    """Parlamentar com `maior` para um fornecedor e o restante espalhado."""
    notas = [nota(p, grupo, "Fornecedor Maior", "11222333000181", maior)]
    notas += [nota(p, grupo, f"Outro {i}", f"445556660001{i:02d}", (resto - maior) / 4) for i in range(4)]
    return notas


# faixas por Casa: 40% senador entra, 45% vereador não, 50% vereador entra
entra = {x["p"]: x for x in ga.concentracoes(
    caso("Senadora 40", "senador", 40) + caso("Senador 39", "senador", 39)
    + caso("Federal 40", "federal", 40) + caso("Estadual 40", "estadual", 40)
    + caso("Vereador 45", "vereador", 45) + caso("Vereador 50", "vereador", 50)
    + caso("Vereadora 49", "vereador", 49))}
ok("Senadora 40" in entra, "senador com exatamente 40% deveria entrar")
ok("Senador 39" not in entra, "senador com 39% não deveria entrar")
ok("Federal 40" in entra and "Estadual 40" in entra, "federal/estadual com 40% deveriam entrar")
ok("Vereador 45" not in entra, "vereador com 45% não deveria entrar (faixa de 50%)")
ok("Vereador 50" in entra, "vereador com exatamente 50% deveria entrar")
ok("Vereadora 49" not in entra, "vereador com 49% não deveria entrar")
ok(entra["Senadora 40"]["faixa"] == 0.40 and entra["Vereador 50"]["faixa"] == 0.50, "faixas gravadas erradas")
ok(abs(entra["Vereador 50"]["participacao"] - 0.50) < 1e-9, "participação do vereador deveria ser 50%")

# agrupamento: mesmo CNPJ com grafias diferentes soma; sem CNPJ agrupa pelo nome;
# nota sem fornecedor entra só no denominador (não vira fornecedor fantasma)
notas = [nota("Senadora X", "senador", "Aerotur Serviços", "05120923000109", 25),
         nota("Senadora X", "senador", "AEROTUR SERVICOS LTDA", "05120923000109", 20),
         nota("Senadora X", "senador", "Escritório Sem CNPJ", "", 10),
         nota("Senadora X", "senador", "escritorio sem cnpj", "", 10),
         nota("Senadora X", "senador", "", "", 35)]
x = ga.concentracoes(notas)
ok(len(x) == 1 and x[0]["cnpj"] == "05120923000109" and x[0]["valor"] == 45 and x[0]["total"] == 100,
   "mesmo CNPJ deveria somar (45 de 100) e a nota sem fornecedor só entra no total")
ok(x and x[0]["nNotasForn"] == 2 and x[0]["nNotas"] == 5, "contagem de notas do maior fornecedor/total errada")

# nível médio e rótulo nosso
ok(ga.NIVEL["fornecedor_concentrado"] == "médio", "nível deveria ser médio")
ok(ga.ROTULO["fornecedor_concentrado"] == "Um fornecedor concentra a cota", "rótulo inesperado")

# explicação inocente + ressalva do Ato 028 só para vereador
vereador = bs.inocente({"teste": "fornecedor_concentrado", "grupo": "vereador"})
senador = bs.inocente({"teste": "fornecedor_concentrado", "grupo": "senador"})
ok("Ato 028" in vereador and "assessoria técnica" in vereador, "cartão do vereador sem a ressalva do Ato 028")
ok("Ato 028" not in senador, "cartão do senador não deveria citar o Ato 028")
ok("Concentrar não é proibido" in vereador and "Concentrar não é proibido" in senador,
   "explicação inocente da concentração faltando")

if falhas:
    print("❌ " + "; ".join(falhas))
    sys.exit(1)
print("✅ concentração de fornecedor: faixas por Casa e ressalva do Ato 028")
