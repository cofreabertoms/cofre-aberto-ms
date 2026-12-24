#!/usr/bin/env python3
"""Início real da coleta para a trava de 2 h do ICP (regra aprovada pelo dono em 24/12/2026).

Imprime o horário em que o primeiro job desta execução começou a rodar, e não o do disparo (`run_started_at`): em
24/12/2026 a coleta dos deputados federais foi disparada às 17h07 UTC, ficou 2h17 na fila do GitHub e só começou às
19h24; contando do disparo, a conferência caiu fora da janela. Se a consulta aos jobs falhar, usa o disparo
(comportamento anterior, mais restritivo). Usa as variáveis do Actions GITHUB_REPOSITORY e GITHUB_RUN_ID e o `gh`.
"""
import os
import subprocess


def gh(caminho, jq):
    try:
        r = subprocess.run(["gh", "api", caminho, "--jq", jq], capture_output=True, text=True, timeout=60)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def main():
    repo, run = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_RUN_ID")
    if not repo or not run:
        return
    ini = gh(f"repos/{repo}/actions/runs/{run}/jobs?per_page=100", "[.jobs[].started_at | select(. != null)] | min // empty")
    print(ini or gh(f"repos/{repo}/actions/runs/{run}", ".run_started_at"))


if __name__ == "__main__":
    main()
