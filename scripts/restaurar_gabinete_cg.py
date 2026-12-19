#!/usr/bin/env python3
"""Restaura nomes da equipe dos gabinetes da Câmara CG da folha oficial de 11/2026.

A folha republicada não informa o gabinete. Por isso só entra nome quando o
casamento é único: mesmo cargo e bruto na folha inteira, quantidade de
candidatos igual à quantidade na composição publicada e todos os itens do
grupo no mesmo gabinete. O restante fica sem nome ("não verificado" na
página), nunca com gabinete inventado. Sem CPF nem matrícula.
"""
import json
from collections import defaultdict
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
ARQUIVO = ROOT / "dados" / "camara_municipal.json"
URL = ("http://45.225.6.93:8079/transparencia/VersaoJson/Pessoal/"
       "?Listagem=Servidores&Empresa=1&Ano=2026&ConectarExercicio=2026&MesFinalPeriodo=11")


def valor(v):
    if isinstance(v, str) and "," in v:
        v = v.replace(".", "").replace(",", ".")
    return round(float(v or 0), 2)


def main():
    registros = requests.get(URL, timeout=120, headers={"User-Agent": "Mozilla/5.0 (CofreAbertoMS/1.0)"}).json()
    if not isinstance(registros, list) or len(registros) < 100:
        raise SystemExit("folha de 11/2026 indisponível ou parcial; nada restaurado")
    candidatos = defaultdict(list)
    for r in registros:
        nome = str(r.get("NOME") or "").strip().title()
        cargo = str(r.get("CARGO") or "").strip().capitalize()
        if nome and cargo:
            candidatos[(cargo, valor(r.get("PROVENTOS")))].append(nome)

    dados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    grupos = defaultdict(list)
    for v in dados.get("vereadores") or []:
        for p in (v.get("gabinete") or {}).get("equipe") or []:
            p.pop("nome", None)
            grupos[(p.get("cargo"), round(float(p.get("bruto") or 0), 2))].append((v.get("nome"), p))

    restaurados = 0
    for chave, itens in grupos.items():
        nomes = sorted(candidatos.get(chave) or [])
        if len(nomes) == len(itens) and len({v for v, _ in itens}) == 1:
            for nome, (_, p) in zip(nomes, itens):
                p["nome"] = nome
                restaurados += 1
    total = sum(len(x) for x in grupos.values())
    ARQUIVO.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"equipe do gabinete: {restaurados}/{total} nomes restaurados por casamento único; "
          f"{total - restaurados} não verificados")
    return 0 if restaurados else 1


if __name__ == "__main__":
    raise SystemExit(main())
