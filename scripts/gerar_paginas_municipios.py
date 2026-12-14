#!/usr/bin/env python3
"""
Cofre Aberto MS — Página de cada município de MS: /municipio/<slug>/

Junta, para cada um dos 79 municípios:
  - emendas parlamentares pagas no ano (dados/emendas_municipios.json): total,
    de quem (com link para a página do parlamentar de MS), por tipo e quem recebeu
  - Emendas Pix (transferências especiais) pagas no ano e quem mandou
  - transferências da União no ano (dados/transferencias_uniao_ms.json → municipio)

Gera /municipio/<slug>/index.html, o índice /municipio/, dados/municipios_index.json
(o sitemap é montado por gerar_sitemap.py). Roda depois de gerar_paginas_orgaos.py.
"""

import json, re, unicodedata

from cartoes import cartao  # noqa: E402
from gerar_paginas_parlamentares import (ANO, DADOS, HOJE, ROOT, RODAPE, SITE, brl, cabecalho, compacto, data_br, e,  # noqa: E402
                                         escreve_se_mudou, milhar)

PASTA = ROOT / "municipio"
CSS_EXTRA = """
.lst td:first-child a{color:var(--ink);font-weight:600}
.busca{width:100%;padding:10px 14px;margin:6px 0 16px;border:1px solid var(--border);border-radius:9px;background:var(--surface-2);color:var(--ink);font-size:.9rem}
.barras{display:flex;flex-direction:column;gap:8px;margin:10px 0 4px}
.barra{display:grid;grid-template-columns:minmax(90px,200px) 1fr auto;gap:10px;align-items:center;font-size:.84rem}
.barra .t{height:8px;border-radius:4px;background:var(--surface-2);overflow:hidden}
.barra .f{height:100%;border-radius:4px;background:linear-gradient(90deg,#c98500,#f5c842)}
.barra .v{font-variant-numeric:tabular-nums;white-space:nowrap}
.citar{overflow-wrap:anywhere}
"""
CSS_MAPA = """
.mapa-ms{margin:6px 0 22px}
.mapa-ms .ctl{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center;margin-bottom:10px}
.mapa-ms select{background:var(--surface-2);color:var(--ink);border:1px solid var(--border);border-radius:9px;padding:8px 10px;font:600 .84rem Inter,sans-serif;max-width:100%}
.mapa-ms .modo{display:inline-flex;border:1px solid var(--border);border-radius:9px;overflow:hidden}
.mapa-ms .modo button{background:var(--surface-2);color:var(--ink-soft);border:0;padding:8px 12px;font:600 .8rem Inter,sans-serif;cursor:pointer}
.mapa-ms .modo button[aria-pressed=true]{background:var(--accent-btn);color:#fff}
.mapa-ms .desc{font-size:.8rem;margin:0 0 8px;max-width:none}
.mapa-ms .tela{position:relative}
.mapa-ms svg{width:100%;height:auto;display:block;max-height:560px}
.mapa-ms path{stroke:var(--surface);stroke-width:.8;stroke-linejoin:round;cursor:pointer;fill-rule:evenodd}
.mapa-ms svg a{-webkit-tap-highlight-color:transparent;outline:none}
.mapa-ms a.ativo path,.mapa-ms a:hover path{stroke:#f0f3fa;stroke-width:1.6}
.mapa-ms .dica{position:absolute;pointer-events:none;background:#000c;border:1px solid var(--border);border-radius:8px;padding:6px 10px;font-size:.8rem;color:var(--ink);white-space:nowrap;transform:translate(-50%,calc(-100% - 10px));display:none;z-index:2}
.mapa-ms .dica b{display:block;font-family:"Sora",sans-serif}.mapa-ms .dica small{color:var(--ink-soft)}
.mapa-ms .legenda{display:flex;flex-wrap:wrap;gap:6px 12px;font-size:.74rem;color:var(--ink-soft);margin:10px 0 4px}
.mapa-ms .legenda span{display:inline-flex;align-items:center;gap:5px}.mapa-ms .legenda i{width:14px;height:14px;border-radius:3px;display:inline-block}
.mapa-ms .mapa-det{border-top:1px solid var(--border);margin-top:10px;padding-top:10px;font-size:.82rem}.mapa-ms .mapa-det summary{color:var(--ink);font-weight:600}
.mapa-ms ol{columns:3 190px;gap:18px;font-size:.8rem;line-height:1.75;margin:8px 0 0;padding-left:2.2em}
.mapa-ms ol a{color:var(--ink)}.mapa-ms ol a:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:3px}
.mapa-ms ol span{color:var(--ink-caption);margin-left:4px;font-variant-numeric:tabular-nums}
.mapa-ms .fonte{font-size:.72rem;color:var(--ink-caption);margin:10px 0 0;max-width:none}
"""


def carregar(nome):
    try:
        return json.load(open(DADOS / nome, encoding="utf-8"))
    except Exception:
        return {}


def slug(t):
    t = unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def chave(t):
    return re.sub(r"[^A-Z]", "", unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().upper())


def tabela(cab, linhas):
    th = "".join(f"<th{' class=num' if c.startswith('#') else ''}>{e(c.lstrip('#'))}</th>" for c in cab)
    return f"<div class='tabela-wrap'><table><thead><tr>{th}</tr></thead><tbody>{''.join(linhas)}</tbody></table></div>"


def barras(itens):
    mx = max((v for _, v in itens), default=0) or 1
    return "<div class='barras'>" + "".join(
        f"<div class='barra'><span>{e(n)}</span><div class='t'><div class='f' style='width:{v / mx * 100:.1f}%'></div></div>"
        f"<span class='v'>{compacto(v)}</span></div>" for n, v in itens) + "</div>"


CSS_VOLTAR = """
.voltar{display:inline-flex;align-items:center;gap:6px;margin:18px 0 0;padding:8px 14px;border:1px solid var(--border);border-radius:9px;background:var(--surface);color:var(--ink)!important;font-weight:600;font-size:.86rem;text-decoration:none!important}
.voltar:hover{border-color:var(--accent)}
.voltar+.breadcrumb{padding-top:12px}
"""


def voltar(padrao):
    """Botão "← Voltar" do topo das páginas de cidade e de câmara: se a pessoa veio de uma página do próprio site
    (o mapa, a lista, o painel), volta para onde estava (history.back); senão, leva para `padrao`."""
    # (num onclick escrito no HTML, "URL" seria document.URL, um texto: por isso a comparação é por prefixo, sem new URL)
    return (f'<a class="voltar" href="{padrao}" onclick="if(document.referrer.indexOf(location.origin+\'/\')===0'
            f'&amp;&amp;history.length&gt;1){{history.back();return false}}">← Voltar</a>')


CORES_MAPA = ["#1757ac", "#2370cd", "#338ced", "#6aabf1", "#b6d5f8"]  # azul sequencial (menos → mais)
COR_SEM_DADO = "#3a4050"


def mapa_html(ind, defs):
    """Card do mapa dos 79 municípios (malha do IBGE salva em dados/ibge_ms.json).
    ind: {chave(nome): {indicador: valor}}; defs: [(id, rótulo, descrição)]."""
    ib = carregar("ibge_ms.json")
    if not ib.get("municipios"):
        return ""
    muns, paths = [], []
    for m in ib["municipios"]:
        sl = slug(m["nome"])
        v = ind.get(chave(m["nome"]), {})
        muns.append({"n": m["nome"], "s": sl, "p": m.get("populacao"), "v": {k: round(v[k], 2) for k, _, _ in defs if v.get(k)}})
        paths.append(f"<a href='/municipio/{sl}/' tabindex='-1' data-i='{len(paths)}'><path d='{m['d']}'/></a>")
    opcoes = "".join(f"<option value='{k}'>{e(r)}</option>" for k, r, _ in defs)
    dados = json.dumps({"m": muns, "d": {k: d for k, _, d in defs}, "c": CORES_MAPA}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return f"""<h2>Mapa dos municípios</h2>
<div class="graf mapa-ms" id="mapa-ms">
<div class="ctl"><label class="sr" for="mapa-ind" style="position:absolute;left:-9999px">Indicador</label><select id="mapa-ind">{opcoes}</select>
<span class="modo" role="group" aria-label="Valor"><button type="button" data-m="total" aria-pressed="true">Total</button><button type="button" data-m="hab" aria-pressed="false">Por habitante</button></span></div>
<p class="desc" id="mapa-desc"></p>
<div class="tela"><svg viewBox="{ib['viewBox']}" role="img" aria-labelledby="mapa-tit"><title id="mapa-tit">Mapa dos municípios de Mato Grosso do Sul colorido pelo indicador escolhido; a lista abaixo traz os mesmos valores</title>{''.join(paths)}</svg>
<div class="dica" role="status" aria-live="polite"></div></div>
<div class="legenda" id="mapa-leg"></div>
<details class="mapa-det" id="mapa-det"><summary>Lista dos 79 municípios em ordem do indicador</summary><ol id="mapa-lista" aria-label="Municípios em ordem do indicador escolhido"></ol></details>
<p class="fonte">Malha municipal e população residente estimada ({ib.get('anoPopulacao')}): IBGE, salvas no site em {data_br(ib.get('baixadoEm', ''))}. Cinza: sem dado nesta base para o município (não quer dizer que o valor seja zero na fonte).
Cores em cinco faixas com o mesmo número de municípios. Toque ou passe o mouse para ver o valor; clique para abrir a página do município.</p>
<script type="application/json" id="mapa-dados">{dados}</script>
<script>
(function () {{
  var D = JSON.parse(document.getElementById("mapa-dados").textContent), raiz = document.getElementById("mapa-ms");
  var sel = raiz.querySelector("#mapa-ind"), dica = raiz.querySelector(".dica"), tela = raiz.querySelector(".tela");
  var as = raiz.querySelectorAll("svg a"), lista = raiz.querySelector("#mapa-lista"), modo = "total", ativo = -1, cortes = [];
  var fmtT = function (v) {{ return v >= 1e9 ? "R$ " + (v / 1e9).toLocaleString("pt-BR", {{maximumFractionDigits: 1}}) + " bi" : v >= 1e6 ? "R$ " + (v / 1e6).toLocaleString("pt-BR", {{maximumFractionDigits: 1}}) + " mi"
    : v >= 1e3 ? "R$ " + (v / 1e3).toLocaleString("pt-BR", {{maximumFractionDigits: 1}}) + " mil" : v.toLocaleString("pt-BR", {{style: "currency", currency: "BRL"}}); }};
  var fmt = function (v) {{ return v == null ? "sem dado" : modo === "hab" ? v.toLocaleString("pt-BR", {{style: "currency", currency: "BRL"}}) + " por habitante" : fmtT(v); }};
  var valor = function (m) {{ var v = m.v[sel.value]; if (!v) return null; if (modo === "hab") return m.p ? v / m.p : null; return v; }};
  var faixa = function (v) {{ if (v == null) return -1; for (var i = 0; i < cortes.length; i++) if (v <= cortes[i]) return i; return cortes.length - 1; }};
  function mostrar(i, x, y) {{
    as.forEach(function (a) {{ a.classList.remove("ativo"); }});
    ativo = i; if (i < 0) {{ dica.style.display = "none"; return; }}
    var m = D.m[i]; as[i].classList.add("ativo"); as[i].parentNode.appendChild(as[i]);
    dica.innerHTML = "<b></b><small></small>"; dica.firstChild.textContent = m.n; dica.lastChild.textContent = fmt(valor(m));
    if (x == null) {{ var r = as[i].getBoundingClientRect(), t = tela.getBoundingClientRect(); x = r.left + r.width / 2 - t.left; y = r.top + r.height / 2 - t.top; }}
    dica.style.left = Math.max(70, Math.min(tela.clientWidth - 70, x)) + "px"; dica.style.top = Math.max(40, y) + "px"; dica.style.display = "block";
  }}
  function pintar() {{
    var vals = D.m.map(valor), ok = vals.filter(function (v) {{ return v != null; }}).sort(function (a, b) {{ return a - b; }});
    cortes = [1, 2, 3, 4, 5].map(function (k) {{ return ok[Math.min(ok.length - 1, Math.ceil(ok.length * k / 5) - 1)]; }});
    as.forEach(function (a) {{ var m = D.m[+a.dataset.i], f = faixa(vals[+a.dataset.i]); a.firstChild.style.fill = f < 0 ? "{COR_SEM_DADO}" : D.c[f];
      a.setAttribute("aria-label", m.n + ": " + fmt(vals[+a.dataset.i])); }});
    raiz.querySelector("#mapa-desc").textContent = D.d[sel.value] + (modo === "hab" ? " Dividido pela população estimada do IBGE." : "");
    var leg = raiz.querySelector("#mapa-leg"), h = "";
    cortes.forEach(function (c, i) {{ if (!ok.length || (i && c === cortes[i - 1])) return; h += "<span><i style='background:" + D.c[i] + "'></i>" + "até " + (modo === "hab" ? c.toLocaleString("pt-BR", {{style: "currency", currency: "BRL"}}) : fmtT(c)) + "</span>"; }});
    var sem = vals.filter(function (v) {{ return v == null; }}).length;
    leg.innerHTML = h + "<span><i style='background:{COR_SEM_DADO}'></i>sem dado (" + sem + ")</span>";
    var ord = D.m.map(function (m, i) {{ return i; }}).sort(function (a, b) {{ return (vals[b] == null ? -1 : vals[b]) - (vals[a] == null ? -1 : vals[a]) || D.m[a].n.localeCompare(D.m[b].n, "pt"); }});
    lista.innerHTML = ""; ord.forEach(function (i) {{ var li = document.createElement("li"), a = document.createElement("a"), sp = document.createElement("span");
      a.href = "/municipio/" + D.m[i].s + "/"; a.textContent = D.m[i].n; a.dataset.i = i; sp.textContent = fmt(vals[i]); li.appendChild(a); li.appendChild(sp); lista.appendChild(li); }});
    if (ativo >= 0) mostrar(ativo);
  }}
  sel.addEventListener("change", pintar);
  raiz.querySelectorAll(".modo button").forEach(function (b) {{ b.addEventListener("click", function () {{ modo = b.dataset.m;
    raiz.querySelectorAll(".modo button").forEach(function (o) {{ o.setAttribute("aria-pressed", o === b); }}); pintar(); }}); }});
  var toque = false;
  as.forEach(function (a) {{
    a.addEventListener("pointerdown", function (ev) {{ toque = ev.pointerType !== "mouse"; }});
    a.addEventListener("pointermove", function (ev) {{ if (ev.pointerType !== "mouse") return; var t = tela.getBoundingClientRect(); mostrar(+a.dataset.i, ev.clientX - t.left, ev.clientY - t.top); }});
    a.addEventListener("click", function (ev) {{ var i = +a.dataset.i; if (toque && ativo !== i) {{ ev.preventDefault(); mostrar(i); }} }});  // toque: 1º mostra, 2º abre
  }});
  raiz.querySelector("svg").addEventListener("pointerleave", function (ev) {{ if (ev.pointerType === "mouse") mostrar(-1); }});
  lista.addEventListener("focusin", function (ev) {{ if (ev.target.dataset.i) mostrar(+ev.target.dataset.i); }});
  lista.addEventListener("focusout", function () {{ mostrar(-1); }});
  lista.addEventListener("mouseover", function (ev) {{ var a = ev.target.closest("a"); if (a) mostrar(+a.dataset.i); }});
  lista.addEventListener("mouseleave", function () {{ mostrar(-1); }});
  if (window.matchMedia("(min-width:700px)").matches) raiz.querySelector("#mapa-det").open = true;  // no celular a lista começa fechada
  pintar();
}})();
</script>
</div>"""


def main():
    em = carregar("emendas_municipios.json")
    if not em.get("municipios"):
        print("⚠️ emendas_municipios.json vazio — páginas de municípios não geradas")
        return
    pags = carregar("paginas_index.json") or {}
    por_nome = {}
    for k, url in pags.items():
        por_nome.setdefault(chave(k.split("|", 1)[1]), url)
    pix = (em.get("pix") or {}).get("porAno") or {}
    pix_mun = {}
    for a, d in pix.items():
        for m in d.get("municipios", []):
            pix_mun.setdefault(chave(m["municipio"]), {})[a] = m
    cb = {chave(m.get("cidade")): m for m in (carregar("camada_basica.json").get("municipios") or {}).values()}
    tu = carregar("transferencias_uniao_ms.json")
    uniao = {chave(m["nome"]): m["valor"] for m in (tu.get("municipio") or [])}
    uniao_ano = tu.get("ate")
    ano_em = em.get("ano", ANO)
    # shows por cidade, com link para a página de cachê do artista quando existe (gerar_paginas_cache.py)
    cidx = carregar("cache_index.json") or {}
    shows_d = carregar("shows.json") or {}
    shows_cidade = {}
    for x in shows_d.get("shows") or []:
        if x.get("tipo") == "show" and (x.get("valor") or 0) > 0 and (x.get("cidade") or x.get("cidadeOrgao")):
            shows_cidade.setdefault(chave(x.get("cidade") or x.get("cidadeOrgao")), []).append(x)

    def autor_link(a):
        url = por_nome.get(chave(a["autor"])) if a.get("atual") else None
        return f"<a href='{url}'>{e(a['autor'])}</a>" if url else e(a["autor"])

    paginas = []
    for m in em["municipios"]:
        nome = m["municipio"]
        if nome in ("—", ""):
            continue
        sl = slug(nome)
        url = f"/municipio/{sl}/"
        pix_ano = pix_mun.get(chave(nome), {}).get(str(ano_em))  # só o ano de referência
        pix_total = pix_ano["valor"] if pix_ano else 0
        tu = uniao.get(chave(nome))
        itens = [(brl(m["total"]), f"em emendas parlamentares pagas em {ano_em}"),
                 (milhar(len(m["autores"])), "autores de emenda"),
                 (brl(pix_total), f"em Emendas Pix pagas em {ano_em}")]
        if tu:
            itens.append((brl(tu), f"transferidos pela União em {ANO}" + (f" (até {uniao_ano})" if uniao_ano else "")))
        grid = "<div class='resumo-grid'>" + "".join(f"<div class='resumo-item'><div class='resumo-val'>{e(v)}</div><div class='resumo-label'>{e(l)}</div></div>" for v, l in itens) + "</div>"
        blocos = [grid, "<p class='aviso'>Emenda paga não indica irregularidade: o site só reúne o que o Portal da Transparência do Governo Federal publica. "
                        "O valor é o do mês do pagamento — inclui emendas de anos anteriores pagas agora.</p>"]
        blocos.append(f"<h2>De quem vieram as emendas em {ano_em}</h2>" + tabela(["Autor", "#Valor"], [
            f"<tr><td class='f'>{autor_link(a)}{' <small>parlamentar atual de MS</small>' if a.get('atual') else ''}</td><td class='num'>{brl(a['valor'])}</td></tr>"
            for a in m["autores"][:40]]))
        if m.get("tipos"):
            blocos.append("<h2>Por tipo de emenda</h2>" + barras([(t["tipo"], t["valor"]) for t in m["tipos"]]))
        if m.get("favorecidos"):
            blocos.append("<h2>Quem recebeu o dinheiro</h2><p>Prefeitura, fundos, hospitais e entidades do município que receberam os pagamentos.</p>" + tabela(
                ["Favorecido", "#Valor"], [
                    f"<tr><td class='f'>{e(f['nome'])}<small>{e(f.get('natureza') or '')}</small></td><td class='num'>{brl(f['valor'])}</td></tr>"
                    for f in m["favorecidos"][:20]]))
        if pix_ano:
            blocos.append(f"<h2>Emendas Pix em {ano_em}</h2><p>Transferências especiais: dinheiro que cai direto no caixa da prefeitura, sem convênio. "
                          f"{brl(pix_total)} pagos em {ano_em}{' até agora' if ano_em == HOJE.year else ''}, de:</p>" + tabela(["Autor", "#Valor"], [
                f"<tr><td class='f'>{autor_link(a)}</td><td class='num'>{brl(a['valor'])}</td></tr>" for a in pix_ano["autores"][:20]]))
        sh = sorted(shows_cidade.get(chave(nome), []), key=lambda x: -x["valor"])
        if any(x.get("chaveArtista") in cidx for x in sh):
            nome_art = lambda x: (f"<a href='{cidx[x['chaveArtista']]}'>{e(x.get('artista') or '')}</a>" if x.get("chaveArtista") in cidx
                                  else e(x.get("artista") or (x.get("objeto") or "")[:60]))
            blocos.append(f"<h2>Shows contratados em {e(nome)} em {shows_d.get('ano', ANO)}</h2><p>Contratos de show publicados no PNCP. "
                          f"<a href='/cache/'>Cachê de cada artista em MS →</a></p>" + tabela(["Artista", "Evento", "Contratante", "#Valor"], [
                f"<tr><td class='f'>{nome_art(x)}</td><td>{e(x.get('evento') or '—')}</td><td>{e(x.get('orgao') or '')}</td><td class='num'>{brl(x['valor'])}</td></tr>"
                for x in sh[:20]]))
        hist = ((cb.get(chave(nome)) or {}).get("siconfi") or {}).get("historico") or {}
        if hist:
            linhas_hist = []
            for ano_h in sorted(hist):
                b = hist[ano_h] or {}
                if b.get("naoVerificado"):
                    linhas_hist.append(f"<tr><td>{e(ano_h)}</td><td colspan='4'><small>não verificado — {e(b['naoVerificado'])}</small></td></tr>")
                else:
                    linhas_hist.append(
                        f"<tr><td>{e(ano_h)}</td><td class='num'>{brl((b.get('prefeitura') or {}).get('total'))}</td>"
                        f"<td class='num'>{brl((b.get('prefeitura') or {}).get('pessoal'))}</td>"
                        f"<td class='num'>{brl((b.get('camara') or {}).get('total'))}</td>"
                        f"<td class='num'>{brl(b.get('repasseCamara'))}</td></tr>")
            blocos.append("<h2>Histórico do município (Tesouro Nacional)</h2>"
                          "<p>Despesa liquidada declarada pelo próprio município ao SICONFI (MSC de dezembro de cada ano): "
                          "prefeitura, pessoal da prefeitura, câmara e repasse à câmara. É total declarado, não conferência "
                          "registro a registro; ano sem entrega fica não verificado, com o motivo.</p>"
                          + tabela(["Ano", "#Prefeitura", "#Pessoal da prefeitura", "#Câmara", "#Repasse à câmara"], linhas_hist))
        resumo = (f"{nome} recebeu {compacto(m['total'])} em emendas parlamentares pagas em {ano_em}, de {len(m['autores'])} autores"
                  + (f", dos quais {compacto(pix_total)} em Emendas Pix" if pix_total else "") + ".")
        titulo = f"{nome} (MS): emendas parlamentares e Emendas Pix em {ano_em} | Cofre Aberto MS"
        jsonld = {"@context": "https://schema.org", "@type": "City", "name": f"{nome} (MS)", "url": SITE + url,
                  "containedInPlace": {"@type": "State", "name": "Mato Grosso do Sul"}}
        corpo = f"""{voltar("/municipio/")}
<p class="breadcrumb"><a href="/">Início</a> / <a href="/municipio/">Emendas Municípios</a> / {e(nome)}</p>
<article><h1>{e(nome)}</h1>
<p class="cargo" style="margin-bottom:16px">{e(resumo)}</p>
{''.join(blocos)}
{f'<p style="margin-top:18px"><a href="/perguntas/quanto-ganha-um-vereador-de-{sl}/">Quanto ganha um vereador de {e(nome)}? →</a></p>' if (ROOT / "perguntas" / f"quanto-ganha-um-vereador-de-{sl}" / "index.html").exists() else ''}{f'<p style="margin-top:18px"><a href="/prefeitura-municipal/{sl}/">Prefeitura de {e(nome)}: gastos, folha e conferência com o Tesouro →</a></p>' if (DADOS / "prefeituras" / f"{sl}.json").exists() else ''}{f'<p style="margin-top:18px"><a href="/camara-municipal/{sl}/">Câmara Municipal de {e(nome)}: vereadores e gastos →</a></p>' if nome != "Campo Grande" else '<p style="margin-top:18px"><a href="/vereadores-campo-grande.html">Câmara Municipal de Campo Grande: vereadores e gastos →</a></p>'}
<div class="acoes" style="margin-top:18px"><a class="btn prim" href="/cofre-aberto-ms.html#aba=emendas&p={e(nome)}">Ver no painel</a>
<a class="btn" href="/dados/csv/emendas_municipios.csv" download>Baixar planilha (CSV)</a></div>
<h2>Como citar</h2>
<div class="citar">COFRE ABERTO MS. <i>{e(nome)} — emendas parlamentares em {ano_em}</i>. Fonte dos dados: Portal da Transparência do Governo Federal (CGU). Compilados em {data_br(HOJE.isoformat())}. Disponível em: {SITE}{url}.</div>
</article>"""
        img = cartao("municipio-" + url.strip("/").split("/")[-1], nome, "Município de Mato Grosso do Sul",
                     brl(m["total"]).split(",")[0], f"em emendas parlamentares pagas em {ano_em}")
        html = cabecalho(titulo, resumo[:300], url, img, jsonld, tipo="website").replace("</style>", CSS_EXTRA + CSS_VOLTAR + "</style>", 1) + corpo + RODAPE
        paginas.append({"slug": sl, "nome": nome, "total": m["total"], "pix": pix_total, "uniao": tu or 0, "autores": len(m["autores"]), "html": html})

    # indicadores do mapa (os mesmos dados já publicados nas abas e páginas do site)
    ind = {}
    def soma(nome, k, v):
        if v:
            d = ind.setdefault(chave(nome), {})
            d[k] = d.get(k, 0) + v
    for m in em["municipios"]:
        soma(m["municipio"], "emendas", m.get("total"))
    for c, lst in shows_cidade.items():
        ind.setdefault(c, {})["shows"] = sum(x["valor"] for x in lst)
    obras_d = carregar("obras.json") or {}
    for c in obras_d.get("porCidade") or []:
        if c["nome"].endswith("/MS"):
            soma(c["nome"][:-3], "obras", c.get("valor"))
    ent_d = carregar("entidades.json") or {}
    for x in ent_d.get("entidades") or []:
        if x.get("uf") == "MS":
            soma(x.get("municipio"), "entidades", x.get("total"))
    for c, v in uniao.items():
        soma(c, "uniao", v)
    defs = [("emendas", f"Emendas parlamentares recebidas ({ano_em})", f"Emendas parlamentares pagas ao município em {ano_em} (Portal da Transparência, CGU)."),
            ("shows", f"Shows contratados ({shows_d.get('ano', ANO)})", f"Contratos de show com data no município publicados no PNCP em {shows_d.get('ano', ANO)}."),
            ("obras", "Obras do Governo de MS em andamento", "Valor contratado das obras do Governo de MS em andamento no município (AGESUL e outros órgãos; obras de vários municípios ficam de fora)."),
            ("entidades", f"ONGs e entidades ({ent_d.get('ano', ANO)})", f"Dinheiro público pago em {ent_d.get('ano', ANO)} a ONGs e entidades com sede no município (Governo de MS, Prefeitura de CG e emendas)."),
            ("uniao", f"Transferências da União ({ANO})", f"Transferências da União ao município em {ANO}" + (f", até {uniao_ano}" if uniao_ano else "") + " (Portal da Transparência, CGU).")]
    mapa = mapa_html(ind, defs)

    PASTA.mkdir(exist_ok=True)
    validos, mudou = set(), 0
    for p in paginas:
        c = PASTA / p["slug"] / "index.html"
        validos.add(c.parent)
        mudou += escreve_se_mudou(c, p["html"])
    for d in PASTA.iterdir():
        if d.is_dir() and d not in validos:
            for f in d.iterdir():
                f.unlink()
            d.rmdir()
    linhas = "".join(f"<tr data-n='{e(chave(p['nome']).lower())}'><td><a href='/municipio/{p['slug']}/'>{e(p['nome'])}</a></td><td class='num'>{brl(p['total'])}</td>"
                     f"<td class='num'>{brl(p['pix'])}</td><td class='num'>{brl(p['uniao']) if p['uniao'] else '—'}</td></tr>"
                     for p in sorted(paginas, key=lambda p: -p["total"]))
    idx = cabecalho(f"Emendas Municípios — emendas parlamentares e Emendas Pix em MS {ano_em} | Cofre Aberto MS",
                    f"Os {len(paginas)} municípios de Mato Grosso do Sul: quanto cada um recebeu de emendas parlamentares em {ano_em}, de quem, Emendas Pix e transferências da União.",
                    "/municipio/", None, {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Emendas Municípios", "url": SITE + "/municipio/"},
                    tipo="website").replace("</style>", CSS_EXTRA + (CSS_MAPA if mapa else "") + "</style>", 1) + f"""<p class="breadcrumb"><a href="/">Início</a> / Emendas Municípios</p>
<article><h1>Emendas Municípios</h1><p class="cargo" style="margin-bottom:12px">{len(paginas)} municípios: emendas parlamentares e Emendas Pix pagas em {ano_em}
e transferências da União em {ANO}. Clique no nome para ver de quem veio o dinheiro e quem recebeu.</p>
{mapa}
<h2>Todos os municípios</h2>
<input class="busca" id="busca-mun" type="search" placeholder="buscar município…" oninput="var q=this.value.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase().replace(/[^a-z]/g,'');document.querySelectorAll('#lst-mun tbody tr').forEach(function(t){{t.style.display=t.dataset.n.indexOf(q)>-1?'':'none'}})">
<div class="tabela-wrap"><table class="lst" id="lst-mun"><thead><tr><th>Município</th><th class="num">Emendas {ano_em}</th><th class="num">Emendas Pix {ano_em}</th><th class="num">União {ANO}</th></tr></thead><tbody>{linhas}</tbody></table></div>
</article>""" + RODAPE
    escreve_se_mudou(PASTA / "index.html", idx)
    # sitemap.xml: montado só por scripts/gerar_sitemap.py (passo final do robô), a partir de todas as páginas publicadas
    escreve_se_mudou(DADOS / "municipios_index.json", json.dumps({p["nome"]: f"/municipio/{p['slug']}/" for p in paginas},
                                                                 ensure_ascii=False, separators=(",", ":")))
    print(f"✅ {len(paginas)} páginas de municípios ({mudou} alteradas) + índice /municipio/")


if __name__ == "__main__":
    main()
