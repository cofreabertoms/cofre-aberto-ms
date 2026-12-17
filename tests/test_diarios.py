#!/usr/bin/env python3
"""Diários ASSOMASUL/DOEMS: CPF descartado na entrada, filtro de ato,
nome de nomeação publicado, bases no ICP/monitoramento, páginas geradas."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import diarios_comum as dc  # noqa: E402

falhas = []

# descarte de CPF na entrada (formatado, rotulado só dígitos, com espaços)
texto, n = dc.descartar_cpf("candidato CPF 123.456.789-09 e CPF: 98765432100 e 111 222 333 44")
if n < 2 or "123.456" in texto or "98765432100" in texto:
    falhas.append(f"descartar_cpf falhou: n={n} texto={texto!r}")

# filtro: edital de seletivo fora; contrato e nomeação dentro, com nome
paginas = [
    "EXTRATO DE CONTRATO Nº 01/2026\nCONTRATADA: EMPRESA X LTDA\nCNPJ 12.345.678/0001-90\n"
    "VALOR: R$ 10.000,00\nOBJETO: prestação de serviços de limpeza predial do município\n",
    "EDITAL DE PROCESSO SELETIVO Nº 02/2026\nLISTA DE CANDIDATOS aprovados\n",
    "PORTARIA Nº 03/2026\nNOMEAR Maria da Silva Santos para o cargo de Secretária Municipal\n",
]
atos = dc.extrair_atos(paginas, 1, "2026-12-17", "https://exemplo.invalid/ed.pdf")
tipos = [a["tipo"] for a in atos]
if tipos != ["contrato", "nomeacao"]:
    falhas.append(f"filtro de atos falhou: {tipos}")
if atos and atos[0]["valor"] != 10000.0:
    falhas.append("valor rotulado não extraído")
if len(atos) > 1 and not (atos[1].get("nome") or "").startswith("Maria"):
    falhas.append(f"nome de nomeação não extraído: {atos[1].get('nome')!r}")

for chave, arquivo, slug in [("assomasul", "assomasul.json", "diario-oficial-assomasul"),
                             ("doems", "doems.json", "diario-oficial-estado-ms")]:
    p = ROOT / "dados" / arquivo
    if not p.exists():
        falhas.append(f"{arquivo} ausente")
        continue
    bruto = p.read_text(encoding="utf-8")
    if re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", bruto):
        falhas.append(f"CPF formatado em {arquivo}")
    d = json.loads(bruto)
    if not d.get("atos") or not d.get("edicoes"):
        falhas.append(f"{arquivo} sem atos/edições")
    pagina = ROOT / slug / "index.html"
    if not pagina.exists() or "busca-diario" not in pagina.read_text(encoding="utf-8"):
        falhas.append(f"página {slug} ausente ou sem busca")

import gerar_icp as gi  # noqa: E402
import gerar_monitoramento as gm  # noqa: E402
for chave in ("assomasul", "doems"):
    if gi.EXTRA.get(chave, (None, None))[1] != 1:
        falhas.append(f"base {chave} fora do ICP ou peso != 1")
    if chave not in gm.FONTES:
        falhas.append(f"base {chave} fora do monitoramento")

if falhas:
    print("❌ diarios:", "; ".join(falhas))
    sys.exit(1)
print("✅ diarios: CPF descartado na entrada, filtro ok, bases ICP peso 1")
