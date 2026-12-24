#!/usr/bin/env python3
"""Teste da exportação CSV do portal novo da Câmara de Campo Grande (45.225.6.90), 24/12/2026. Só leitura.

Para Diárias, Despesas e Transferências de 2026 e 2025: entra pelo filtro do ano, clica em Exportação → CSV,
baixa o arquivo e mostra só colunas, número de linhas, somas das colunas de valor e as requisições usadas.
Nunca imprime linhas (há nomes e CPF): o log do Actions é público. O arquivo baixado não é guardado.
"""
import csv
import io
import re
from playwright.sync_api import sync_playwright

TELAS = {"Diárias": "/grid_diarias/", "Despesas": "/grid_despesa_v2/", "Transferências": "/grid_repasse_duodecimo/"}


def num(v):
    v = (v or "").strip().replace("R$", "").strip()
    return float(v.replace(".", "").replace(",", ".")) if re.fullmatch(r"-?[\d.]+,\d{2}", v) else None


with sync_playwright() as p:
    b = p.chromium.launch()
    for ano in ("2026", "2025"):
        for cartao in TELAS:
            print(f"===== {cartao} {ano}")
            ctx = b.new_context(ignore_https_errors=True, accept_downloads=True)
            pg = ctx.new_page()
            reqs = []
            pg.on("request", lambda r: reqs.append((r.method, r.url, (r.post_data or "")[:300])) if "45.225.6.90" in r.url and not re.search(r"\.(css|js|png|gif|svg|woff2?|ttf|ico)(\?|$)", r.url) else None)
            try:
                pg.goto("http://45.225.6.90/index/", wait_until="networkidle", timeout=90000)
                for fr in pg.frames:
                    loc = fr.get_by_text(cartao, exact=True)
                    if loc.count():
                        loc.first.click()
                        break
                pg.wait_for_timeout(6000)
                fil = next(fr for fr in pg.frames if "filtro" in fr.url)
                cards = fil.locator(f"text=Exercício {ano}")
                botao = cards.first.locator("xpath=ancestor::*[.//*[contains(text(),'Acessar')]][1]").get_by_text("Acessar").first if cards.count() else fil.get_by_text("Acessar").first
                botao.click()
                pg.wait_for_timeout(12000)
                grade = next(fr for fr in pg.frames if TELAS[cartao].strip("/") in fr.url)
                n0 = len(reqs)
                grade.get_by_text("Exportação", exact=True).first.click()
                pg.wait_for_timeout(1500)
                with pg.expect_download(timeout=120000) as dl:
                    grade.get_by_text("CSV", exact=True).first.click()
                    pg.wait_for_timeout(3000)
                    for fr in pg.frames:
                        for rot in ("OK", "Ok", "Gerar", "Baixar", "Download"):
                            loc = fr.get_by_text(rot, exact=True)
                            if loc.count():
                                try:
                                    loc.first.click(timeout=3000)
                                except Exception:
                                    pass
                d = dl.value
                bruto = open(d.path(), "rb").read()
                txt = bruto.decode("utf-8-sig", errors="replace") if bruto[:3] == b"\xef\xbb\xbf" or b"\xc3" in bruto[:2000] else bruto.decode("latin-1")
                sep = ";" if txt.count(";") > txt.count(",") else ","
                rows = list(csv.reader(io.StringIO(txt), delimiter=sep))
                cab = rows[0] if rows else []
                print(f"   arquivo: {d.suggested_filename} · {len(bruto)} bytes · separador {sep!r} · {len(rows) - 1} linhas")
                print(f"   colunas: {cab}")
                somas = {}
                for r in rows[1:]:
                    for i, v in enumerate(r):
                        x = num(v)
                        if x is not None:
                            somas[cab[i] if i < len(cab) else i] = round(somas.get(cab[i] if i < len(cab) else i, 0) + x, 2)
                print(f"   somas: {somas}")
                print("   requisições da exportação:")
                for m, u, dados in reqs[n0:]:
                    campos = re.sub(r"=[^&]*", "=…", dados) if dados else ""
                    print(f"      {m} {u[:160]} {campos[:300]}")
            except Exception as e:
                print(f"   erro: {type(e).__name__}: {str(e)[:300]}")
            ctx.close()
    b.close()
