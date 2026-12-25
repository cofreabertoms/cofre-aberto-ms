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


def main():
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
