#!/usr/bin/env python3
"""Gerador SEO Cofre gabinete/servidor CG (aprovado pelo dono em 23/12/2026).
Lê só dados/camara_municipal.json já conferido. Gera páginas vereador/gabinete/servidor
com canonical, OG, JSON-LD, breadcrumb, links internos e sitemaps.
Trava: sem CPF/matrícula/6+ dígitos identificadores; servidor sem nome não ganha página;
lotação só onde a composição conferida traz nome. Não sobrescreve página de vereador nem /vereadores/.
"""
import json, re, unicodedata, html
from pathlib import Path
from collections import Counter
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gerar_paginas_parlamentares import GA_TAG  # noqa: E402  (tag do GA4 igual à da capa)

BASE = "https://cofreabertoms.com.br"
SRC = Path(__file__).resolve().parent.parent/"dados/camara_municipal.json"
OUT = Path(__file__).resolve().parent.parent
REF = "novembro/2026"

def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii","ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+","-",s).strip("-")
def money(v): return "R$ " + f"{v:,.2f}".replace(",","X").replace(".",",").replace("X",".")
def esc(s): return html.escape(str(s), quote=True)

def page(url, title, desc, body, schema):
    ld = json.dumps(schema, ensure_ascii=False)
    assert not re.search(r"\b\d{6,}\b", ld), "identificador longo no schema"
    return f"""<!doctype html><html lang="pt-BR"><head>
{GA_TAG}<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title><meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{BASE}{url}">
<meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{BASE}{url}"><meta property="og:type" content="website"><meta property="og:image" content="{BASE}/og-cofre-aberto-ms-2026-12-19.jpg"><meta property="og:site_name" content="Cofre Aberto MS"><meta property="og:locale" content="pt_BR"><meta name="twitter:card" content="summary_large_image"><meta name="robots" content="index,follow,max-image-preview:large"><script src="/embutido.js?v=2" defer></script>
<script type="application/ld+json">{ld}</script>
<style>body{{font-family:system-ui;background:#111;color:#f5f5f5;max-width:900px;margin:auto;padding:24px;line-height:1.5}}a{{color:#F4C841}}table{{width:100%;border-collapse:collapse}}td,th{{padding:8px;border-bottom:1px solid #444;text-align:left}}.card{{background:#1c1c1c;border:1px solid #333;border-radius:12px;padding:16px;margin:16px 0}}</style>
</head><body>{body}<footer><p>Fonte: Portal da Transparência da Câmara Municipal de Campo Grande/MS, folha de {REF}. Sem CPF nem matrícula. Lotação não verificada não é afirmada.</p></footer></body></html>"""

def crumbs(items):
    return {"@type":"BreadcrumbList","itemListElement":[
        {"@type":"ListItem","position":i+1,"name":n,"item":BASE+u} for i,(n,u) in enumerate(items)]}

def write(rel, content):
    p = OUT/rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content, encoding="utf-8")
    return "/" + rel.replace("index.html","")

def desl_txt(g):
    """' (21 ativos; 1 desligado em 01/11/2026)' — 26/12/2026, decisão do dono de 25/12/2026 (folha paga + equipe ativa)."""
    datas = sorted({x["desligadoEm"] for x in g["equipe"] if x.get("desligadoEm")})
    n = sum(1 for x in g["equipe"] if x.get("desligadoEm"))
    if not n:
        return ""
    return f" ({len(g['equipe']) - n} ativos; {n} desligado{'s' if n > 1 else ''} em {' e '.join(datas)})"

def main():
    d = json.loads(SRC.read_text(encoding="utf-8"))
    urls = {"vereadores":[], "gabinetes":[], "servidores":[]}
    servidor_links = []; gabinete_links = []
    for v in d["vereadores"]:
        vs = slug(v["nome"]); g = v["gabinete"]
        nomeados = [e for e in g["equipe"] if e.get("nome")]
        sem_nome = len(g["equipe"]) - len(nomeados)
        # servidor pages first (links)
        rows = ""
        for e in sorted(nomeados, key=lambda x:-x["bruto"]):
            ss = slug(e["nome"])
            surl = f"/servidor/{ss}/"
            schema = {"@context":"https://schema.org","@graph":[
                {"@type":"Person","name":e["nome"].title(),"jobTitle":e["cargo"],
                 "worksFor":{"@type":"GovernmentOrganization","name":"Câmara Municipal de Campo Grande/MS"},
                 "url":BASE+surl,
                 "description":f"{e['cargo']} na Câmara de Campo Grande, bruto de {money(e['bruto'])} em {REF}, folha oficial."},
                crumbs([("Início","/"),("Servidores","/servidores/"),(e["nome"].title(),surl)])]}
            ordenados = sorted(nomeados, key=lambda x:-x["bruto"])
            pos = [x["nome"] for x in ordenados].index(e["nome"]) + 1
            colegas = " · ".join(f'<a href="/servidor/{slug(x["nome"])}/">{esc(x["nome"].title())}</a>'
                                  for x in [y for y in ordenados if y["nome"] != e["nome"]][:8])
            body = f"""<nav><a href="/">Início</a> › <a href="/servidores/">Servidores</a> › <a href="/vereador/{vs}/gabinete/">Gabinete de {esc(v['nome'])}</a></nav>
<h1>{esc(e['nome'].title())}</h1><div class="card"><p>{esc(e['cargo'])} — Câmara Municipal de Campo Grande/MS, gabinete de <a href="/vereador/{vs}/">{esc(v['nome'])}</a>.</p>
{f"<p><strong>Desligado em {esc(e['desligadoEm'])}</strong>, segundo a data de desligamento da folha republicada pela Câmara; o salário de {REF} foi pago.</p>" if e.get("desligadoEm") else ""}<p>Salário bruto em {REF}: <strong>{money(e['bruto'])}</strong>, folha oficial do Portal da Transparência da Câmara. Bruto é o valor antes dos descontos; o líquido não é publicado nesta página.</p>
<p>É o {pos}º maior bruto entre os {len(nomeados)} servidores nomeados do gabinete, cuja folha bruta total é {money(g['gastoPessoalMensal'])} em {REF} ({g['numFuncionarios']} servidores).</p>
<p><a href="/vereador/{vs}/gabinete/">Equipe completa do gabinete de {esc(v['nome'])}</a> · <a href="/vereador/{vs}/">{esc(v['nome'])}, vereador: gastos e notas</a> · <a href="/camara-municipal/campo-grande/atividade/">Atividade dos vereadores de Campo Grande</a> · <a href="/orgao/camara-campo-grande/">Câmara de Campo Grande no Cofre Aberto MS</a> · <a href="/servidores/">Todos os servidores nomeados</a></p></div>
<div class="card"><h2>Outros servidores do mesmo gabinete</h2><p>{colegas}</p></div>"""
            urls["servidores"].append(write(f"servidor/{ss}/index.html",
                page(surl, f"{e['nome'].title()}, {e['cargo']} em Campo Grande (MS): salário bruto",
                     f"{e['nome'].title()}, {e['cargo']} da Câmara de Campo Grande: bruto de {money(e['bruto'])} em {REF}, folha oficial.", body, schema)))
            servidor_links.append((e["nome"].title(), surl, e["cargo"], v["nome"]))
            dsl = f'<br><small style="color:#F4C841">desligado em {esc(e["desligadoEm"])}</small>' if e.get("desligadoEm") else ""
            rows += f'<tr><td><a href="{surl}">{esc(e["nome"].title())}</a>{dsl}</td><td>{esc(e["cargo"])}</td><td>{money(e["bruto"])}</td></tr>'
        # gabinete
        gurl = f"/vereador/{vs}/gabinete/"
        nota = "<p>Presidência: gabinete inclui estrutura da Mesa Diretora.</p>" if v["nome"]=="Papy" else ""
        aviso = f"<p>{sem_nome} posto(s) sem nome verificado na folha republicada, somados no total e fora da lista nominal: nome não verificado, motivo casamento ambíguo cargo+bruto.</p>" if sem_nome else ""
        schema = {"@context":"https://schema.org","@graph":[
            {"@type":"GovernmentOrganization","name":f"Gabinete de {v['nome']} — Câmara de Campo Grande",
             "parentOrganization":{"@type":"GovernmentOrganization","name":"Câmara Municipal de Campo Grande/MS"},"url":BASE+gurl},
            crumbs([("Início","/"),("Vereadores","/vereadores/"),(v["nome"],f"/vereador/{vs}/"),("Gabinete",gurl)])]}
        body = f"""<nav><a href="/">Início</a> › <a href="/vereadores/">Vereadores</a> › <a href="/vereador/{vs}/">{esc(v['nome'])}</a></nav>
<h1>Gabinete de {esc(v['nome'])}, vereador de Campo Grande (MS)</h1>
<div class="card"><p>{g['numFuncionarios']} servidores pagos em {REF}{desl_txt(g)}, folha bruta de <strong>{money(g['gastoPessoalMensal'])}</strong> em {REF}.</p>{nota}{aviso}</div>
<table><tr><th>Servidor</th><th>Cargo</th><th>Bruto {REF}</th></tr>{rows}</table>
<div class="card"><p><a href="/vereador/{vs}/">{esc(v['nome'])}, vereador: verba, notas e emendas</a> · <a href="/camara-municipal/campo-grande/atividade/">Atividade e ranking dos vereadores</a> · <a href="/orgao/camara-campo-grande/">Câmara de Campo Grande</a> · <a href="/servidores/">Servidores de todos os gabinetes</a></p></div>"""
        urls["vereadores"].append(f"/vereador/{vs}/"); gabinete_links.append((v["nome"], gurl))
        urls["gabinetes"].append(write(f"vereador/{vs}/gabinete/index.html",
            page(gurl, f"Gabinete de {v['nome']} em Campo Grande (MS): equipe e folha",
                 f"Equipe do gabinete de {v['nome']}: {g['numFuncionarios']} servidores, {money(g['gastoPessoalMensal'])} brutos em {REF}.", body, schema)))
    # índices
    sidx = "".join(f'<li><a href="{u}">{esc(n)}</a> — {esc(c)}, gabinete de {esc(ver)}</li>' for n,u,c,ver in sorted(servidor_links))
    gidx = "".join(f'<li><a href="{u}">Gabinete de {esc(n)}</a></li>' for n,u in sorted(gabinete_links))
    write("servidores/index.html", page("/servidores/","Servidores da Câmara de Campo Grande (MS): cargo e salário bruto",
        f"Servidores nomeados dos gabinetes da Câmara de Campo Grande, folha de {REF}.",
        f"<h1>Servidores da Câmara de Campo Grande (MS)</h1><p>{len(servidor_links)} servidores nomeados dos 29 gabinetes, com cargo e salário bruto da folha oficial de {REF}. Posto sem nome verificado fica fora da lista nominal e entra só no total do gabinete.</p><h2>Gabinetes</h2><ul>{gidx}</ul><h2>Servidores</h2><ul>{sidx}</ul>",
        {"@context":"https://schema.org",**crumbs([("Início","/"),("Servidores","/servidores/")])}))
    # sitemaps próprios, ligados no robots.txt
    for nome, lista in urls.items():
        xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + \
              "\n".join(f"<url><loc>{BASE}{u}</loc></url>" for u in sorted(set(lista))) + "\n</urlset>\n"
        (OUT/f"sitemap-{nome}.xml").write_text(xml, encoding="utf-8")
    print({k: len(set(v)) for k,v in urls.items()})

if __name__ == "__main__":
    main()
