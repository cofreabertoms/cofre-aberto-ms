#!/usr/bin/env python3
"""Relatório privado de nomeações cruzadas: HTML autossuficiente, sem recurso externo, sem CPF/matrícula (dados fictícios)."""
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pf_relatorio_nepotismo as r  # noqa: E402

ok = 0


def check(c, msg):
    global ok
    if not c:
        raise SystemExit(f"❌ {msg}")
    ok += 1


lig = lambda a, b, s: {"comissionado": f"FULANO {s}", "cargo": "Assessor — Gabinete", "orgaoComissionado": a, "agente": f"BELTRANO {s}",
                       "cargoAgente": "Conselheiro", "orgaoAgente": b, "regra": "raro", "sobrenome": s, "dataNomeacao": None, "fonteData": None}
dados = {"resumo": {"geradoEm": "2026-12-30", "regra": "sobrenome raro", "comissionados": {"Órgão A": 10, "Órgão B": 5},
                    "agentes": {"Órgão A": 3, "Órgão B": 2}, "porNivel": {"médio": 1}, "cobertura": {}},
         "pares": [{"orgaoA": "Órgão A", "orgaoB": "Órgão B", "nivel": "médio", "sinais": 2, "datasProximas": False, "acimaDoAcaso": False,
                    "acaso": {"observado": 2, "esperado": 0.5, "razao": 4.0, "p": 0.02, "rodadas": 100},
                    "ligacoesAparaB": [lig("Órgão A", "Órgão B", "XAVANTZ")], "ligacoesBparaA": [lig("Órgão B", "Órgão A", "QUORIM")]}],
         "simplesCasos": [lig("Órgão A", "Órgão C", "ZEBRIN")],
         "homonimosCasos": [{"comissionado": "CICLANO SILVEIRAX", "cargo": "Chefe", "orgaoComissionado": "Órgão A", "orgaoAgente": "Órgão B",
                             "regra": "raro", "sobrenome": "SILVEIRAX", "agentes": ["A SILVEIRAX", "B SILVEIRAX"], "dataNomeacao": None}]}
h = r.montar(dados, {"XAVANTZ": 1}, 1000)
check(h.startswith("<!DOCTYPE html>"), "começa com doctype")
check(not re.search(r"""(src|href)=["']?(https?:)?//""", h) and "@import" not in h and "url(" not in h, "sem recurso externo")
check("noindex" in h, "noindex")
check("XAVANTZ: 1 de 1.000" in h, "frequência do sobrenome")
check("não verificado" in h and "não prova parentesco" in h, "avisos de homônimo e parentesco")
check("fraude" not in h.lower(), "sem a palavra fraude")
with tempfile.TemporaryDirectory() as t:
    try:
        r.gravar(h.replace("FULANO XAVANTZ", "FULANO 123.456.789-01"), Path(t) / "x.html")
        check(False, "CPF devia ser recusado")
    except SystemExit as e:
        check("CPF" in str(e), "trava de CPF")
    try:
        r.gravar(h + "matrícula 12345", Path(t) / "y.html")
        check(False, "matrícula devia ser recusada")
    except SystemExit:
        check(True, "trava de matrícula")
    arq = Path(t) / "ok.html"
    r.gravar(h, arq)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sync_playwright = None
    if sync_playwright:
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            erros = []
            pg.on("pageerror", lambda e: erros.append(str(e)))
            pg.goto(arq.as_uri())
            check(not erros, f"sem erro de JavaScript: {erros}")
            check(pg.locator("#tpares tbody tr").count() == 1, "tabela de pares")
            pg.fill("#fpar", "inexistente")
            check(pg.locator("#tpares tbody tr").count() == 0, "filtro de pares")
            pg.fill("#fpar", "quorim")
            check(pg.locator("#tpares tbody tr").count() == 1, "filtro por sobrenome")
            pg.click("#tpares th[data-s=p]")
            check(pg.locator("#casos details").count() == 1 and "QUORIM" in pg.inner_text("#casos"), "casos do par")
            check("SILVEIRAX" in pg.inner_text("#homon") and "ZEBRIN" in pg.inner_text("#simples"), "homônimos e simples")
            b.close()
print(f"✅ relatório privado de nomeações cruzadas: {ok} checagens OK")
