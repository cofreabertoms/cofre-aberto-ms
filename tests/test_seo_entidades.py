#!/usr/bin/env python3
"""SEO entidades/cidades (24/12/2026): breadcrumb nas páginas de entidade, hub de
cidade interligado, página leve de empresa com OG/schema/FAQ e descrição de nota
sem duplicado. Recalcula do disco, sem usar os geradores (exceto a página leve,
que só existe na publicação)."""
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
erros = []

for secao in ("empresa", "orgao", "municipio", "prefeitura-municipal",
              "camara-municipal", "confiabilidade"):
    for f in sorted((ROOT / secao).glob("*/index.html")):
        t = f.read_text(encoding="utf-8", errors="ignore")
        if "noindex" in t or 'http-equiv="refresh"' in t:
            continue
        if "BreadcrumbList" not in t:
            erros.append(f"{f.relative_to(ROOT)}: sem BreadcrumbList")
        for bloco in re.findall(r'<script type="application/ld\+json">(.*?)</script>', t, re.S):
            try:
                if json.loads(bloco) is None:
                    erros.append(f"{f.relative_to(ROOT)}: ld+json null")
            except Exception:
                erros.append(f"{f.relative_to(ROOT)}: ld+json inválido")

# hub de cidade: bloco presente e todo link dele existe no disco
for mun in sorted((ROOT / "municipio").glob("*/index.html")):
    slug = mun.parent.name
    for secao in ("municipio", "prefeitura-municipal", "camara-municipal", "prefeito"):
        f = ROOT / secao / slug / "index.html"
        if not f.exists():
            continue
        t = f.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'data-seo-cidade.*?</p>', t, re.S)
        if not m:
            erros.append(f"{f.relative_to(ROOT)}: sem hub de cidade")
            continue
        for href in re.findall(r'href="(/[^"]+)"', m.group(0)):
            if not (ROOT / href.strip("/") / "index.html").exists():
                erros.append(f"{f.relative_to(ROOT)}: hub linka {href} que não existe")

# página leve de empresa (gerada na publicação, fora do repositório)
sys.path.insert(0, str(ROOT / "scripts"))
import gerar_fornecedores_leves as leves  # noqa: E402

h = leves.pagina("12345678", "EMPRESA TESTE LTDA", {"12345678000190"},
                 {"Prefeitura de Água Clara": 1000.0, "Governo de MS": 500.0}, [], [])
for marca in ('property="og:title"', 'name="twitter:card"', '"FAQPage"',
              '"BreadcrumbList"', 'href=\'/prefeitura-municipal/agua-clara/\'',
              "Perguntas frequentes"):
    if marca not in h:
        erros.append(f"página leve de empresa sem {marca}")

# descrição das notas da Câmara CG sem duplicado
descs = collections.Counter()
for f in (ROOT / "vereador").glob("*/nota/*/index.html"):
    m = re.search(r'<meta name="description" content="([^"]*)"',
                  f.read_text(encoding="utf-8", errors="ignore"))
    if m:
        descs[m.group(1)] += 1
dup = {d: n for d, n in descs.items() if n > 1}
if dup:
    erros.append(f"descrição de nota duplicada: {list(dup.items())[:3]}")

if erros:
    print("❌ SEO entidades:\n" + "\n".join(erros[:30]))
    sys.exit(1)
print(f"✅ SEO entidades: breadcrumb/hub ok, página leve ok, {sum(descs.values())} descrições de nota sem duplicado")
