"""Páginas de alcance (10/12/2026): "Quanto ganha o prefeito de <cidade>".

Confere: páginas do prefeito: título com o valor, primeira frase com valor e fonte, fora quem não tem valor na folha mais recente.
"""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
falhas = []


def ok(cond, msg):
    print(("  ✅ " if cond else "  ❌ ") + msg)
    if not cond:
        falhas.append(msg)


def titulo(p):
    m = re.search(r"<title>(.*?)</title>", p.read_text(encoding="utf-8"), re.S)
    return m.group(1).replace("&amp;", "&") if m else ""


def resposta(p):
    m = re.search(r"<div class='resposta'>(.*?)</div>", p.read_text(encoding="utf-8"), re.S)
    return m.group(1) if m else ""


# --- quanto ganha o prefeito
import gerar_paginas_temas as g  # noqa: E402
pref = g.perguntas_prefeitos()
ok(len(pref) >= 20, f"{len(pref)} páginas 'Quanto ganha o prefeito de <cidade>'")
for s, p, r, corpo, aba, desc, tit in pref:
    if not re.match(r"Quanto ganha o prefeito de .+ em \d{4}: (de )?R\$ [\d.,]+", tit):
        ok(False, f"título fora do padrão: {tit}")
    if "R$" not in r or "fonte: folha de pagamento da Prefeitura Municipal" not in r:
        ok(False, f"primeira frase sem valor ou fonte: {s}")
    if not (ROOT / "perguntas" / s / "index.html").exists():
        ok(False, f"página não gerada: /perguntas/{s}/")
slugs = {s for s, *_ in pref}
for sl in ("pedro-gomes", "coxim"):  # prefeito com R$ 0,00 / fora da folha mais recente
    arq = ROOT / "dados" / "prefeituras" / f"{sl}.json"
    if arq.exists():
        pv = (json.loads(arq.read_text(encoding="utf-8")).get("folha") or {}).get("prefeitoVice") or {}
        if pv:
            ult = max(pv, key=int)
            tem = any("VICE" not in str(x.get("cargo", "")).upper() and (x.get("proventos") or 0) > 0 for x in pv[ult])
            ok((f"quanto-ganha-o-prefeito-de-{sl}" in slugs) == tem, f"{sl}: página só se o prefeito tem valor na folha mais recente")
ok("Quanto ganha o prefeito no interior de MS" in (ROOT / "perguntas" / "index.html").read_text(encoding="utf-8"),
   "índice /perguntas/ lista as páginas do prefeito")

print("\n" + ("❌ " + str(len(falhas)) + " falha(s)" if falhas else "✅ páginas de alcance OK"))
sys.exit(1 if falhas else 0)
