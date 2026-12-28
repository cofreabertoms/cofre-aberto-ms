#!/usr/bin/env python3
"""Marca em cada página com dado o lugar do selo do ICP da base (mudança só de exibição aprovada pelo dono em 27/12/2026).

Logo depois do primeiro </h1>, entre <!--SELO-ICP--> e <!--/SELO-ICP--> (refeito a cada execução), grava
<p data-selo-base="base"> e o script /selo-icp.js, que preenche o selo (verde/cinza/vermelho, sem número) com o
estado de dados/icp_resumo.json. Assim a página só muda quando muda a base dela, não a cada conferência diária.
O endereço → base está em config/selo_bases.json; /confiabilidade/ (Sobre → Confiabilidade) não recebe selo.
Uso: python3 scripts/aplicar_selo_icp.py [--raiz PASTA]
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARCA = re.compile(r"<!--SELO-ICP-->.*?<!--/SELO-ICP-->", re.S)
PULAR = ("/.git/", "/node_modules/", "/pente_fino_tmp/", "/docs/", "/tests/", "/confiabilidade/", "/fila_repo/")


def vereadores_cg(raiz):
    """Slugs das páginas /vereador/<slug>/ da Câmara de CG (as do interior começam pelo nome da cidade)."""
    cidades = {f.stem for f in (raiz / "dados" / "camaras").glob("*.json")}
    return {d.name for d in (raiz / "vereador").glob("*/") if not any(d.name.startswith(c + "-") for c in cidades)}


def base_da_pagina(url, prefixos, vcg):
    if url.startswith("/confiabilidade/"):
        return None
    m = re.match(r"^/vereador/([^/]+)/", url)
    if m:
        return "camara" if m.group(1) in vcg else "camaras-ms"
    melhor = max((p for p in prefixos if url.startswith(p)), key=len, default=None)
    return prefixos.get(melhor) if melhor else None


def bloco(base, nome):
    return (f'<!--SELO-ICP--><p class="selo-icp-linha" data-selo-base="{html.escape(base)}" data-selo-nome="{html.escape(nome)}" '
            f'style="margin:6px 0 10px;min-height:1.4em" hidden></p><script src="/selo-icp.js" defer></script><!--/SELO-ICP-->')


def paginas(raiz):
    for f in raiz.rglob("*.html"):
        rel = "/" + f.relative_to(raiz).as_posix()
        if rel.startswith(PULAR):
            continue
        yield f, (rel[:-len("index.html")] if rel.endswith("/index.html") else rel)


def aplicar(raiz=ROOT):
    prefixos = json.loads((raiz / "config" / "selo_bases.json").read_text(encoding="utf-8"))["prefixos"]
    bases = (json.loads((raiz / "dados" / "icp.json").read_text(encoding="utf-8")) or {}).get("bases") or {}
    vcg = vereadores_cg(raiz)
    n = mud = 0
    for f, url in paginas(raiz):
        b = base_da_pagina(url, prefixos, vcg)
        t = f.read_text(encoding="utf-8")
        novo_bloco = bloco(b, (bases[b].get("nome") or b)) if b in bases else ""
        if MARCA.search(t):
            novo = MARCA.sub(lambda _m: novo_bloco, t, count=1)
        elif novo_bloco and "</h1>" in t:
            novo = t.replace("</h1>", "</h1>" + novo_bloco, 1)
        else:
            novo = t
        n += bool(novo_bloco)
        if novo != t:
            f.write_text(novo, encoding="utf-8")
            mud += 1
    print(f"selo do ICP: {n} páginas com base, {mud} alteradas")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    sys.exit(aplicar(Path(a[a.index("--raiz") + 1]) if "--raiz" in a else ROOT))
