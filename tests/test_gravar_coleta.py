#!/usr/bin/env python3
"""Gravação da coleta no main (09/12/2026; repositórios git temporários, sem rede).

07/12: com um arquivo alterado fora da lista de publicação, o "git pull --rebase" da função sincronizar parou
("You have unstaged changes"), a função devolveu sucesso sem ter unido nada e o push foi recusado — a coleta não gravou.
Confere, rodando a função sincronizar do próprio workflow:
  - com arquivo alterado fora da lista e o main tendo mudado, a união funciona e o envio passa;
  - se o pull falha sem conflito de arquivo, a função devolve falha (nunca sucesso falso);
  - o envio final tenta de novo (une e envia) antes de falhar;
  - a reserva do GitHub conta a coleta do dia pelo início dela (run_started_at), não pelo fim.
"""
import re, subprocess, sys, tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
w = yaml.safe_load(open(ROOT / ".github/workflows/atualizar.yml", encoding="utf-8"))
passo = next(s for s in w["jobs"]["commit_e_push"]["steps"] if "sincronizar()" in str(s.get("run")))
run = passo["run"]
oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)


def funcao(nome):
    m = re.search(rf"^( *){nome}\(\) \{{\n.*?^\1\}}\n", run, re.S | re.M)
    return m.group(0)


FUNCS = "ARQUIVOS_MANUAIS=''\n" + funcao("resolver_conflitos") + funcao("sincronizar")


def sh(cmd, cwd):
    return subprocess.run(["bash", "-c", cmd], cwd=cwd, capture_output=True, text=True)


with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    git = "git -c user.name=t -c user.email=t@t "
    sh(f"git init -q --bare -b main origem.git && git clone -q origem.git a 2>/dev/null; cd a && echo 1 > dados.json && echo x > solto.txt"
       f" && git add . && {git}commit -qm base && git push -q origin HEAD:main", t)
    sh(f"git clone -q origem.git b && cd b && echo y > outro.json && git add . && {git}commit -qm 'outro commit' && git push -q origin main", t)
    # coleta: altera o dado publicado (commit) e um arquivo fora da lista (não commitado), com o main já à frente
    sh(f"cd a && echo 2 > dados.json && git add dados.json && {git}commit -qm coleta && echo mudou > solto.txt", t)
    r = sh(f"cd a && export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t\n{FUNCS}\nsincronizar && git push -q origin HEAD:main", t)
    check(r.returncode == 0, f"arquivo alterado fora da lista: une e envia ({r.stderr.strip()[-200:]})")
    log = sh("cd a && git log --format=%s origin/main", t).stdout
    check("coleta" in log and "outro commit" in log, "o main fica com os dois commits (nada perdido)")
    check(sh("cd a && cat solto.txt", t).stdout.strip() == "mudou", "a alteração fora da lista volta depois da união")
    # pull que falha sem conflito (remoto inexistente): a função tem de devolver falha
    r = sh(f"cd a && git remote set-url origin {t}/nao-existe.git\n{FUNCS}\nsincronizar", t)
    check(r.returncode != 0, "pull que falha sem conflito: sincronizar devolve falha, não sucesso falso")

check(re.search(r"for t in 1 2 3 4 5; do\s+if git push origin main", run) is not None and "sincronizar ||" in run.split("for t in 1 2 3 4 5")[-1],
      "envio final: tenta de novo (une e envia) até 5 vezes antes de falhar")
reserva = next(s for s in w["jobs"]["decidir"]["steps"] if s.get("id") == "reserva")["run"]
reserva += (ROOT / "scripts/reserva_so.py").read_text(encoding="utf-8")  # 27/12/2026: a decisão da reserva fica no script (item c)
check('r.get("run_started_at")' in reserva and 'r["updated_at"]' not in reserva,
      "reserva: a coleta conta no dia em que começou (run_started_at), não no dia em que terminou")

for m in oks:
    print("✓", m)
for m in erros:
    print("✗", m)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
