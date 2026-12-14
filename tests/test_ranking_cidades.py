"""Ranking entre cidades (13/12/2026, item 13 aprovado pelo dono): critério separado,
níveis 1–2, não verificado no fim, sem subsídio nem pago/habitante do portal."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


d = json.load(open(ROOT / "dados" / "ranking_cidades.json", encoding="utf-8"))
check(len(d["prefeituraPorHabitante"]) == 79, "prefeitura/habitante: 79 cidades (SICONFI 2025)")
check(len(d["camaraPorHabitante"]) == 78, "câmara/habitante: 78 câmaras (sem Campo Grande)")
check(all(x["cidade"] != "Campo Grande" for x in d["camaraPorHabitante"]), "CG fora da câmara/hab")
check(len(d["limitesCamaras"]) == 78, "limites art. 29-A: 78 câmaras")
for chave, campo in (("prefeituraPorHabitante", "porHabitante"), ("camaraPorHabitante", "porHabitante"),
                     ("limitesCamaras", "usoLimite29A"), ("diariasPorVereador", "porVereador")):
    vals = [x[campo] for x in d[chave]]
    ordenado = vals == sorted(vals, key=lambda v: (v is None, -(v or 0)))
    check(ordenado, f"{chave} ordenado, não verificado no fim")
check(d["prefeituraPorHabitante"][0]["cidade"] == "Figueirão", "Figueirão lidera prefeitura/hab")
dia = d["diariasPorVereador"]
n_camaras = len(list((ROOT / "dados" / "camaras").glob("*.json")))
check(len(dia) == n_camaras,
      f"diárias/vereador: {n_camaras} câmaras coletadas rotuladas (expansão do interior)")
check(any("subsídio" in x for x in d["naoRankeado"]), "subsídio fora do ranking, declarado")
html = (ROOT / "ranking-das-cidades-ms" / "index.html").read_text(encoding="utf-8")
check("sem nota única" in html and "O que não entra no ranking" in html,
      "critério separado e exclusões escritos na página")

if erros:
    print(f"\n❌ {len(erros)} falha(s)")
    sys.exit(1)
print("\n✅ ranking das cidades ok")
