#!/usr/bin/env python3
"""Inventário do portal novo da Câmara de Campo Grande (45.225.6.90) num navegador automático, 24/12/2026.

Só leitura. Para cada cartão da página inicial (Despesas, Transferências, Cronologia de Pagamentos, Diárias):
clica, mostra os campos do filtro e suas opções, aplica o filtro padrão e registra as requisições que o portal faz
(endereço e nomes dos campos enviados), os cabeçalhos da tabela, a quantidade de linhas, a paginação e os botões de
exportação. Nunca imprime o conteúdo das linhas (há nomes de pessoas): o log do Actions é público.
"""
import re
from playwright.sync_api import sync_playwright

CARTOES = ["Despesas", "Transferências", "Cronologia de Pagamentos", "Diárias"]


def estrutura(frame, rot):
    try:
        info = frame.evaluate("""() => {
          const t = s => (s||'').replace(/\\s+/g,' ').trim();
          const ths = [...document.querySelectorAll('th, td[class*=Label], td[class*=label], .scGridLabelFont')].map(e=>t(e.innerText)).filter(x=>x && x.length<60);
          const linhas = document.querySelectorAll('tr[class*=scGridFieldOdd], tr[class*=scGridFieldEven], tr.scGridFieldOdd, tr.scGridFieldEven').length;
          const campos = [...document.querySelectorAll('input,select')].map(e=>({n:e.name||e.id, tipo:e.type||e.tagName, opcoes:e.tagName=='SELECT'?[...e.options].slice(0,40).map(o=>t(o.text)):undefined})).filter(c=>c.n && c.tipo!='hidden');
          const botoes = [...document.querySelectorAll('a,button,input[type=button],input[type=submit]')].map(e=>t(e.innerText||e.value||e.title||e.id)).filter(x=>x && x.length<40);
          const pag = t((document.querySelector('[id*=sc_grid_toobar_bot], .scGridToolbar, [class*=Toolbar]')||{}).innerText||'').slice(0,200);
          const tot = t((document.querySelector('[class*=Total], [id*=total]')||{}).innerText||'').slice(0,200);
          return {url: location.href, ths: [...new Set(ths)].slice(0,40), linhas, campos: campos.slice(0,40), botoes:[...new Set(botoes)].slice(0,50), pag, tot};
        }""")
    except Exception as e:
        print(f"   {rot}: não leu o quadro ({type(e).__name__})")
        return
    print(f"   [{rot}] {info['url']}")
    print(f"      cabeçalhos: {info['ths']}")
    print(f"      linhas visíveis: {info['linhas']} · paginação: {info['pag']!r} · total: {info['tot']!r}")
    print(f"      campos: {info['campos']}")
    print(f"      botões: {info['botoes']}")


with sync_playwright() as p:
    b = p.chromium.launch()
    for cartao in CARTOES:
        print(f"===== {cartao}")
        ctx = b.new_context(ignore_https_errors=True)
        pg = ctx.new_page()
        reqs = []
        pg.on("request", lambda r: reqs.append((r.method, r.url, sorted(re.findall(r"(?:^|&)([^=&]+)=", r.post_data or ""))[:30])) if "45.225.6.90" in r.url and not re.search(r"\.(css|js|png|gif|svg|woff2?|ttf|ico)(\?|$)", r.url) else None)
        try:
            pg.goto("http://45.225.6.90/index/", wait_until="networkidle", timeout=90000)
            alvo = None
            for fr in pg.frames:
                loc = fr.get_by_text(cartao, exact=True)
                if loc.count():
                    alvo = loc.first
                    break
            if not alvo:
                print("   cartão não encontrado")
                continue
            alvo.click()
            pg.wait_for_timeout(8000)
            for i, fr in enumerate(pg.frames):
                if "filtro" in fr.url or "grid" in fr.url or "cronologia" in fr.url:
                    estrutura(fr, f"quadro {i} antes do filtro")
            # aplica o filtro padrão (botão Pesquisar/OK/Filtrar)
            clicou = False
            for fr in pg.frames:
                anos = re.findall(r"Exerc[íi]cio\s+(\d{4})", fr.inner_text("body") if "filtro" in fr.url else "")
                if anos:
                    print(f"   anos oferecidos no filtro: {anos}")
                for rot in ("Acessar", "Pesquisar", "Filtrar", "OK", "Consultar", "Buscar"):
                    loc = fr.get_by_role("button", name=re.compile(rot, re.I))
                    if not loc.count():
                        loc = fr.locator(f"input[value*='{rot}' i], a:has-text('{rot}')")
                    if loc.count():
                        loc.first.click()
                        clicou = rot
                        break
                if clicou:
                    break
            print(f"   filtro aplicado com o botão: {clicou}")
            pg.wait_for_timeout(15000)
            for i, fr in enumerate(pg.frames):
                if re.search(r"grid_|cronologia|repasse|diaria|despesa", fr.url, re.I):
                    estrutura(fr, f"quadro {i} depois do filtro")
                    try:
                        txt = fr.inner_text("body")
                        print("      marcas de total/paginação:", re.findall(r"(?:Total|Registros?|P[áa]gina|de \d+)[^\n]{0,60}", txt)[:8])
                    except Exception:
                        pass
        except Exception as e:
            print(f"   erro: {type(e).__name__}: {str(e)[:200]}")
        print("   requisições do portal:")
        vistos = set()
        for m, u, campos in reqs:
            k = (m, u.split("?")[0], tuple(campos))
            if k in vistos:
                continue
            vistos.add(k)
            print(f"      {m} {u[:200]} campos={campos}")
        ctx.close()
    b.close()
