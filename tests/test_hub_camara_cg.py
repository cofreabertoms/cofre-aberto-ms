#!/usr/bin/env python3
"""Hub da Câmara de Campo Grande (aprovado pelo dono em 26/12/2026): a página e a aba de atividade existem, a tabela dos 29 vem
do maior custo para o menor, os endereços antigos redirecionam para o hub (levando ?utm e #âncora), o menu aponta para o hub,
a página do vereador tem as seções fixas e o gerador das câmaras do interior não apaga a pasta do hub."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
erros, oks = [], 0


def ok(cond, msg):
    global oks
    if cond:
        oks += 1
    else:
        erros.append(msg)


hub = (ROOT / "camara-municipal/campo-grande/index.html")
ok(hub.exists(), "hub /camara-municipal/campo-grande/ não existe")
if hub.exists():
    t = hub.read_text(encoding="utf-8")
    for aba in ("visao-geral", "vereadores", "equipes", "verba", "diarias", "emendas", "despesas", "duodecimo", "atividade"):
        ok(f"id='{aba}'" in t, f"hub sem a aba {aba}")
    m = re.search(r"<table class='ord' id='t29'>.*?<tbody>(.*?)</tbody>", t, re.S)
    custos = [float(x) for x in re.findall(r"<tr><td data-v='[^']*'>.*?</td><td class='num' data-v='([\d.]+)'", m.group(1), re.S)] if m else []
    ok(len(custos) == 29, f"tabela dos 29 com {len(custos)} linhas")
    ok(custos == sorted(custos, reverse=True), "tabela dos 29 fora da ordem do maior custo para o menor (pedido do dono, 26/12/2026)")
    ok("data-o='nome'" in t, "tabela dos 29 sem a opção A–Z")
    # 26/12/2026 (pedido do dono): a aba abre em cartões, do maior custo para o menor, com botão para a tabela; no celular, 1 por linha
    ok("<div id='v-cartoes'>" in t and "<div id='v-tabela' style='display:none'>" in t, "aba Vereadores não abre em cartões por padrão")
    ok("<button data-v='cartoes' class='on'>Cartões</button><button data-v='tabela'>Tabela</button>" in t, "botões Cartões (ativo) e Tabela ausentes")
    cc = [float(x) for x in re.findall(r"<div class='cv' data-nome='[^']*' data-custo='([\d.]+)'>", t)]
    ok(len(cc) == 29 and cc == sorted(cc, reverse=True), f"cartões: {len(cc)} ou fora da ordem do maior custo para o menor")
    ok("@media(max-width:640px){.grade{grid-template-columns:1fr}}" in t, "cartões sem 1 por linha no celular")
    ok("Quanto ganha um vereador de Campo Grande?" in t and "FAQPage" in t, "hub sem a pergunta do salário (FAQ)")
    ok("http-equiv" not in t, "o hub não pode ser redirecionamento")
ok((ROOT / "camara-municipal/campo-grande/atividade/index.html").exists(), "aba de atividade (/camara-municipal/campo-grande/atividade/) não existe")
for antigo, destino in (("vereadores-campo-grande.html", "/camara-municipal/campo-grande/"),
                        ("atividade-vereadores-campo-grande/index.html", "/camara-municipal/campo-grande/atividade/")):
    f = ROOT / antigo
    tx = f.read_text(encoding="utf-8") if f.exists() else ""
    ok("http-equiv='refresh'" in tx and f"url={destino}" in tx and "location.search" in tx and "location.hash" in tx,
       f"{antigo}: não redireciona para {destino} levando a busca e a âncora")
mapa = json.loads((ROOT / "mapa-site.json").read_text(encoding="utf-8"))
itens = {i[0]: i[1] for g in mapa.get("grupos") or [] for i in g.get("itens") or []}
ok(itens.get("Câmara CG") == "/camara-municipal/campo-grande/", f"menu: Câmara CG aponta para {itens.get('Câmara CG')}")
# 27/12/2026 (pedido do dono): o item "Atividade vereadores CG" do menu abre o hub na aba Membros (#vereadores)
ok(itens.get("Atividade vereadores CG") == "/camara-municipal/campo-grande/#vereadores", f"menu: Atividade aponta para {itens.get('Atividade vereadores CG')}")
v = (ROOT / "vereador/professor-riverton/index.html").read_text(encoding="utf-8")
secoes = re.findall(r"<section class='sec' id='([^']+)'", v)
sys.path.insert(0, str(ROOT / "scripts"))
import layout_padrao as lp  # noqa: E402  modelo único (layout aprovado pelo dono em 27/12/2026)
ok(secoes == [i for i, _ in lp.MODELO_POLITICO],
   f"página do vereador sem as seções fixas na ordem: {secoes}")
src = (ROOT / "scripts/gerar_paginas_camaras.py").read_text(encoding="utf-8")
ok('d.name != "campo-grande"' in src, "gerar_paginas_camaras.py pode apagar a pasta do hub (camara-municipal/campo-grande/)")
sm = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
ok("/camara-municipal/campo-grande/</loc>" in sm and "/camara-municipal/campo-grande/atividade/</loc>" in sm, "hub ou aba de atividade fora do sitemap")
ok("/vereadores-campo-grande.html</loc>" not in sm and "/atividade-vereadores-campo-grande/</loc>" not in sm, "endereço antigo (redirecionamento) no sitemap")

for x in erros:
    print("❌", x)
print(f"{'✅' if not erros else '❌'} hub da Câmara de CG: {oks} checagens OK · {len(erros)} erro(s)")
sys.exit(1 if erros else 0)
