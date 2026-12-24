#!/usr/bin/env python3
"""SEO (aprovado pelo dono em 23/12/2026): JSON-LD WebPage+Breadcrumb nas páginas
principais que ainda não têm schema. Idempotente; só título/descrição/canonical da própria página."""
import json, re
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
BASE="https://cofreabertoms.com.br"
PAGINAS=["deputados-estaduais-ms.html","senadores-ms.html","metodologia.html","press.html","atividade-vereadores-campo-grande/index.html"]
for rel in PAGINAS:
    p=ROOT/rel
    if not p.exists(): continue
    t=p.read_text(encoding="utf-8",errors="ignore")
    if "ld+json" in t: continue
    title=re.search(r"<title>([^<]+)",t); desc=re.search(r'name="description" content="([^"]+)',t)
    can=re.search(r'rel="canonical" href="([^"]+)',t)
    url=can.group(1) if can else BASE+"/"+rel.replace("index.html","")
    schema={"@context":"https://schema.org","@graph":[
      {"@type":"WebPage","name":title.group(1) if title else "Cofre Aberto MS",
       "description":desc.group(1) if desc else "Transparência do dinheiro público de Mato Grosso do Sul, com fonte oficial.",
       "url":url,"inLanguage":"pt-BR",
       "isPartOf":{"@type":"WebSite","name":"Cofre Aberto MS","url":BASE+"/"},
       "publisher":{"@type":"Organization","name":"Cofre Aberto MS","url":BASE+"/"}},
      {"@type":"BreadcrumbList","itemListElement":[
        {"@type":"ListItem","position":1,"name":"Início","item":BASE+"/"},
        {"@type":"ListItem","position":2,"name":title.group(1) if title else "Página","item":url}]}]}
    tag='<script type="application/ld+json">'+json.dumps(schema,ensure_ascii=False)+"</script>"
    t=t.replace("</head>",tag+"</head>",1) if "</head>" in t else t+tag
    p.write_text(t,encoding="utf-8"); print("schema",rel)


# SEO 23/12/2026: página do vereador linka o gabinete (antes, gabinete só era
# alcançável pelo sitemap/índice de servidores). Idempotente pelo marcador.
for gab in sorted((ROOT/"vereador").glob("*/gabinete/index.html")):
    pagina_vereador = gab.parent.parent/"index.html"
    if not pagina_vereador.exists(): continue
    slug = gab.parent.parent.name
    t = pagina_vereador.read_text(encoding="utf-8",errors="ignore")
    if "data-seo-gabinete" in t: continue
    bloco = (f'<p data-seo-gabinete style="margin:18px 0"><a href="/vereador/{slug}/gabinete/">'
             f'Gabinete: equipe e folha dos servidores →</a> · '
             f'<a href="/servidores/">Servidores da Câmara de Campo Grande</a></p>')
    t = t.replace("</article>", bloco+"</article>",1) if "</article>" in t else t.replace("</body>", bloco+"</body>",1)
    pagina_vereador.write_text(t,encoding="utf-8"); print("link gabinete",slug)


# SEO 24/12/2026 (auditoria profunda): BreadcrumbList nas páginas de entidade que
# não tinham (empresa completa, órgão, município, prefeitura, câmara, confiabilidade
# — esta com ld+json "null" — e deputado federal de MS) + links cruzados de cidade,
# órgão e empresa. Idempotente pelos marcadores; só link para página que existe.
import html as _html

SECOES_BC = {
    "empresa": ("Empresas", "/empresa/"),
    "orgao": ("Órgãos públicos de MS", "/orgao/"),
    "municipio": ("Municípios de MS", "/municipio/"),
    "prefeitura-municipal": ("Prefeituras de MS", "/prefeitura-municipal/"),
    "camara-municipal": ("Câmaras municipais de MS", "/camara-municipal/"),
    "confiabilidade": ("Confiabilidade dos dados (ICP)", "/cofre-aberto-ms.html#aba=confiabilidade"),
    "deputado-federal": ("Deputados federais", "/deputado-federal/"),
}


def _titulo(t):
    m = re.search(r"<title>([^<]+)", t)
    nome = _html.unescape(m.group(1)).split(" | Cofre Aberto MS")[0].strip() if m else "Página"
    return nome[:120]


def _breadcrumb(nome, hub_nome, hub_url, url):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Início", "item": BASE + "/"},
        {"@type": "ListItem", "position": 2, "name": hub_nome, "item": BASE + hub_url},
        {"@type": "ListItem", "position": 3, "name": nome, "item": url}]}


def _inserir(t, bloco):
    return t.replace("</article>", bloco + "</article>", 1) if "</article>" in t else t.replace("</body>", bloco + "</body>", 1)


for secao, (hub_nome, hub_url) in SECOES_BC.items():
    for pagina in sorted((ROOT / secao).glob("*/index.html")):
        t = pagina.read_text(encoding="utf-8", errors="ignore")
        if "noindex" in t or 'http-equiv="refresh"' in t:
            continue
        mudou = False
        if "BreadcrumbList" not in t:
            can = re.search(r'rel="canonical" href="([^"]+)', t)
            url = can.group(1) if can else f"{BASE}/{secao}/{pagina.parent.name}/"
            bc = _breadcrumb(_titulo(t), hub_nome, hub_url, url)
            if secao == "confiabilidade":
                bc = {"@context": "https://schema.org", "@graph": [
                    {"@type": "WebPage", "name": _titulo(t), "url": url, "inLanguage": "pt-BR",
                     "isPartOf": {"@type": "WebSite", "name": "Cofre Aberto MS", "url": BASE + "/"}},
                    {k: v for k, v in bc.items() if k != "@context"}]}
            tag = '<script type="application/ld+json">' + json.dumps(bc, ensure_ascii=False) + "</script>"
            if '<script type="application/ld+json">null</script>' in t:
                t = t.replace('<script type="application/ld+json">null</script>', tag, 1)
            elif "</head>" in t:
                t = t.replace("</head>", tag + "</head>", 1)
            mudou = True
        if secao == "empresa" and "data-seo-empresa" not in t:
            t = _inserir(t, '<p data-seo-empresa style="margin:18px 0">Veja também: '
                            '<a href="/empresa/">todas as empresas que recebem dinheiro público em MS</a> · '
                            '<a href="/orgao/">órgãos públicos de MS</a> · '
                            '<a href="/municipio/">municípios de MS</a> · '
                            '<a href="/perguntas/">perguntas sobre dinheiro público em MS</a></p>')
            mudou = True
        if secao == "orgao" and "data-seo-orgao" not in t:
            t = _inserir(t, '<p data-seo-orgao style="margin:18px 0">Veja também: '
                            '<a href="/orgao/">todos os órgãos públicos de MS</a> · '
                            '<a href="/empresa/">empresas que recebem dinheiro público em MS</a> · '
                            '<a href="/agencias-e-estatais/">agências e estatais de MS</a> · '
                            '<a href="/supersalarios-ms/">supersalários em MS</a></p>')
            mudou = True
        if mudou:
            pagina.write_text(t, encoding="utf-8")

# Hub de cidade: prefeitura × câmara × prefeito × emendas × perguntas da mesma cidade
# (antes, prefeitura/câmara não linkavam o prefeito e município não linkava o prefeito).
for mun in sorted((ROOT / "municipio").glob("*/index.html")):
    slug = mun.parent.name
    nome_cidade = _titulo(mun.read_text(encoding="utf-8", errors="ignore")).split(" (MS)")[0]
    alvos = [(f"/prefeitura-municipal/{slug}/", f"Prefeitura de {nome_cidade}"),
             (f"/camara-municipal/{slug}/", f"Câmara de {nome_cidade}"),
             (f"/prefeito/{slug}/", f"Prefeito(a) de {nome_cidade}"),
             (f"/municipio/{slug}/", f"Emendas para {nome_cidade}"),
             (f"/perguntas/quanto-ganha-o-prefeito-de-{slug}/", f"Quanto ganha o prefeito de {nome_cidade}"),
             (f"/perguntas/quanto-ganha-um-vereador-de-{slug}/", f"Quanto ganha um vereador de {nome_cidade}")]
    links = [(u, n) for u, n in alvos if (ROOT / u.strip("/") / "index.html").exists()]
    if len(links) < 2:
        continue
    bloco = (f'<p data-seo-cidade style="margin:18px 0">{_html.escape(nome_cidade)} (MS) no Cofre Aberto MS: '
             + " · ".join(f'<a href="{u}">{_html.escape(n)}</a>' for u, n in links) + "</p>")
    for secao in ("municipio", "prefeitura-municipal", "camara-municipal", "prefeito"):
        pagina = ROOT / secao / slug / "index.html"
        if not pagina.exists():
            continue
        t = pagina.read_text(encoding="utf-8", errors="ignore")
        if "data-seo-cidade" in t or "noindex" in t:
            continue
        pagina.write_text(_inserir(t, bloco), encoding="utf-8")
print("seo entidades/cidades ok")
