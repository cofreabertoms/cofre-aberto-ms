#!/usr/bin/env python3
"""SEO gabinete/servidor CG × fonte (dados/camara_municipal.json)."""
import json, re, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
d=json.loads((ROOT/"dados/camara_municipal.json").read_text())
nomeados=sum(1 for v in d["vereadores"] for e in v["gabinete"]["equipe"] if e.get("nome"))
serv=list((ROOT/"servidor").glob("*/index.html")); gab=list((ROOT/"vereador").glob("*/gabinete/index.html"))
assert len(serv)==nomeados, (len(serv),nomeados)
assert len(gab)==len(d["vereadores"])==29, len(gab)
for p in serv+gab+[(ROOT/"servidores/index.html")]:
    t=p.read_text(errors="ignore")
    assert "noindex" not in t and 'rel="canonical"' in t and "ld+json" in t and 'name="description"' in t, p
    assert not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b",t), p
for nome,esperado in [("sitemap-servidores.xml",nomeados),("sitemap-gabinetes.xml",29),("sitemap-vereadores.xml",29)]:
    assert (ROOT/nome).read_text().count("<url>")==esperado, nome
robots=(ROOT/"robots.txt").read_text()
assert "sitemap-servidores.xml" in robots
for rel in ["deputados-estaduais-ms.html","senadores-ms.html","metodologia.html","press.html","camara-municipal/campo-grande/atividade/index.html"]:
    assert "ld+json" in (ROOT/rel).read_text(errors="ignore"), rel
print(f"SEO OK: {len(serv)} servidores, {len(gab)} gabinetes")
