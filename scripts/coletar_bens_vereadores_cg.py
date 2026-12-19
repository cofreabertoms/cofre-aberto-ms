#!/usr/bin/env python3
"""Bens itemizados (tipo + valor) dos vereadores de CG no TSE, por candidatura.
Descrição livre do bem NÃO é publicada (pode trazer endereço/placa); só tipo e valor.
Grava em dados/eleicoes.json -> atuais[].patrimonio[].bens, casando pelo SQ_CANDIDATO
de 2024 (camara_municipal.json) e pelo nome civil completo nos demais anos."""
import csv, io, json, re, unicodedata, zipfile
from pathlib import Path
import requests
from coletar_tse import ArquivoRemoto, BASE, UA, num

ROOT = Path(__file__).parent.parent
DADOS = ROOT / "dados"

def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "").upper())
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()

def ler_csv(url, nome):
    with zipfile.ZipFile(ArquivoRemoto(url)) as z:
        with z.open(nome) as f:
            yield from csv.DictReader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";")

def main():
    cam = json.loads((DADOS / "camara_municipal.json").read_text(encoding="utf-8"))
    ele = json.loads((DADOS / "eleicoes.json").read_text(encoding="utf-8"))
    por_sq = {str(v["sqcand"]): v["nome"] for v in cam["vereadores"] if v.get("sqcand")}
    por_nome = {norm(v.get("nomeCompleto")): v["nome"] for v in cam["vereadores"]}
    bens = {}  # (nome, ano) -> [ {tipo, valor} ]
    for ano in (2024, 2020):
        sq_nome = dict(por_sq) if ano == 2024 else {}
        if ano != 2024:
            for r in ler_csv(f"{BASE}/consulta_cand/consulta_cand_{ano}.zip", f"consulta_cand_{ano}_MS.csv"):
                if norm(r.get("NM_CANDIDATO")) in por_nome and "CAMPO GRANDE" in norm(r.get("NM_UE")):
                    sq_nome[r["SQ_CANDIDATO"]] = por_nome[norm(r["NM_CANDIDATO"])]
        for r in ler_csv(f"{BASE}/bem_candidato/bem_candidato_{ano}.zip", f"bem_candidato_{ano}_MS.csv"):
            nome = sq_nome.get(r["SQ_CANDIDATO"])
            if nome:
                bens.setdefault((nome, ano), []).append(
                    {"tipo": (r.get("DS_TIPO_BEM_CANDIDATO") or "").strip().capitalize(),
                     "valor": round(num(r["VR_BEM_CANDIDATO"]), 2)})
        print(ano, sum(len(v) for (n, a), v in bens.items() if a == ano), "bens")
    for x in ele.get("atuais", []):
        if not x.get("chave", "").startswith("vereador|"):
            continue
        for s in x.get("patrimonio") or []:
            b = bens.get((x["nome"], s["ano"]))
            if b:
                s["bens"] = sorted(b, key=lambda i: -i["valor"])
    (DADOS / "eleicoes.json").write_text(json.dumps(ele, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("ok", len(bens), "candidaturas com bens itemizados")

if __name__ == "__main__":
    main()
