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

# CPF mascarado pela fonte expõe os 6 dígitos do meio: fora na entrada também
for trecho in ("CPF: ***.123.456-**", "CPF nº xxx.123.456-xx", "CPF 123.XXX.XXX-45",
               "CPF Nº. 123.xxx.xxx-45"):
    texto, n = dc.descartar_cpf(trecho + " como fiscal")
    if n < 1 or re.search(r"\d{3}\.\d{3}|\d{3}\.X", texto, re.I):
        falhas.append(f"CPF mascarado não descartado: {trecho!r} -> {texto!r}")

# matrícula em qualquer grafia do ato: número fora, palavra fica
for trecho in ("matrícula: 12", "Matricula n°. 1234", "matrícula nº. 123456789",
               "matrícula n. 123456789", "matrícula 123/1", "MATRÍCULA: 12345"):
    texto, _ = dc.descartar_cpf("servidor, " + trecho + ", ocupante do cargo")
    if re.search(r"\d", texto.split("ocupante")[0].split("servidor,")[1]):
        falhas.append(f"matrícula não descartada: {trecho!r} -> {texto!r}")
texto, _ = dc.descartar_cpf("alunos matriculados na rede municipal")
if "matriculados" not in texto:
    falhas.append("descartar_cpf mexeu em 'matriculados'")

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

# interface 17/12/2026: abas, rolagem cima/baixo, pessoal sem valor no ato
import diario_ui as ui  # noqa: E402
if ui.valor_html({"tipo": "nomeacao", "valor": None}, str) != "sem valor no ato":
    falhas.append("nomeação sem valor não virou 'sem valor no ato'")
if "motivo:" not in ui.valor_html({"tipo": "contrato", "valor": None, "link": "x", "pagina": 1}, str):
    falhas.append("contrato sem valor sem motivo")
for arquivo, slug in [("diogrande.json", "diario-oficial-campo-grande"),
                      ("assomasul.json", "diario-oficial-assomasul"),
                      ("doems.json", "diario-oficial-estado-ms"),
                      ("diario_alems.json", "diario-oficial-alems")]:
    bruto = (ROOT / "dados" / arquivo).read_text(encoding="utf-8")
    if dc.CPF_MASCARADO.search(bruto) or dc.MATRICULA.search(bruto):
        falhas.append(f"{arquivo} com CPF mascarado ou matrícula publicado")
    atos = json.loads(bruto)["atos"]
    html = (ROOT / slug / "index.html").read_text(encoding="utf-8")
    if dc.CPF_MASCARADO.search(html) or dc.MATRICULA.search(html):
        falhas.append(f"{slug} com CPF mascarado ou matrícula publicado")
    c = ui.contagens(atos)
    for rotulo, chave in [("Sinais de atenção", "sinais"), ("Com valor", "com-valor"),
                          ("Pessoal", "pessoal"), ("Todos", "todos")]:
        if f"{rotulo} ({c[chave]})" not in html:
            falhas.append(f"{slug} sem aba {rotulo} ({c[chave]})")
    for marca in ("diario-rolagem-topo", "diario-rolagem-baixo", "position:sticky",
                  "@media (max-width:700px)", "data-grupos=",
                  ".diario-tabela-wrap::-webkit-scrollbar{display:none}",
                  "scrollbar-width:none", "table.diario-tabela{min-width:0"):
        if marca not in html:
            falhas.append(f"{slug} sem {marca}")
    sem_pessoal = sum(1 for a in atos if a["tipo"] in ui.PESSOAL and not a.get("valor"))
    if html.count("<td class='valor' data-rotulo='Valor'>sem valor no ato</td>") != sem_pessoal:
        falhas.append(f"{slug} contagem 'sem valor no ato' diverge")
    sem_outros = sum(1 for a in atos if a["tipo"] not in ui.PESSOAL and not a.get("valor"))
    if html.count("motivo: valor não rotulado") != sem_outros:
        falhas.append(f"{slug} contagem valor não verificado diverge")
    com_sinal = sum(1 for a in atos if a.get("sinais"))
    if html.count("<tr class='com-sinal'") != com_sinal:
        falhas.append(f"{slug} linhas com sinal sem destaque de cor")
    if html.count("Sinal de atenção — por quê:") != com_sinal:
        falhas.append(f"{slug} sinal sem descrição do motivo")
    # Fundo normal na linha com sinal (pedido do dono em 17/12/2026): sem
    # fundo amarelo/âmbar; ficam a borda laranja e a caixa com o motivo.
    if "rgba(244,200,65,.16)" in html:
        falhas.append(f"{slug} linha com sinal ainda tem fundo amarelo")
    for marca in ("tr.com-sinal td:first-child{box-shadow:inset 5px 0 0 #d97706}",
                  "tr.com-sinal{border:2px solid #d97706}",
                  ".sinal-desc{"):
        if marca not in html:
            falhas.append(f"{slug} sem CSS de destaque {marca}")


# aba inicial útil e uma rolagem cima/baixo sem a terceira barra (19/12/2026)
sem_sinal = ui.abas_html([{"tipo": "nomeacao", "valor": None, "sinais": []}])
if "diario-aba ativa' data-aba='todos'" not in sem_sinal:
    print("❌ diarios: sem sinal, aba inicial não é Todos"); sys.exit(1)
com_sinal_html = ui.abas_html([{"tipo": "contrato", "valor": 1, "sinais": ["x"]}])
if "diario-aba ativa' data-aba='sinais'" not in com_sinal_html:
    print("❌ diarios: com sinal, aba inicial não é Sinais"); sys.exit(1)

if falhas:
    print("❌ diarios:", "; ".join(falhas))
    sys.exit(1)
print("✅ diarios: CPF descartado na entrada, filtro ok, bases ICP peso 1")

