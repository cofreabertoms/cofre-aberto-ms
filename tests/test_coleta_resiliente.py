#!/usr/bin/env python3
"""Coleta resiliente (correção geral dos estouros de tempo aprovada pelo dono em 27/12/2026).
(a) todo passo de fonte externa dos jobs de coleta tem limite próprio (config/orcamento_passos.json) e, ao estourar, desfaz o
    que gravou, marca "fonte lenta" e o job segue; o limite do job é só rede de segurança (≥ soma dos passos)."""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import passo_fonte as pf  # noqa: E402

erros, oks = [], 0


def ok(c, m):
    global oks
    oks += 1 if c else 0
    if not c:
        erros.append(m)


WF = yaml.safe_load(open(ROOT / ".github/workflows/atualizar.yml", encoding="utf-8"))
ORC = json.loads((ROOT / "config/orcamento_passos.json").read_text(encoding="utf-8"))
FONTE = re.compile(r"scripts/(coletar_|conferir_siconfi|camada_basica|gerar_imagens_notas)")
# ---------------------------------------------------------------- (a) limite por passo
for nome, job in WF["jobs"].items():
    if not nome.startswith("coletar_"):
        continue
    soma = 0
    for s in job["steps"]:
        r = s.get("run") or ""
        if FONTE.search(r):
            m = re.search(r'passo_fonte\.py "([^"]+)" (\d+)', r)
            ok(bool(m), f"{nome}: passo de fonte sem limite próprio: {s.get('name')}")
            if m:
                soma += int(m.group(2))
                ok(ORC["limites"].get(f"{nome}|{m.group(1)}") == int(m.group(2)), f"{nome}: limite de '{m.group(1)}' fora de config/orcamento_passos.json")
                ok(r.index("passo_fonte.py") < r.index("scripts/coletar_") if "scripts/coletar_" in r else True, f"{nome}: coletor fora do passo_fonte")
    ok(job.get("timeout-minutes", 0) >= soma + 10, f"{nome}: limite do job ({job.get('timeout-minutes')}) menor que a soma dos passos ({soma}) + folga")
# ---------------------------------------------------------------- comportamento do passo_fonte (repositório temporário)
with tempfile.TemporaryDirectory() as tmp:
    t = Path(tmp)
    run = lambda *a: subprocess.run(list(a), cwd=t, capture_output=True, text=True)
    (t / "dados").mkdir()
    (t / "dados" / "a.json").write_text('{"v": 1}')
    (t / "dados" / "b.json").write_text('{"v": 1}')
    run("git", "init", "-q"); run("git", "add", "-A"); run("git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
    os.environ["RUNNER_TEMP"] = tmp; os.environ["GITHUB_JOB"] = "teste"
    (t / "dados" / "b.json").write_text('{"v": 2}')  # alterado por um passo anterior do mesmo job: fica como está
    # 1) estourou o limite: desfaz o que o passo gravou, marca fonte lenta e devolve 0
    rc = pf.rodar("lento", 0.03, "echo '{\"v\": 9}' > dados/a.json; echo x > dados/novo.json; sleep 30", raiz=t, folga_kill=2)
    ok(rc == 0, "fonte lenta deveria deixar o job seguir (saída 0)")
    ok((t / "dados/a.json").read_text().strip() == '{"v": 1}' and not (t / "dados/novo.json").exists(), "fonte lenta não desfez o que o passo gravou")
    ok((t / "dados/b.json").read_text().strip() == '{"v": 2}', "fonte lenta desfez arquivo de outro passo")
    # 2) falhou antes do limite: desfaz e devolve o código de erro
    rc = pf.rodar("quebra", 1, "echo '{\"v\": 7}' > dados/a.json; exit 3", raiz=t)
    ok(rc == 3 and (t / "dados/a.json").read_text().strip() == '{"v": 1}', "falha não devolveu o código ou não desfez")
    # 3) sucesso: mantém o que gravou
    rc = pf.rodar("bom", 1, "echo '{\"v\": 5}' > dados/a.json", raiz=t)
    ok(rc == 0 and (t / "dados/a.json").read_text().strip() == '{"v": 5}', "sucesso não manteve o dado novo")
    lin = [json.loads(x) for x in open(Path(tmp) / "situacao_passos.jsonl", encoding="utf-8")]
    ok([x["situacao"] for x in lin] == ["fonte lenta", "falhou", "ok"] and all(x["job"] == "teste" for x in lin), f"situação dos passos: {lin}")
    # 4) bloco de várias linhas mantém "set -e" (erro no meio para o bloco)
    rc = pf.rodar("bloco", 1, "false\necho '{\"v\": 8}' > dados/a.json", raiz=t)
    ok(rc != 0 and (t / "dados/a.json").read_text().strip() == '{"v": 5}', "bloco não parou no erro como no Actions")
if erros:
    print("\n".join("❌ " + e for e in erros)); print(f"❌ coleta resiliente: {oks} OK · {len(erros)} erro(s)"); sys.exit(1)
print(f"✅ coleta resiliente: {oks} checagens OK")
