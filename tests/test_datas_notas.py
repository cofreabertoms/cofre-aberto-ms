#!/usr/bin/env python3
"""Data escrita à mão em nota de correção não pode ser posterior ao dia (de Campo Grande) do commit que a escreveu.

Caso de 16/12/2026: a nota dos credores do Governo de MS foi escrita como "17/12/2026" (data de UTC copiada à mão) num
commit feito às 21h de 16/12 em Campo Grande. O tests/test_sem_fuso.py olha só chamadas de data no código e o
tests/test_datas_cg.py só as notas geradas por datas_cg; texto digitado passava. Aqui, para cada linha com
"Correção em DD/MM/AAAA" (scripts, páginas, painel) e cada linha do Registro de correções da Metodologia, o
git blame dá o commit da linha; a data da nota tem de ser no máximo o dia desse commit em Campo Grande. Linha ainda
não commitada compara com o dia de hoje em Campo Grande. Clone raso: a linha atribuída ao commit de fronteira
fica com data mais nova, e o teste só pode ficar mais permissivo, nunca reprovar à toa.
"""
import re, subprocess, sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from datas_cg import hoje  # noqa: E402

CG = timezone(timedelta(hours=-4))
NOTA = re.compile(r"Correção em (\d{2})/(\d{2})/(\d{4})")
REGISTRO = re.compile(r'<tr><td style="white-space:nowrap">(\d{2})/(\d{2})/(\d{4})</td>')
ARQS = sorted((ROOT / "scripts").rglob("*.py")) + [ROOT / "cofre-aberto-ms.html"]
erros, n = [], 0


def blame_dias(arq):
    """{número da linha: dia do commit em Campo Grande}"""
    p = subprocess.run(["git", "-C", str(ROOT), "blame", "--line-porcelain", "--", str(arq.relative_to(ROOT))],
                       capture_output=True, text=True)
    if p.returncode:
        return {}
    dias, tempo, linha = {}, None, None
    for ln in p.stdout.splitlines():
        m = re.match(r"^[0-9a-f]{40} \d+ (\d+)", ln)
        if m:
            linha = int(m.group(1))
        elif ln.startswith("author-time "):
            tempo = int(ln.split()[1])
        elif ln.startswith("\t") and linha:
            dias[linha] = datetime.fromtimestamp(tempo, CG).date() if tempo else hoje()
    return dias


def confere(arq, padrao):
    global n
    linhas = arq.read_text(encoding="utf-8").splitlines()
    if not any(padrao.search(x) for x in linhas):
        return
    dias = blame_dias(arq)
    for i, txt in enumerate(linhas, 1):
        for m in padrao.finditer(txt):
            d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            limite = min(dias.get(i, hoje()), hoje())
            n += 1
            if d > limite:
                erros.append(f"{arq.relative_to(ROOT)}:{i}: data {d:%d/%m/%Y} depois do dia do commit em Campo Grande "
                             f"({limite:%d/%m/%Y}) — data de UTC digitada à mão?")


for a in ARQS:
    confere(a, NOTA)
confere(ROOT / "metodologia.html", REGISTRO)
for e in erros:
    print("❌ " + e)
print(("✅" if not erros else "❌") + f" datas de notas de correção: {n} conferidas, {len(erros)} problema(s)")
sys.exit(1 if erros else 0)
