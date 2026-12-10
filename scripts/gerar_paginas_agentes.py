#!/usr/bin/env python3
"""Cofre Aberto MS — índices "Prefeitos de MS" (/prefeitos/) e "Vereadores de MS" (/vereadores/) (pedido do dono, 10/12/2026).

Só agentes políticos (prefeito, vice e vereadores), nunca servidor.
  /prefeitos/   79 cidades: prefeito e vice eleitos (TSE 2024, config/prefeitos_tse_2024_ms.json), partido, salário bruto mensal
                quando confirmado na folha da prefeitura (dados/prefeituras/<cidade>.json, com o mês da folha), links para a
                página da prefeitura e para "Quanto ganha o prefeito de <cidade>?".
  /vereadores/  78 câmaras do interior: vagas e eleitos (TSE 2024, dados/camada_basica.json), subsídio quando confirmado na
                folha da câmara (dados/camaras/<cidade>.json), link para a página da câmara. A Câmara de CG tem página própria.
Uso: python3 scripts/gerar_paginas_agentes.py
"""
import json
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gerar_paginas_parlamentares import ANO, DADOS, ROOT, RODAPE, SITE, brl, cabecalho, e  # noqa: E402
from gerar_paginas_municipios import CSS_EXTRA, slug  # noqa: E402

MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
CSS = """.busca{width:100%;max-width:420px;padding:10px 12px;border-radius:10px;border:1px solid var(--border);background:var(--card,transparent);color:inherit;margin:6px 0 14px}
table.lst td small{display:block;color:var(--ink-soft,#9aa3b2);font-size:.78rem}"""
BUSCA = ("<input class=\"busca\" type=\"search\" placeholder=\"buscar por nome ou cidade…\" oninput=\"var q=this.value.normalize('NFD')"
         ".replace(/[\\u0300-\\u036f]/g,'').toLowerCase();document.querySelectorAll('.lst tbody tr').forEach(function(t){t.style.display="
         "t.dataset.n.indexOf(q)>-1?'':'none'})\">")


def J(rel):
    try:
        return json.load(open(DADOS / rel, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def norm(t):
    import unicodedata
    return unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower()


def titulo(n):
    return " ".join(w if w.lower() in ("da", "de", "do", "das", "dos", "e") else w.capitalize() for w in (n or "").lower().split())


def salario_prefeito(sl):
    """(valor, mês) do prefeito na folha mais recente da prefeitura; None se não coletada; "" se coletada sem o prefeito."""
    arq = DADOS / "prefeituras" / f"{sl}.json"
    if not arq.exists():
        return None
    pv = ((J(f"prefeituras/{sl}.json").get("folha") or {}).get("prefeitoVice")) or {}
    if not pv:
        return ""
    ult = max(pv, key=lambda m: int(m))
    p = [x for x in pv[ult] if "VICE" not in str(x.get("cargo") or "").upper() and (x.get("proventos") or 0) > 0]
    return (p[0]["proventos"], MESES[int(ult) - 1]) if p else ""


def breadcrumb(nome, url):
    return {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Início", "item": SITE + "/"},
                                                           {"@type": "ListItem", "position": 2, "name": nome, "item": SITE + url}]}


def prefeitos():
    tse = (json.load(open(ROOT / "config" / "prefeitos_tse_2024_ms.json", encoding="utf-8")).get("municipios") or {})
    perguntas = ROOT / "perguntas"
    linhas, itens = [], []
    for cidade in sorted(tse, key=norm):
        t = tse[cidade]
        sl = slug(cidade)
        p, v = t.get("prefeito") or {}, t.get("vice") or {}
        pag = "/prefeitura-campo-grande/" if sl == "campo-grande" else f"/prefeitura-municipal/{sl}/"
        sal = salario_prefeito(sl)
        if sal:
            s_txt = f"{brl(sal[0])}<small>folha de {sal[1]} de {ANO}</small>"
        elif sal == "":
            s_txt = "<small>não publicado pela prefeitura</small>"
        else:
            s_txt = "<small>folha ainda não coletada pelo site</small>"
        quanto = perguntas / f"quanto-ganha-o-prefeito-de-{sl}" / "index.html"
        links = f"<a href='{pag}'>Prefeitura</a>" + (f" · <a href='/perguntas/quanto-ganha-o-prefeito-de-{sl}/'>Quanto ganha</a>" if quanto.exists() else "")
        n = norm(f"{cidade} {p.get('nome')} {p.get('urna')} {v.get('nome')} {v.get('urna')}")
        linhas.append(f"<tr data-n='{e(n)}'><td><a href='{pag}'>{e(cidade)}</a></td>"
                      f"<td>{e(titulo(p.get('urna') or p.get('nome')))}<small>{e(titulo(p.get('nome')))}</small></td><td>{e(p.get('partido') or '—')}</td>"
                      f"<td>{e(titulo(v.get('urna') or v.get('nome')))}<small>{e(v.get('partido') or '')}</small></td>"
                      f"<td class='num'>{s_txt}</td><td>{links}</td></tr>")
        itens.append({"@type": "ListItem", "position": len(itens) + 1, "name": f"Prefeito(a) de {cidade}: {titulo(p.get('urna') or p.get('nome'))}",
                      "url": SITE + pag})
    url = "/prefeitos/"
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "ItemList", "name": "Prefeitos de MS", "numberOfItems": len(itens), "itemListElement": itens}, breadcrumb("Prefeitos de MS", url)]}
    com = sum(1 for l in linhas if "folha de " in l)
    html = cabecalho(f"Prefeitos de MS em {ANO}: quem são e quanto ganham | Cofre Aberto MS",
                     f"Os prefeitos e vices das {len(linhas)} cidades de Mato Grosso do Sul (eleição de 2024, TSE), com o partido e o salário bruto "
                     f"quando a folha da prefeitura publica.", url, None, jsonld, tipo="website").replace("</style>", CSS_EXTRA + CSS + "</style>", 1) + f"""
<p class="breadcrumb"><a href="/">Início</a> / Prefeitos de MS</p>
<article><h1>Prefeitos de MS em {ANO}: quem são e quanto ganham</h1>
<p>Prefeito e vice eleitos em 2024 nas {len(linhas)} cidades de Mato Grosso do Sul, segundo o TSE (em cidades com eleição suplementar, vale a
mais recente). O salário bruto mensal aparece quando a folha publicada pela prefeitura traz o prefeito ({com} cidades); o mês é o da folha mais
recente. É o resultado da eleição, não necessariamente quem está no cargo hoje.</p>
{BUSCA}
<div class='tabela-wrap'><table class='lst'><thead><tr><th>Cidade</th><th>Prefeito(a)</th><th>Partido</th><th>Vice</th><th class='num'>Salário bruto mensal</th><th>Páginas</th></tr></thead>
<tbody>{''.join(linhas)}</tbody></table></div>
<p class="aviso">Fontes: TSE (resultado da eleição de 2024) e folha de pagamento do portal de transparência de cada prefeitura. Veja também os
<a href="/vereadores/">vereadores de MS</a>.</p></article>""" + RODAPE
    return url, html, len(linhas)


def vereadores():
    cb = J("camada_basica.json").get("municipios") or {}
    linhas, itens = [], []
    for r in sorted(cb.values(), key=lambda r: norm(r.get("cidade"))):
        cidade = r.get("cidade") or ""
        sl = slug(cidade)
        if sl == "campo-grande":
            continue
        t = r.get("tse") or {}
        d = J(f"camaras/{sl}.json")
        subs = [(v.get("subsidioMensal"), v.get("referenciaFolha")) for v in d.get("vereadores") or [] if (v.get("subsidioMensal") or 0) > 0]
        if subs:
            (val, ref), _ = Counter(subs).most_common(1)[0]
            mes = (ref or "").split("-")[-1].strip().lower()
            s_txt = f"{brl(val)}<small>{e(('folha de ' + mes) if mes else 'folha da câmara')}</small>"
        else:
            s_txt = "<small>não confirmado na folha</small>" if d else "<small>portal da câmara ainda não coletado</small>"
        nomes = ", ".join(titulo(x.get("urna") or x.get("nome")) for x in t.get("eleitos") or [])
        pag = f"/camara-municipal/{sl}/"
        linhas.append(f"<tr data-n='{e(norm(cidade + ' ' + ' '.join((x.get('urna') or '') + ' ' + (x.get('nome') or '') for x in t.get('eleitos') or [])))}'>"
                      f"<td><a href='{pag}'>{e(cidade)}</a></td><td class='num'>{t.get('vagas') or '—'}</td>"
                      f"<td><small style='display:inline'>{e(nomes) or '—'}</small></td><td class='num'>{s_txt}</td></tr>")
        itens.append({"@type": "ListItem", "position": len(itens) + 1, "name": f"Câmara Municipal de {cidade}", "url": SITE + pag})
    url = "/vereadores/"
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "ItemList", "name": "Vereadores de MS", "numberOfItems": len(itens), "itemListElement": itens}, breadcrumb("Vereadores de MS", url)]}
    html = cabecalho(f"Vereadores de MS em {ANO}: quem são e quanto ganham | Cofre Aberto MS",
                     f"Os vereadores eleitos em 2024 nas {len(linhas)} câmaras do interior de Mato Grosso do Sul (TSE), com o número de vagas e o "
                     f"subsídio quando a folha da câmara publica.", url, None, jsonld, tipo="website").replace("</style>", CSS_EXTRA + CSS + "</style>", 1) + f"""
<p class="breadcrumb"><a href="/">Início</a> / Vereadores de MS</p>
<article><h1>Vereadores de MS em {ANO}: quem são e quanto ganham</h1>
<p>Vereadores eleitos em 2024 nas {len(linhas)} câmaras do interior de Mato Grosso do Sul, segundo o TSE, com o número de vagas de cada câmara.
O subsídio mensal aparece quando a folha publicada pela câmara traz os vereadores (vale o valor mais comum na folha mais recente).
A Câmara de Campo Grande tem <a href="/vereadores-campo-grande.html">página própria</a>. É o resultado da eleição; quem assumiu depois
(suplente) aparece na página de cada câmara.</p>
{BUSCA}
<div class='tabela-wrap'><table class='lst'><thead><tr><th>Câmara</th><th class='num'>Vagas</th><th>Eleitos em 2024 (TSE)</th><th class='num'>Subsídio mensal</th></tr></thead>
<tbody>{''.join(linhas)}</tbody></table></div>
<p class="aviso">Fontes: TSE (resultado da eleição de 2024) e folha de pagamento do portal de transparência de cada câmara. Veja também os
<a href="/prefeitos/">prefeitos de MS</a>.</p></article>""" + RODAPE
    return url, html, len(linhas)


def main():
    for f in (prefeitos, vereadores):
        url, html, n = f()
        arq = ROOT / url.strip("/") / "index.html"
        arq.parent.mkdir(exist_ok=True)
        if not arq.exists() or arq.read_text(encoding="utf-8") != html:
            arq.write_text(html, encoding="utf-8")
        print(f"✅ {url}: {n} linhas")


if __name__ == "__main__":
    main()
