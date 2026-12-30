#!/usr/bin/env python3
"""Diagnóstico SÓ LEITURA (pedido do dono em 30/12/2026): servidores da Câmara de Dourados no Betha (consulta 86838
"Servidores Públicos"), filtrando os ativos em 11/2026 antes do nepotismo cruzado. O log traz só contagens (situação,
vínculo, cargos mais frequentes) — nunca nome, matrícula ou CPF."""
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import betha_transparencia as B  # noqa: E402

HASH, CONSULTA, FIM = "a5NyG03gA5IdLN7_UB9meA==", 86838, date(2026, 11, 30)


def _d(x):
    s = str(x or "")[:10]
    try:
        if "/" in s:
            dd, mm, aa = s.split("/")
            return date(int(aa), int(mm), int(dd))
        aa, mm, dd = s.split("-")
        return date(int(aa), int(mm), int(dd))
    except ValueError:
        return None


def main():
    b = B.Betha(HASH)
    p = b.portal() or {}
    print("portal:", (p.get("nome") or p.get("descricao") or "?"), "IBGE", p.get("codigoIbge") or p.get("ibge") or "?")
    regs, total = b.registros(CONSULTA, lote=500)
    print(f"registros lidos: {len(regs)} de {total}")
    print("situação:", Counter(str(r.get("situacao") or "") for r in regs).most_common(10))
    ativos = []
    for r in regs:
        adm, resc = _d(r.get("dataAdmissao")), _d(r.get("dataRescisao"))
        sit = str(r.get("situacao") or "").upper()
        if adm and adm > FIM:
            continue
        if resc and resc <= FIM:
            continue
        if sit and not any(t in sit for t in ("ATIV", "TRABALH", "NORMAL")):
            continue
        ativos.append(r)
    print(f"ativos em 11/2026 (admitidos até 30/11/2026, sem rescisão até essa data, situação ativa): {len(ativos)}")
    print("vínculo dos ativos:", Counter(str(r.get("vinculoEmpregaticio") or "") for r in ativos).most_common(10))
    print("cargos mais frequentes dos ativos:", Counter(str(r.get("cargoAtual") or "")[:40] for r in ativos).most_common(12))
    print("com data de admissão:", sum(1 for r in ativos if _d(r.get("dataAdmissao"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
