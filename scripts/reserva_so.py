#!/usr/bin/env python3
"""Reserva do GitHub que refaz só o que falhou (correção geral dos estouros de tempo aprovada pelo dono em 27/12/2026,
item c).

  python3 scripts/reserva_so.py decidir      no job "decidir" da coleta agendada (reserva): lê dados/coleta_por_base.json
                                             do main e as coletas com sucesso de hoje; grava em $GITHUB_OUTPUT
                                             coletar=true|false e so=",coletar_x,coletar_y," (vazio = coleta inteira)
  python3 scripts/reserva_so.py conferir     bases que a conferência desta execução pode conferir (separadas por espaço)
  python3 scripts/reserva_so.py registro     bases que o registro do ICP desta execução pode registrar (separadas por vírgula)

Regra do ICP mantida: a conferência só vale na mesma execução da coleta. Numa reserva "só", só entram na conferência e no
registro as bases em que TODOS os jobs que as alimentam rodaram nesta execução (as outras ficam com a conferência e o
registro da coleta anterior de hoje); os jobs próprios de conferência (supersalários, emendas, ALEMS, PNCP) só rodam na
coleta inteira.
"""
import json, os, subprocess, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
CG = timezone(timedelta(hours=-4))


def jobs_de_coleta():
    cfg = json.loads((RAIZ / "config" / "coleta_bases.json").read_text(encoding="utf-8"))["bases"]
    return sorted({k.split("|", 1)[0] for k in cfg})


def decidir(por_base, sucesso_hoje, hoje, jobs=None):
    """('cancelar'|'tudo'|'so', [jobs], motivo).
    * dados/coleta_por_base.json de hoje → refaz só os jobs que falharam, ficaram com base não atualizada ou não rodaram
      hoje; nenhum → encerra;
    * sem registro de hoje → como antes: coleta inteira, salvo se já houve coleta com sucesso hoje (encerra)."""
    jobs = jobs or jobs_de_coleta()
    if (por_base or {}).get("dia_cg") == hoje:
        j = por_base.get("jobs") or {}
        refazer = [n for n in jobs if (j.get(n) or {}).get("dia") != hoje or (j.get(n) or {}).get("refazer")]
        if not refazer:
            return "cancelar", [], "todos os jobs de coleta já gravaram hoje sem pendência"
        if len(refazer) == len(jobs):
            return "tudo", [], "nenhum job de coleta gravou hoje sem pendência"
        return "so", refazer, "refaz só: " + ", ".join(refazer)
    if sucesso_hoje:
        return "cancelar", [], "já houve coleta com sucesso hoje (sem registro por base)"
    return "tudo", [], "nenhuma coleta gravada hoje"


def bases_inteiras(so_jobs):
    """Bases do ICP em que todos os jobs que as alimentam estão em so_jobs (rodaram nesta execução)."""
    from registrar_execucao import JOB_BASES
    so = set(so_jobs)
    todas = {b for n, bs in JOB_BASES.items() if n in so for b in bs}
    return sorted(b for b in todas if all(n in so for n, bs in JOB_BASES.items() if b in bs and n != "coletar_deputados_federais"))


def _so_jobs():
    return [j for j in (os.environ.get("SO") or "").split(",") if j]


def main(argv):
    cmd = argv[0] if argv else ""
    if cmd == "conferir":
        from validar_fontes import CONFERENCIAS
        chaves = {c for c, _ in CONFERENCIAS}
        print(" ".join(b for b in bases_inteiras(_so_jobs()) if b in chaves))
        return 0
    if cmd == "registro":
        print(",".join(bases_inteiras(_so_jobs())))
        return 0
    if cmd != "decidir":
        print(__doc__)
        return 2
    repo, run = os.environ["REPO"], os.environ["RUN"]
    hoje_ini = datetime.now(CG).replace(hour=0, minute=0, second=0, microsecond=0)
    runs = json.loads(subprocess.run(["gh", "api", f"repos/{repo}/actions/workflows/atualizar.yml/runs?status=success&per_page=10"],
                                     capture_output=True, text=True, check=True).stdout)["workflow_runs"]
    # conta pelo início da coleta (run_started_at), não pelo fim (09/12/2026); "hoje" é o dia de Campo Grande (26/11/2026)
    ok = [r for r in runs if str(r["id"]) != run
          and datetime.fromisoformat((r.get("run_started_at") or r["created_at"]).replace("Z", "+00:00")) >= hoje_ini]
    r = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw", f"repos/{repo}/contents/dados/coleta_por_base.json"],
                       capture_output=True, text=True)
    try:
        por_base = json.loads(r.stdout) if r.returncode == 0 else {}
    except ValueError:
        por_base = {}
    acao, so, motivo = decidir(por_base, bool(ok), hoje_ini.date().isoformat())
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as saida:
        saida.write(f"coletar={'false' if acao == 'cancelar' else 'true'}\n")
        saida.write(f"so={(',' + ','.join(so) + ',') if acao == 'so' else ''}\n")
    print(("⏭ " if acao == "cancelar" else "▶️ ") + motivo)
    return 10 if acao == "cancelar" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
