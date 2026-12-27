#!/usr/bin/env python3
"""Máscara de CPF incremental nos jobs + varredura completa diária que trava a publicação (correção geral dos estouros de
tempo aprovada pelo dono em 27/12/2026, item d)."""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import varredura_cpf_ok as v  # noqa: E402

erros, oks = [], 0


def ok(c, m):
    global oks
    oks += 1 if c else 0
    if not c:
        erros.append(m)


wf = yaml.safe_load(open(ROOT / ".github/workflows/atualizar.yml", encoding="utf-8"))
for nome, job in wf["jobs"].items():
    for s in job.get("steps") or []:
        r = s.get("run") or ""
        if "mascarar_cpf.py" in r and nome.startswith(("coletar_", "conferir_", "gravar_")):
            ok("--alterados" in r and "test_cpf.py --alterados" in r, f"{nome}: máscara de CPF sem --alterados")
cp = "\n".join(s.get("run") or "" for s in wf["jobs"]["commit_e_push"]["steps"])
ok("mascarar_cpf.py --paginas" in cp and re.search(r"test_cpf\.py(?! --alterados)", cp), "commit_e_push perdeu a varredura completa antes de gravar")
vc = yaml.safe_load(open(ROOT / ".github/workflows/varredura-cpf.yml", encoding="utf-8"))
gatilho = vc.get(True) or vc.get("on")
ok("schedule" in gatilho and "push" in gatilho and "scripts/mascarar_cpf.py" in gatilho["push"]["paths"] and "tests/test_cpf.py" in gatilho["push"]["paths"],
   "varredura completa sem horário diário ou sem rodar quando a regra muda")
ok(any("python3 tests/test_cpf.py" == (s.get("run") or "").strip() for s in vc["jobs"]["varrer"]["steps"]), "varredura não roda o teste completo")
pub = yaml.safe_load(open(ROOT / ".github/workflows/publicar-site.yml", encoding="utf-8"))
passos = [s.get("run") or "" for s in pub["jobs"]["montar"]["steps"]]
ok(passos.index("python3 scripts/varredura_cpf_ok.py") < next(i for i, r in enumerate(passos) if "montar_site.py" in r), "publicação sem a trava de CPF antes de montar")
# lógica da trava
ok(v.decidir([])[0] == 0, "sem varredura concluída deveria seguir")
ok(v.decidir([{"status": "completed", "conclusion": "failure", "id": 1}])[0] == 1, "varredura com achado não bloqueou")
ok(v.decidir([{"status": "in_progress", "conclusion": None}, {"status": "completed", "conclusion": "success", "id": 2}])[0] == 0, "varredura ok não liberou")
ok(v.decidir([{"status": "completed", "conclusion": "success", "id": 3}, {"status": "completed", "conclusion": "failure", "id": 2}])[0] == 0,
   "a mais recente passou: deveria liberar")
# --alterados acha só o que mudou e mascara (repositório temporário, CPF sintético gerado na hora e nunca impresso)
import random
def cpf():
    d = [random.randint(0, 9) for _ in range(9)]
    for k in (10, 11):
        s_ = sum(x * w for x, w in zip(d, range(k, 1, -1))) % 11
        d.append(0 if s_ < 2 else 11 - s_)
    return "%d%d%d.%d%d%d.%d%d%d-%d%d" % tuple(d)
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    (t / "scripts").mkdir(); (t / "dados").mkdir()
    for f in ("mascarar_cpf.py", "regra_cnpj.py"):
        (t / "scripts" / f).write_text((ROOT / "scripts" / f).read_text(encoding="utf-8"), encoding="utf-8")
    (t / "dados" / "velho.json").write_text('{"cpf": "%s"}' % cpf(), encoding="utf-8")
    run = lambda *a: subprocess.run(list(a), cwd=t, capture_output=True, text=True)
    run("git", "init", "-q"); run("git", "add", "-A"); run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
    (t / "dados" / "novo.json").write_text('{"cpf": "%s"}' % cpf(), encoding="utf-8")
    r = run(sys.executable, "scripts/mascarar_cpf.py", "--alterados")
    ok(r.returncode == 0 and "***.***.***-**" in (t / "dados" / "novo.json").read_text() and "***" not in (t / "dados" / "velho.json").read_text(),
       "--alterados não mascarou só o arquivo novo")
if erros:
    print("\n".join("❌ " + e for e in erros)); print(f"❌ CPF incremental: {oks} OK · {len(erros)} erro(s)"); sys.exit(1)
print(f"✅ CPF incremental + varredura diária + trava da publicação: {oks} checagens OK")
