#!/usr/bin/env python3
"""Cofre Aberto MS — regra única CNPJ × CPF (scripts/regra_cnpj.py), aprovada pelo dono em 25/12/2026.

Empresa = CNPJ válido que não é CPF completado com zeros. Caso ambíguo (vale como CNPJ e como "000" + CPF válido): só é
empresa se o cadastro da Receita confirmar — o número inteiro, ou a raiz + o nome começando pela razão social. Nome
"BANCO…" sozinho não basta (25/12/2026: dois números com nome "BANCO DO BRASIL" não existiam como CNPJ na Receita).
Os números ambíguos deste teste são gerados na hora e são fictícios; nenhum CPF real aparece aqui.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import regra_cnpj as rc  # noqa: E402

falhas = []


def check(cond, msg):
    print(("✅ " if cond else "❌ ") + msg)
    if not cond:
        falhas.append(msg)


def dv_cnpj(base12):
    def dv(base, pesos):
        r = sum(int(x) * w for x, w in zip(base, pesos)) % 11
        return "0" if r < 2 else str(11 - r)
    d1 = dv(base12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])
    return base12 + d1 + dv(base12 + d1, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2])


def ambiguo_ficticio(rng):
    """Número que vale como CNPJ e como "000" + CPF válido, com raiz fora do cadastro (fictício)."""
    inteiros, raizes = rc._cadastro()
    while True:
        n = dv_cnpj("000" + "".join(str(rng.randint(0, 9)) for _ in range(9)))
        if rc.cpf_valido(n[3:]) and n[:8] not in raizes and n not in inteiros:
            return n


rng = random.Random(2512)
amb = ambiguo_ficticio(rng)
check(rc.cnpj_valido(amb) and rc.cpf_valido(amb[3:]), "gerador: o número fictício é ambíguo (CNPJ e 000+CPF válidos)")
check(not rc.e_empresa(amb, "BANCO DO BRASIL S/A"), "ambíguo fora do cadastro com nome 'BANCO DO BRASIL S/A' → pessoa física")
check(rc.documento_publico(amb, "BANCO DO BRASIL S/A") == "***.***.***-**", "… e sai como ***.***.***-**, sem nenhum dígito")
check(not rc.e_empresa(amb, "FULANO DE TAL LTDA"), "ambíguo fora do cadastro com 'LTDA' no nome → pessoa física")
check(rc.e_empresa("00000000000191", "BANCO DO BRASIL S.A"), "Banco do Brasil (00.000.000/0001-91, no cadastro) → empresa")
check(rc.e_empresa("00000000000191", "FOLHA DE PAGTO SEC. OBRAS"), "número inteiro no cadastro da Receita → empresa, qualquer nome")
filial = dv_cnpj("00000000" + "4716")
check(rc.e_empresa(filial, "BANCO DO BRASIL SA - AGENCIA JARDIM"), "filial do Banco do Brasil (raiz conferida) com nome do banco → empresa")
bb_outro_nome = dv_cnpj("00000000" + "9931")
if rc.cpf_valido(bb_outro_nome[3:]) and bb_outro_nome not in rc._cadastro()[0]:
    check(not rc.e_empresa(bb_outro_nome, "JOAO DA SILVA"), "raiz do BB mas nome de pessoa e número fora do cadastro → pessoa física")
check(rc.e_empresa(dv_cnpj("00000208" + "0001"), "BRB BANCO DE BRASILIA SA"), "BRB (raiz conferida na Receita) → empresa")
check(rc.e_empresa("00028682000140", "PROMEDON DO BRASIL"), "CNPJ começado por 000 que não é CPF → empresa (sem desempate)")
check(not rc.e_empresa("00028682000141", "PROMEDON DO BRASIL"), "dígito verificador errado → não é empresa")
check(rc.documento_publico("11222333000180", "X") is None, "número de 14 dígitos inválido não é publicado")
check(rc.documento_publico("00028682000141", "X") == "***.***.***-**", "14 dígitos com 000 e inválido → na dúvida, pessoa física")
check(rc.documento_publico("12345678909", "FULANO") == "***.***.***-**", "CPF de 11 dígitos → ***.***.***-**")
check(rc.documento_publico("***.123.456-**", "FULANO") == "***.***.***-**", "máscara do Portal → ***.***.***-**")
if falhas:
    print(f"❌ regra CNPJ × CPF: {len(falhas)} falha(s)")
    sys.exit(1)
print("✅ regra única CNPJ × CPF: casos conferidos")
