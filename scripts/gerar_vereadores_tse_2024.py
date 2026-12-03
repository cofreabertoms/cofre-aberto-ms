#!/usr/bin/env python3
"""
Cofre Aberto MS — eleitos e suplentes a vereador em MS nas eleições de 2024 (TSE), por município.

Fonte: TSE, dados abertos, consulta_cand_2024 (recorte MS). Guarda só nome civil, nome de urna, partido e situação
(eleito / suplente) — sem CPF, título, data de nascimento ou e-mail. Usado para conferir que cada "vereador" das
páginas de câmara é vereador de verdade (tests/test_vereadores_camaras.py e coletar_dados.coletar_camara_fiorilli).

Gera config/vereadores_tse_2024_ms.json. Uso: python3 scripts/gerar_vereadores_tse_2024.py
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import coletar_tse as t  # noqa: E402

SAIDA = Path(__file__).parent.parent / "config" / "vereadores_tse_2024_ms.json"


def main():
    rows = list(t.ler_csv(f"{t.BASE}/consulta_cand/consulta_cand_2024.zip", "consulta_cand_2024_MS.csv"))
    out = {}
    for r in rows:
        if (r.get("DS_CARGO") or "").upper() != "VEREADOR":
            continue
        sit = (r.get("DS_SIT_TOT_TURNO") or "").upper()
        grupo = "eleitos" if sit.startswith("ELEITO") else "suplentes" if sit == "SUPLENTE" else None
        if not grupo:
            continue
        m = out.setdefault(r["NM_UE"].strip().title(), {"eleitos": [], "suplentes": []})
        m[grupo].append({"nome": r["NM_CANDIDATO"].strip(), "urna": (r.get("NM_URNA_CANDIDATO") or "").strip(),
                         "partido": (r.get("SG_PARTIDO") or "").strip()})
    for m in out.values():
        for g in m.values():
            g.sort(key=lambda x: x["nome"])
    SAIDA.write_text(json.dumps({
        "_leia": "Eleitos e suplentes a vereador em MS, eleições de 2024 (TSE, consulta_cand_2024, recorte MS), por município. "
                 "Só nome civil, nome de urna e partido; sem CPF. Gerado por scripts/gerar_vereadores_tse_2024.py.",
        "fonte": f"{t.BASE}/consulta_cand/consulta_cand_2024.zip",
        "municipios": dict(sorted(out.items()))}, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"✅ {SAIDA.name}: {len(out)} municípios, {sum(len(m['eleitos']) for m in out.values())} eleitos, "
          f"{sum(len(m['suplentes']) for m in out.values())} suplentes")


if __name__ == "__main__":
    main()
