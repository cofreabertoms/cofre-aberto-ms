#!/usr/bin/env python3
"""Nenhum script depende do fuso do sistema (03/12/2026, dono). O GitHub Actions roda em UTC: das 20h à meia-noite de Campo
Grande, date.today() já é o dia seguinte. Datas e horas vêm de scripts/datas_cg.py (hoje, agora, agora_local).

Reprova, em scripts/**/*.py (menos o próprio datas_cg.py), pela árvore do código (comentários e textos não contam):
  date.today(), datetime.today(), datetime.utcnow() e datetime.now() SEM fuso.
datetime.now(<fuso>) é permitido (o fuso está escrito).
"""
import ast, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROIBIDOS = {("date", "today"), ("datetime", "today"), ("datetime", "utcnow")}
erros = []


def nome_base(no):
    """'date' em date.today(), 'datetime' em datetime.now() e em datetime.datetime.now()."""
    if isinstance(no, ast.Name):
        return no.id
    if isinstance(no, ast.Attribute):
        return no.attr
    return None


arquivos = sorted(p for p in (ROOT / "scripts").rglob("*.py") if p.name != "datas_cg.py" and "__pycache__" not in p.parts)
for arq in arquivos:
    try:
        arvore = ast.parse(arq.read_text(encoding="utf-8"))
    except SyntaxError as e:
        erros.append(f"{arq.relative_to(ROOT)}: não compila ({e})")
        continue
    for no in ast.walk(arvore):
        if not (isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)):
            continue
        par = (nome_base(no.func.value), no.func.attr)
        sem_fuso = par == ("datetime", "now") and not no.args and not no.keywords
        if par in PROIBIDOS or sem_fuso:
            erros.append(f"{arq.relative_to(ROOT)}:{no.lineno}: {par[0]}.{par[1]}() sem fuso — use datas_cg (hoje, agora, agora_local)")

for x in erros:
    print("❌", x)
print(f"{'✅' if not erros else '❌'} datas sem fuso do sistema: {len(arquivos)} scripts verificados · {len(erros)} uso(s) proibido(s)")
sys.exit(1 if erros else 0)
