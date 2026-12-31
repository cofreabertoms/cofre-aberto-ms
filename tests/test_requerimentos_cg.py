#!/usr/bin/env python3
"""Requerimentos dos vereadores de CG 2025–2026 (Legis, regras do dono de 31/12/2026): todos os números oficiais contam;
coautoria conta para todos; Mesa Diretora sem crédito individual; nº 35/2025 e 41/2025 fora até resolver, com a
divergência visível nas páginas de Luiza Ribeiro e Jean Ferreira; nota da Mesa na página do Papy; sem CPF."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import requerimentos_cg as r  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
d = r.dados()
c = r.contagem(d)
check(len(d["itens"]) == 202, "202 requerimentos (88 de 2025 e 114 de 2026)")
for ano, n in ((2025, 88), (2026, 114)):
    nums = sorted(int(x["numero"].split("/")[0]) for x in d["itens"] if x["ano"] == ano)
    check(nums == list(range(1, n + 1)), f"{ano}: numeração 1 a {n} sem buraco")
check(c["_mesa"] == 11 and "Mesa Diretora" not in c, "Mesa Diretora (11) sem crédito individual")
check(c["_divergentes"] == ["35/2025", "41/2025"], "nº 35/2025 e 41/2025 fora da contagem")
check(c["Luiza Ribeiro"]["total"] == 38 and c["Jean Ferreira"]["total"] == 17, "Luiza Ribeiro 38 e Jean Ferreira 17 sem os divergentes")
check(c["Carlão"]["repetidos"] is None and all(v["repetidos"] is not None for k, v in c.items() if not k.startswith("_") and k != "Carlão"),
      "repetidos 'não verificado' só para Carlão (assunto genérico)")
co = [x for x in d["itens"] if len(x["autores"]) > 1]
check(co and all(c[a]["total"] >= 1 for x in co for a in x["autores"]), "coautoria conta para todos os signatários")
check(all(x["situacao"] == "não verificado" for x in d["itens"]), "situação (respondido ou não) não verificado")
check(not re.search(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}", (ROOT / "dados/requerimentos_camara_cg.json").read_text(encoding="utf-8")), "nenhum CPF nos dados")
for slug in ("luiza-ribeiro", "jean-ferreira"):
    p = ROOT / f"vereador/{slug}/index.html"
    if p.exists():
        t = p.read_text(encoding="utf-8")
        check("Divergência entre fontes" in t and "35/2025" in t and "41/2025" in t, f"{slug}: divergência dos nº 35 e 41/2025 visível")
p = ROOT / "vereador/papy/index.html"
if p.exists():
    check("requerimentos da Mesa Diretora, que ele preside, não entram no total individual" in p.read_text(encoding="utf-8"), "papy: nota da Mesa Diretora")
for x in oks:
    print("✓", x)
for x in erros:
    print("✗", x)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
