#!/usr/bin/env python3
"""Cofre Aberto MS — guarda de commits proibidos no push (scripts/conferir_commits_proibidos.sh, chamado pelo
scripts/push_seguro.sh). Plano da reescrita do histórico (dono, 25/12/2026): depois da reescrita, nenhuma cópia antiga
pode trazer o histórico velho de volta. Teste num repositório temporário: commit proibido no histórico → recusa;
commit proibido fora do histórico, SHA inexistente ou lista só com comentários → passa."""
import shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
falhas = []


def check(cond, msg):
    print(("✅ " if cond else "❌ ") + msg)
    if not cond:
        falhas.append(msg)


def git(r, *a):
    return subprocess.run(["git", "-C", str(r), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                          capture_output=True, text=True, check=True).stdout.strip()


with tempfile.TemporaryDirectory() as td:
    r = Path(td) / "r"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    (r / "scripts").mkdir(); (r / "config").mkdir()
    shutil.copy(ROOT / "scripts" / "conferir_commits_proibidos.sh", r / "scripts")
    shas = []
    for i in range(3):
        (r / f"a{i}.txt").write_text(str(i))
        git(r, "add", "-A"); git(r, "commit", "-q", "-m", f"c{i}")
        shas.append(git(r, "rev-parse", "HEAD"))
    git(r, "checkout", "-q", "-b", "outro", shas[0])
    (r / "x.txt").write_text("x"); git(r, "add", "-A"); git(r, "commit", "-q", "-m", "fora")
    fora = git(r, "rev-parse", "HEAD")
    git(r, "checkout", "-q", "main")

    def roda(lista):
        (r / "config" / "commits_proibidos.txt").write_text(lista)
        p = subprocess.run(["bash", "scripts/conferir_commits_proibidos.sh", "HEAD"], cwd=r, capture_output=True, text=True)
        return p.returncode, p.stdout

    c, out = roda(f"# comentário\n{shas[1][:10]}  # proibido\n")
    check(c == 1 and "proibido" in out, "commit proibido no histórico do HEAD → recusa (código 1)")
    c, _ = roda(f"{fora}  # existe, mas fora do histórico do main\n")
    check(c == 0, "commit proibido que não está no histórico → passa")
    c, _ = roda("0123456789abcdef0123456789abcdef01234567  # não existe neste clone\n")
    check(c == 0, "SHA inexistente no clone → passa")
    c, _ = roda("# só comentário\n\n")
    check(c == 0, "lista vazia → passa")

lista = (ROOT / "config" / "commits_proibidos.txt").read_text(encoding="utf-8")
check("44a5a67982" in lista, "a lista do repositório tem o 44a5a67982 (ordem do dono de 16/12/2026)")
ps = (ROOT / "scripts" / "push_seguro.sh").read_text(encoding="utf-8")
check(ps.find("conferir_commits_proibidos.sh") != -1 and ps.find("conferir_commits_proibidos.sh") < ps.find("git push -q origin main"),
      "push_seguro.sh confere a lista antes do git push")
r0 = subprocess.run(["bash", str(ROOT / "scripts" / "conferir_commits_proibidos.sh"), "HEAD"], cwd=ROOT, capture_output=True, text=True)
check(r0.returncode == 0, "o histórico atual do repositório não tem commit proibido")
if falhas:
    print(f"❌ guarda de commits proibidos: {len(falhas)} falha(s)")
    sys.exit(1)
print("✅ guarda de commits proibidos: ok")
