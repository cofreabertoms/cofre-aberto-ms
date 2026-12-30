#!/usr/bin/env python3
"""Coleta resiliente (correção geral dos estouros de tempo aprovada pelo dono em 27/12/2026).
(a) todo passo de fonte externa dos jobs de coleta tem limite próprio (config/orcamento_passos.json) e, ao estourar, desfaz o
    que gravou, marca "fonte lenta" e o job segue; o limite do job é só rede de segurança (≥ soma dos passos).
(b) o que cada job coletou bem entra no main mesmo que um passo vizinho tenha estourado; passo interrompido pelo limite do
    job é desfeito; dados/coleta_por_base.json guarda a data da coleta por base e as páginas mostram o aviso
    "os dados de <base> são de DD/MM/AAAA" (coleta-aviso.js, carregado pelo apoie-config.js em todas as páginas).
(c) a reserva confere o que já gravou hoje e refaz só os jobs que falharam (scripts/reserva_so.py); numa reserva "só",
    conferência e registro do ICP só das bases coletadas inteiras nesta execução; jobs próprios de conferência só na
    coleta inteira."""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import passo_fonte as pf  # noqa: E402
import coleta_por_base as cpb  # noqa: E402
import reserva_so as rs  # noqa: E402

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
    # 5) job interrompido no meio de um passo (limite do job): a marca fica e --desfazer-interrompido desfaz a metade
    antes = pf.status(t)
    t0 = __import__("time").time() - 1
    pf._marca().write_text(json.dumps({"passo": "metade", "limite": 5, "t0": t0, "antes": antes}), encoding="utf-8")
    (t / "dados/a.json").write_text('{"v": "pela metade"')
    (t / "dados/meio.json").write_text("x")
    ok(pf.desfazer_interrompido(t) == "metade", "desfazer-interrompido não achou a marca")
    ok((t / "dados/a.json").read_text().strip() == '{"v": 1}' and not (t / "dados/meio.json").exists(),
       "passo interrompido não foi desfeito (JSON pela metade deveria voltar ao do checkout)")
    ok(not pf._marca().exists() and pf.desfazer_interrompido(t) is None, "marca do passo interrompido não foi apagada")
    lin = [json.loads(x) for x in open(Path(tmp) / "situacao_passos.jsonl", encoding="utf-8")]
    ok(lin[-1]["situacao"] == "interrompido", "passo interrompido não foi registrado")
    rc = pf.rodar("limpo", 1, "true", raiz=t)
    ok(rc == 0 and not pf._marca().exists(), "passo terminado deixou a marca de interrompido")
# ---------------------------------------------------------------- (b) o que cada job coletou bem entra no main
CFG = json.loads((ROOT / "config/coleta_bases.json").read_text(encoding="utf-8"))["bases"]
ok(set(CFG) == set(ORC["limites"]), "config/coleta_bases.json e config/orcamento_passos.json com passos diferentes")
for nome, job in WF["jobs"].items():
    if not nome.startswith("coletar_"):
        continue
    passos = job["steps"]
    ids = {s.get("id"): i for i, s in enumerate(passos)}
    ok("lgpd" in ids, f"{nome}: passo de máscara sem id lgpd")
    if "lgpd" not in ids:
        continue
    m = passos[ids["lgpd"]]
    ok(m.get("if") == "always()", f"{nome}: máscara não roda depois de passo vizinho com falha (if: always())")
    ok("passo_fonte.py --desfazer-interrompido" in m.get("run", "") and m["run"].index("desfazer") < m["run"].index("mascarar_cpf"),
       f"{nome}: máscara não desfaz antes o passo interrompido")
    for s in passos[ids["lgpd"] + 1:]:
        n = s.get("name", "")
        if re.search(r"(?i)cifrar|upload artifact|guardar", n):
            ok("always()" in (s.get("if") or "") and "steps.lgpd.outcome == 'success'" in (s.get("if") or ""),
               f"{nome}: '{n[:50]}' precisa de always() && steps.lgpd.outcome == 'success'")
    sit = [s for s in passos if s.get("name", "").startswith("Situação dos passos")]
    up = [s for s in passos if s.get("name", "") == "Upload — situação dos passos"]
    ok(len(sit) == 1 and sit[0].get("if") == "always()" and "__entrega__" in sit[0]["run"] and "steps.lgpd.outcome" in sit[0]["run"],
       f"{nome}: falta o passo de situação com a entrega")
    ok(len(up) == 1 and up[0].get("if") == "always()" and up[0]["with"]["name"] == "situacao-${{ github.job }}" and passos[-1] is up[0],
       f"{nome}: upload da situação ausente ou fora do fim")
cp = WF["jobs"]["commit_e_push"]
ok("!cancelled()" in cp.get("if", ""), "commit_e_push não roda quando um job de coleta falha")
for s in cp["steps"]:
    cond = s.get("if") or ""
    if re.search(r"needs\.coletar_\w+\.result", cond):
        ok("== 'success'" not in cond, f"commit_e_push: '{s.get('name','')[:50]}' ainda exige o job inteiro com sucesso")
    if (s.get("uses") or "").startswith("actions/download-artifact") and "coletar_" in cond:
        ok(s.get("continue-on-error") is True, f"commit_e_push: download sem continue-on-error: {s.get('name','')[:50]}")
nomes = [s.get("name", "") for s in cp["steps"]]
i_sit = next((i for i, n in enumerate(nomes) if n.startswith("Baixar a situação dos passos")), -1)
i_cpb = next((i for i, n in enumerate(nomes) if n.startswith("Data da coleta por base")), -1)
i_pag = next((i for i, n in enumerate(nomes) if n.startswith("Gerar uma página por parlamentar")), 10**6)
ok(0 <= i_sit < i_cpb < i_pag, "commit_e_push: data da coleta por base fora de ordem (baixar situação → gravar → páginas)")
if i_cpb >= 0:
    ok("toJSON(needs)" in cp["steps"][i_cpb].get("env", {}).get("NEEDS_JSON", ""), "coleta_por_base sem NEEDS_JSON")
# lógica de coleta_por_base
import datetime as _dt
cfg = {"jx|A": {"base": "base A", "paginas": ["/a/"]}, "jx|B": {"base": "base B", "paginas": ["/b/"]},
       "jx|S": {"base": "semanal", "paginas": [], "agenda": "semanal"}, "jx|P": {"base": "diária sem linha", "paginas": []}, "jy|C": {"base": "base C", "paginas": ["/c/"]},
       "jz|D": {"base": "base D", "paginas": ["/d/"]}}
ant = {"bases": {"jx|B": {"ultima_ok": "2026-12-26", "situacao": "ok", "coleta": "2026-12-26", "aviso": False},
                 "jy|C": {"ultima_ok": "2026-12-26", "situacao": "ok", "coleta": "2026-12-26", "aviso": False},
                 "jx|S": {"ultima_ok": "2026-12-21", "situacao": "ok", "coleta": "2026-12-21", "aviso": False}}, "jobs": {}}
agora = _dt.datetime(2026, 12, 28, 6, 0, tzinfo=_dt.timezone.utc)  # 28/12 02h00 em Campo Grande
r = cpb.montar(cfg, {"jx": {"result": "success"}, "jy": {"result": "failure"}, "jz": {"result": "skipped"}},
               {"jx": {"A": {"situacao": "ok"}, "B": {"situacao": "fonte lenta", "minutos": 26, "limite": 26}}}, {"jx": "success", "jy": "success"},
               ant, agora)
b = r["bases"]
ok(r["dia_cg"] == "2026-12-28", "dia de Campo Grande errado")
ok(b["jx|A"]["ultima_ok"] == "2026-12-28" and not b["jx|A"]["aviso"], "base ok sem a data de hoje")
ok(b["jx|B"]["ultima_ok"] == "2026-12-26" and b["jx|B"]["aviso"] and b["jx|B"]["motivo"] == "a fonte não respondeu a tempo",
   "base com fonte lenta não manteve a data anterior com aviso")
ok(b["jx|S"]["situacao"] == "não programado" and not b["jx|S"]["aviso"] and b["jx|S"]["ultima_ok"] == "2026-12-21", "passo semanal virou aviso")
ok(b["jy|C"]["situacao"] == "não concluído" and b["jy|C"]["aviso"], "job que falhou antes do passo não marcou aviso")
# 30/12/2026: passo diário que não deixou linha com o job verde (Presidência, 27–30/12) não é "não programado"
ok(b["jx|P"]["situacao"] == "sem registro" and b["jx|P"]["aviso"] and b["jx|P"]["motivo"] == "o passo da coleta não chegou a rodar",
   "passo diário sem registro ficou escondido como não programado")
ok(b["jz|D"]["situacao"] is None and not b["jz|D"]["aviso"], "job que não rodou mudou a base")
ok(r["jobs"]["jx"]["refazer"] and r["jobs"]["jx"]["pendentes"] == ["B", "P"] and r["jobs"]["jy"]["refazer"] and "jz" not in r["jobs"],
   f"jobs a refazer errados: {r['jobs']}")
r2 = cpb.montar(cfg, {"jx": {"result": "success"}}, {"jx": {"A": {"situacao": "ok"}}}, {"jx": "failure"}, ant, agora)
ok(r2["bases"]["jx|A"]["situacao"] == "não entregue" and r2["bases"]["jx|A"]["ultima_ok"] is None and r2["bases"]["jx|A"]["aviso"] is True,
   "dado não entregue (máscara falhou) contou como coletado")
ok(r2["bases"]["jx|B"]["aviso"] and r2["bases"]["jx|B"]["ultima_ok"] == "2026-12-26", "não entregue sem aviso")
# segunda execução do mesmo dia só com o job que falhou (item c): o resto fica como estava
r3 = cpb.montar(cfg, {"jx": {"result": "skipped"}, "jy": {"result": "success"}}, {"jy": {"C": {"situacao": "ok"}}}, {"jy": "success"}, r, agora)
ok(r3["bases"]["jx|B"] == r["bases"]["jx|B"] and r3["bases"]["jy|C"]["ultima_ok"] == "2026-12-28" and not r3["bases"]["jy|C"]["aviso"],
   "refazer só o job que falhou mudou as outras bases ou não limpou o aviso")
ok(r3["jobs"]["jx"] == r["jobs"]["jx"] and r3["jobs"]["jy"]["refazer"] is False, "jobs da reserva errados")
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp) / "sit"; d.mkdir()
    (d / "jx.jsonl").write_text('{"job":"jx","passo":"A","situacao":"falhou"}\n{"job":"jx","passo":"A","situacao":"ok"}\nlixo\n'
                                '{"job": "jx", "passo": "__entrega__", "situacao": "success"}\n', encoding="utf-8")
    pas, ent = cpb.ler_situacao(d)
    ok(pas["jx"]["A"]["situacao"] == "ok" and ent == {"jx": "success"}, "leitura da situação dos passos errada")
    ok(cpb.ler_situacao(Path(tmp) / "nada") == ({}, {}), "situação ausente quebrou")
# toda fonte do registro tem a sua chamada ao passo_fonte.py (sem ela, a fonte não deixa linha e a reserva não a vê)
import re as _re
_chamadas = set()
for _wf in ("atualizar.yml", "deputados-federais.yml"):
    _t = (ROOT / ".github" / "workflows" / _wf).read_text(encoding="utf-8")
    _chamadas |= {a or b_ for a, b_ in _re.findall(r'passo_fonte\.py\s+"([^"]+)"|passo_fonte\.py\s+\'([^\']+)\'', _t)}
_reg = json.loads((ROOT / "config" / "coleta_bases.json").read_text(encoding="utf-8"))["bases"]
_sem = [k for k in _reg if k.split("|", 1)[1] not in _chamadas]
ok(not _sem, f"fonte do registro sem chamada ao passo_fonte.py: {_sem}")
# disparo manual de só alguns jobs (30/12/2026): entrada "so" validada contra os jobs do registro
_at = (ROOT / ".github" / "workflows" / "atualizar.yml").read_text(encoding="utf-8")
ok("so:" in _at.split("jobs:")[0] and "steps.manual.outputs.so" in _at and "job desconhecido em so" in _at, "disparo manual sem a entrada so")
ok('inputs[so]=$SO' in (ROOT / "scripts" / "push_seguro.sh").read_text(encoding="utf-8"), "push_seguro sem --so")
# aviso no site
js = (ROOT / "coleta-aviso.js").read_text(encoding="utf-8")
ok("/dados/coleta_por_base.json" in js and "ultima_ok" in js and "textContent" in js, "coleta-aviso.js não lê a data por base")
ok(not re.search(r"#(b91c1c|dc2626|ef4444|16a34a|22c55e|15803d)", js, re.I), "aviso de coleta usa cor reservada (vermelho/verde)")
ok("/coleta-aviso.js" in (ROOT / "apoie-config.js").read_text(encoding="utf-8"), "apoie-config.js não carrega o aviso de coleta")
# 30/12/2026 (dono): capa sem aviso; painel só com ícone na aba afetada; página da base com 1 linha neutra no topo
ok('if (cam === "/") return;' in js, "a capa voltou a mostrar o aviso de data da coleta")
ok("coleta-icone" in js and "data-tab" in js and ".title = t" in js.replace("ic.title", ".title"), "painel sem o ícone discreto na aba da base")
ok("Data da coleta:</strong>" not in js and "geral ?" not in js, "aviso grande (lista de todas as bases) ainda existe")
ok("coleta-aviso.js" in (ROOT / ".github/site.txt").read_text(encoding="utf-8").split(), "coleta-aviso.js fora da lista do site")
ok("dados/" in (ROOT / ".github/publicar.txt").read_text(encoding="utf-8").split(), "dados/coleta_por_base.json não vai para o main")
for chave, info in CFG.items():
    ok(info.get("base") and all(p.startswith("/") for p in info.get("paginas", [])), f"coleta_bases: {chave} sem base ou página inválida")
# ---------------------------------------------------------------- (c) reserva refaz só o que falhou
JOBS = rs.jobs_de_coleta()
ok(len(JOBS) == 12 and set(JOBS) == {n for n in WF["jobs"] if n.startswith("coletar_")}, f"jobs de coleta da reserva: {JOBS}")
H = "2026-12-28"
todos_ok = {"dia_cg": H, "jobs": {j: {"dia": H, "refazer": False} for j in JOBS}}
ok(rs.decidir(todos_ok, True, H)[0] == "cancelar", "reserva não encerrou com tudo gravado hoje")
um = json.loads(json.dumps(todos_ok)); um["jobs"]["coletar_verba_camara"]["refazer"] = True
ok(rs.decidir(um, True, H)[:2] == ("so", ["coletar_verba_camara"]), "reserva não refez só o job com pendência")
falta = json.loads(json.dumps(todos_ok)); del falta["jobs"]["coletar_tjms"]; falta["jobs"]["coletar_trt24"]["dia"] = "2026-12-27"
ok(rs.decidir(falta, True, H)[:2] == ("so", ["coletar_tjms", "coletar_trt24"]), "reserva não refez os jobs que não rodaram hoje")
nenhum = {"dia_cg": H, "jobs": {j: {"dia": H, "refazer": True} for j in JOBS}}
ok(rs.decidir(nenhum, False, H)[:2] == ("tudo", []), "com todos os jobs pendentes a reserva deveria coletar tudo")
ok(rs.decidir({"dia_cg": "2026-12-27", "jobs": {}}, False, H)[0] == "tudo", "sem registro de hoje e sem sucesso: coleta inteira")
ok(rs.decidir({}, True, H)[0] == "cancelar", "sem registro de hoje e com sucesso hoje: a reserva deveria encerrar como antes")
ok(rs.bases_inteiras(["coletar_verba_camara"]) == ["camara"], "base da Câmara CG não entrou na reserva só")
ok("judiciario" not in rs.bases_inteiras(["coletar_tjms"]) and "supersalarios" not in rs.bases_inteiras(["coletar_tjms"]),
   "base alimentada por job que não rodou entrou na conferência da reserva só")
ok("judiciario" in rs.bases_inteiras(["coletar_tjms", "coletar_trt24", "coletar_tre_ms"]), "judiciário inteiro não entrou")
ok(rs.bases_inteiras([]) == [], "reserva só sem jobs conferiria tudo")
dec = WF["jobs"]["decidir"]
ok("so" in dec.get("outputs", {}) and "steps.reserva.outputs.so" in dec["outputs"]["so"], "decidir sem a saída so")
rsv = [x for x in dec["steps"] if x.get("id") == "reserva"]
ok(rsv and "reserva_so.py decidir" in rsv[0]["run"] and "gh run cancel" in rsv[0]["run"], "decidir não usa reserva_so.py")
for nome in JOBS:
    cond = WF["jobs"][nome].get("if", "")
    ok(f"contains(needs.decidir.outputs.so, ',{nome},')" in cond and "needs.decidir.outputs.so == ''" in cond,
       f"{nome}: não obedece à reserva só")
for nome in ("conferir_emendas", "conferir_alems", "conferir_pncp", "conferir_supersalarios"):
    j = WF["jobs"][nome]
    ok("decidir" in j["needs"] and "needs.decidir.outputs.so == ''" in j.get("if", ""), f"{nome}: rodaria na reserva só")
conf = next(x for x in cp["steps"] if x.get("name", "").startswith("Conferir os dados direto nas fontes oficiais"))
ok("reserva_so.py conferir" in conf["run"] and "validar_fontes.py $BASES" in conf["run"] and 'exit 0' in conf["run"]
   and "needs.decidir.outputs.so" in conf["env"].get("SO", ""), "conferência da reserva só sem o filtro de bases")
reg_ = next(x for x in cp["steps"] if x.get("name", "").startswith("ICP — registro da execução"))
ok("reserva_so.py registro" in reg_["run"] and "REGISTRO_SO" in reg_["run"], "registro do ICP da reserva só sem o filtro de bases")
if erros:
    print("\n".join("❌ " + e for e in erros)); print(f"❌ coleta resiliente: {oks} OK · {len(erros)} erro(s)"); sys.exit(1)
print(f"✅ coleta resiliente: {oks} checagens OK")
