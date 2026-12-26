#!/usr/bin/env python3
"""Câmara CG — nomes da equipe dos 29 gabinetes pela folha de 11/2026 com "local de trabalho" (uso único, 26/12/2026).

Decisão do dono de 25/12/2026 (prévia aprovada em 26/12/2026): nome, cargo, gabinete e salário bruto vêm da folha de
11/2026 com o campo "local de trabalho", como a Câmara publicava até 15/12/2026 (dados/camara_municipal.json do commit
f229b9ddd1, campo vereadores[].gabinete.equipe, 690 servidores). Custo e ranking continuam pela folha paga; a equipe
ativa desconta os desligados no mês. Os 2 servidores que o dono tirou do gabinete de Maicon Nogueira em 23/12/2026
ficam em "Câmara — lotação a confirmar" (688 nos gabinetes + 2 = 690).

Desligados: a folha 11/2026 republicada traz a data de desligamento; o diagnóstico do Actions (execução 51977277320,
scripts/diagnostico_inventario_portal_cg.py, etapa "desligados") deu só a POSIÇÃO de cada um na lista pública
servidoresNomes de 15/12 e a data — nenhum nome no log. As posições ficam abaixo.

Roda localmente (precisa do histórico do Git para ler o commit f229b9ddd1). Sem CPF nem matrícula.
Uso: python3 scripts/preencher_gabinetes_cg_112026.py
"""
import collections, json, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAPSHOT = "f229b9ddd1"
DESLIGADOS = {49: "01/11/2026", 185: "01/11/2026", 275: "01/11/2026", 649: "01/11/2026", 652: "03/11/2026",
              729: "01/11/2026", 790: "01/11/2026", 850: "01/11/2026"}  # posição em servidoresNomes.lista de 15/12 → data


def main():
    snap = json.loads(subprocess.run(["git", "-C", str(ROOT), "show", f"{SNAPSHOT}:dados/camara_municipal.json"],
                                     capture_output=True, text=True, check=True).stdout)
    lista = snap["servidoresNomes"]["lista"]
    desl = {lista[i][0]: d for i, d in DESLIGADOS.items()}
    arq = ROOT / "dados" / "camara_municipal.json"
    cur = json.loads(arq.read_text(encoding="utf-8"))
    sv = {v["nome"]: v for v in snap["vereadores"]}
    tot = n_desl = 0
    for v in cur["vereadores"]:
        antes = v["gabinete"]["equipe"]
        extra = {x["nome"]: x for x in antes if x.get("nome")}
        sobra = collections.Counter((x["cargo"], round(x["bruto"], 2)) for x in antes)
        nova = []
        for x in sorted(sv[v["nome"]]["gabinete"]["equipe"], key=lambda y: -y["bruto"]):
            k = (x["cargo"], round(x["bruto"], 2))
            if sobra[k] <= 0:   # Maicon Nogueira: os 2 de "lotação a confirmar" (decisão do dono de 23/12/2026)
                continue
            sobra[k] -= 1
            y = dict(extra.get(x["nome"], {}))
            y.update({"nome": x["nome"], "cargo": x["cargo"], "bruto": x["bruto"]})
            y.pop("desligadoEm", None)
            if x["nome"] in desl:
                y["desligadoEm"] = desl[x["nome"]]
                n_desl += 1
            nova.append(y)
        if len(nova) != len(antes) or sum(sobra.values()):
            raise SystemExit(f"{v['nome']}: a composição publicada não bate com a folha de 15/12 — nada gravado")
        v["gabinete"]["equipe"] = nova
        v["gabinete"]["ativosNaFolha"] = sum(1 for y in nova if not y.get("desligadoEm"))
        tot += len(nova)
    cur.setdefault("gabinetesFonte", {})["composicao"] = (
        "nome, cargo, gabinete e salário bruto da folha de 11/2026 com o campo \"local de trabalho\", como a Câmara publicava até "
        "15/12/2026 (decisão do dono de 25/12/2026); desligados conforme a data de desligamento da folha republicada")
    arq.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ gabinetes: {tot} servidores com nome · {n_desl} desligados marcados")


if __name__ == "__main__":
    main()
