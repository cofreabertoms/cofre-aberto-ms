#!/usr/bin/env python3
"""Como o portal novo da Câmara CG (45.225.6.90) troca de página na grade de Diárias, 24/12/2026. Só leitura.

Entra em Diárias 2026, clica na página 2 e mostra o POST feito (nomes e valores dos campos nmgp_*, que são
controle da grade), a estrutura HTML de uma linha (classes e número de células, sem texto) e o seletor das
células. Não imprime conteúdo de linhas.
"""
import re
from urllib.parse import parse_qsl
from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(ignore_https_errors=True)
    pg = ctx.new_page()
    reqs = []
    pg.on("request", lambda r: reqs.append((r.method, r.url, r.post_data or "")) if "45.225.6.90" in r.url and not re.search(r"\.(css|js|png|gif|svg|woff2?|ttf|ico)(\?|$)", r.url) else None)
    pg.goto("http://45.225.6.90/index/", wait_until="networkidle", timeout=90000)
    for fr in pg.frames:
        loc = fr.get_by_text("Diárias", exact=True)
        if loc.count():
            loc.first.click()
            break
    pg.wait_for_timeout(6000)
    fil = next(fr for fr in pg.frames if "filtro" in fr.url)
    fil.get_by_text("Acessar").first.click()
    pg.wait_for_timeout(12000)
    g = next(fr for fr in pg.frames if "grid_diarias" in fr.url)
    info = g.evaluate("""() => {
      const tr = document.querySelector('tr[class*=scGridFieldOdd], tr[class*=scGridFieldEven]');
      if (!tr) return null;
      return {cls: tr.className, tds: [...tr.children].map(td => (td.className||'') + '|' + ((td.querySelector('span')||{}).id||'').replace(/_\\d+$/, '_N'))};
    }""")
    print("estrutura de uma linha:", info)
    print("pedidos até a grade:")
    for m, u, d in reqs:
        print("  ", m, u[:120], [(k, v[:60]) for k, v in parse_qsl(d) if k.startswith(("nmgp", "script_case", "ano", "grid"))])
    n0 = len(reqs)
    alvo = g.locator("a, span, td").filter(has_text=re.compile(r"^\s*2\s*$")).first
    alvo.click()
    pg.wait_for_timeout(8000)
    print("pedidos ao clicar na página 2:")
    for m, u, d in reqs[n0:]:
        print("  ", m, u[:120], [(k, v[:80]) for k, v in parse_qsl(d)][:40])
    g2 = next(fr for fr in pg.frames if "grid_diarias" in fr.url)
    print("linhas visíveis após clicar:", g2.evaluate("() => document.querySelectorAll('tr[class*=scGridFieldOdd], tr[class*=scGridFieldEven]').length"))
    print("marcas:", re.findall(r"\[\s*\d+\s*a\s*\d+\s*de\s*\d+\s*\]", g2.inner_text("body"))[:3])
    b.close()
