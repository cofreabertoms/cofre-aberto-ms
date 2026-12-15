#!/usr/bin/env python3
"""Agências e estatais de MS (/agencias-e-estatais/): páginas, conferência de totais, sem dado pessoal e item no menu."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
erros, ok = [], 0


def checa(cond, msg):
    global ok
    if cond:
        ok += 1
    else:
        erros.append(msg)
        print("  ❌", msg)


import gerar_paginas_agencias as ga  # noqa: E402
import coletar_agencias_estatais as ca  # noqa: E402

# 1. só administração indireta (XX02XX) entra na coleta
amostra = [{"codigo": 310201, "orgao": "DETRAN"}, {"codigo": 290101, "orgao": "SED"}, {"codigo": 310901, "orgao": "FUNDO"}, {"codigo": 830203, "orgao": "MS MINERAL"}]
checa([o["codigo"] for o in ca.indiretas(amostra)] == [310201, 830203], "indiretas(): só códigos com 02 no 3º e 4º dígitos")
checa(ca.sem_cpf("JOAO 123.456.789-09 ME") == "JOAO ME", "sem_cpf() tira os dígitos do CPF do nome")
checa(ga.tipo("FUNDAÇÃO DE CULTURA") == "Fundação" and ga.tipo("EMPRESA DE GESTÃO") == "Empresa estatal dependente"
      and ga.tipo("DEPARTAMENTO ESTADUAL DE TRANSITO") == "Autarquia", "tipo() pelo nome")
checa(ga.pct(64.53) == "64,5%" and ga.pct(-3, sinal=True) == "-3,0%", "percentual com vírgula")

# 1b. página da estatal não dependente (dados sintéticos): fornecedor PF e CPF com zeros nunca aparecem
x = {"sigla": "TESTE", "slug": "teste", "nome": "Empresa Teste S.A.", "desde": "20250101", "totalContratos": 3, "consultadoEm": "2026-12-11T10:00:00",
     "contratos": [{"fornecedor": "pessoa física", "cnpjFornecedor": None, "valor": 10, "assinatura": "2026-01-02", "numero": "1", "objeto": "x"},
                   {"fornecedor": "FULANO", "cnpjFornecedor": "00012345678909", "valor": 20, "assinatura": "2026-01-03", "numero": "2", "objeto": "y"},
                   {"fornecedor": "EMPRESA X LTDA", "cnpjFornecedor": "11222333000181", "valor": 30, "assinatura": "2026-01-04", "numero": "3", "objeto": "z",
                    "link": "https://pncp.gov.br/app/contratos/1/2026/1"}]}
u_, h_ = ga.pagina_estatal(x, {})
checa(u_ == "/agencias-e-estatais/teste/" and "FULANO" not in h_ and "12345678909" not in h_ and "EMPRESA X LTDA" in h_ and "Pessoa física" in h_,
      "página da estatal: só empresa pelo nome; PF e CPF com zeros viram 'Pessoa física'")

# 2. dados e páginas
d = json.load(open(ROOT / "dados" / "agencias_estatais.json", encoding="utf-8"))
gov = {o["codigo"]: o for o in json.load(open(ROOT / "dados" / "governo_ms.json", encoding="utf-8"))["orgaos"]}
checa(len(d["unidades"]) >= 20, f"pelo menos 20 unidades (veio {len(d['unidades'])})")
for u in d["unidades"]:
    if "totalPago" not in u:
        continue
    sem_div = not u.get("divergencias")
    bate = abs(u["somaCredores"] - u["totalPago"]) <= 0.01 and abs(u["somaElementos"] - u["totalPago"]) <= 0.01 \
        and (u["codigo"] not in gov or abs(u["totalPago"] - u["pagoPainel"]) <= 0.01)
    checa(sem_div == bate, f"{u['codigo']}: campo divergencias coerente com as somas")
    for c in u.get("credoresCnpj", []):
        checa(len(c["cnpj"]) == 14, f"{u['codigo']}: credor sem CNPJ de 14 dígitos no arquivo")
    sl = ga.sl(ga.UNIDADES[u["codigo"]][0]) if u["codigo"] in ga.UNIDADES else None
    checa(sl and (ROOT / "agencias-e-estatais" / sl / "index.html").exists(), f"{u['codigo']}: página gerada")
    if sl:
        h = (ROOT / "agencias-e-estatais" / sl / "index.html").read_text(encoding="utf-8")
        checa(not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}|PF\.\d{3}", h), f"{sl}: sem CPF nem identificador de pessoa física")
        checa(("As somas conferem" in h) == sem_div and (("Divergência na fonte" in h) == (not sem_div)), f"{sl}: conferência visível e coerente")
        checa('"@type": "BreadcrumbList"' in h or '"@type":"BreadcrumbList"' in h, f"{sl}: breadcrumb no JSON-LD")
idx = (ROOT / "agencias-e-estatais" / "index.html").read_text(encoding="utf-8")
checa("ItemList" in idx and "Estatais que não dependem do orçamento" in idx, "índice com ItemList e as estatais não dependentes")

# 3. menu (lateral, celular usa o mesmo), mapa do rodapé, publicação
painel = (ROOT / "cofre-aberto-ms.html").read_text(encoding="utf-8")
i_gov, i_ag, i_pref = painel.find('data-tab="governo-ms"'), painel.find('data-tab="pg-agencias"'), painel.find('data-tab="prefeitura"')
checa(0 < i_gov < i_ag < i_pref, "menu lateral: Agências e estatais logo abaixo de Governo MS")
checa('id="tab-pg-agencias"' in painel and '[/^\\/agencias-e-estatais\\//, "pg-agencias"]' in painel, "aba e rota do painel")
import mapa_site  # noqa: E402
exe = dict((g, [n for n, _ in it]) for g, _, it in mapa_site.GRUPOS)["Executivo"]
checa(exe[:3] == ["Governo MS", "Governo MS completo", "Agências e estatais"], "mapa do rodapé: Agências e estatais depois de Governo MS")
site = (ROOT / ".github" / "site.txt").read_text(encoding="utf-8").split()
pub = (ROOT / ".github" / "publicar.txt").read_text(encoding="utf-8").split()
checa("agencias-e-estatais" in site, "site.txt publica a pasta")
for p in ("agencias-e-estatais/", "prefeitos/", "vereadores/"):
    checa(p in pub, f"publicar.txt grava {p} na coleta")

print(f"{'✅' if not erros else '❌'} agências e estatais: {ok} checagens OK · {len(erros)} erro(s)")
sys.exit(1 if erros else 0)
