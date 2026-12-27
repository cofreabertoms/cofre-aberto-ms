#!/usr/bin/env python3
"""
Cofre Aberto MS — Emendas conferida em job próprio (28/11/2026; casos simulados, sem rede)

Na conferência geral o teto de 300 s não cabia (4 coletas sem conferir). Agora o passo principal pula Emendas
(CONFERENCIA_PULAR=emendas) e o job "conferir_emendas", depois da publicação, roda só Emendas com teto próprio
(CONFERENCIA_TETO_SEG), dentro da janela de 2 h da coleta.
05/12/2026: Shows e Aluguéis (PNCP) seguem o mesmo caminho no job "conferir_pncp" (CONFERENCIA_TETOS, um teto por
base), e nenhuma conferência passa do fim da janela de 2 h (antes, a janela só era vista no começo).
Uso: python3 tests/test_emendas_job_proprio.py   (código 1 se algum teste falhar)
"""
import os, sys, tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import validar_fontes as vf  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
tmp = Path(tempfile.mkdtemp())
vf.SAIDA, vf.HISTORICO = tmp / "validacao_fontes.json", tmp / "historico.jsonl"
vf.janela_coleta = lambda: (True, "teste")
chamadas, tetos = [], {}


def falsa(nome):
    def f():
        chamadas.append(nome)
        tetos[nome] = round(vf.PRAZO["fim"] - vf.time.monotonic())
        return {"resultado": "confere", "em": vf.AGORA, "conferidos": 1, "comparados": []}
    return f


vf.CONFERENCIAS = [("emendas", falsa("emendas")), ("obras", falsa("obras")), ("shows", falsa("shows")), ("alugueis", falsa("alugueis"))]
vf.registrar = lambda fonte, r, out: out.__setitem__(fonte, r) or r


def rodar(argv, env):
    chamadas.clear(); tetos.clear()
    for k in ("CONFERENCIA_PULAR", "CONFERENCIA_TETO_SEG", "CONFERENCIA_TETOS", "COLETA_INICIO"):
        os.environ.pop(k, None)
    os.environ.update(env)
    sys.argv = ["validar_fontes.py"] + argv
    vf.main()


rodar([], {"CONFERENCIA_PULAR": "emendas,shows,alugueis"})
check(chamadas == ["obras"], "passo principal: Emendas, Shows e Aluguéis puladas, as outras conferidas")
rodar(["emendas"], {"CONFERENCIA_TETO_SEG": "1080", "CONFERENCIA_PRAZO_MIN": "18"})
check(chamadas == ["emendas"], "job próprio: só Emendas")
check(1000 < tetos.get("emendas", 0) <= 1080, "job próprio: teto de 18 min em vez de 300 s")
rodar([], {})
check(tetos.get("emendas", 0) <= 300, "sem o job próprio, o teto de Emendas continua 300 s")

rodar(["shows", "alugueis"], {"CONFERENCIA_TETOS": "shows=1500,alugueis=600", "CONFERENCIA_PRAZO_MIN": "36"})
check(sorted(chamadas) == ["alugueis", "shows"], "job PNCP: só Shows e Aluguéis")
check(1400 < tetos.get("shows", 0) <= 1500 and 500 < tetos.get("alugueis", 0) <= 600, f"job PNCP: teto próprio de cada base ({tetos})")
rodar([], {})
check(tetos.get("shows", 0) <= vf.TETO_BASE_SEG["shows"] and tetos.get("alugueis", 0) <= vf.TETO_BASE_SEG["alugueis"],
      "sem o job próprio, os tetos de Shows e Aluguéis não mudam")
from datetime import datetime, timedelta, timezone  # noqa: E402
ini = (datetime.now(timezone.utc) - timedelta(minutes=110)).isoformat()  # faltam 10 min para fechar a janela de 2 h
rodar(["shows"], {"CONFERENCIA_TETOS": "shows=1500", "CONFERENCIA_PRAZO_MIN": "36", "COLETA_INICIO": ini})
check(0 < tetos.get("shows", 0) <= 600, f"nenhuma conferência passa do fim da janela de 2 h ({tetos})")
ini = (datetime.now(timezone.utc) - timedelta(minutes=119, seconds=50)).isoformat()
rodar(["shows"], {"CONFERENCIA_TETOS": "shows=1500", "COLETA_INICIO": ini})
check(chamadas == [], "sem tempo antes do fim da janela: não começa (fica a conferência anterior)")

w = yaml.safe_load(open(ROOT / ".github/workflows/atualizar.yml", encoding="utf-8"))
j = w["jobs"].get("conferir_emendas") or {}
check(j.get("needs") in (["commit_e_push"], ["decidir", "commit_e_push"]), "job conferir_emendas depois da publicação")
passo = [s for s in j.get("steps", []) if "validar_fontes.py emendas" in str(s.get("run"))]
check(passo and passo[0]["env"].get("CONFERENCIA_TETO_SEG") == "1080", "job roda só Emendas com teto de 1080 s")
principal = [s for s in w["jobs"]["commit_e_push"]["steps"] if "validar_fontes.py" in str(s.get("run"))]
check(principal and set(principal[0]["env"].get("CONFERENCIA_PULAR", "").split(",")) == {"emendas", "shows", "alugueis", "deputados", "deputados-estaduais"},
      "passo principal pula Emendas, Shows, Aluguéis, Deputados federais (coleta do meio do dia) e Deputados estaduais (job próprio)")
# 23/12/2026: deputados estaduais (ALEMS) em job próprio, com teto de 600 s e a mesma janela de 2 h da coleta
ja = w["jobs"].get("conferir_alems") or {}
pa = [s for s in ja.get("steps") or [] if "validar_fontes.py deputados-estaduais" in str(s.get("run"))]
check(ja.get("needs") in (["commit_e_push"], ["decidir", "commit_e_push"]) and pa and pa[0]["env"].get("CONFERENCIA_TETOS") == "deputados-estaduais=600"
      and "COLETA_INICIO" in str(pa[0].get("run")), "job conferir_alems roda só a ALEMS, teto 600 s, com o início da coleta")
j = w["jobs"].get("conferir_pncp") or {}
check(j.get("needs") in (["commit_e_push"], ["decidir", "commit_e_push"]), "job conferir_pncp depois da publicação")
passo = [s for s in j.get("steps", []) if "validar_fontes.py shows alugueis" in str(s.get("run"))]
check(passo and passo[0]["env"].get("CONFERENCIA_TETOS") ==
      ",".join(f"{b}={t}" for b, t in vf.TETO_JOB_PNCP_SEG.items()), "job PNCP usa os tetos de TETO_JOB_PNCP_SEG")
check(passo and "COLETA_INICIO" in passo[0]["run"], "job PNCP passa o início da coleta (trava de 2 h)")
grava = [s for s in j.get("steps", []) if "git push" in str(s.get("run"))]
check(grava and "icp_verificacoes.jsonl" in grava[0]["run"] and "/tmp/pncp/fontes.json" in grava[0]["run"],
      "job PNCP grava só o resultado de Shows e Aluguéis e acrescenta o histórico")

for m in oks:
    print("✓", m)
for m in erros:
    print("✗", m)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
