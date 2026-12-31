#!/usr/bin/env python3
"""Requerimentos escritos dos vereadores de Campo Grande, 2025–2026 (fonte: Legis da Câmara Municipal de Campo Grande,
lido pelo navegador e entregue em CSV; coluna no ranking aprovada pelo dono em 31/12/2026).

Regras (dono, 31/12/2026): conta todos os números oficiais; coautoria conta para todos os signatários; requerimento
da Mesa Diretora não tem crédito individual; nº 35/2025 e 41/2025 (autoria divergente Legis × atas) não contam para
ninguém até resolver, com a divergência visível; "(X com assunto repetido)" = números a mais com o mesmo autor e o
mesmo assunto; quem só tem assunto genérico ("Requerimento") fica com os repetidos "não verificado"; situação (respondido ou não)
"não verificado" porque a página não informa. Requerimento mede volume, não qualidade.
Uso: python3 scripts/requerimentos_cg.py importar <arquivo.csv>   (grava dados/requerimentos_camara_cg.json)"""
import csv, json, re, sys, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ARQ = ROOT / "dados" / "requerimentos_camara_cg.json"
MESA = "Mesa Diretora"
DIVERGENTES = {"35/2025": "Legis: Luiza Ribeiro · atas: Jean Ferreira", "41/2025": "Legis: Jean Ferreira · atas: Luiza Ribeiro"}
NOMES_SITE = {"Dr. Lívio": "Dr. Livio"}
GENERICO_MIN = 16   # assunto com menos de 16 letras ("Requerimento", "Tapa buraco") não permite achar repetição
CPF = re.compile(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}")


def _norm(s):
    return re.sub(r"\W+", " ", unicodedata.normalize("NFKD", (s or "").lower()).encode("ascii", "ignore").decode()).strip()


def importar(csv_path):
    itens = []
    for r in csv.DictReader(open(csv_path, encoding="utf-8-sig")):
        autores = [NOMES_SITE.get(a.strip(), a.strip()) for a in (r.get("autor") or "").split(";") if a.strip()]
        assunto = CPF.sub("[omitido]", (r.get("assunto") or "").strip())
        itens.append({"numero": f"{int(r['numero'])}/{r['ano']}", "ano": int(r["ano"]), "autores": autores,
                      "data": (r.get("data") or "").strip(), "assunto": assunto, "situacao": "não verificado"})
    d = {"fonte": "Legis da Câmara Municipal de Campo Grande (requerimentos escritos), lido em 31/12/2026",
         "lidoEm": "2026-12-31", "itens": itens,
         "divergentes": DIVERGENTES,
         "regras": __doc__.split("\n\n")[1].strip()}
    ARQ.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def dados():
    return json.loads(ARQ.read_text(encoding="utf-8")) if ARQ.exists() else {"itens": []}


def contagem(d=None):
    """{vereador: {"total": n, "repetidos": k ou None (não verificado)}}, mais "_mesa" e "_divergentes"."""
    d = d or dados()
    tot, rep, gen = Counter(), Counter(), Counter()
    grupos = defaultdict(int)
    mesa = 0
    for x in d.get("itens", []):
        if x["numero"] in DIVERGENTES:
            continue
        aut = [a for a in x["autores"] if a != MESA]
        if not aut:
            mesa += 1
            continue
        a_norm = _norm(x["assunto"])
        for a in aut:
            tot[a] += 1
            if len(a_norm) < GENERICO_MIN:
                gen[a] += 1
            else:
                grupos[(a, a_norm)] += 1
    for (a, _s), n in grupos.items():
        rep[a] += n - 1
    # repetição "não verificado" só quando todos os assuntos do vereador são genéricos (caso Carlão, dono 31/12/2026);
    # assunto genérico isolado conta como não repetido
    out = {a: {"total": tot[a], "repetidos": (None if gen[a] == tot[a] else rep[a])} for a in tot}
    out["_mesa"] = mesa
    out["_divergentes"] = sorted(DIVERGENTES)
    return out


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "importar":
        d = importar(sys.argv[2])
        c = contagem(d)
        print(f"✅ {len(d['itens'])} requerimentos · Mesa {c['_mesa']} · divergentes fora: {', '.join(c['_divergentes'])}")


def nota_pagina(nome, esc=lambda t: t):
    """Notas na página do vereador (dono, 31/12/2026): divergência dos nº 35 e 41/2025 (Luiza Ribeiro e Jean Ferreira)
    e requerimentos da Mesa Diretora (Papy). Texto neutro; nunca escolhe um lado da divergência."""
    partes = []
    if nome in ("Luiza Ribeiro", "Jean Ferreira"):
        partes.append("<p><b>Divergência entre fontes:</b> os requerimentos nº 35/2025 e 41/2025 aparecem com autoria "
                      "trocada entre o Legis da Câmara (35/2025: Luiza Ribeiro; 41/2025: Jean Ferreira) e as atas das sessões "
                      "(35/2025: Jean Ferreira; 41/2025: Luiza Ribeiro). Até a Câmara esclarecer, os dois não contam para nenhum vereador.</p>")
    if nome.startswith("Papy"):
        partes.append("<p class='nota'>Os requerimentos da Mesa Diretora, que ele preside, não entram no total individual.</p>")
    return "".join(partes)
