#!/usr/bin/env python3
"""Emendas: favorecido pessoa física sem nome e sem nenhum dígito do CPF (regra do dono de 25/12/2026; erro nosso
corrigido em 31/12/2026 — nome e 6 dígitos estavam em dados/emendas_municipios.json, no painel e na página do município).
Confere a regra no coletor (linha simulada), os dados publicados e as páginas."""
import glob, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import coletar_emendas_municipios as cem  # noqa: E402
import validar_fontes as vf  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
check(cem.PF_ROTULO == vf.PF_ROTULO_EMENDAS, "coletor e conferência usam o mesmo rótulo de pessoa física")
src = (ROOT / "scripts/coletar_emendas_municipios.py").read_text(encoding="utf-8")
check("if len(doc) != 14:" in src and "doc, fav = \"\", PF_ROTULO" in src, "o coletor troca pessoa física pelo rótulo, sem dígitos")
CHAVE_PF = re.compile(r"\d{12}\|\d{6}\|\d{2}/20\d{2}")
for f in ("dados/emendas_municipios.json", "dados/painel/emendas_municipios.json"):
    p = ROOT / f
    if not p.exists():
        continue
    t = p.read_text(encoding="utf-8")
    d = json.loads(t)
    docs = re.findall(r'"doc": ?"([^"]*)"', t)
    check(all(len(re.sub(r"\D", "", x)) in (0, 14) for x in docs), f"{f}: nenhum documento de pessoa física (só CNPJ ou vazio)")
    vazios = [m.group(0) for m in re.finditer(r'"(?:nome|favorecido)": ?"([^"]*)"[^{}]{0,200}?"doc": ?""', t)]
    check(all(cem.PF_ROTULO in v for v in vazios), f"{f}: favorecido sem CNPJ só aparece como '{cem.PF_ROTULO}'")
for f in ["dados/validacao_fontes.json", "dados/icp.json"] + glob.glob(str(ROOT / "confiabilidade/emendas/*.html")):
    p = Path(f) if f.startswith("/") else ROOT / f
    if p.exists():
        check(not CHAVE_PF.search(p.read_text(encoding="utf-8")), f"{p.name}: nenhuma chave de emenda com 6 dígitos de CPF")
for x in oks:
    print("✓", x)
for x in erros:
    print("✗", x)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
