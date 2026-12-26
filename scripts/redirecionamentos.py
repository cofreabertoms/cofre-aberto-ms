#!/usr/bin/env python3
"""Páginas de redirecionamento (endereço antigo → página nova), no padrão do site: meta refresh + canonical + JS que
leva junto a busca (?utm_...) e a âncora (#...). 26/12/2026: hub da Câmara de Campo Grande (aprovado pelo dono em
26/12/2026) — os endereços antigos continuam funcionando, inclusive os links já publicados no Instagram."""
import html
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://cofreabertoms.com.br"

# endereço antigo → (destino, âncora padrão, título)
CAMARA_CG = {
    "vereadores-campo-grande.html": ("/camara-municipal/campo-grande/", "", "Câmara Municipal de Campo Grande"),
    "atividade-vereadores-campo-grande/index.html": ("/camara-municipal/campo-grande/atividade/", "", "Atividade dos vereadores de Campo Grande"),
}


def pagina(destino, ancora="", titulo="Página nova"):
    d, t = html.escape(destino, quote=True), html.escape(titulo)
    return (f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><title>{t} — Cofre Aberto MS</title>"
            f"<link rel='canonical' href='{SITE}{d}'><meta name='robots' content='noindex,follow'>"
            f"<meta http-equiv='refresh' content='0; url={d}{html.escape(ancora, quote=True)}'>"
            f"<script>location.replace('{d}'+location.search+(location.hash||'{html.escape(ancora, quote=True)}'));</script></head>"
            f"<body><p>Esta página mudou para <a href='{d}{html.escape(ancora, quote=True)}'>{t}</a>.</p></body></html>")


def escrever(rel, destino, ancora="", titulo="Página nova"):
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    novo = pagina(destino, ancora, titulo)
    if not p.exists() or p.read_text(encoding="utf-8") != novo:
        p.write_text(novo, encoding="utf-8")
        return 1
    return 0


def main():
    n = sum(escrever(rel, *v) for rel, v in CAMARA_CG.items())
    print(f"✅ redirecionamentos da Câmara de CG: {len(CAMARA_CG)} ({n} alterados)")


if __name__ == "__main__":
    main()
