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
from gerar_paginas_municipios import CSS_EXTRA, slug
import bloco_diogrande  # decretos de crédito do DIOGRANDE na página da prefeita de CG (17/12/2026)  # noqa: E402
import bloco_emendas_vereadores as bev  # emendas impositivas do interior (15/12/2026)  # noqa: E402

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
    """18/12/2026 (prévia aprovada pelo dono): /prefeitos/ redireciona para /prefeitura-municipal/
    ("Prefeituras MS", as 79 com todos os dados); o primeiro escalão tem página própria."""
    html = ("<!doctype html><html lang=\"pt-BR\"><head><meta charset=\"utf-8\">"
            "<title>Prefeituras de MS | Cofre Aberto MS</title>"
            f"<link rel=\"canonical\" href=\"{SITE}/prefeitura-municipal/\">"
            "<meta http-equiv=\"refresh\" content=\"0; url=/prefeitura-municipal/\"></head>"
            "<body><p>Esta página mudou para <a href=\"/prefeitura-municipal/\">Prefeituras de MS</a>.</p>"
            "<script>location.replace('/prefeitura-municipal/')</script></body></html>")
    return "/prefeitos/", html, 0


def _secretarios(sl):
    """(mês, [secretários]) da folha mais recente; prefeito e vice fora (página só do escalão)."""
    esc = ((J(f"prefeituras/{sl}.json").get("folha") or {}).get("primeiroEscalao") or {})
    meses = [m for m in esc if str(m)[:2].isdigit()]
    if not meses:
        return None, []
    ult = max(meses, key=lambda m: int(str(m)[:2]))
    sec = [x for x in esc[ult] if "PREFEIT" not in str(x.get("cargo") or "").upper()]
    return ult, sec


def primeiro_escalao():
    """18/12/2026 (prévia aprovada pelo dono): só secretários titulares das 79 prefeituras
    (Campo Grande: os 17 cargos AGP-1); cidade sem secretário na folha fica não verificada, com motivo."""
    tse = (json.load(open(ROOT / "config" / "prefeitos_tse_2024_ms.json", encoding="utf-8")).get("municipios") or {})
    linhas, faltam, total, com = [], [], 0, 0
    for cidade in sorted(tse, key=norm):
        sl = slug(cidade)
        pag = "/prefeitura-campo-grande/" if sl == "campo-grande" else f"/prefeitura-municipal/{sl}/"
        if sl == "campo-grande":
            cg = J("prefeitura_primeiro_escalao.json")
            sec = [x for x in cg.get("itens") or [] if "PREFEIT" not in str(x.get("cargo") or "").upper()]
            mes = (cg.get("competencia") or "").split("-")[-1]
            mes_txt = f"{MESES[int(mes) - 1]} de {ANO} · AGP-1" if mes.isdigit() else "AGP-1"
        else:
            ult, sec = _secretarios(sl)
            mes_txt = f"folha de {MESES[int(str(ult)[:2]) - 1]} de {ANO}" if ult else ""
        if not sec:
            faltam.append(cidade)
            linhas.append(f"<tr data-n='{e(norm(cidade))}'><td><a href='{pag}'>{e(cidade)}</a></td>"
                          "<td colspan='3'><small>não verificado — a folha publicada pela prefeitura não traz "
                          "os secretários separados (ou o portal ainda não foi coletado em detalhe)</small></td></tr>")
            continue
        com += 1
        total += len(sec)
        for x in sorted(sec, key=lambda x: norm(x.get("nome"))):
            if x.get("proventos"):
                bruto = f"{brl(x['proventos'])}<small>líquido {brl(x['liquido'])}</small>" if x.get("liquido") else brl(x["proventos"])
            elif x.get("liquido"):
                bruto = f"<small>não verificado</small><small>líquido publicado {brl(x['liquido'])}</small>"
            else:
                bruto = "<small>não verificado</small>"
            n = norm(f"{cidade} {x.get('nome')} {x.get('cargo')} {x.get('orgao')}")
            linhas.append(f"<tr data-n='{e(n)}'><td><a href='{pag}#primeiro-escalao'>{e(cidade)}</a><small>{e(mes_txt)}</small></td>"
                          f"<td>{e(titulo(x.get('nome')))}</td><td>{e(titulo(x.get('cargo')))}<small>{e(titulo(x.get('orgao')))}</small></td>"
                          f"<td class='num'>{bruto}</td></tr>")
    url = "/primeiro-escalao-prefeituras/"
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "name": "Primeiro escalão das prefeituras de MS", "url": SITE + url},
        breadcrumb("Primeiro escalão prefeituras", url)]}
    html = cabecalho(f"Primeiro escalão das prefeituras de MS em {ANO}: secretários e salários | Cofre Aberto MS",
                     f"Os secretários titulares das prefeituras de Mato Grosso do Sul na folha mais recente de cada uma "
                     f"({total} cargos em {com} cidades; {len(faltam)} não verificadas, com o motivo).",
                     url, None, jsonld, tipo="website").replace("</style>", CSS_EXTRA + CSS + "</style>", 1) + f"""
<p class="breadcrumb"><a href="/">Início</a> / Primeiro escalão prefeituras</p>
<article><h1>Primeiro escalão das prefeituras: secretários</h1>
<p>Só secretários titulares, na folha mais recente publicada por cada prefeitura. Em Campo Grande, os 17 cargos AGP-1
(secretários, diretores-presidentes e procuradora-geral). Prefeito e vice não se repetem aqui: ficam em
<a href="/prefeitura-municipal/">Prefeituras MS</a>, com todos os dados de cada cidade.</p>
<p><b>{total} cargos identificados</b> em {com} das {len(tse)} cidades. Nas {len(faltam)} restantes
({e(", ".join(faltam))}), o primeiro escalão fica <b>não verificado</b>, com o motivo na tabela. Onde a folha só
publica o líquido, o bruto consta não verificado e o líquido aparece como publicado.</p>
{BUSCA}
<div class='tabela-wrap'><table class='lst'><thead><tr><th>Cidade</th><th>Secretário(a)</th><th>Cargo / pasta</th><th class='num'>Bruto mensal</th></tr></thead>
<tbody>{''.join(linhas)}</tbody></table></div>
<p class="aviso">Fonte: folha de pagamento do portal de transparência de cada prefeitura (Campo Grande: consulta
oficial SIG). Veja também <a href="/prefeitura-municipal/">todos os dados de cada prefeitura</a>.</p></article>""" + RODAPE
    return url, html, total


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
        nomes = ", ".join(f"<a href='/vereador/{sl}-{slug(x.get('urna') or x.get('nome'))}/'>{e(titulo(x.get('urna') or x.get('nome')))}</a>" for x in t.get("eleitos") or [])
        pag = f"/camara-municipal/{sl}/"
        linhas.append(f"<tr data-n='{e(norm(cidade + ' ' + ' '.join((x.get('urna') or '') + ' ' + (x.get('nome') or '') for x in t.get('eleitos') or [])))}'>"
                      f"<td><a href='{pag}'>{e(cidade)}</a></td><td class='num'>{t.get('vagas') or '—'}</td>"
                      f"<td><small style='display:inline'>{nomes or '—'}</small></td><td class='num'>{s_txt}</td></tr>")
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
<a href="/prefeitura-municipal/">prefeituras de MS</a>.</p></article>""" + RODAPE
    return url, html, len(linhas)



def _pagina_agente(url, titulo_pag, desc, breadcrumb_nome, corpo):
    jsonld = {"@context": "https://schema.org", "@graph": [breadcrumb(breadcrumb_nome, url)]}
    html = cabecalho(titulo_pag, desc, url, None, jsonld, tipo="website").replace(
        "</style>", CSS_EXTRA + CSS + "</style>", 1) + corpo + RODAPE
    arq = ROOT / url.strip("/") / "index.html"
    arq.parent.mkdir(parents=True, exist_ok=True)
    if not arq.exists() or arq.read_text(encoding="utf-8") != html:
        arq.write_text(html, encoding="utf-8")
    return url


def individuais():
    """14/12/2026 (Bloco 4): página individual de cada prefeito (79, /prefeito/<cidade>/)
    e de cada vereador eleito do interior (820, /vereador/<cidade>-<urna>/; Campo Grande
    já tem as suas). Só dado público do cargo: TSE 2024, salário/subsídio da folha quando
    confirmado, diárias e CEAP quando a câmara detalhada publica. Sem contato pessoal."""
    tse_p = (json.load(open(ROOT / "config" / "prefeitos_tse_2024_ms.json", encoding="utf-8")).get("municipios") or {})
    tse_v = (json.load(open(ROOT / "config" / "vereadores_tse_2024_ms.json", encoding="utf-8")).get("municipios") or {})
    n_pref = n_ver = 0
    indice = {"prefeitos": [], "vereadores": []}
    for cidade in sorted(tse_p, key=norm):
        sl = slug(cidade)
        t = tse_p[cidade]
        p, v = t.get("prefeito") or {}, t.get("vice") or {}
        nome = titulo(p.get("urna") or p.get("nome"))
        pag_pref = "/prefeitura-campo-grande/" if sl == "campo-grande" else f"/prefeitura-municipal/{sl}/"
        pag_cam = "/vereadores-campo-grande.html" if sl == "campo-grande" else f"/camara-municipal/{sl}/"
        sal = salario_prefeito(sl)
        if sal:
            s_txt = f"{brl(sal[0])} brutos por mês (folha de {sal[1]} de {ANO}, portal da prefeitura)"
        elif sal == "":
            s_txt = "não verificado — a folha publicada pela prefeitura não traz o prefeito separado"
        else:
            s_txt = "não verificado — folha da prefeitura ainda não coletada pelo site"
        d = J(f"prefeituras/{sl}.json")
        desp = d.get("despesas") or {}
        total = (f"<p>A <a href='{pag_pref}'>Prefeitura de {e(cidade)}</a> pagou "
                 f"<b>{brl(desp['totalPago'])}</b> em {ANO} nos empenhos coletados do portal oficial "
                 f"(última coleta: {e(d.get('ultimaAtualizacao') or 'não verificado')}).</p>"
                 if desp.get("totalPago") else
                 f"<p>As despesas da <a href='{pag_pref}'>Prefeitura de {e(cidade)}</a> ainda não foram "
                 "coletadas em detalhe pelo site (não verificado); a página da prefeitura traz a camada "
                 "básica oficial.</p>")
        quanto = ROOT / "perguntas" / f"quanto-ganha-o-prefeito-de-{sl}" / "index.html"
        corpo = f"""
<p class="breadcrumb"><a href="/">Início</a> / <a href="/prefeitura-municipal/">Prefeituras de MS</a> / {e(cidade)}</p>
<article><h1>{e(nome)}, prefeito(a) de {e(cidade)} (MS)</h1>
<p><b>{e(titulo(p.get('nome')))}</b> ({e(p.get('partido') or 'partido não verificado')}) foi eleito(a) prefeito(a) de
<a href="/municipio/{sl}/">{e(cidade)}</a> na eleição de 2024, segundo o TSE. Vice: {e(titulo(v.get('urna') or v.get('nome')))}
({e(v.get('partido') or '—')}). É o resultado da eleição, não necessariamente quem está no cargo hoje.</p>
<p><b>Salário:</b> {e(s_txt)}.</p>
{total}
{bloco_diogrande.do_prefeito() if sl == 'campo-grande' else ''}
<p>Veja também: <a href="{pag_pref}">Prefeitura de {e(cidade)}</a> ·
<a href="{pag_cam}">Câmara de {e(cidade)}</a> ·
<a href="/municipio/{sl}/">Município de {e(cidade)}</a>{f" · <a href='/perguntas/quanto-ganha-o-prefeito-de-{sl}/'>Quanto ganha o prefeito de {e(cidade)}</a>" if quanto.exists() else ""} ·
<a href="/prefeitura-municipal/">Todas as prefeituras de MS</a></p>
<p class="aviso">Fontes: TSE (eleição de 2024) e portal de transparência da prefeitura. Valor que a fonte não
publica fica como não verificado, com o motivo.</p></article>"""
        _pagina_agente(f"/prefeito/{sl}/",
                       f"{nome}, prefeito(a) de {cidade} (MS): salário e despesas | Cofre Aberto MS",
                       f"{nome} ({p.get('partido') or ''}), prefeito(a) eleito(a) de {cidade} em 2024 (TSE): "
                       f"salário na folha da prefeitura e quanto a prefeitura pagou em {ANO}.",
                       f"Prefeito(a) de {cidade}", corpo)
        indice["prefeitos"].append({"nome": nome, "cidade": cidade, "url": f"/prefeito/{sl}/"})
        n_pref += 1
    for cidade in sorted(tse_v, key=norm):
        sl = slug(cidade)
        if sl == "campo-grande":
            continue  # CG já tem página individual própria
        d = J(f"camaras/{sl}.json")
        na_folha = {norm(x.get("nome")): x for x in d.get("vereadores") or []}
        for x in (tse_v[cidade].get("eleitos") or []):
            urna = titulo(x.get("urna") or x.get("nome"))
            url = f"/vereador/{sl}-{slug(x.get('urna') or x.get('nome'))}/"
            f = na_folha.get(norm(x.get("nome"))) or {}
            partes = []
            if (f.get("subsidioMensal") or 0) > 0:
                partes.append(f"<p><b>Subsídio:</b> {brl(f['subsidioMensal'])} brutos por mês "
                              f"(folha da câmara, {e(f.get('referenciaFolha') or 'mês não verificado')}).</p>")
            elif d:
                partes.append("<p><b>Subsídio:</b> não verificado — a folha publicada pela câmara não traz "
                              "o subsídio deste vereador separado.</p>")
            else:
                partes.append("<p><b>Subsídio:</b> não verificado — portal da câmara ainda não coletado "
                              "em detalhe pelo site.</p>")
            if f.get("numDiarias2026") is not None:
                partes.append(f"<p><b>Diárias em {ANO}:</b> {brl(f.get('totalDiarias2026') or 0)} em "
                              f"{f.get('numDiarias2026') or 0} diária(s), no portal da câmara.</p>")
            ceap = f.get("ceap") if isinstance(f.get("ceap"), dict) else {}
            if ceap.get("totalPago"):
                partes.append(f"<p><b>Verba indenizatória (CEAP) em {ANO}:</b> {brl(ceap['totalPago'])} pagos "
                              "em empenhos de indenização no portal da câmara (não são as notas fiscais "
                              "individuais; onde a câmara não publica a prestação, ela fica não verificada).</p>")
            corpo = f"""
<p class="breadcrumb"><a href="/">Início</a> / <a href="/vereadores/">Vereadores de MS</a> / {e(cidade)}</p>
<article><h1>{e(urna)}, vereador(a) de {e(cidade)} (MS)</h1>
<p><b>{e(titulo(x.get('nome')))}</b> ({e(x.get('partido') or 'partido não verificado')}) foi eleito(a) vereador(a) de
<a href="/municipio/{sl}/">{e(cidade)}</a> na eleição de 2024, segundo o TSE. É o resultado da eleição; quem assumiu
depois (suplente) aparece na página da câmara.</p>
{''.join(partes)}{bev.bloco_interior(sl, x.get('nome') or '') or bev.bloco_interior(sl, urna)}
<p>Veja também: <a href="/camara-municipal/{sl}/">Câmara de {e(cidade)}</a> ·
<a href="/prefeitura-municipal/{sl}/">Prefeitura de {e(cidade)}</a> ·
<a href="/municipio/{sl}/">Município de {e(cidade)}</a> ·
<a href="/vereadores/">Todos os vereadores de MS</a></p>
<p class="aviso">Fontes: TSE (eleição de 2024) e portal de transparência da câmara. Valor que a fonte não
publica fica como não verificado, com o motivo.</p></article>"""
            _pagina_agente(url,
                           f"{urna}, vereador(a) de {cidade} (MS): subsídio e diárias | Cofre Aberto MS",
                           f"{urna} ({x.get('partido') or ''}), vereador(a) eleito(a) de {cidade} em 2024 (TSE): "
                           f"subsídio na folha da câmara e diárias em {ANO}.",
                           f"Vereador(a) de {cidade}", corpo)
            indice["vereadores"].append({"nome": urna, "cidade": cidade, "url": url})
            n_ver += 1
    (DADOS / "agentes_index.json").write_text(json.dumps(indice, ensure_ascii=False), encoding="utf-8")
    print(f"✅ páginas individuais: {n_pref} prefeitos, {n_ver} vereadores do interior")
    return n_pref, n_ver


def main():
    individuais()
    for f in (prefeitos, primeiro_escalao, vereadores):
        url, html, n = f()
        arq = ROOT / url.strip("/") / "index.html"
        arq.parent.mkdir(exist_ok=True)
        if not arq.exists() or arq.read_text(encoding="utf-8") != html:
            arq.write_text(html, encoding="utf-8")
        print(f"✅ {url}: {n} linhas")


if __name__ == "__main__":
    main()
