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
