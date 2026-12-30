#!/usr/bin/env python3
"""Data da coleta por base (correção geral dos estouros de tempo aprovada pelo dono em 27/12/2026, item b).

Roda no job commit_e_push, depois de baixar os artefatos "situacao-<job>" (uma linha por passo, gravada por
scripts/passo_fonte.py) e antes das páginas. Grava dados/coleta_por_base.json:

* para cada base (job|passo de config/coleta_bases.json): situação nesta coleta (ok, fonte lenta, falhou, interrompido,
  não concluído, não entregue, não programado, não rodou), data da última coleta ok e se a página deve mostrar o aviso
  "os dados de <base> são de DD/MM/AAAA";
* para cada job: resultado e se a reserva deve refazê-lo (item c).

Uma base que não foi atualizada hoje mantém o dado anterior (passo_fonte desfaz a gravação) e a data anterior — as páginas
nunca misturam base nova e base antiga sem aviso. Sem dado pessoal: só nomes de passo, situação e datas.

  NEEDS_JSON='${{ toJSON(needs) }}' python3 scripts/coleta_por_base.py --situacao DIR [--saida dados/coleta_por_base.json]
"""
import argparse, datetime as dt, json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quedas_operacao  # noqa: E402

QUEDAS = quedas_operacao.passos_em_queda()

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config" / "coleta_bases.json"
SAIDA = RAIZ / "dados" / "coleta_por_base.json"
CG = dt.timezone(dt.timedelta(hours=-4))  # Campo Grande, sem horário de verão

COM_AVISO = {"fonte lenta", "falhou", "interrompido", "não concluído", "não entregue", "sem registro"}
MOTIVO = {
    "fonte lenta": "a fonte não respondeu a tempo",
    "falhou": "a fonte respondeu com erro",
    "interrompido": "a coleta não terminou",
    "não concluído": "a coleta não terminou",
    "não entregue": "a conferência de segurança da coleta não passou",
    "sem registro": "o passo da coleta não chegou a rodar",
}


def ler_situacao(pasta):
    """{job: {passo: linha}} e {job: situação da entrega} a partir dos .jsonl de cada job."""
    passos, entrega = {}, {}
    p = Path(pasta) if pasta else None
    if not p or not p.exists():
        return passos, entrega
    for arq in sorted(p.rglob("*.jsonl")):
        for ln in arq.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            job, passo = d.get("job") or arq.stem, d.get("passo")
            if not passo:
                continue
            if passo == "__entrega__":
                entrega[job] = d.get("situacao") or ""
            else:
                passos.setdefault(job, {})[passo] = d  # a última linha do passo vale
    return passos, entrega


def montar(config, needs, passos, entrega, anterior, agora, execucao=""):
    hoje = agora.astimezone(CG).date().isoformat()
    ant_bases = (anterior or {}).get("bases") or {}
    ant_jobs = (anterior or {}).get("jobs") or {}
    bases, jobs = {}, {}
    for chave, info in config.items():
        job, passo = chave.split("|", 1)
        ant = ant_bases.get(chave) or {}
        res = (needs.get(job) or {}).get("result")
        reg = dict(ant)
        reg.update({"job": job, "passo": passo, "base": info.get("base", passo), "paginas": info.get("paginas", []),
                    "ultima_ok": ant.get("ultima_ok"), "situacao": ant.get("situacao"), "coleta": ant.get("coleta"),
                    "aviso": bool(ant.get("aviso"))})
        if res in (None, "skipped"):
            bases[chave] = reg  # o job não rodou nesta execução: fica tudo como estava (data e aviso anteriores)
            continue
        linha = (passos.get(job) or {}).get(passo)
        if entrega.get(job, "success") != "success":
            sit = "não entregue"
        elif linha:
            sit = linha.get("situacao") or "falhou"
        elif res == "success" and info.get("agenda"):
            sit = "não programado"  # passo com agenda própria (config "agenda": semanal/mensal) que não rodou hoje
        elif res == "success":
            # 30/12/2026: passo diário sem linha com o job verde = o passo nem rodou (ex.: erro de sintaxe no bash da
            # Presidência, 27–30/12/2026). Antes contava como "não programado" e a reserva não o refazia.
            sit = "sem registro"
        else:
            sit = "não concluído"
        reg["coleta"] = hoje
        reg["situacao"] = sit
        if sit == "ok":
            reg["ultima_ok"] = hoje
            reg["aviso"] = False
        elif sit == "não programado":
            pass  # nada mudou nesta base: mantém data e aviso anteriores
        else:
            reg["aviso"] = sit in COM_AVISO and reg.get("ultima_ok") != hoje
        if reg["aviso"]:
            reg["motivo"] = MOTIVO.get(reg["situacao"], "a coleta não terminou")
        else:
            reg.pop("motivo", None)
        if linha and linha.get("minutos") is not None:
            reg["minutos"], reg["limite"] = linha.get("minutos"), linha.get("limite")
        bases[chave] = reg
    for job in sorted({c.split("|", 1)[0] for c in config}):
        res = (needs.get(job) or {}).get("result")
        if res in (None, "skipped"):
            if job in ant_jobs:
                jobs[job] = ant_jobs[job]
            continue
        pend = [b["passo"] for b in bases.values() if b["job"] == job and b["coleta"] == hoje and b["aviso"]]
        # 28/12/2026 (dono): passo com queda de fonte registrada em docs/OPERACAO.md não faz a reserva refazer o job;
        # fica só a tentativa diária (a página continua mostrando a data do dado)
        em_queda = [p_ for p_ in pend if p_ in QUEDAS]
        resto = [p_ for p_ in pend if p_ not in QUEDAS]
        jobs[job] = {"resultado": res, "dia": hoje, "refazer": res != "success" or bool(resto), "pendentes": resto}
        if em_queda:
            jobs[job]["pendentesComQuedaRegistrada"] = em_queda
    return {"_sobre": "Data da coleta por base (item b da correção de 27/12/2026). Gerado por scripts/coleta_por_base.py; "
                      "aviso=true: a página mostra que os dados dessa base são da data em ultima_ok.",
            "gerado": agora.astimezone(CG).isoformat(timespec="seconds"), "dia_cg": hoje, "execucao": execucao,
            "jobs": jobs, "bases": bases}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--situacao", default="")
    ap.add_argument("--saida", default=str(SAIDA))
    a = ap.parse_args(argv)
    config = json.loads(CONFIG.read_text(encoding="utf-8"))["bases"]
    try:
        needs = json.loads(os.environ.get("NEEDS_JSON") or "{}")
    except ValueError:
        needs = {}
    saida = Path(a.saida)
    try:
        anterior = json.loads(saida.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        anterior = {}
    passos, entrega = ler_situacao(a.situacao)
    novo = montar(config, needs, passos, entrega, anterior, dt.datetime.now(dt.timezone.utc), os.environ.get("GITHUB_RUN_ID", ""))
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(json.dumps(novo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    atras = [b for b in novo["bases"].values() if b["aviso"]]
    print(f"📅 coleta por base: {len(novo['bases'])} bases; {len(atras)} com dado de coleta anterior"
          + "".join(f"\n   · {b['base']}: dados de {b.get('ultima_ok') or 'coleta anterior'} ({b['situacao']})" for b in atras))
    return 0


if __name__ == "__main__":
    sys.exit(main())
