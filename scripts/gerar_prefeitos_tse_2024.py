#!/usr/bin/env python3
"""
Cofre Aberto MS — prefeito e vice-prefeito eleitos em MS nas eleições de 2024 (TSE), por município.
Fonte: TSE, dados abertos, consulta_cand_2024 (recorte MS). Guarda só nome civil, nome de urna, partido, a eleição
(ordinária ou suplementar, data e turno) — sem CPF, título, data de nascimento ou e-mail. Quando o município teve mais
de uma eleição em 2024 (suplementar), vale a mais recente. É o resultado da eleição, não quem está no cargo hoje.
Gera config/prefeitos_tse_2024_ms.json. Uso: python3 scripts/gerar_prefeitos_tse_2024.py
"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import coletar_tse as t  # noqa: E402

SAIDA = Path(__file__).parent.parent / "config" / "prefeitos_tse_2024_ms.json"


def chave_data(d):
    dd, mm, aa = (d or "01/01/1900").split("/")
    return f"{aa}{mm}{dd}"


def main():
    rows = list(t.ler_csv(f"{t.BASE}/consulta_cand/consulta_cand_2024.zip", "consulta_cand_2024_MS.csv"))
    por = {}
    for r in rows:
        cargo = (r.get("DS_CARGO") or "").upper()
        if cargo not in ("PREFEITO", "VICE-PREFEITO") or not (r.get("DS_SIT_TOT_TURNO") or "").upper().startswith("ELEITO"):
            continue
        m = r["NM_UE"].strip().title()
        ch = (chave_data(r.get("DT_ELEICAO")), r.get("NR_TURNO") or "1")
        reg = {"nome": r["NM_CANDIDATO"].strip(), "urna": (r.get("NM_URNA_CANDIDATO") or "").strip(),
               "partido": (r.get("SG_PARTIDO") or "").strip()}
        el = {"eleicao": (r.get("DS_ELEICAO") or "").strip().title(), "data": r.get("DT_ELEICAO"), "turno": r.get("NR_TURNO")}
        atual = por.get(m)
        if atual is None or ch > atual["_ch"]:
            atual = por[m] = {"_ch": ch, **el}
        if ch == atual["_ch"]:
            atual["prefeito" if cargo == "PREFEITO" else "vice"] = reg
    out = {m: {k: v for k, v in d.items() if k != "_ch"} for m, d in sorted(por.items())}
    SAIDA.write_text(json.dumps({
        "_leia": "Prefeito e vice-prefeito eleitos em MS em 2024 (TSE, consulta_cand_2024, recorte MS), por município; vale a eleição "
                 "mais recente do ano (suplementar, se houve). Só nome civil, nome de urna e partido; sem CPF. É o resultado da eleição, "
                 "não quem está no cargo hoje. Gerado por scripts/gerar_prefeitos_tse_2024.py.",
        "fonte": f"{t.BASE}/consulta_cand/consulta_cand_2024.zip", "municipios": out}, ensure_ascii=False, indent=0), encoding="utf-8")
    sup = [m for m, d in out.items() if "suplementar" in (d.get("eleicao") or "").lower()]
    print(f"✅ {SAIDA.name}: {len(out)} municípios; suplementares: {sup}; sem vice: {[m for m, d in out.items() if 'vice' not in d]}")


if __name__ == "__main__":
    main()
