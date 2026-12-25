#!/usr/bin/env python3
"""Cofre Aberto MS — telas do portal novo da Câmara de CG (http://45.225.6.90), só leitura (25/12/2026, pedido do dono).

Procura no menu do portal uma tela própria de verba indenizatória (out–dez/2026 sumiu do portal antigo). Um acesso a
cada 7 s, sem paralelo. Imprime só o menu (rótulos e nomes das telas) e, para telas candidatas, o total de registros
e os NOMES das colunas — nunca valores nem nomes de pessoas (o log do Actions é público). Não grava nada.
"""
import html, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coletar_portal_camara_cg as P  # noqa: E402

P.PAUSA = 7.0
CANDIDATA = re.compile(r"verba|indeniz|gabinete|parlament|ressarc|reembols|cota", re.I)


def texto(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h or ""))).strip()


def menu_no_navegador():
    """O menu do portal é montado por JavaScript: abre /index/ no Chromium (uma carga de página) e lê, em todos os
    quadros, os rótulos curtos e os nomes de tela (grid_/form_/…) que aparecem nos atributos ou no código da página."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("== navegador: Playwright não instalado", flush=True)
        return {}
    import time
    telas = {}
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(P.BASE + "/index/", wait_until="networkidle", timeout=120000)
        time.sleep(6)
        for fr in pg.frames:
            try:
                itens = fr.evaluate(r"""() => Array.from(document.querySelectorAll('a,li,span,div,button,option'))
                    .filter(e => e.children.length === 0 && e.textContent.trim().length > 1 && e.textContent.trim().length < 90)
                    .map(e => { const c = e.closest('[onclick],[href],[data-link],[data-url]');
                                return [e.textContent.trim().replace(/\s+/g, ' '),
                                        c ? [c.getAttribute('onclick'), c.getAttribute('href'), c.getAttribute('data-link'), c.getAttribute('data-url')].filter(Boolean).join(' ') : '']; })""")
                fonte = fr.content()
            except Exception as e:
                print(f"== quadro {fr.url}: {type(e).__name__}", flush=True)
                continue
            for rot, attrs in itens:
                apps = re.findall(r"(?:grid|form|cons|chart|blank)_[A-Za-z0-9_]+", attrs or "")
                if apps or CANDIDATA.search(rot):
                    telas.setdefault(rot, set()).update(apps)
            for app in re.findall(r"\b((?:grid|form|cons|chart)_[A-Za-z0-9_]+)\b", fonte):
                telas.setdefault("(nome no código do quadro)", set()).add(app)
            print(f"== quadro {fr.url[:120]}: {len(itens)} rótulos curtos", flush=True)
            rotulos = sorted({r for r, _ in itens})
            print(f"   rótulos: {' | '.join(rotulos)[:6000]}", flush=True)
        b.close()
    return telas


def main():
    telas_nav = menu_no_navegador()
    s = P.Sessao()
    paginas = {"index": s.req("GET", "/index/"),
               "menu": s.req("GET", "/index/menu_form_php.php?sc_item_menu=menu&sc_apl_menu=homepage_blank&sc_apl_link=%2F&sc_usa_grupo=")}
    telas = {}
    for nome, h in paginas.items():
        h = h.replace("\\/", "/")
        for m in re.finditer(r"<a\b([^>]*)>(.*?)</a>", h, re.S | re.I):
            attrs, rot = m.group(1), texto(m.group(2))
            alvo = re.findall(r"(?:sc_apl_link|sc_apl_menu|href|onclick)=[\"']?([^\"'>]+)", attrs)
            app = re.findall(r"(?:grid|form|cons|blank|menu|chart|pdf)_[A-Za-z0-9_]+", " ".join(alvo))
            if rot or app:
                telas.setdefault(rot or "(sem rótulo)", set()).update(app)
        for app in re.findall(r"\b(grid_[A-Za-z0-9_]+|form_[A-Za-z0-9_]+|cons_[A-Za-z0-9_]+|chart_[A-Za-z0-9_]+)\b", h):
            telas.setdefault("(nome no código da página)", set()).add(app)
        print(f"== {nome}: {len(h)} bytes; texto do menu: {texto(h)[:4000]}", flush=True)
    for rot, apps in telas_nav.items():
        telas.setdefault(rot, set()).update(apps)
    print("== telas encontradas (rótulo → nomes de tela):", flush=True)
    for rot, apps in sorted(telas.items()):
        print(f"   {rot[:80]} → {sorted(apps)}", flush=True)
    cand = sorted({a for rot, apps in telas.items() for a in apps if CANDIDATA.search(a) or CANDIDATA.search(rot)})
    print(f"== candidatas a verba indenizatória: {cand or 'nenhuma'}", flush=True)
    for app in cand[:6]:
        if not app.startswith("grid_"):
            continue
        try:
            h = P.Sessao().abrir(f"/{app}/", 2026)
            campos = sorted({c for c in re.findall(r"id_sc_field_([a-z0-9_]+?)_\d+", h)})
            print(f"   /{app}/ 2026: registros={P.total_registros(h)} · colunas={campos}", flush=True)
        except Exception as e:
            print(f"   /{app}/: {type(e).__name__}: {str(e)[:120]}", flush=True)


if __name__ == "__main__":
    main()
