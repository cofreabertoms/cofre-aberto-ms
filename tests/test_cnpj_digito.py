#!/usr/bin/env python3
"""
Cofre Aberto MS — nenhum CNPJ com dígito verificador inválido em dado publicado.

Regressão de 18/12/2026: 19 notas da Câmara de Campo Grande publicavam CNPJ
com dígito inválido (6 erro de leitura, corrigidos pelo PDF original; 13 já
vinham errados no documento da Câmara e viraram "CNPJ não verificado").
O mesmo problema existia no placeholder de telefonia dos deputados federais
e em 3 atos da ASSOMASUL. Número inválido não é publicado: ou o documento
original confirma o número certo, ou fica "não verificado" sem o número.

Uso: python3 tests/test_cnpj_digito.py   (código 1 se algum teste falhar)
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import validar_camara_cg as v  # noqa: E402
import diarios_comum as dc  # noqa: E402

oks, erros = [], []


def checa(nome, cond):
    (oks if cond else erros).append(nome)


def cnpj_valido(n):
    if len(n) != 14 or len(set(n)) == 1:
        return False
    def dv(s, w):
        r = sum(int(x) * y for x, y in zip(s, w)) % 11
        return "0" if r < 2 else str(11 - r)
    return dv(n[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) == n[12] and \
        dv(n[:13], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) == n[13]


# varredura: qualquer campo *cnpj* com 14 dígitos em dados publicados
invalidos, varridos = [], 0
for p in sorted((ROOT / "dados").rglob("*.json")):
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception:
        continue

    def walk(x, caminho=""):
        global varridos
        if isinstance(x, dict):
            for k, val in x.items():
                if "cnpj" in k.lower() and isinstance(val, str):
                    dig = re.sub(r"\D", "", val)
                    if len(dig) == 14:
                        varridos += 1
                        if not cnpj_valido(dig):
                            invalidos.append(f"{p.relative_to(ROOT)}{caminho}/{k}={val}")
                walk(val, f"{caminho}/{k}")
        elif isinstance(x, list):
            for i, val in enumerate(x):
                walk(val, f"{caminho}[{i}]")

    walk(d)

checa(f"nenhum CNPJ inválido em dados publicados ({varridos} campos varridos)", not invalidos)
for i in invalidos[:20]:
    print("  inválido:", i)

# Câmara CG: CNPJ inválido novo (fora do registro) não é publicado como número
nota = {"data": "2026-01-10", "fornecedor": "Posto Exemplo Ltda", "valor": 100.0,
        "cnpj": "11.111.111/1111-11", "origem": {"trecho": "CNPJ 11.111.111/1111-11 R$ 100,00"}}
v.aplicar_correcoes_cnpj("Vereador Exemplo", [nota])
checa("Câmara CG: inválido novo vira não verificado, sem número",
      nota["cnpj"] is None and "não verificado" in nota.get("cnpjNaoVerificado", "")
      and "11.111.111" not in nota["origem"]["trecho"])

# diários: texto publicado não mostra CNPJ inválido
checa("diários: resumo sem CNPJ inválido",
      "11.111.111" not in dc.limpar_cnpj_invalido("CNPJ: 11.111.111/1111-11, valor R$ 1.000,00"))

print(f"{'✅' if not erros else '❌'} CNPJ dígito verificador: {len(oks)} ok, {len(erros)} erro(s)")
for e in erros:
    print("  erro:", e)
sys.exit(1 if erros else 0)
