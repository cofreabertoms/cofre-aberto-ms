#!/usr/bin/env python3
"""ALEMS servidores (aprovado pelo dono em 19/12/2026): nome, cargo, símbolo e
vencimento-base da tabela, maiores primeiro, sem CPF nem matrícula; lotação e
remuneração individual não verificadas; correção da equipe "até 7" datada.
Sem rede: lê os dados publicados e o painel.
Uso: python3 tests/test_alems_funcionarios.py
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
erros = []


def checa(cond, msg):
    if not cond:
        erros.append(msg)


d = json.loads((ROOT / "dados/alems_servidores.json").read_text(encoding="utf-8"))
ss = d.get("servidores") or []
checa(len(ss) == d.get("total") and len(ss) > 1000, f"total {d.get('total')} != lista {len(ss)}")
checa(all(x.get("nome") and x.get("cargo") and x.get("simbolo") for x in ss),
      "servidor sem nome, cargo ou símbolo")
checa(not any(any(k in x for k in ("matricula", "matrícula", "cpf")) for x in ss),
      "matrícula ou CPF na lista da ALEMS")
venc = [x.get("vencimento") for x in ss]
checa(venc == sorted(venc, key=lambda v: (v is None, -(v or 0))),
      "lista fora da ordem de maiores vencimentos primeiro (sem valor no fim)")
com = sum(1 for v in venc if v is not None)
checa(com == d.get("comVencimentoTabela"), "comVencimentoTabela não fecha com a lista")
checa(len(ss) - com == d.get("semVencimentoTabela"), "semVencimentoTabela não fecha com a lista")
cob = d.get("cobertura") or {}
checa(cob.get("nomeCargoSimbolo") == len(ss), "cobertura nome/cargo/símbolo não fecha")
checa(cob.get("vencimentoBaseTabela") == com, "cobertura vencimento-base não fecha")
checa(cob.get("vencimentoNaoVerificado") == len(ss) - com, "cobertura sem vencimento não fecha")
checa(cob.get("lotacao") == 0 and cob.get("lotacaoMotivo"), "lotação tem de ficar 0 com motivo (não verificado)")
checa(cob.get("remuneracaoIndividual") == 0 and cob.get("remuneracaoMotivo"),
      "remuneração individual tem de ficar 0 com motivo (não verificado)")
conf = d.get("conferenciaNomes") or {}
checa(conf.get("registros") == len(ss) and conf.get("divergencias") == 0,
      "conferência um a um dos nomes não registrada ou com divergência")
comissao = {"PLSEC", "PLCH", "PLAS", "PLDS", "PLAI", "PLAP", "PLIN", "PLTP", "FCL"}
soma = round(sum(x["vencimento"] or 0 for x in ss if x["simbolo"].split(".")[0] in comissao), 2)
checa(soma == d.get("vencimentosComissionadosMes"),
      f"soma dos vencimentos-base {soma} != {d.get('vencimentosComissionadosMes')}")
plap = sum(1 for x in ss if x["simbolo"].startswith("PLAP."))
checa(plap == d.get("assessoresGabinete"), "assessores de gabinete não fecham com a lista")
checa(d.get("deputados") == 24 and abs(d.get("mediaPorGabinete", 0) - round(plap / 24, 1)) < 0.05,
      "média por cadeira não fecha (24 cadeiras)")

painel = json.loads((ROOT / "dados/painel/alems_servidores.json").read_text(encoding="utf-8"))
checa(painel.get("servidores") == ss, "cópia do painel difere da lista da ALEMS")

deps = json.loads((ROOT / "dados/deputados_estaduais_ms.json").read_text(encoding="utf-8"))
checa(not any("equipeEstimada" in (v.get("gabinete") or {}) for v in deps.get("vereadores") or []),
      "campo legado equipeEstimada voltou aos deputados estaduais")

with open(ROOT / "dados/csv/alems_servidores.csv", encoding="utf-8-sig") as f:
    linhas = list(csv.reader(f, delimiter=";"))
cab = linhas[1] if linhas and "Cofre Aberto MS" in linhas[0][0] else linhas[0]
checa("nome" not in cab and "matricula" not in cab, "planilha CSV da ALEMS tem de continuar sem nome e sem matrícula")

html = (ROOT / "cofre-aberto-ms.html").read_text(encoding="utf-8")
for trecho in ("Servidores da ALEMS: <span", "#aba=assembleia&secao=alems-servidores",
               'id="alems-servidores" hidden', 'id="assembleia-inicio"',
               "← Voltar para Assembleia", "mostrarServidoresAlems",
               "Servidores nome a nome — maiores vencimentos-base primeiro",
               "Correção em 19/12/2026 (vale até 19/03/2027)", "747 assessores de gabinete",
               "LAI pronta", "não verificada", "buscar por nome, cargo ou símbolo"):
    checa(trecho in html, f"painel sem: {trecho}")
checa("Funcionários da ALEMS" not in html, "painel ainda chama servidores da ALEMS de funcionários")
checa('equipeEstimada ?? "até 7"' not in html, "painel ainda mostra equipe até 7 do deputado estadual")

claude = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
checa("Servidores da ALEMS com nome, cargo, símbolo e vencimento-base: aprovado pelo dono em 19/12/2026" in claude,
      "exceção da ALEMS sem registro no CLAUDE.md")
icp = (ROOT / "ICP_DOCUMENTACAO.md").read_text(encoding="utf-8")
checa("ALEMS: funcionários nome a nome e correção da equipe" in icp,
      "exceção da ALEMS sem registro na seção 3.0 do ICP")

for e in erros:
    print(f"❌ {e}")
print(f"{'✅' if not erros else '❌'} ALEMS servidores: {len(ss)} na lista, {com} com vencimento-base, "
      f"{len(ss) - com} não verificados, {len(erros)} problema(s)")
sys.exit(1 if erros else 0)
