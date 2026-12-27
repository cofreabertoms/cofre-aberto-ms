#!/usr/bin/env python3
"""Passo que acessa fonte externa, com limite de tempo próprio (correção geral dos estouros de tempo aprovada pelo dono em
27/12/2026, item a).

  python3 scripts/passo_fonte.py "<rótulo>" <minutos> '<comando>'     comando de uma linha (roda com bash -c)
  python3 scripts/passo_fonte.py "<rótulo>" <minutos> - <<'PASSO'      bloco de várias linhas, lido da entrada
  ...
  PASSO

* Até <minutos>: o comando roda normalmente e o código de saída dele é devolvido.
* Passou do limite (fonte lenta): o grupo de processos recebe TERM (e KILL 30 s depois), o que o passo gravou é desfeito
  (arquivo versionado alterado só por este passo volta ao do checkout; arquivo novo deste passo sai; arquivo que um passo
  anterior já tinha alterado fica, salvo JSON que não abre mais — gravado pela metade —, que volta ao do checkout), o passo é marcado
  "fonte lenta" e o job SEGUE (saída 0). O limite do job vira só rede de segurança.
* Falhou antes do limite: o que o passo gravou é desfeito do mesmo jeito e o código de erro é devolvido (o "|| echo" de cada
  passo continua valendo).
* Cada passo grava uma linha em $RUNNER_TEMP/situacao_passos.jsonl (job, rótulo, situação, minutos, limite) — sem dado
  pessoal; vira o artefato "situacao-<job>" para a data da coleta por base (item b).
* Se o JOB inteiro for interrompido no meio de um passo (limite do job, rede de segurança), o passo deixa a marca
  $RUNNER_TEMP/passo_em_andamento.json; o passo "Mascarar CPF" (if: always()) roda antes
  `python3 scripts/passo_fonte.py --desfazer-interrompido`, que desfaz a gravação pela metade e marca o passo
  "interrompido" — assim o que os outros passos coletaram bem entra no main sem dado pela metade (item b).
"""
import json, os, signal, subprocess, sys, time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def status(raiz=RAIZ):
    r = subprocess.run(["git", "-C", str(raiz), "status", "--porcelain", "-uall", "--no-renames"], capture_output=True, text=True)
    out = {}
    for ln in r.stdout.splitlines() if r.returncode == 0 else []:
        if len(ln) > 3:
            out[ln[3:].strip().strip('"')] = ln[:2]
    return out


def _quebrado(f):
    """JSON/JSONL que não abre mais (gravação interrompida no meio)."""
    if f.suffix not in (".json", ".jsonl"):
        return False
    try:
        txt = f.read_text(encoding="utf-8")
        if f.suffix == ".json":
            json.loads(txt)
        else:
            for ln in txt.splitlines():
                if ln.strip():
                    json.loads(ln)
        return False
    except (OSError, ValueError):
        return True


def desfazer(antes, t0, raiz=RAIZ):
    """Desfaz o que o passo gravou. Devolve (restaurados, removidos, mantidos — alterados também antes, neste job)."""
    rest, rem, mant = [], [], []
    for caminho, cod in status(raiz).items():
        f = raiz / caminho
        try:
            mexeu = f.exists() and f.stat().st_mtime >= t0
        except OSError:
            mexeu = False
        if caminho in antes:
            if mexeu:
                if _quebrado(f):  # gravado pela metade: melhor o dado do checkout que um arquivo quebrado
                    if cod == "??":
                        f.unlink(missing_ok=True); rem.append(caminho)
                    elif subprocess.run(["git", "-C", str(raiz), "checkout", "--", caminho], capture_output=True).returncode == 0:
                        rest.append(caminho)
                    continue
                mant.append(caminho)  # já estava alterado por um passo anterior deste job: não há versão "antes" para voltar
            continue
        if cod == "??":
            try:
                f.unlink(); rem.append(caminho)
            except OSError:
                pass
        else:
            if subprocess.run(["git", "-C", str(raiz), "checkout", "--", caminho], capture_output=True).returncode == 0:
                rest.append(caminho)
    return rest, rem, mant


def registrar(rotulo, situacao, minutos, limite, rc):
    destino = Path(os.environ.get("RUNNER_TEMP") or "/tmp") / "situacao_passos.jsonl"
    linha = {"job": os.environ.get("GITHUB_JOB", ""), "passo": rotulo, "situacao": situacao, "minutos": round(minutos, 1),
             "limite": limite, "codigo": rc, "fim": time.strftime("%Y-%m-%dT%H:%M:%S")}
    with open(destino, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(linha, ensure_ascii=False) + "\n")


def _marca():
    return Path(os.environ.get("RUNNER_TEMP") or "/tmp") / "passo_em_andamento.json"


def desfazer_interrompido(raiz=RAIZ):
    """Desfaz o passo que ficou pela metade quando o job foi interrompido. Devolve o rótulo (ou None)."""
    m = _marca()
    if not m.exists():
        return None
    try:
        d = json.loads(m.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        m.unlink(missing_ok=True)
        return None
    rest, rem, mant = desfazer(d.get("antes") or {}, float(d.get("t0") or 0), raiz)
    minutos = (time.time() - float(d.get("t0") or time.time())) / 60
    print(f"::warning title=Passo interrompido::{d.get('passo')} ficou pela metade (job interrompido) — desfeito "
          f"({len(rest)} restaurado(s), {len(rem)} novo(s) removido(s)); dado anterior mantido", flush=True)
    registrar(d.get("passo", "?"), "interrompido", minutos, d.get("limite"), None)
    m.unlink(missing_ok=True)
    return d.get("passo")


def rodar(rotulo, limite_min, comando, raiz=RAIZ, folga_kill=30):
    antes = status(raiz)
    t0 = time.time() - 1
    _marca().write_text(json.dumps({"passo": rotulo, "limite": limite_min, "t0": t0, "antes": antes}, ensure_ascii=False),
                        encoding="utf-8")
    p = subprocess.Popen(["bash", "-eo", "pipefail", "-c", comando], cwd=raiz, start_new_session=True)  # mesma regra do Actions
    try:
        rc = p.wait(timeout=limite_min * 60)
        estourou = False
    except subprocess.TimeoutExpired:
        estourou = True
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            p.wait(timeout=folga_kill)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
        rc = 124
    minutos = (time.time() - t0) / 60
    _marca().unlink(missing_ok=True)
    if estourou or rc != 0:
        rest, rem, mant = desfazer(antes, t0, raiz)
        print(f"↩️ {rotulo}: desfeito o que o passo gravou ({len(rest)} restaurado(s), {len(rem)} novo(s) removido(s))"
              + (f"; {len(mant)} já alterado(s) antes neste job ficam como estavam" if mant else ""), flush=True)
    if estourou:
        print(f"::warning title=Fonte lenta::{rotulo} passou de {limite_min} min — dado anterior mantido; o job segue", flush=True)
        registrar(rotulo, "fonte lenta", minutos, limite_min, rc)
        return 0
    registrar(rotulo, "ok" if rc == 0 else "falhou", minutos, limite_min, rc)
    return rc


def main(argv):
    if argv[:1] == ["--desfazer-interrompido"]:
        desfazer_interrompido()
        return 0
    if len(argv) < 3:
        print(__doc__)
        return 2
    rotulo, limite, comando = argv[0], float(argv[1]), argv[2]
    if comando == "-":
        comando = sys.stdin.read()
    return rodar(rotulo, limite, comando)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
