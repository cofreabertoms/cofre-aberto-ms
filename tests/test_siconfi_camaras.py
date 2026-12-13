#!/usr/bin/env python3
"""Cofre Aberto MS — conferência dos totais das câmaras com a declaração ao Tesouro (SICONFI), sem rede (03/12/2026).

  - diferença de qualquer tamanho (até R$ 0,04) é divergência; natureza que só existe de um lado também;
  - a MSC do RPPS (10132) e a da prefeitura (10131) não entram na conta da câmara (20231);
  - a página mostra a divergência com o texto aprovado, o detalhe registrado em config/esclarecimentos_fonte.json e o
    pedido de esclarecimento, sem dizer qual número está certo; "sinal de atenção", nunca "fraude";
  - os cinco casos de 03/12/2026 estão registrados; no ICP é indicador à parte (texto), não entra na nota.
Uso: python3 tests/test_siconfi_camaras.py
"""
import json, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import conferir_siconfi_municipios as cs  # noqa: E402

erros, ok = [], 0


def check(c, msg):
    global ok
    if c:
        ok += 1
    else:
        erros.append(msg); print("❌ " + msg)


def item(po, nat, v, conta="6221304"):
    return {"poder_orgao": po, "conta_contabil": conta + "00", "natureza_conta": "C", "natureza_despesa": nat + "00", "valor": v}


msc = [item("20231", "319013", 731600.04), item("20231", "319011", 100.0), item("10131", "319011", 999.0),
       item("10132", "319011", 5.0), item("20231", "319011", 7.0, conta="6221399")]
cache = {"X": (10, msc)}
d = {"despesasInstitucionais": {"despesas": [
    {"natureza": "319013", "data": "2026-03-01", "empenhado": 731600.0},
    {"natureza": "319011", "data": "2026-10-31", "empenhado": 100.0},
    {"natureza": "319011", "data": "2026-11-02", "empenhado": 50.0}]}}
r = cs.conferir("camara", "X", d, "X", 2026, 10, cache)
check(r["resultado"] == "diverge" and r["diferencaTotal"] == -0.04, f"R$ 0,04 é divergência ({r.get('diferencaTotal')})")
check(r["totalSiconfi"] == 731700.04, "só o poder da câmara (20231) e só as contas de empenhado entram")
check(r["totalSite"] == 731700.0, "empenho emitido depois do mês da MSC não entra")
d2 = {"despesasInstitucionais": {"despesas": [{"natureza": "319013", "data": "2026-03-01", "empenhado": 731600.04},
                                              {"natureza": "319011", "data": "2026-03-01", "empenhado": 100.0},
                                              {"natureza": "339014", "data": "2026-03-01", "empenhado": 1.0}]}}
r2 = cs.conferir("camara", "X", d2, "X", 2026, 10, cache)
check(r2["resultado"] == "diverge" and r2["naturezasDivergentes"] == 1, "natureza só do lado do site é divergência")
d3 = {"despesasInstitucionais": {"despesas": [{"natureza": "319013", "data": "2026-03-01", "empenhado": 731600.04},
                                              {"natureza": "319011", "data": "2026-03-01", "empenhado": 100.0}]}}
check(cs.conferir("camara", "X", d3, "X", 2026, 10, cache)["resultado"] == "confere", "tudo igual = confere")
check(cs.conferir("camara", "X", {"despesasInstitucionais": {"despesas": [{"data": "2026-01-01", "empenhado": 1}]}}, "X", 2026, 10, cache)["resultado"]
      == "nao_verificado", "sem natureza = não verificado")

# 13/12/2026 (correção de erro nosso): o filtro do lado do site olha ano e mês — empenho de outro ano não entra
d4 = {"despesasInstitucionais": {"despesas": [
    {"natureza": "319013", "data": "2026-03-01", "empenhado": 731600.04},
    {"natureza": "319011", "data": "2026-03-01", "empenhado": 100.0},
    {"natureza": "319011", "data": "2025-03-01", "empenhado": 999.0},
    {"natureza": "319011", "data": "2027-01-15", "empenhado": 888.0}]}}
check(dict(cs.site_ate_mes("camara", d4, 2026, 10)) == {"319013": 731600.04, "319011": 100.0},
      "empenho de outro ano fora da soma do ano conferido")
check(cs.conferir("camara", "X", d4, "X", 2026, 10, cache)["resultado"] == "confere",
      "conferência de 2026 não soma empenho de 2025 nem de 2027")

# ── casos registrados e texto da página ──
esc = json.load(open(RAIZ / "config" / "esclarecimentos_fonte.json", encoding="utf-8"))["pedidos"]
cam = {x["orgaoId"]: x for x in esc if x.get("base") == "camaras-ms"}
check(set(cam) >= {"camara:sidrolandia", "camara:chapadao-do-sul", "camara:amambai", "camara:aquidauana", "camara:brasilandia"},
      "os cinco casos de 03/12/2026 registrados")
check(all("fraude" not in (x.get("assunto") or "").lower() for x in esc), "registro sem a palavra fraude")
check("sinal de atenção" in cam["camara:sidrolandia"]["assunto"].lower() and "13,55" in cam["camara:sidrolandia"]["assunto"]
      and "9,53" in cam["camara:sidrolandia"]["assunto"], "Sidrolândia: sinal de atenção com a queda do acumulado")

import gerar_paginas_camaras as gp  # noqa: E402
conf = json.load(open(RAIZ / "dados" / "siconfi_conferencia.json", encoding="utf-8"))["entidades"]
for k, v in conf.items():
    sl = k.split(":", 1)[1]
    html = gp.bloco_siconfi(sl)
    if v["resultado"] == "diverge":
        check("Divergência entre o portal da câmara e a declaração ao Tesouro (SICONFI); o site reproduz o portal." in html,
              f"{sl}: texto da divergência")
        check("Pedido de esclarecimento" in html, f"{sl}: pedido de esclarecimento à vista")
        if v.get("mesReferencia") == "10/2026" and f"camara:{sl}" in cam:
            check("O que encontramos" in html, f"{sl}: detalhe do caso na página")
    elif v["resultado"] == "confere":
        check("batem com a" in html and "não de cada empenho" in html, f"{sl}: confere explica que é conferência de totais")
    else:
        check("Não verificado" in html, f"{sl}: não verificado com o motivo")
    check("fraude" not in html.lower() and "está certo" not in html.lower() and "correto" not in html.lower(),
          f"{sl}: sem fraude e sem dizer qual número está certo")

# mês novo, ainda divergindo: aviso de análise em andamento (a análise antiga fica só no registro)
orig = gp.siconfi
gp.siconfi = lambda sl: ({"resultado": "diverge", "mesReferencia": "11/2026", "totalSite": 1.0, "totalSiconfi": 2.0, "diferencaTotal": -1.0,
                          "naturezasConferidas": 0, "naturezasDivergentes": 1}, None)
html = gp.bloco_siconfi("chapadao-do-sul")
gp.siconfi = orig
check("Nova divergência em 11/2026; análise em andamento." in html and "O que encontramos" not in html, "mês novo divergindo: análise em andamento")

print(f"{'✅' if not erros else '❌'} {ok} checagens OK · {len(erros)} erros")
sys.exit(1 if erros else 0)
