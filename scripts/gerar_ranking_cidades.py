#!/usr/bin/env python3
"""Cofre Aberto MS — Ranking entre cidades por critério separado (item 13 aprovado pelo dono em 13/12/2026).

Sem nota única somando tudo: cada ranking com universo, ano e "não verificado" visível
(cidade sem dado vai para o fim da lista, nunca zerada).
  Nível 1 (comparável, já coletado):
    - despesa da prefeitura por habitante: SICONFI 2025 (liquidada, Executivo com fundos)
      ÷ população estimada IBGE 2024 — 79 cidades;
    - despesa da câmara por habitante: SICONFI 2025 ÷ IBGE 2024 — 78 câmaras (sem CG,
      que tem bases próprias);
    - limites constitucionais da câmara 2025 (art. 29-A e 29-A §1º), 78 câmaras.
  Nível 2 (parcial, rotulado com o universo):
    - diárias por vereador em 2026 nas câmaras com portal coletado (27; Dourados sem
      dado separado = não verificado, não zero).
Não rankeia subsídio de vereador (64 de 78 não verificados) nem pago por habitante
pelo portal da prefeitura (só entidade principal, fundos fora — o recorte muda por cidade).
Ranking é sinal de atenção para olhar, não nota de qualidade da gestão.

Gera dados/ranking_cidades.json; a página é /ranking-das-cidades-ms/
(scripts/gerar_paginas_temas.py). Datas em America/Campo_Grande.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from datas_cg import hoje as _hoje_cg  # noqa: E402
import caminho_dinheiro as cd  # noqa: E402
from gerar_paginas_municipios import slug  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
HOJE = _hoje_cg()


def main():
    cb = (cd._jload(DADOS / "camada_basica.json").get("municipios") or {})
    pref_hab, cam_hab = [], []
    for r in cb.values():
        cidade, pop = r.get("cidade"), (r.get("populacao") or {}).get("estimativa2024")
        sic = ((r.get("siconfi") or {}).get("ano2025") or {})
        for lista, ente in ((pref_hab, "prefeitura"), (cam_hab, "camara")):
            if ente == "camara" and cd.sa(cidade) == "CAMPO GRANDE":
                continue
            total = (sic.get(ente) or {}).get("total")
            lista.append({"cidade": cidade, "slug": slug(cidade), "populacao": pop,
                          "despesa2025": round(total, 2) if total else None,
                          "porHabitante": round(total / pop, 2) if total and pop else None})
    for lista in (pref_hab, cam_hab):
        lista.sort(key=lambda x: (x["porHabitante"] is None, -(x["porHabitante"] or 0)))

    lim = cd._jload(DADOS / "camaras_limites.json")
    limites = []
    for v in (lim.get("camaras") or {}).values() if isinstance(lim.get("camaras"), dict) \
            else (lim.get("camaras") or []):
        a, a1 = v.get("art29A") or {}, v.get("art29A1") or {}
        limites.append({"cidade": v.get("cidade"), "slug": slug(v.get("cidade") or ""),
                        "populacao": (v.get("populacao") or {}).get("estimativa2024"),
                        "usoLimite29A": a.get("usoPercentual"), "resultado29A": a.get("resultado"),
                        "despesa": a.get("despesa"), "limite": a.get("limite"),
                        "usoFolhaRepasse": a1.get("usoPercentual"),
                        "resultadoFolha": a1.get("resultado")})
    limites.sort(key=lambda x: (x["usoLimite29A"] is None, -(x["usoLimite29A"] or 0)))

    diarias = []
    for p in sorted((DADOS / "camaras").glob("*.json")):
        d = cd._jload(p)
        ver = [v for v in (d.get("vereadores") or []) if not v.get("exVereador")]
        if not d.get("cidade"):
            continue
        if not ver:  # folha sem vereadores (ex.: Miranda, Dois Irmãos): rotulada não verificada, nunca fora
            diarias.append({"cidade": d["cidade"], "slug": p.stem, "vereadores": 0,
                            "totalDiarias": None, "porVereador": None,
                            "coletadoEm": (d.get("ultimaAtualizacao") or "")[:10] or None,
                            "motivoNaoVerificado": "não verificado: a folha coletada não traz os vereadores"})
            continue
        total = round(sum(v.get(f"totalDiarias{HOJE.year}") or 0 for v in ver), 2)
        sem_dado = not d.get("temDadosFinanceiros") or total == 0
        diarias.append({"cidade": d["cidade"], "slug": p.stem, "vereadores": len(ver),
                        "totalDiarias": None if sem_dado else total,
                        "porVereador": None if sem_dado else round(total / len(ver), 2),
                        "coletadoEm": (d.get("ultimaAtualizacao") or "")[:10] or None,
                        "motivoNaoVerificado": ("não verificado: o portal coletado não traz diárias "
                                                "separadas por vereador nesta coleta") if sem_dado else None})
    diarias.sort(key=lambda x: (x["porVereador"] is None, -(x["porVereador"] or 0)))

    saida = {"geradoEm": HOJE.isoformat(), "anoSiconfi": 2025, "anoPopulacao": 2024,
             "anoDiarias": HOJE.year,
             "nota": "Ranking por critério separado, sem nota única. Sinal de atenção para olhar, "
                     "não nota de qualidade da gestão. Cidade sem dado aparece como não verificado "
                     "no fim da lista, nunca zerada.",
             "prefeituraPorHabitante": pref_hab, "camaraPorHabitante": cam_hab,
             "limitesCamaras": limites, "diariasPorVereador": diarias,
             "naoRankeado": ["subsídio de vereador (64 de 78 câmaras não verificadas)",
                             "pago da prefeitura por habitante pelo portal (só entidade principal, fundos fora)"]}
    (DADOS / "ranking_cidades.json").write_text(
        json.dumps(saida, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ ranking_cidades.json — prefeitura/hab {len(pref_hab)} cidades "
          f"(1º {pref_hab[0]['cidade']} R$ {pref_hab[0]['porHabitante']:,.2f}), "
          f"câmara/hab {len(cam_hab)} (1º {cam_hab[0]['cidade']} R$ {cam_hab[0]['porHabitante']:,.2f}), "
          f"limites {len(limites)} câmaras, diárias/vereador {len(diarias)} câmaras "
          f"({sum(1 for x in diarias if x['porVereador'] is None)} não verificada(s))")


if __name__ == "__main__":
    main()
