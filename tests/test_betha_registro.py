"""Betha parcial (13/12/2026, item 6 aprovado pelo dono): hashes das câmaras de
Rio Brilhante, Nova Andradina e Deodápolis registrados com entidade "não verificado",
sem coleta ligada; Deodápolis nas câmaras acompanhadas."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


d = json.load(open(ROOT / "config" / "betha_portais.json", encoding="utf-8"))
nv = {x["cidade"]: x for x in d.get("portaisNaoVerificados") or []}
esperado = {"Rio Brilhante": ("5007208", "1Ky6jhx6LPIGRklhLS_wGQ=="),
            "Nova Andradina": ("5006200", "g8W2Erf-PDWAlWuD2fif9w=="),
            "Deodápolis": ("5003454", "UhKGlSEgXD68Aun9tfrP6w==")}
for cidade, (ibge, hash_) in esperado.items():
    x = nv.get(cidade) or {}
    check(x.get("ibge") == ibge and x.get("hash") == hash_ and x.get("tipo") == "camara",
          f"{cidade}: hash+IBGE registrados")
    check(x.get("entidade") == "não verificado" and "nomeConfirmado" not in x,
          f"{cidade}: entidade não verificado, sem nome confirmado")
    check(bool(x.get("fonteHash")), f"{cidade}: fonte do hash citada")
confirmados = {(x["tipo"], x["cidade"]) for x in d["portais"]}
check(not any(("camara", c) in confirmados for c in esperado),
      "nenhuma das 3 entrou como portal confirmado (coleta não ligada)")
cam = json.load(open(ROOT / "config" / "camaras_ms.json", encoding="utf-8"))["camaras"]
deo = next((c for c in cam if c["cidade"] == "Deodápolis"), {})
check(bool(deo) and "Betha" in deo.get("sistema", "") and not deo.get("dadosUrl"),
      "Deodápolis acompanhada, sem coleta ligada")
html = (ROOT / "camara-municipal" / "deodapolis" / "index.html").read_text(encoding="utf-8")
check("não verificado" in html, "página de Deodápolis mostra não verificado")
sys.exit(1 if erros else 0)
