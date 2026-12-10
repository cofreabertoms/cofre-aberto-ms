"""Limites da Constituição das câmaras (10/12/2026): faixas, regra da população dupla e o bloco na página."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import limites_camaras as lc  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


check(lc.pct_29a(8142) == 7.0 and lc.pct_29a(243367) == 6.0 and lc.pct_29a(400000) == 5.0, "art. 29-A: faixas de 7%, 6% e 5%")
check(lc.pct_vi(8142) == 20 and lc.pct_vi(14516) == 30 and lc.pct_vi(96268) == 40 and lc.pct_vi(132152) == 50, "art. 29, VI: faixas")
check(lc.max_iv(14516) == 9 and lc.max_iv(20158) == 11 and lc.max_iv(243367) == 21, "art. 29, IV: faixas")
check(lc.dupla(True, True) == "confere" and lc.dupla(False, False) == "sinal" and lc.dupla(True, False) == "nao_verificado",
      "população dupla: dentro pelas duas confere; fora pelas duas sinal; uma de cada não verificado")
lim = json.load(open(ROOT / "dados" / "camaras_limites.json", encoding="utf-8"))["camaras"]
for sl, r in lim.items():
    for k in ("art29A", "art29A1", "art29VI", "art29IV"):
        res = (r.get(k) or {}).get("resultado")
        if res not in ("confere", "sinal", "nao_verificado"):
            check(False, f"{sl} {k}: resultado inválido {res}")
        if res == "nao_verificado" and k != "art29IV" and k != "art29VI" and not r[k].get("motivo"):
            check(False, f"{sl} {k}: não verificado sem motivo")
sel = lim.get("selviria")
if sel and sel["art29A"]["resultado"] == "sinal":
    pg = (ROOT / "camara-municipal" / "selviria" / "index.html").read_text(encoding="utf-8")
    check("Pela regra estrita" in pg and "compensação pelo uso de recursos hídricos" in pg and "corresponde a uma base de" in pg,
          "Selvíria: a página mostra as três contas (estrita, com a compensação hídrica e a base do repasse)")
    check("Sinal de atenção" in pg and "fraude" not in pg.lower(), "Selvíria: rótulo \"Sinal de atenção\", nunca \"fraude\"")
for sl in lim:
    pg = ROOT / "camara-municipal" / sl / "index.html"
    if pg.exists() and "Limites da Constituição" not in pg.read_text(encoding="utf-8"):
        check(False, f"{sl}: página sem o bloco dos limites")
print(f"\n{'✅' if not erros else '❌'} limites das câmaras: {len(erros)} erro(s)")
sys.exit(1 if erros else 0)
