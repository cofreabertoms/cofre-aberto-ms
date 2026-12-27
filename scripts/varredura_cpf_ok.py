#!/usr/bin/env python3
"""Trava da publicação (correção geral aprovada pelo dono em 27/12/2026, item d): o "Publicar o site" só segue se a última
varredura completa de CPF concluída (workflow varredura-cpf.yml) não falhou. Sem nenhuma varredura concluída ainda, segue.
Uso no Actions: GH_TOKEN=... REPO=dono/repo python3 scripts/varredura_cpf_ok.py   (código 1 = publicação bloqueada)"""
import json, os, subprocess, sys


def ultima(runs):
    feitas = [r for r in runs if r.get("status") == "completed" and r.get("conclusion") in ("success", "failure")]
    return feitas[0] if feitas else None


def decidir(runs):
    u = ultima(runs)
    if u is None:
        return 0, "ℹ️ nenhuma varredura completa de CPF concluída ainda — publicação segue"
    if u["conclusion"] == "failure":
        return 1, (f"❌ a última varredura completa de CPF ({u.get('id')}, {u.get('created_at')}) achou CPF ou falhou — publicação "
                   "bloqueada até uma nova varredura passar (Actions → Varredura completa de CPF → Run workflow)")
    return 0, f"✅ última varredura completa de CPF sem achados ({u.get('id')}, {u.get('created_at')})"


def main():
    r = subprocess.run(["gh", "api", f"repos/{os.environ['REPO']}/actions/workflows/varredura-cpf.yml/runs?per_page=10"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        if "Not Found" in (r.stderr + r.stdout):
            print("ℹ️ workflow da varredura ainda não existe no main — publicação segue")
            return 0
        print(f"⚠️ não consegui ler as varreduras ({r.stderr.strip()[:200]}) — publicação bloqueada por segurança")
        return 1
    codigo, msg = decidir(json.loads(r.stdout).get("workflow_runs") or [])
    print(msg)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
