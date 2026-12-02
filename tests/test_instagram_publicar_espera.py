#!/usr/bin/env python3
"""
Cofre Aberto MS — Instagram: espera o contêiner FINISHED e tenta publicar até 3 vezes (01/12/2026; simulado, sem rede)

Em 01/12 às 19h00 o Instagram respondeu "Media ID is not available": o publicador publicava mesmo sem o contêiner pronto.
Uso: python3 tests/test_instagram_publicar_espera.py   (código 1 se algum teste falhar)
"""
import json, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import publicar_instagram as pi  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
f = Path(tempfile.mkdtemp()) / "historico.json"
post = {"tema": "obras", "angulo": "maior atraso"}


def rodar(status, falhas_publicar):
    hist, esperas, n = {"publicados": []}, [], {"pub": 0}
    seq = iter(status)

    def publica():
        n["pub"] += 1
        if n["pub"] <= falhas_publicar:
            raise RuntimeError("17841400153468200/media_publish: Media ID is not available")
        return "MID"
    try:
        r = pi.publicar_conteiner("U", "T", "C", post, hist, f, espera=esperas.append, consulta=lambda: next(seq, "IN_PROGRESS"), publica=publica)
    except SystemExit as e:
        r = e
    return r, hist, esperas, n["pub"]


r, h, esp, n = rodar(["IN_PROGRESS"] * 3 + ["FINISHED"], 0)
check(r == "MID" and n == 1 and esp.count(10) == 3, "espera FINISHED (consulta a cada 10 s) e publica")
r, h, esp, n = rodar(["FINISHED"], 2)
check(r == "MID" and n == 3, "Media ID is not available nas 2 primeiras: publica na 3ª tentativa")
r, h, esp, n = rodar(["FINISHED"], 3)
check(isinstance(r, SystemExit) and n == 3 and h["falhas"][-1]["tema"] == "obras", "3 falhas: encerra com erro e registra a falha")
r, h, esp, n = rodar(["IN_PROGRESS"] * 30, 0)
check(isinstance(r, SystemExit) and n == 0 and len(esp) == 18 and "3 min" in h["falhas"][-1]["motivo"], "contêiner não pronto em 3 min: não tenta publicar")
check(json.load(open(f))["falhas"], "a falha fica gravada no histórico")
src = (ROOT / "scripts" / "gerar_posts_instagram.py").read_text(encoding="utf-8")
check('hist.get("falhas")' in src, "gerador: a base da última falha fica fora do horário seguinte")
for x in oks:
    print("✓", x)
for x in erros:
    print("✗", x)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
