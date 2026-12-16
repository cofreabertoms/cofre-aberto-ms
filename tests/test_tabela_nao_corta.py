"""Tabela larga não come coluna (foto do dono, 16/12/2026): o detalhe longo da célula
numérica (lista de contratos do caminho do dinheiro) herdava white-space:nowrap e empurrava
Empenhado/Liquidado/Pago para fora da tela. A regra de quebra tem de estar no CSS base dos
geradores e no embutido.js (que corrige as páginas já publicadas, soltas e dentro do painel)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


base = (ROOT / "scripts" / "gerar_paginas_parlamentares.py").read_text(encoding="utf-8")
emb = (ROOT / "embutido.js").read_text(encoding="utf-8")

for nome, texto in (("CSS base", base), ("embutido.js", emb)):
    check("td small{white-space:normal;overflow-wrap:anywhere}" in texto.replace(".tabela-wrap ", "").replace(".tw ", ""),
          f"{nome}: detalhe da célula quebra linha")
    check("th{white-space:normal}" in texto.replace(".tabela-wrap ", "").replace(".tw ", ""),
          f"{nome}: cabeçalho quebra linha")
    check("overflow-x:auto" in texto and "max-width:100%" in texto,
          f"{nome}: rolagem horizontal contida no bloco da tabela")

if erros:
    print(f"\n❌ {len(erros)} falha(s)")
    raise SystemExit(1)
print("\n✅ tabela não corta coluna")
