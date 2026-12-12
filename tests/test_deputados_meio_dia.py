#!/usr/bin/env python3
"""Deputados federais: coleta e conferência no meio do dia (09/12/2026, aprovado pelo dono; sem rede).

Às 00h37 a API da Câmara deixou de mandar as passagens aéreas em 7 de 12 noites. Confere:
  - a madrugada não coleta nem confere os deputados federais (COLETA_PULAR, CONFERENCIA_PULAR) e não registra a base
    (REGISTRO_PULAR): o estado da base no ICP continua o da coleta do meio do dia;
  - o workflow do meio do dia coleta só os deputados, confere na mesma execução (nome com "Atualizar dados": vale a
    trava de 2 h), registra só a base deputados (REGISTRO_SO) e grava com novas tentativas;
  - o Worker da Cloudflare dispara o workflow às 17h07 UTC (13h07 de Campo Grande).
"""
import json, os, sys, tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import registrar_execucao as rx  # noqa: E402
import validar_fontes as vf  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
wf = lambda n: yaml.safe_load(open(ROOT / ".github/workflows" / n, encoding="utf-8"))

# madrugada
a = wf("atualizar.yml")
passo = lambda job, txt: next((s for s in a["jobs"][job]["steps"] if txt in str(s.get("run"))), {})
check(passo("coletar_dados", "coletar_dados.py").get("env", {}).get("COLETA_PULAR") == "deputados-federais", "madrugada: não coleta os deputados federais")
check("deputados" in passo("commit_e_push", "validar_fontes.py").get("env", {}).get("CONFERENCIA_PULAR", "").split(","),
      "madrugada: não confere os deputados federais")
check(passo("commit_e_push", "registrar_execucao.py").get("env", {}).get("REGISTRO_PULAR") == "deputados", "madrugada: não registra a base deputados")
src = (ROOT / "scripts/coletar_dados.py").read_text(encoding="utf-8")
check('"deputados-federais" in _pular' in src and 'os.environ.get("COLETA_SO") == "deputados-federais"' in src,
      "coletor: COLETA_PULAR e COLETA_SO dos deputados federais")

# meio do dia
d = wf("deputados-federais.yml")
check("Atualizar dados" in d["name"], "nome com \"Atualizar dados\" (a conferência vale na trava de 2 h)")
check(d["concurrency"]["group"] == "coleta-diaria", "mesma fila da coleta da madrugada (nunca ao mesmo tempo)")
job = d["jobs"].get("coletar_deputados_federais") or {}
check("coletar_deputados_federais" in rx.JOB_BASES and rx.JOB_BASES["coletar_deputados_federais"] == ["deputados"], "registro: job → base deputados")
st = {s.get("name"): s for s in job.get("steps", [])}
col = next((s for s in st.values() if "coletar_dados.py" in str(s.get("run"))), {})
check(col.get("env", {}).get("COLETA_SO") == "deputados-federais", "meio do dia: coleta só os deputados federais")
conf = next((s for s in st.values() if "validar_fontes.py deputados" in str(s.get("run"))), {})
check(bool(conf) and "COLETA_INICIO" in conf["run"] and "deputados=" in conf.get("env", {}).get("CONFERENCIA_TETOS", ""),
      "meio do dia: confere os deputados na mesma execução, com o início da coleta e teto próprio")
reg = next((s for s in st.values() if "registrar_execucao.py" in str(s.get("run"))), {})
check(reg.get("env", {}).get("REGISTRO_SO") == "deputados", "meio do dia: registra só a base deputados")
inst = next((s for s in st.values() if "pip install" in str(s.get("run"))), {})
check(all(m in inst.get("run", "") for m in ("requests", "pyyaml")),
      "meio do dia: instala o pyyaml (sem ele a proteção da publicação bloqueou a 1ª coleta, 09/12/2026)")
grava = next((s for s in st.values() if "git push" in str(s.get("run"))), {})
check("for t in 1 2 3 4 5" in grava.get("run", "") and "--autostash" in grava.get("run", ""), "meio do dia: grava com novas tentativas")
check([c["cron"] for c in (d.get("on") or d[True])["schedule"]] == ["41 18 * * *"], "reserva do GitHub às 14h41 de Campo Grande")
os.environ.update({"GITHUB_RUN_ID": "1", "GITHUB_WORKFLOW": d["name"], "COLETA_INICIO": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()})
check(vf.janela_coleta()[0], "a conferência do meio do dia entra na janela da coleta")

# registro: madrugada mantém deputados da coleta do meio do dia; meio do dia só atualiza deputados
with tempfile.TemporaryDirectory() as tmp:
    rx.DADOS = Path(tmp)
    (rx.DADOS / "icp_execucoes.json").write_text(json.dumps({"runId": "100", "bases": {"deputados": "sem_avisos", "senadores": "com_avisos"}}))
    base = {"runId": "200", "inicio": "x", "fim": "y", "leitura": "ok", "jobs": {},
            "bases": {"deputados": "falha_execucao", "senadores": "sem_avisos", "prefeitura": "sem_avisos"}}
    rx.montar_registro = lambda repo, run: json.loads(json.dumps({**base, "runId": str(run)}))
    rx.registros_por_base = rx.arquivos_atualizados = rx.resultado_testes = lambda: None
    rx.J = lambda n: json.loads((rx.DADOS / n).read_text()) if (rx.DADOS / n).exists() else {}
    os.environ.update({"GITHUB_REPOSITORY": "x/y", "GITHUB_RUN_ID": "200", "REGISTRO_PULAR": "deputados"})
    os.environ.pop("REGISTRO_SO", None)
    sys.argv = ["registrar_execucao.py"]
    rx.main()
    atual = json.loads((rx.DADOS / "icp_execucoes.json").read_text())
    hist = [json.loads(l) for l in (rx.DADOS / "icp_execucoes_historico.jsonl").read_text().splitlines()]
    check(atual["bases"]["deputados"] == "sem_avisos" and atual["basesDeOutraExecucao"] == {"deputados": "100"},
          "madrugada: deputados fica com o estado da coleta do meio do dia (e diz de qual execução)")
    check("deputados" not in hist[-1]["bases"] and hist[-1]["bases"]["senadores"] == "sem_avisos", "madrugada: histórico sem a base deputados")
    os.environ.pop("REGISTRO_PULAR")
    os.environ.update({"GITHUB_RUN_ID": "300", "REGISTRO_SO": "deputados"})
    rx.main()
    atual = json.loads((rx.DADOS / "icp_execucoes.json").read_text())
    hist = [json.loads(l) for l in (rx.DADOS / "icp_execucoes_historico.jsonl").read_text().splitlines()]
    check(atual["runId"] == "200" and atual["bases"]["deputados"] == "falha_execucao" and atual["bases"]["prefeitura"] == "sem_avisos"
          and atual["basesDeOutraExecucao"]["deputados"] == "300", "meio do dia: só deputados muda no estado atual")
    check(hist[-1]["bases"] == {"deputados": "falha_execucao"} and hist[-1]["runId"] == "300", "meio do dia: linha do histórico só com deputados")

# 12/12/2026: o registro roda dentro do próprio job (ainda em andamento): vale o log local, não "falha_execucao";
# registros antigos feitos assim são relidos pela API depois que o job terminou (o histórico só recebe acréscimo)
import importlib  # noqa: E402
rx = importlib.reload(rx)
with tempfile.TemporaryDirectory() as tmp:
    rx.DADOS = Path(tmp)
    ts = "2026-12-12T17:08:00.0000000Z"
    log = "\n".join(f"{ts} {l}" for l in ["##[group]Run python3 scripts/coletar_dados.py", "Câmara dos Deputados: 8 deputados de MS",
                                            "  notas: 1.234 lidas", "✅ deputados federais gravados", "fim"])
    loc = Path(tmp) / "coleta.log"
    loc.write_text(log, encoding="utf-8")
    job = {"id": 1, "name": "coletar_deputados_federais", "status": "in_progress", "conclusion": None, "started_at": "2026-12-12T17:08:00Z",
           "steps": [{"name": "Coletar os deputados federais", "conclusion": "success"}]}

    def falso_get(url, *a, **k):
        if url.endswith("/logs"):
            return 200, log.encode(), None
        if "/runs/400/" in url:
            return 200, json.dumps({"total_count": 1, "jobs": [{**job, "status": "completed", "conclusion": "success",
                                                                 "completed_at": "2026-12-11T17:20:00Z"}]}).encode(), None
        return 200, json.dumps({"total_count": 1, "jobs": [job]}).encode(), None
    os.environ.update({"GITHUB_RUN_ID": "500", "REGISTRO_LOG_LOCAL": str(loc)})
    r = rx.montar_registro("x/y", "500", falso_get)
    check(r["bases"].get("deputados") in ("sem_avisos", "com_avisos") and r["leitura"] == "ok",
          f"registro com o job ainda rodando usa o log local (veio {r['bases'].get('deputados')}, leitura {r['leitura']})")
    job["steps"].append({"name": "Proteger a publicação", "conclusion": "failure"})
    r = rx.montar_registro("x/y", "500", falso_get)
    check(r["bases"].get("deputados") == "falha_execucao", "etapa que falhou antes do registro continua sendo falha")
    job["steps"].pop()
    (rx.DADOS / "icp_execucoes_historico.jsonl").write_text(json.dumps({"runId": "400", "inicio": "x", "fim": None, "leitura": "indisponivel",
                                                                         "bases": {"deputados": "falha_execucao"}, "coletaPropria": ["deputados"]}) + "\n")
    os.environ.pop("REGISTRO_LOG_LOCAL")
    rel = rx.reler_pendentes("x/y", "500", {"deputados"}, falso_get)
    check(len(rel) == 1 and rel[0]["runId"] == "400" and rel[0]["bases"]["deputados"] in ("sem_avisos", "com_avisos") and rel[0].get("relido"),
          f"registro antigo feito com o job rodando é relido pela API ({rel})")
    os.environ.pop("GITHUB_RUN_ID", None)

# Worker
js = (ROOT / "infra/cloudflare-worker/disparo-coleta.js").read_text(encoding="utf-8")
check('"7 17 * * *": { workflow: "deputados-federais.yml"' in js, "Worker: cron 7 17 * * * dispara deputados-federais.yml")

for m in oks:
    print("✓", m)
for m in erros:
    print("✗", m)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
