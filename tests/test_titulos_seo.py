#!/usr/bin/env python3
"""Títulos e descrições das páginas de pergunta e do STF (04/12/2026): o número principal do título e da descrição é o
mesmo dos arquivos de dados, e a descrição cita a fonte. Recalcula cada número do JSON, sem usar o gerador."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE_URL = "https://cofreabertoms.com.br"
J = lambda n: json.load(open(ROOT / "dados" / n, encoding="utf-8"))
erros, oks = [], 0


def brl(v):
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def meta(url):
    t = (ROOT / url.strip("/") / "index.html").read_text(encoding="utf-8")
    tit = re.search(r"<title>([^<]*)</title>", t).group(1)
    desc = re.search(r'<meta name="description" content="([^"]*)"', t).group(1)
    return tit.replace("&amp;", "&"), desc.replace("&amp;", "&")


def confere(url, numero, nome):
    global oks
    tit, desc = meta(url)
    for onde, txt in (("título", tit), ("descrição", desc)):
        if numero not in txt:
            erros.append(f"{url}: {nome} {numero} não está no {onde} (\"{txt}\")")
        else:
            oks += 1
    if "Fonte:" not in desc:
        erros.append(f"{url}: descrição sem a fonte (\"{desc}\")")
    else:
        oks += 1


ss = J("supersalarios.json")
teto = ss["teto"]
confere("/salario-ministros-stf/", brl(teto), "subsídio do STF")
confere("/perguntas/quanto-ganha-um-deputado-federal/", brl(float(J("deputados_federais_ms.json")["deputados"][0]["salarioBase"])), "salário")
confere("/perguntas/quanto-ganha-um-deputado-estadual-de-ms/", brl(float(J("deputados_estaduais_ms.json")["vereadores"][0]["salarioBase"])), "salário")
st = J("stf.json")
confere("/perguntas/quanto-ganha-um-senador/", brl(st.get("subsidio") or teto), "salário")
gov = next(p for p in J("governo_ms.json")["primeiroEscalao"]["pessoas"] if p["cargo"] == "GOVERNADOR")
confere("/perguntas/quanto-ganha-o-governador-de-ms/", brl(gov["bruto"]), "bruto")
n = f"{ss.get('liquidoAcimaTeto') or 0:,}".replace(",", ".")
confere("/perguntas/o-que-e-supersalario-e-teto-constitucional/", n, "pessoas acima do teto")

# dados estruturados (04/12/2026): FAQPage com dateModified e BreadcrumbList nas páginas de pergunta, do STF e dos vereadores de CG
for f in [ROOT / "salario-ministros-stf/index.html", ROOT / "camara-municipal/campo-grande/index.html"] + sorted((ROOT / "perguntas").glob("*/index.html")):
    t = f.read_text(encoding="utf-8")
    if 'http-equiv="refresh"' in t:
        continue
    tipos, dm = [], None
    for bloco in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', t, re.S):
        j = json.loads(bloco)
        for x in j.get("@graph", [j]):
            tipos.append(x.get("@type"))
            dm = dm or x.get("dateModified")
    falta = [x for x in ("FAQPage", "BreadcrumbList") if x not in tipos] + ([] if dm else ["dateModified"])
    if falta:
        erros.append(f"{f.relative_to(ROOT)}: dados estruturados sem {', '.join(falta)}")
    else:
        oks += 1

# páginas "Quanto ganha um vereador de <cidade>?" (04/12/2026): todo valor do título está na folha da câmara nos dados
for f in sorted((ROOT / "perguntas").glob("quanto-ganha-um-vereador-de-*/index.html")):
    sl = f.parent.name.removeprefix("quanto-ganha-um-vereador-de-")
    if sl == "campo-grande":
        continue
    c = json.load(open(ROOT / "dados" / "camaras" / f"{sl}.json", encoding="utf-8"))
    folha = {brl(float(v["subsidioMensal"])) for v in c.get("vereadores") or [] if v.get("subsidioMensal") and v.get("referenciaFolha")}
    tit, desc = meta(f"/perguntas/{f.parent.name}/")
    vals = re.findall(r"R\$ [\d.]+,\d{2}", tit)
    if not folha:  # 05/12/2026: folha sem subsídio nesta coleta → página sem valor, com "não verificado" e o motivo
        corpo = f.read_text(encoding="utf-8")
        if vals or "R$" in desc or "Não verificado" not in corpo or "Fonte:" not in desc:
            erros.append(f"{f.parent.name}: folha sem subsídio nos dados, mas a página não está como não verificado ({vals})")
        else:
            oks += 1
        continue
    if not vals or any(v not in folha for v in vals) or "Fonte:" not in desc:
        erros.append(f"{f.parent.name}: título {vals} fora da folha {sorted(folha)} ou descrição sem fonte")
    else:
        oks += 1

# /llms.txt (10/12/2026): publicado, com as bases, a metodologia e a licença (dados CC BY 4.0; código e textos reservados)
llms = (ROOT / "llms.txt").read_text(encoding="utf-8") if (ROOT / "llms.txt").exists() else ""
site_txt = (ROOT / ".github" / "site.txt").read_text(encoding="utf-8").split()
for trecho in ("# Cofre Aberto MS", "CC BY 4.0", "todos os direitos reservados", "ICP", "PNCP", "não verificado"):
    if trecho not in llms:
        erros.append(f"llms.txt sem \"{trecho}\"")
    else:
        oks += 1
if "llms.txt" not in site_txt:
    erros.append("llms.txt fora da lista de publicação (.github/site.txt)")
if "MIT" in llms.split():
    erros.append("llms.txt cita licença MIT")

# capa (10/12/2026): busca pelo nome — descrição começa por "Cofre Aberto MS" e cabe no resultado; WebSite + Organization
capa = (ROOT / "index.html").read_text(encoding="utf-8")
desc_capa = re.search(r'<meta name="description" content="([^"]*)"', capa).group(1)
if not desc_capa.startswith("Cofre Aberto MS") or len(desc_capa) > 160:
    erros.append(f"capa: descrição deve começar por \"Cofre Aberto MS\" e ter até 160 caracteres ({len(desc_capa)})")
else:
    oks += 1
g = []
for bloco in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', capa, re.S):
    j = json.loads(bloco)
    g += j.get("@graph", [j])
tipos_capa = {x.get("@type"): x for x in g}
org, web, sec = tipos_capa.get("Organization") or {}, tipos_capa.get("WebSite") or {}, tipos_capa.get("ItemList") or {}
if not (org.get("logo") and org.get("sameAs") and web.get("url") and len(sec.get("itemListElement") or []) >= 8):
    erros.append("capa: dados estruturados sem Organization (logo, sameAs), WebSite ou lista das seções principais")
else:
    for it in sec["itemListElement"]:
        cam = it["url"].replace(SITE_URL, "")
        alvo = ROOT / cam.strip("/")
        if not (alvo.is_file() or (alvo / "index.html").is_file()):
            erros.append(f"capa: seção {it['name']} aponta para página que não existe ({cam})")
    oks += 1

# snippets de 26/12/2026 (aprovados pelo dono em 26/12/2026): título até 60 e descrição até 155 caracteres nas páginas de
# muita impressão e CTR baixo e nas famílias (artista, empresa, prefeito); FAQPage onde a proposta pôs
import html as _html


def _ld_tipos(texto):
    out = []
    for bloco in re.findall(r'<script type="application/ld\+json"[^>]*>(.*?)</script>', texto, re.S):
        j = json.loads(bloco)
        out += [x.get("@type") for x in j.get("@graph", [j])]
    return out


_snip = ["/salario-ministros-stf/", "/perguntas/quanto-ganha-um-deputado-federal/", "/perguntas/quanto-ganha-um-senador/",
         "/perguntas/o-que-e-supersalario-e-teto-constitucional/", "/cache/", "/shows-pagos-com-dinheiro-publico-ms/",
         "/confiabilidade/doems/", "/diario-oficial-estado-ms/"]
_familias = sorted(p for d in ("cache", "empresa", "prefeito") for p in (ROOT / d).glob("*/index.html"))
for arq in [ROOT / u.strip("/") / "index.html" for u in _snip] + _familias:
    if not arq.exists():
        erros.append(f"{arq.relative_to(ROOT)}: página não existe")
        continue
    tx = arq.read_text(encoding="utf-8")
    if 'http-equiv="refresh"' in tx:
        continue
    tit = _html.unescape(re.search(r"<title>([^<]*)</title>", tx).group(1))
    desc = _html.unescape(re.search(r'<meta name="description" content="([^"]*)"', tx).group(1))
    if len(tit) > 60 or len(desc) > 155:
        erros.append(f"{arq.relative_to(ROOT)}: título com {len(tit)} (máx. 60) ou descrição com {len(desc)} caracteres (máx. 155)")
    else:
        oks += 1
for u in ("/cache/", "/shows-pagos-com-dinheiro-publico-ms/", "/diario-oficial-estado-ms/", "/empresa/06628333/", "/prefeito/ivinhema/"):
    arq = ROOT / u.strip("/") / "index.html"
    if arq.exists() and "FAQPage" not in _ld_tipos(arq.read_text(encoding="utf-8")):
        erros.append(f"{u}: sem FAQPage nos dados estruturados")
    else:
        oks += 1

for x in erros:
    print("❌", x)
print(f"{'✅' if not erros else '❌'} títulos e descrições (perguntas e STF): {oks} conferências OK · {len(erros)} erro(s)")
sys.exit(1 if erros else 0)
