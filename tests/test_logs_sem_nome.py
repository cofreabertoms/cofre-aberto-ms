#!/usr/bin/env python3
"""Cofre Aberto MS — log do Actions sem nome de pessoa comum (25/12/2026, privacidade 2b aprovada pelo dono em 25/12/2026).

O repositório é público e o log de cada execução do Actions pode ser lido por qualquer pessoa logada. Até 25/12/2026 seis
coletores de câmaras escreviam no log o nome de quem recebeu diária e não é vereador confirmado pelo TSE 2024 (motorista,
servidor…), e o das câmaras Fiorilli escrevia o nome do favorecido de diária classificado como empresa. Este teste lê os
coletores e falha se uma dessas linhas voltar a levar o nome (só a contagem ou o valor podem ir para o log).
"""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PROIBIDO = [
    (re.compile(r"""(log|print)\(f["'][^"'\n]*\{n\}\s*não confirmado"""), "nome de quem não é vereador confirmado pelo TSE"),
    (re.compile(r"""(log|print)\(f["'][^"'\n]*favorecido[^"'\n]*\(\{(nome|fav|favorecido)"""), "nome do favorecido de diária"),
    (re.compile(r"""for n in outros\.pop\("nomes"[^)]*\):\s*\n\s*(log|print)\("""), "laço que imprime cada nome de 'outros'"),
]
falhas = []
for arq in sorted((RAIZ / "scripts").glob("*.py")):
    t = arq.read_text(encoding="utf-8", errors="ignore")
    for rx, oque in PROIBIDO:
        for m in rx.finditer(t):
            linha = t[:m.start()].count("\n") + 1
            falhas.append(f"{arq.relative_to(RAIZ)}:{linha}: {oque} no log público")
# autoteste: o detector pega o formato antigo e deixa passar o novo
antigo = 'for n in outros.pop("nomes"):\n    log(f"  ℹ️ {cidade}: {n} não confirmado(a) pelo TSE 2024")\n'
novo = 'log(f"  ℹ️ {cidade}: {len(_nomes_fora)} pessoa(s) não confirmada(s) pelo TSE 2024")\n'
auto_ok = any(rx.search(antigo) for rx, _ in PROIBIDO) and not any(rx.search(novo) for rx, _ in PROIBIDO)
if not auto_ok:
    falhas.append("autoteste do detector falhou")
if falhas:
    print("❌ log público com nome de pessoa:")
    for f in falhas:
        print("  " + f)
    sys.exit(1)
print("✅ coletores sem nome de pessoa comum nas linhas de log vigiadas (autoteste ok)")
