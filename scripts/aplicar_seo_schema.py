#!/usr/bin/env python3
"""SEO (aprovado pelo dono em 23/12/2026): JSON-LD WebPage+Breadcrumb nas páginas
principais que ainda não têm schema. Idempotente; só título/descrição/canonical da própria página."""
import json, re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gerar_paginas_parlamentares import GA_TAG  # noqa: E402  (tag do GA4 igual à da capa)
ROOT=Path(__file__).resolve().parent.parent
BASE="https://cofreabertoms.com.br"
PAGINAS=["deputados-estaduais-ms.html","senadores-ms.html","metodologia.html","press.html","camara-municipal/campo-grande/atividade/index.html"]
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

# SEO 24/12/2026 rodada seguinte: 404 útil, hub de dados abertos CSV,
# ItemList nas perguntas e links internos para os hubs. Idempotente.
def _pagina(titulo, desc, url, corpo, schema, robots="index,follow,max-image-preview:large"):
    return f"""<!DOCTYPE html><html lang="pt-BR"><head>
{GA_TAG}<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titulo} | Cofre Aberto MS</title><meta name="description" content="{desc}">
<meta name="robots" content="{robots}"><link rel="canonical" href="{url}">
<meta property="og:type" content="website"><meta property="og:locale" content="pt_BR">
<meta property="og:title" content="{titulo} | Cofre Aberto MS"><meta property="og:description" content="{desc}">
<meta property="og:url" content="{url}"><meta property="og:image" content="{BASE}/og-cofre-aberto-ms-2026-12-19.jpg">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{json.dumps(schema,ensure_ascii=False)}</script>
<style>body{{font-family:system-ui,sans-serif;background:#111;color:#f5f5f5;max-width:900px;margin:auto;padding:24px;line-height:1.6}}a{{color:#F4C841}}li{{margin:8px 0}}</style>
</head><body><main id="conteudo"><p><a href="/">Cofre Aberto MS</a></p>{corpo}</main>
<script defer src="/embutido.js?v=2"></script></body></html>"""

_hubs = [("Perguntas sobre dinheiro público de MS","/perguntas/"),("Dados abertos em CSV","/dados-abertos/"),
 ("Câmara de Campo Grande","/camara-municipal/campo-grande/"),("Prefeituras de MS","/prefeitura-municipal/"),
 ("Câmaras municipais de MS","/camara-municipal/"),("Empresas que recebem dinheiro público","/empresa/"),
 ("Órgãos públicos de MS","/orgao/"),("Municípios de MS","/municipio/"),("Metodologia e fontes","/metodologia.html")]
_links = "".join(f'<li><a href="{u}">{n}</a></li>' for n,u in _hubs)
(ROOT/"404.html").write_text(_pagina("Página não encontrada",
 "A página procurada não existe ou mudou de endereço. Veja as seções do Cofre Aberto MS.",
 BASE+"/404.html",
 f"<h1>Página não encontrada</h1><p>O endereço pode ter mudado. Comece por uma destas seções:</p><ul>{_links}</ul>",
 {"@context":"https://schema.org","@type":"WebPage","name":"Página não encontrada","url":BASE+"/404.html","inLanguage":"pt-BR"},
 robots="noindex,follow"),encoding="utf-8")

_csvs = sorted((ROOT/"dados"/"csv").glob("*.csv"))
_itens_csv = "".join(
 f'<li><a href="/dados/csv/{c.name}" download>{c.stem.replace("_"," ")}</a> (CSV, {max(1,c.stat().st_size//1024)} KB)</li>'
 for c in _csvs)
_dados = ROOT/"dados-abertos"; _dados.mkdir(exist_ok=True)
(_dados/"index.html").write_text(_pagina("Dados abertos de MS em CSV",
 "Baixe as planilhas do Cofre Aberto MS em CSV: gastos, contratos, emendas, parlamentares e prefeituras de Mato Grosso do Sul, com fonte oficial.",
 BASE+"/dados-abertos/",
 f"<h1>Dados abertos de Mato Grosso do Sul em CSV</h1><p>{len(_csvs)} planilhas regeneradas na coleta diária, separador ponto e vírgula, UTF-8, licença CC BY 4.0 citando o Cofre Aberto MS. A primeira linha traz a assinatura e a licença; a tabela começa na segunda. Metodologia e fontes em <a href=\"/metodologia.html\">Metodologia</a>.</p><ul>{_itens_csv}</ul><h2>Veja também</h2><ul>{_links}</ul>",
 {"@context":"https://schema.org","@type":"DataCatalog","name":"Dados abertos do Cofre Aberto MS",
  "url":BASE+"/dados-abertos/","inLanguage":"pt-BR","license":"https://creativecommons.org/licenses/by/4.0/",
  "dataset":[{"@type":"Dataset","name":c.stem.replace("_"," "),
              "distribution":{"@type":"DataDownload","encodingFormat":"text/csv",
                              "contentUrl":BASE+"/dados/csv/"+c.name}} for c in _csvs]}),encoding="utf-8")
print("404 + dados-abertos", len(_csvs), "CSVs")

# ItemList no hub de perguntas (links reais da própria página)
_p = ROOT/"perguntas"/"index.html"
if _p.exists():
    _t = _p.read_text(encoding="utf-8",errors="ignore")
    if '"ItemList"' not in _t:
        _urls = []
        for _m in re.finditer(r"""href=["'](?:/perguntas/)?([a-z0-9-]+)/["']""", _t):
            _u = "/perguntas/" + _m.group(1) + "/"
            if (ROOT/"perguntas"/_m.group(1)/"index.html").exists() and _u not in _urls:
                _urls.append(_u)
        _schema = {"@context":"https://schema.org","@type":"ItemList",
                   "name":"Perguntas sobre dinheiro público de MS",
                   "numberOfItems":len(_urls),
                   "itemListElement":[{"@type":"ListItem","position":i+1,"url":BASE+u}
                                      for i,u in enumerate(_urls)]}
        _t = _t.replace("</head>",'<script type="application/ld+json">'
                        +json.dumps(_schema,ensure_ascii=False)+"</script></head>",1)
        _p.write_text(_t,encoding="utf-8"); print("ItemList perguntas",len(_urls))
