#!/usr/bin/env python3
"""Toda página publicada tem a mesma tag do GA4 da capa (04/12/2026).

Varre as páginas HTML publicadas (.github/publicar.txt, .github/site.txt e os .html da raiz) e reprova a que não carregar o gtag.js com o
ID da capa ou não fizer o gtag("config") com esse ID. Páginas de redirecionamento (meta refresh) ficam de fora: o
visitante sai delas na hora. O ID é lido da capa (index.html), não fixado aqui.
"""
import re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
capa = (ROOT / "index.html").read_text(encoding="utf-8")
ids = set(re.findall(r"gtag/js\?id=(G-[A-Z0-9]+)", capa))
erros = []
if len(ids) != 1:
    print(f"❌ a capa deveria ter exatamente uma tag do GA4 (achei {sorted(ids) or 'nenhuma'})")
    sys.exit(1)
GA = ids.pop()
REFRESH = re.compile(r"<meta[^>]+http-equiv=[\"']refresh[\"']", re.I)
CONFIG = re.compile(r"gtag\(\s*[\"']config[\"']\s*,\s*[\"']" + re.escape(GA) + r"[\"']")

# 24/12/2026: também a lista do que vai ao ar (.github/site.txt); /servidor/, gabinetes e a atividade dos vereadores
# estavam só nela e escaparam do teste.
pastas = []
for lista in ("publicar.txt", "site.txt"):
    pastas += [l.strip().rstrip("/") for l in open(ROOT / ".github" / lista, encoding="utf-8") if l.strip() and not l.startswith("#")]
arqs = set(ROOT.glob("*.html"))
for p in pastas:
    q = ROOT / p
    if q.is_dir() and not p.startswith("dados"):
        arqs |= set(q.rglob("*.html"))
    elif q.suffix == ".html" and q.exists():
        arqs.add(q)

vistas = 0
for a in sorted(arqs):
    t = a.read_text(encoding="utf-8", errors="ignore")
    if REFRESH.search(t):
        continue
    vistas += 1
    if f"gtag/js?id={GA}" not in t or not CONFIG.search(t):
        erros.append(str(a.relative_to(ROOT)))
    elif re.findall(r"gtag/js\?id=(G-[A-Z0-9]+)", t) != [GA]:
        erros.append(f"{a.relative_to(ROOT)} (outra tag ou tag repetida)")

por_pasta = {}
for x in erros:
    por_pasta.setdefault(x.split("/")[0], []).append(x)
for k, v in sorted(por_pasta.items()):
    print(f"❌ {k}: {len(v)} página(s) sem a tag {GA} — ex.: {v[0]}")
print(f"{'✅' if not erros else '❌'} tag do GA4 ({GA}): {vistas - len(erros)} de {vistas} páginas com a tag")
sys.exit(1 if erros else 0)
