#!/usr/bin/env python3
"""Funcionários da Prefeitura de Campo Grande (aprovado pelo dono em 19/12/2026).

Confere, sem rede: dados/prefeitura_cg_funcionarios.json com os 32.522 registros
ativos de 10/2026 nome a nome (nome, cargo, função, lotação, bruto), do maior
salário para o menor, sem CPF nem matrícula, soma e divergências fechando com a
conferência da prévia; página leve (lista no JSON separado, busca/paginação no
navegador, padrão maior salário) com divergências, não verificado e LAI pronta
visíveis; atalho no topo da página da Prefeitura, no HTML e no gerador; exceção
de nome registrada no CLAUDE.md e na seção 3.0 do ICP, só para página/dados;
coletor mensal do SIG (sanitização sem CPF/matrícula, competência mais recente,
conferência um a um sem tolerância) ligado à coleta e à geração no workflow.
Uso: python3 tests/test_prefeitura_cg_funcionarios.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
falhas = []


def ok(cond, msg):
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        falhas.append(msg)


d = json.loads((ROOT / "dados" / "prefeitura_cg_funcionarios.json").read_text(encoding="utf-8"))
itens = d.get("itens") or []
ok(d.get("competencia") == "2026-10" and d.get("situacao") == "Ativo", "competência 10/2026, só ativos")
ok(len(itens) == d.get("total") == 32522, f"32.522 registros (achei {len(itens)})")
ok(all(isinstance(x, list) and len(x) == 5 and x[0] and x[3] for x in itens),
   "itens [nome, cargo, função, lotação, bruto], todos com nome e lotação")
ok(itens == sorted(itens, key=lambda x: (-x[4], x[0])), "ordenados do maior salário para o menor")
soma = round(sum(x[4] for x in itens), 2)
ok(soma == d.get("somaBruto") == 196289750.54, f"soma do bruto fecha: R$ {soma:,.2f}")
div = d.get("divergencias") or {}
ok(div.get("brutoZero") == sum(1 for x in itens if x[4] == 0) == 272, "272 com bruto R$ 0,00")
ok(div.get("brutoNegativo") == sum(1 for x in itens if x[4] < 0) == 77, "77 com bruto negativo")
ok(div.get("semCargo") == sum(1 for x in itens if not x[1]) == 132, "132 sem cargo")
ok(div.get("comFuncao") == sum(1 for x in itens if x[2]) == 1678, "função em 1.678 registros")
ok(div.get("acimaTeto46366_19") == sum(1 for x in itens if x[4] > 46366.19) == 214,
   "214 acima do teto de referência")
secs = d.get("porSecretaria") or []
ok(len(secs) == 27 and sum(s[1] for s in secs) == 32522
   and round(sum(s[2] for s in secs), 2) == soma, "27 secretarias/órgãos fechando total e soma")
bruto = (ROOT / "dados" / "prefeitura_cg_funcionarios.json").read_text(encoding="utf-8")
ok(not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\"(cpf|matricula|matrícula)\"", bruto, re.I),
   "sem CPF nem matrícula nos dados")
ok(len(d.get("naoVerificado") or []) >= 3 and "12.527/2011" in (d.get("laiPronta") or ""),
   "não verificado e LAI pronta guardados nos dados")
conf = d.get("conferencia") or {}
ok(conf.get("registros") == 32522 and conf.get("divergencias") == 0
   and "um a um" in (conf.get("metodo") or ""), "conferência um a um gravada: 32.522, 0 divergências")
ok(div.get("secretariasSemTitularAGP1") == ["Secretaria Municipal De Saude",
   "Secretaria Munic De Assistencia Social E Cidadania"], "Saúde e Assistência sem titular AGP-1")
# 01/01/2027: a lista cresce com os meses novos sem folha (2027-01...); o teste não depende do mês de hoje
_sr = div.get("competenciasSemRegistros") or []
ok({"2026-12", "2026-11"} <= set(_sr) and all(m > (d.get("competencia") or "") for m in _sr),
   "novembro e dezembro de 2026 sem registros, visível nos dados")

pag = ROOT / "prefeitura-campo-grande" / "funcionarios" / "index.html"
html = pag.read_text(encoding="utf-8")
ok(pag.stat().st_size < 120_000, f"página leve: {pag.stat().st_size} bytes (lista não embutida)")
ok(itens[0][0] not in html and itens[100][0] not in html, "nomes da lista fora do HTML")
ok("fetch('/dados/prefeitura_cg_funcionarios.json')" in html, "página busca o JSON separado")
ok("<option value='bruto' selected>Ordenar: maior salário</option>" in html
   and "b[4]-a[4]" in html, "padrão: maior salário primeiro")
ok("id='pf-q'" in html and "id='pf-lot'" in html and "POR=50" in html
   and "id='pf-ant'" in html and "id='pf-prox'" in html, "busca, filtro por secretaria e paginação")
for trecho in ("32.522", "R$ 196.289.750,54", "sem CPF nem matrícula", "não verificada",
               "Problema na fonte", "Sinal de atenção", "LAI pronta",
               "Sem titular AGP-1 na folha de 10/2026: Secretaria Municipal De Saude",
               "12/2026, 11/2026 retornam 0 registros",
               "Conferência um a um:</b> 32.522 registros relidos"):
    ok(trecho in html, f"visível na página: {trecho}")

atalho = "Servidores da Prefeitura: <span style='color:#F4C841'>ver</span>"
pref = (ROOT / "prefeitura-campo-grande" / "index.html").read_text(encoding="utf-8")
ok(atalho in pref and "href='/prefeitura-campo-grande/funcionarios/'" in pref
   and pref.index(atalho) < pref.index("Secretarias que mais gastaram"),
   "cartão Servidores da Prefeitura: ver no topo da página da Prefeitura")
gerador = (ROOT / "scripts" / "gerar_paginas_temas.py").read_text(encoding="utf-8")
ok(atalho in gerador, "cartão também no gerador (não some na próxima geração)")
painel = (ROOT / "cofre-aberto-ms.html").read_text(encoding="utf-8")
cartao = 'Servidores da Prefeitura: <span style="color:#F4C841">ver</span>'
aba = painel[painel.index('id="tab-prefeitura"'):]
ok(cartao in aba and 'href="/prefeitura-campo-grande/funcionarios/"' in aba
   and aba.index(cartao) < aba.index("Despesas por órgão"),
   "cartão Servidores da Prefeitura: ver no topo da aba Prefeitura CG do painel")
ok("Servidores da Prefeitura de Campo Grande: nome, cargo, salário e secretaria" in html
   and "Servidores por secretaria" in html, "página renomeada para servidores")

claude = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
ok("Servidores da Prefeitura de Campo Grande com nome, cargo, secretaria e salário: "
   "aprovado pelo dono em 19/12/2026" in claude, "exceção registrada no CLAUDE.md")
icp = (ROOT / "ICP_DOCUMENTACAO.md").read_text(encoding="utf-8")
ok("Prefeitura de Campo Grande: funcionários nome a nome (aprovado pelo dono em 19/12/2026" in icp,
   "exceção registrada na seção 3.0 do ICP")
teste_nomes = (ROOT / "tests" / "test_nomes_servidores.py").read_text(encoding="utf-8")
ok("ABA_PREFEITURA_CG_FUNCIONARIOS" in teste_nomes
   and "prefeitura-campo-grande/funcionarios/index" in teste_nomes
   and "dados/prefeitura_cg_funcionarios" in teste_nomes,
   "teste de nomes libera só esta página e estes dados")

# coletor mensal: sanitização, competência e conferência sem rede (fonte simulada)
import importlib.util
from datetime import date
spec = importlib.util.spec_from_file_location(
    "coletor_pf", ROOT / "scripts" / "coletar_prefeitura_cg_funcionarios.py")
coletor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coletor)
falsas = [
    {"situacao": "ATIVO", "nomefun": "MARIA EXEMPLO", "tipo_nome_cargo": "(C) PROFESSOR-EE1/A",
     "tipo_nome_funcao": None, "nome_secretaria": "SECRETARIA MUNICIPAL DE EDUCACAO",
     "vencimentos_bruto": "5000.00", "matricula": "123456", "cpf": "000.000.000-00", "vinculo": "1"},
    {"situacao": "ATIVO", "nomefun": "JOAO EXEMPLO", "tipo_nome_cargo": "",
     "tipo_nome_funcao": "(F) DIRETOR-PRESIDENTE-AGP-1", "nome_secretaria": "FUNDACAO EXEMPLO",
     "vencimentos_bruto": "-10.50", "matricula": "654321", "cpf": "111.111.111-11", "vinculo": "2"},
    {"situacao": "INATIVO", "nomefun": "FORA EXEMPLO", "tipo_nome_cargo": "X",
     "tipo_nome_funcao": None, "nome_secretaria": "Y", "vencimentos_bruto": "1.00"},
]
limpos = coletor.sanitizar(falsas)
ok(limpos == [["Maria Exemplo", "PROFESSOR-EE1/A", "", "Secretaria Municipal De Educacao", 5000.0],
              ["Joao Exemplo", "", "DIRETOR-PRESIDENTE-AGP-1", "Fundacao Exemplo", -10.5]],
   "coletor descarta CPF/matrícula/vínculo e prefixos (C)/(F), só ativos, maior salário primeiro")
ok(coletor.conferir(limpos, list(reversed(limpos)))["divergencias"] == 0,
   "conferência um a um aceita a mesma folha em outra ordem")
alterado = [list(x) for x in limpos]
alterado[0][4] = 5000.01
ok(coletor.conferir(limpos, alterado)["divergencias"] == 2,
   "conferência um a um sem tolerância: 1 centavo divergente conta")
ok(coletor.competencias(date(2026, 12, 19), 4) == [(2026, 12), (2026, 11), (2026, 10), (2026, 9)]
   and coletor.competencias(date(2027, 1, 15), 3) == [(2027, 1), (2026, 12), (2026, 11)],
   "competências mensais para trás, sem a 13 (décimo terceiro)")
wf = (ROOT / ".github" / "workflows" / "atualizar.yml").read_text(encoding="utf-8")
ok("scripts/coletar_prefeitura_cg_funcionarios.py" in wf
   and "'dados/prefeitura_cg_funcionarios.json'" in wf
   and "scripts/gerar_prefeitura_cg_funcionarios.py" in wf,
   "coletor e gerador ligados à atualização (artefato cifrado, nunca texto aberto)")
ok("coletar_prefeitura_cg_funcionarios" in
   (ROOT / "scripts" / "registrar_execucao.py").read_text(encoding="utf-8"),
   "falha do coletor registrada no ICP na base prefeitura")
ok("tests/test_prefeitura_cg_funcionarios.py" in
   (ROOT / ".github" / "workflows" / "testar-site.yml").read_text(encoding="utf-8"),
   "teste roda no workflow do site")

print("\n" + ("❌ " + str(len(falhas)) + " falha(s)" if falhas
              else "✅ funcionários da Prefeitura CG OK"))
sys.exit(1 if falhas else 0)
