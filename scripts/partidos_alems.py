#!/usr/bin/env python3
"""Cofre Aberto MS — partido de deputado estadual quando o cadastro não tem (config/partidos_alems.json, 04/12/2026).

O portal da CEAP da ALEMS não informa partido. Para quem está com partido vazio ou "—", usa a lista oficial da ALEMS
registrada no config (com a fonte); se a fonte não informa, grava "não informado pela fonte". Nunca troca um partido
que já existe no cadastro. Uso direto: python3 scripts/partidos_alems.py (aplica em dados/deputados_estaduais_ms.json).
"""
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
CONFIG = RAIZ / "config" / "partidos_alems.json"
NAO_INFORMADO = "não informado pela fonte"


def aplicar(deps, cfg=None):
    """Preenche d["partido"] (e d["partidoFonte"]) em quem está sem partido. Devolve a lista de nomes alterados."""
    try:
        cfg = cfg or json.load(open(CONFIG, encoding="utf-8"))
    except Exception:
        return []
    mudou = []
    for d in deps:
        reg = (cfg.get("deputados") or {}).get(d.get("nome"))
        if not reg or (d.get("partido") not in (None, "", "—", "-", NAO_INFORMADO)):
            continue
        novo = reg.get("partido") or NAO_INFORMADO
        if d.get("partido") != novo:
            d["partido"] = novo
            mudou.append(d.get("nome"))
        d["partidoFonte"] = {"fonte": cfg.get("fonte"), "nome": cfg.get("fonteNome"), "conferidoEm": cfg.get("conferidoEm"),
                             **({"motivo": reg["motivo"]} if reg.get("motivo") else {})}
    return mudou


if __name__ == "__main__":
    arq = RAIZ / "dados" / "deputados_estaduais_ms.json"
    dados = json.load(open(arq, encoding="utf-8"))
    m = aplicar(dados.get("vereadores") or [])
    arq.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"✅ partidos da ALEMS: {len(m)} preenchido(s) — {', '.join(m) or 'nenhum'}")
