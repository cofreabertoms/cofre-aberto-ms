#!/usr/bin/env python3
"""Cofre Aberto MS — inventário do portal novo da Câmara de CG (http://45.225.6.90), só leitura (26/12/2026, pedido do dono).

Lista telas e endereços (menu, rodapé, links internos e chamadas que a própria página faz), os campos de cada grade
(visíveis e os que a grade declara), botões de exportação/detalhe, o período disponível (anos com dado e datas da
primeira página) e procura folha/lotação. Um acesso a cada 7 s, sem paralelo; captcha ou anti-robô = para e anota.
O log do Actions é público: imprime só estrutura (rótulos, nomes de campos, endereços, contagens e datas) — nunca
valor de linha, nome de pessoa ou documento. Não grava nada no repositório.
Uso: python3 scripts/diagnostico_inventario_portal_cg.py [--etapas descoberta,navegador,grades]
"""
import argparse, html, json, re, sys, time
from pathlib import Path
from urllib.parse import urlparse, parse_qsl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coletar_portal_camara_cg as P  # noqa: E402

P.PAUSA = 7.0
BLOQ = re.compile(r"captcha|recaptcha|hcaptcha|cf-challenge|challenge-platform|bot verification|verifica[cç][aã]o de (seguran|robô|robo)|access denied|acesso negado", re.I)
APP = re.compile(r"\b((?:grid|form|cons|chart|blank|pdf|menu|control|calendar|set|report|dash|search)_[A-Za-z0-9_]+)\b")
TEMA = re.compile(r"folha|servidor|pessoal|remunera|lota|cargo|gabinete|contrat|licita|patrim|conv[eê]ni|passage|verba|indeniz|di[aá]ria|despesa|receita|duod|empenho|liquida|pagamento|nota|anexo|processo|hist[oó]rico|compra|frota|ve[ií]culo|obra|estagi|terceiriz|lei|ato|portaria", re.I)
_orig_req = P.Sessao.req


def req(self, metodo, caminho, **kw):
    h = _orig_req(self, metodo, caminho, **kw)
    if BLOQ.search(h or "") and not re.search(r"recaptcha_public|g-recaptcha-off", h or "", re.I):
        print(f"BLOQUEIO|{metodo} {caminho}|página de verificação/anti-robô — parado, sem contornar", flush=True)
        sys.exit(0)
    return h


P.Sessao.req = req


def texto(h, n=None):
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h or "")))).strip()
    t = P.sem_cpf(t)
    return t[:n] if n else t


def mascara(t):
    """Para o log público: dígitos viram # e texto entre aspas some (pode ser nome), salvo nome de tela ou caminho."""
    def q(m):
        s = m.group(0)
        return s if re.fullmatch(r"[\"'][/A-Za-z0-9_.?=&#-]{0,80}[\"']", s) and not re.search(r"[A-Z]{3,} [A-Z]{3,}", s) else s[0] + "…" + s[-1]
    return re.sub(r"\d", "#", re.sub(r"\"[^\"]*\"|'[^']*'", q, t or ""))


def estrutura(nome, h):
    h = (h or "").replace("\\/", "/")
    tit = re.search(r"<title>(.*?)</title>", h, re.S | re.I)
    print(f"\n== {nome}: {len(h)} bytes · título: {texto(tit.group(1)) if tit else '—'}", flush=True)
    apps = sorted(set(APP.findall(h)))
    print(f"   telas citadas no código: {apps}", flush=True)
    caminhos = sorted({m for m in re.findall(r"[\"'(](/[a-z][a-z0-9_]{2,}/)(?:index\.php)?[\"'?)]", h)})
    print(f"   caminhos internos: {caminhos}", flush=True)
    ext = sorted({u for u in re.findall(r"https?://[^\s\"'<>()]+", h) if "45.225.6.90" not in u and not re.search(r"\.(js|css|png|jpe?g|gif|svg|woff2?|ttf)(\?|$)", u)})
    print(f"   endereços externos ({len(ext)}): {ext[:60]}", flush=True)
    links = []
    for m in re.finditer(r"<a\b([^>]*)>(.*?)</a>", h, re.S | re.I):
        at, rot = m.group(1), texto(m.group(2), 80)
        alvo = " ".join(re.findall(r"(?:href|onclick)=[\"']([^\"']{1,220})", at))
        if rot or alvo:
            links.append(f"{rot or '(sem rótulo)'} → {mascara(alvo)[:160]}")
    print(f"   links ({len(links)}): " + " || ".join(sorted(set(links))[:120]), flush=True)
    onc = sorted({mascara(o)[:140] for o in re.findall(r"onclick=[\"']([^\"']{1,300})", h)})
    print(f"   ações onclick distintas ({len(onc)}): " + " || ".join(onc[:80]), flush=True)
    anos = sorted({int(a) for a in re.findall(r"<option[^>]*value=[\"']?((?:19|20)\d{2})[\"' >]", h)})
    if anos:
        print(f"   anos no seletor: {anos}", flush=True)
    return apps, caminhos, anos


def descoberta():
    s = P.Sessao()
    pags = {"index": s.req("GET", "/index/"),
            "menu": s.req("GET", "/index/menu_form_php.php?sc_item_menu=menu&sc_apl_menu=homepage_blank&sc_apl_link=%2F&sc_usa_grupo="),
            "homepage": s.req("POST", "/homepage_blank/", data={"nmgp_parms": "nm_run_menu?#?1?@?nm_apl_menu?#?menu?@?script_case_init?#?1",
                                                              "script_case_init": "1", "nm_apl_menu": "menu"})}
    todas, anos = set(), set()
    for k, h in pags.items():
        a, c, y = estrutura(k, h)
        todas |= set(a) | {x.strip("/") for x in c}
        anos |= set(y)
    print(f"\n   texto visível da página inicial: {texto(pags['homepage'], 3000)}", flush=True)
    # menu montado por JavaScript: rótulos e destinos que aparecem em estruturas do código (label/link/url)
    blob = pags["index"].replace("\\/", "/")
    itens = re.findall(r"[\"'](?:label|title|text|nome|item_label)[\"']\s*:\s*[\"']([^\"']{2,80})[\"'][^}]{0,300}?[\"'](?:link|url|href|apl|target)[\"']\s*:\s*[\"']([^\"']{1,200})[\"']", blob)
    print(f"   itens de menu no código ({len(itens)}): " + " || ".join(f"{texto(r)} → {mascara(l)}" for r, l in itens[:120]), flush=True)
    return sorted(todas), sorted(anos)


def navegador():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("== navegador: Playwright não instalado", flush=True)
        return set()
    vistos, apps = [], set()

    def anota(r):
        u = urlparse(r.url)
        if u.hostname != "45.225.6.90":
            return
        chaves = ""
        try:
            pd = r.post_data or ""
            if pd and "=" in pd:
                kv = dict(parse_qsl(pd))
                chaves = ",".join(sorted(kv))
                if "grid" in kv:
                    apps.add(kv["grid"].strip("/"))
                    chaves += f" grid={kv['grid']}"
        except Exception:
            pass
        vistos.append(f"{r.method} {u.path} [{r.resource_type}] {chaves}")

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.on("request", anota)
        pg.goto(P.BASE + "/index/", wait_until="networkidle", timeout=120000)
        time.sleep(8)
        for fr in pg.frames:
            try:
                h = fr.content()
            except Exception:
                continue
            if BLOQ.search(h):
                print(f"BLOQUEIO|navegador {fr.url}", flush=True)
                b.close()
                sys.exit(0)
            itens = fr.evaluate(r"""() => Array.from(document.querySelectorAll('a,button,[onclick],li,div.card,div[class*=card],div[class*=item],span[class*=title],h1,h2,h3,h4,h5,img[alt]'))
                .map(e => [(e.innerText || e.getAttribute('alt') || '').trim().replace(/\s+/g,' ').slice(0,120),
                           (e.getAttribute('onclick') || e.getAttribute('href') || '').slice(0,200)])
                .filter(x => x[0] || x[1])""")
            uniq = sorted({f"{t} → {mascara(a)[:140]}" for t, a in itens if not re.search(r"^(Dark|Light) |A\+|A-|Contraste|Fechar|Duplicar|Abrir no navegador", t)})
            print(f"\n== quadro {fr.url[:100]}: {len(uniq)} elementos clicáveis/títulos", flush=True)
            print("   " + " || ".join(uniq[:150]), flush=True)
            apps |= set(APP.findall(h))
        # clica em cada cartão/botão da página inicial que leva a uma tela (um por vez, 7 s entre ações)
        alvos = []
        for fr in pg.frames:
            try:
                alvos += [(fr.url, t) for t in fr.evaluate(r"""() => Array.from(document.querySelectorAll('[onclick]'))
                    .filter(e => /grid|set_grid|nm_|window\.open|location|abre|abrir|link/i.test(e.getAttribute('onclick')||''))
                    .map(e => (e.innerText||'').trim().replace(/\s+/g,' ').slice(0,80)).filter(Boolean)""")]
            except Exception:
                pass
        print(f"\n== {len(alvos)} elementos com ação de navegação: {[t for _, t in alvos][:40]}", flush=True)
        for fr_url, rot in alvos[:25]:
            antes = len(vistos)
            try:
                pg.goto(P.BASE + "/index/", wait_until="networkidle", timeout=120000)
                time.sleep(7)
                fr = next((f for f in pg.frames if f.url.split("?")[0] == fr_url.split("?")[0]), pg.main_frame)
                fr.get_by_text(rot, exact=True).first.click(timeout=15000)
                time.sleep(9)
            except Exception as e:
                print(f"   clique '{rot}': {type(e).__name__}", flush=True)
                continue
            novos = sorted(set(vistos[antes:]))
            print(f"   clique '{rot}' → {novos[:12]}", flush=True)
        b.close()
    print("\n== pedidos feitos pela própria página (método caminho [tipo] parâmetros):", flush=True)
    for v in sorted(set(vistos)):
        print("   " + v, flush=True)
    return apps


JS_CAMPOS = r"""() => {
  const rot = Array.from(document.querySelectorAll('[class*=Label],[class*=label],th,dt,legend,.scFormBlock,.scFormBlockFont,[class*=Title]'))
     .map(e => (e.innerText||'').trim().replace(/\s+/g,' ')).filter(t => t && t.length < 80);
  const ids = Array.from(document.querySelectorAll('[id^=id_sc_field_],[id^=id_read_on_],[id^=id_ajax_label_],[name]'))
     .map(e => (e.id || e.getAttribute('name') || '').replace(/_\d+$/,'')).filter(Boolean);
  const links = Array.from(document.querySelectorAll('a[href]')).map(a => a.getAttribute('href'))
     .filter(h => /\.(pdf|docx?|xlsx?|zip|jpe?g|png)(\?|$)|download|anexo|arquivo/i.test(h)).length;
  const botoes = Array.from(document.querySelectorAll('[id^=sc_b_],[id^=sc_],button,input[type=button]'))
     .map(e => (e.getAttribute('title')||e.value||e.innerText||e.id||'').trim().slice(0,40)).filter(Boolean);
  return {rotulos: [...new Set(rot)], ids: [...new Set(ids)], anexos: links, botoes: [...new Set(botoes)].slice(0,40)};
}"""
JS_LINHA = r"""() => {
  const tr = Array.from(document.querySelectorAll('tr')).find(r => r.querySelector('[id^=id_sc_field_]'));
  if (!tr) return null;
  const acoes = [tr.getAttribute('onclick')||'', ...Array.from(tr.querySelectorAll('[onclick],a[href]')).map(e => e.getAttribute('onclick')||e.getAttribute('href')||'')].filter(Boolean);
  return acoes.map(a => a.slice(0,200));
}"""


def seguros(rotulos):
    """Só rótulo de tela: tira o que parece nome de pessoa (3+ palavras em maiúsculas) ou número (5+ dígitos)."""
    return [r for r in rotulos if not re.search(r"\d{5,}|\d{3}\.\d{3}", r) and not re.fullmatch(r"(?:[A-ZÀ-Ú]{2,}\s+){2,}[A-ZÀ-Ú]{2,}", r.strip())]


def detalhes():
    from playwright.sync_api import sync_playwright
    cartoes = [("Despesas", "grid_despesa_v2"), ("Diárias", "grid_diarias"), ("Transferências", "grid_repasse_duodecimo"),
               ("Cronologia de Pagamentos", "cronologia")]
    with sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context()
        for rotulo, app in cartoes:
            pg = ctx.new_page()
            vistos = []
            pg.on("request", lambda r, v=vistos: v.append(f"{r.method} {urlparse(r.url).path}" + (f" [{','.join(sorted(dict(parse_qsl(r.post_data or '')).keys()))[:160]}]" if r.method == "POST" and r.post_data and "=" in r.post_data else "")) if urlparse(r.url).hostname == "45.225.6.90" and not urlparse(r.url).path.startswith("/_lib/") else None)
            print(f"\n######## cartão '{rotulo}'", flush=True)
            try:
                pg.goto(P.BASE + "/index/", wait_until="networkidle", timeout=120000)
                time.sleep(7)
                home = next(f for f in pg.frames if "homepage_blank" in f.url)
                home.get_by_text(rotulo, exact=True).first.click(timeout=20000)
                time.sleep(12)
            except Exception as e:
                print(f"   não abriu o cartão: {type(e).__name__}: {str(e)[:120]}", flush=True)
                pg.close()
                continue
            alvo = next((f for f in pg.frames if app.split("_")[0] in f.url or app in f.url), None) or \
                next((f for f in reversed(pg.frames) if f.url not in ("about:blank",) and "homepage_blank" not in f.url and "/index/" not in f.url), None)
            if not alvo:
                print(f"   nenhum quadro da tela abriu; quadros: {[urlparse(f.url).path for f in pg.frames]}", flush=True)
                pg.close()
                continue
            if BLOQ.search(alvo.content()):
                print(f"BLOQUEIO|navegador {alvo.url}", flush=True)
                b.close()
                sys.exit(0)
            c = alvo.evaluate(JS_CAMPOS)
            print(f"   quadro: {urlparse(alvo.url).path} · rótulos: {seguros(c['rotulos'])[:80]}", flush=True)
            print(f"   ids/nomes de campo: {c['ids'][:120]}", flush=True)
            print(f"   botões: {seguros(c['botoes'])} · links de arquivo: {c['anexos']}", flush=True)
            acoes = alvo.evaluate(JS_LINHA)
            print(f"   ações da 1ª linha: {[mascara(a) for a in (acoes or [])][:10]}", flush=True)
            antes = len(vistos)
            aberto = None
            for tentativa in ("clique", "duplo", "link"):
                try:
                    tr = alvo.locator("tr:has([id^=id_sc_field_])").first
                    if tentativa == "clique":
                        tr.click(timeout=10000)
                    elif tentativa == "duplo":
                        tr.dblclick(timeout=10000)
                    else:
                        tr.locator("a").first.click(timeout=10000)
                    time.sleep(9)
                except Exception as e:
                    print(f"   {tentativa} na 1ª linha: {type(e).__name__}", flush=True)
                    continue
                novos = [v for v in vistos[antes:] if re.search(r"form_|detalh|vw_", v)]
                quadros = [f for f in pg.frames if re.search(r"form_|detalh|vw_", f.url)] + [x for x in ctx.pages if x is not pg and re.search(r"form_|detalh", x.url)]
                if novos or quadros:
                    print(f"   {tentativa} na 1ª linha abriu: {sorted(set(novos))[:8]}", flush=True)
                    aberto = quadros[0] if quadros else None
                    break
            if aberto is not None:
                fr = aberto if hasattr(aberto, "evaluate") else aberto.main_frame
                d = fr.evaluate(JS_CAMPOS)
                print(f"   DETALHE {urlparse(fr.url).path} · rótulos: {seguros(d['rotulos'])[:120]}", flush=True)
                print(f"   DETALHE ids/nomes de campo: {d['ids'][:150]}", flush=True)
                print(f"   DETALHE botões: {seguros(d['botoes'])} · links de arquivo (anexos): {d['anexos']}", flush=True)
            else:
                print("   detalhe: nenhuma tela de detalhe abriu com clique, duplo clique ou link na 1ª linha", flush=True)
            print(f"   pedidos da tela: {sorted(set(vistos))[:40]}", flush=True)
            pg.close()
            time.sleep(7)
        b.close()


def trechos(h, alvo, n=3, larg=350):
    """Trechos do CÓDIGO (JavaScript/HTML) em volta de um nome, mascarados (dígitos e textos entre aspas)."""
    h = (h or "").replace("\\/", "/")
    out = []
    for m in list(re.finditer(re.escape(alvo), h))[:n]:
        out.append(mascara(re.sub(r"\s+", " ", h[max(0, m.start() - larg):m.end() + larg])))
    return out


def codigo():
    s = P.Sessao()
    home = s.req("POST", "/homepage_blank/", data={"nmgp_parms": "nm_run_menu?#?1?@?nm_apl_menu?#?menu?@?script_case_init?#?1",
                                                   "script_case_init": "1", "nm_apl_menu": "menu"})
    for f in ("function openIframeForm(", "function openIframeFormCronologia", "function openIframeFormDiarias"):
        print(f"\n== página inicial · {f}: {trechos(home, f, 1, 600)}", flush=True)
    for app, det in (("grid_despesa_v2", "form_despesa_detalhada"), ("grid_diarias", "form_diaria_detalhada"),
                     ("grid_repasse_duodecimo", "form_camara_vw_repasse_duodecimo")):
        h = P.Sessao().abrir(f"/{app}/", 2026)
        print(f"\n== /{app}/ · como abre o detalhe ({det}):", flush=True)
        for x in trechos(h, det, 3, 400):
            print(f"   … {x} …", flush=True)
        for x in trechos(h, "function click_tr", 1, 500):
            print(f"   click_tr: … {x} …", flush=True)


def cronologia2():
    s = P.Sessao()
    h = s.abrir("/cronologia_pagamento/", 2026)
    sel = re.search(r"<select[^>]*name=[\"']codtipocontrato[\"'][^>]*>(.*?)</select>", h.replace("\\/", "/"), re.S | re.I)
    opcoes = re.findall(r"<option[^>]*value=[\"']([^\"']*)[\"'][^>]*>(.*?)</option>", sel.group(1), re.S | re.I) if sel else []
    print(f"\n== /cronologia_pagamento/ · tipos de contrato no filtro: {[(v, texto(r, 60)) for v, r in opcoes]}", flush=True)
    print(f"   como o filtro envia a busca: {trechos(h, 'grid_camara_rep_cronologiapagamento_camara', 2, 300)}", flush=True)
    g = "/grid_camara_rep_cronologiapagamento_camara/"
    for tentativa, dados in (("grade direta", {"nmgp_start": "SC"}), ("grade com tela de origem", {"nmgp_start": "SC", "nmgp_outra_jan": "", "script_case_init": "1"})):
        try:
            hg = s.req("POST", g, data=dados)
        except Exception as e:
            print(f"   {tentativa}: {type(e).__name__}", flush=True)
            continue
        hg2 = hg.replace("\\/", "/")
        campos = sorted({c for c in re.findall(r"id_sc_field_([a-z0-9_]+?)_\d+", hg2)})
        rot = re.findall(r"id=[\"']hidden_field_label_([a-z0-9_]+)[\"'][^>]*>(.*?)</t[dh]>", hg2, re.S | re.I)
        ls = P.linhas(hg)
        datas = sorted(d for r in ls for k, v in r.items() if "dat" in k for d in [P.data_iso(v)] if d)
        print(f"   {tentativa}: {len(hg)} bytes · registros={P.total_registros(hg)} · campos={campos} · rótulos={[(c, texto(r, 50)) for c, r in rot]} · datas 1ª pág: {datas[:1] + datas[-1:]}", flush=True)
        if campos:
            break
    for v, r in opcoes[:6]:
        if not v:
            continue
        try:
            hb = s.req("POST", "/cronologia_pagamento/", data={"nmgp_opcao": "busca", "codtipocontrato": v, "script_case_init": "1"})
            print(f"   filtro tipo {v} ({texto(r, 40)}): {len(hb)} bytes · registros={P.total_registros(hb)} · campos={sorted({c for c in re.findall(r'id_sc_field_([a-z0-9_]+?)_\d+', hb)})}", flush=True)
        except Exception as e:
            print(f"   filtro tipo {v}: {type(e).__name__}", flush=True)


def campos_form(h):
    h = (h or "").replace("\\/", "/")
    rot = [texto(x, 70) for x in re.findall(r"<(?:td|span|label|div)[^>]*class=[\"'][^\"']*(?:Label|label|Title|Block)[^\"']*[\"'][^>]*>(.*?)</(?:td|span|label|div)>", h, re.S)]
    ids = sorted({re.sub(r"_\d+$", "", x) for x in re.findall(r"id=[\"'](?:id_sc_field_|id_read_on_|id_ajax_label_)([a-z0-9_]+)[\"']", h)})
    nomes = sorted({x for x in re.findall(r"name=[\"']([a-z][a-z0-9_]{2,40})[\"']", h) if not x.startswith(("nmgp_", "nm_", "sc_", "script_case"))})
    anexos = len(re.findall(r"href=[\"'][^\"']+\.(?:pdf|docx?|xlsx?|zip|jpe?g|png)", h, re.I))
    sub = sorted(set(APP.findall(h)))
    return [r for r in seguros(rot) if r][:120], ids, nomes, anexos, sub


def detalhe(app, det):
    s = P.Sessao()
    h = s.abrir(f"/{app}/", 2026)
    init = re.search(r"script_case_init[\"']?\s*[:=,]\s*[\"']?(\d+)", h)
    init = init.group(1) if init else "1"
    hh = html.unescape(h.replace("\\/", "/"))
    m = re.search(r"actionBar_linkSubmit\d*\(\s*'([^']*)'\s*,\s*'([^']*)'\s*,\s*'([^']*)'\s*,\s*'([^']*)'", hh)
    if not m:
        print(f"\n== {det}: chamada do detalhe não encontrada na grade", flush=True)
        return
    parms = m.group(4)
    chaves = [x.split("?#?")[0] for x in parms.split("?@?") if x]
    print(f"\n== {det}: o botão da linha envia os campos-chave {chaves} (valores não impressos)", flush=True)
    for nome, dados in (("modal", {"nmgp_parms": parms, "nmgp_outra_jan": "true", "nmgp_url_saida": "modal", "script_case_init": init}),
                        ("simples", {"nmgp_parms": parms, "script_case_init": init})):
        try:
            hd = s.req("POST", f"/{det}/", data=dados)
        except Exception as e:
            print(f"   {nome}: {type(e).__name__}: {str(e)[:100]}", flush=True)
            continue
        rot, ids, nomes, anexos, sub = campos_form(hd)
        print(f"   {nome}: {len(hd)} bytes · rótulos: {rot}", flush=True)
        print(f"   {nome}: campos (ids): {ids}", flush=True)
        print(f"   {nome}: campos (nomes de formulário): {nomes[:80]}", flush=True)
        print(f"   {nome}: links de arquivo (anexos): {anexos} · telas ligadas no detalhe: {[x for x in sub if x != det][:30]}", flush=True)
        if ids or rot:
            if det == "form_despesa_detalhada" or "subgrades" in sys.argv[-1]:
                hdd = html.unescape(hd.replace("\\/", "/"))
                for sg in ("grid_camara_rep_liquidacao", "grid_camara_rep_pagamento", "grid_camara_rep_anulacaoempenho"):
                    srcs = re.findall(r"[\"'](/?(?:\.\./)?%s/[^\"']*)[\"']" % sg, hdd)
                    print(f"   sub-grade {sg}: como é chamada: {[mascara(x)[:160] for x in srcs[:2]] or trechos(hdd, sg, 1, 250)}", flush=True)
                    for src in srcs[:1]:
                        url = "/" + src.lstrip("./").lstrip("/")
                        try:
                            hs = s.req("GET", url)
                        except Exception as e:
                            print(f"      abrir: {type(e).__name__}", flush=True)
                            continue
                        hs2 = hs.replace("\\/", "/")
                        cs = sorted({c for c in re.findall(r"id_sc_field_([a-z0-9_]+?)_\d+", hs2)})
                        rot2 = [(c, texto(r2, 50)) for c, r2 in re.findall(r"id=[\"']hidden_field_label_([a-z0-9_]+)[\"'][^>]*>(.*?)</t[dh]>", hs2, re.S | re.I)]
                        print(f"      {len(hs)} bytes · campos: {cs} · rótulos: {seguros([x[1] for x in rot2])}", flush=True)
            break


def cronologia3():
    s = P.Sessao()
    h = s.abrir("/cronologia_pagamento/", 2026)
    hh = h.replace("\\/", "/")
    acao = re.findall(r"<form[^>]*action=[\"']([^\"']*)[\"']", hh, re.I)
    ocultos = dict(re.findall(r"<input[^>]*type=[\"']hidden[\"'][^>]*name=[\"']([^\"']+)[\"'][^>]*value=[\"']([^\"']*)[\"']", hh, re.I))
    ocultos.update(dict((n, v) for v, n in re.findall(r"<input[^>]*type=[\"']hidden[\"'][^>]*value=[\"']([^\"']*)[\"'][^>]*name=[\"']([^\"']+)[\"']", hh, re.I)))
    campos = sorted(set(re.findall(r"<(?:input|select|textarea)[^>]*name=[\"']([^\"']+)[\"']", hh, re.I)))
    print(f"\n== /cronologia_pagamento/ · formulário: ação={acao} · campos={campos} · ocultos={sorted(ocultos)}", flush=True)
    for x in trechos(hh, "function nm_submit_form", 1, 500) + trechos(hh, "nmgp_opcao", 2, 200):
        print(f"   código: … {x} …", flush=True)
    for v in ("", "1##@@FORNECIMENTO DE BENS", "3##@@PRESTAÇÃO DE SERVIÇOS"):
        dados = dict(ocultos)
        dados.update({"codtipocontrato": v, "nmgp_opcao": "busca", "script_case_init": ocultos.get("script_case_init", "1")})
        for k in campos:
            dados.setdefault(k, "")
        try:
            hb = s.req("POST", "/cronologia_pagamento/" + (acao[0].lstrip("./") if acao and not acao[0].startswith("http") else ""), data=dados)
        except Exception as e:
            print(f"   tipo '{v[:30]}': {type(e).__name__}", flush=True)
            continue
        hb2 = hb.replace("\\/", "/")
        if len(hb) < 3000:
            print(f"   resposta curta (código, mascarado): {mascara(re.sub(r'\s+', ' ', hb2))[:700]}", flush=True)
            alvo = re.findall(r"(?:location(?:\.href)?\s*=\s*|action=|sc_session_redir\()\s*[\"']([^\"']+)[\"']", hb2)
            for u in alvo[:2]:
                u2 = u if u.startswith("/") else "/cronologia_pagamento/" + u.lstrip("./")
                try:
                    hb = s.req("POST", u2, data={"script_case_init": dados["script_case_init"], "nmgp_opcao": "resumo"}) if "fim" in u2 else s.req("GET", u2)
                    hb2 = hb.replace("\\/", "/")
                    print(f"   seguiu para {mascara(u2)[:80]}: {len(hb)} bytes", flush=True)
                    if re.search(r"id_sc_field_", hb2):
                        break
                except Exception as e:
                    print(f"   seguir {mascara(u2)[:80]}: {type(e).__name__}", flush=True)
        cs = sorted({c for c in re.findall(r"id_sc_field_([a-z0-9_]+?)_\d+", hb2)})
        rot = [(c, texto(r, 50)) for c, r in re.findall(r"id=[\"']hidden_field_label_([a-z0-9_]+)[\"'][^>]*>(.*?)</t[dh]>", hb2, re.S | re.I)]
        ls = P.linhas(hb)
        datas = sorted(d for r in ls for k, val in r.items() if "dat" in k or "venc" in k or "pag" in k for d in [P.data_iso(val)] if d)
        print(f"   tipo '{v[:30] or 'todos'}': {len(hb)} bytes · registros={P.total_registros(hb)} · campos={cs} · rótulos={rot} · datas 1ª pág: {datas[:1] + datas[-1:]}", flush=True)


def folha_fiorilli():
    """Exportação JSON de servidores do Fiorilli da Câmara CG (45.225.6.93:8079): campos e lotação por servidor.
    Imprime só nomes de campo, lotações (nomes de gabinete/setor), contagens e somas — nunca nome ou documento."""
    import collections, requests
    base = "http://45.225.6.93:8079/transparencia/VersaoJson/Pessoal/?Listagem=Servidores&Empresa=1"
    sess = requests.Session(); sess.headers.update({"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)"})
    for mes in (11, 12):
        for param in ("Ano=2026&ConectarExercicio=2026", "Exercicio=2026"):
            time.sleep(7)
            try:
                r = sess.get(f"{base}&{param}&MesFinalPeriodo={mes:02d}", timeout=120)
                regs = r.json() if r.status_code == 200 else None
            except Exception as e:
                print(f"\n== folha {mes:02d}/2026 ({param.split('=')[0]}): {type(e).__name__}", flush=True)
                continue
            if BLOQ.search(r.text or ""):
                print(f"BLOQUEIO|folha Fiorilli", flush=True)
                return
            if not isinstance(regs, list) or not regs:
                print(f"\n== folha {mes:02d}/2026 ({param.split('=')[0]}): HTTP {r.status_code}, sem lista", flush=True)
                continue
            chaves = list(regs[0].keys())
            print(f"\n== folha {mes:02d}/2026 ({param.split('=')[0]}): {len(regs)} registros · campos: {chaves}", flush=True)
            def val(v):
                try:
                    return float(str(v).replace(".", "").replace(",", ".")) if isinstance(v, str) and "," in str(v) else float(v or 0)
                except Exception:
                    return 0.0
            cp = next((c for c in chaves if "PROVENTO" in c.upper()), None)
            for c in chaves:
                if re.search(r"LOTA|LOCAL|DIVIS|SETOR|DEPART|UNIDADE|SECRET|ORGAO|CENTRO|TRABALHO", c, re.I):
                    cnt = collections.Counter(str(x.get(c) or "").strip() for x in regs)
                    soma = collections.defaultdict(float)
                    for x in regs:
                        soma[str(x.get(c) or "").strip()] += val(x.get(cp)) if cp else 0
                    print(f"   campo {c}: {len(cnt)} valores distintos · " + " | ".join(f"{k or '(vazio)'}: {n} / R$ {soma[k]:,.2f}" for k, n in cnt.most_common(60)), flush=True)
            alvo = [x for x in regs if "ASSISTENTE PARLAMENTAR V" == str(x.get("CARGO") or "").strip().upper() and abs(val(x.get(cp)) - 5748.01) < 0.02]
            print(f"   Assistente Parlamentar V com proventos R$ 5.748,01: {len(alvo)} registro(s) · lotação: {[{c: x.get(c) for c in chaves if re.search(r'LOTA|LOCAL|DIVIS|SETOR|TRABALHO', c, re.I)} for x in alvo]}", flush=True)
            break


def folha_desligados(sha="f229b9ddd139625dca314ce1070830d0c3620c71"):
    """Cruza (no runner, em memória) a folha 11/2026 com local de trabalho publicada no nosso repositório até 15/12/2026
    com a exportação de hoje, pelo nome; imprime só contagens e somas por gabinete, com e sem desligados.
    26/12/2026: o commit do snapshot é o de depois da reescrita do histórico (o SHA antigo deixa de existir); para cada
    desligado de gabinete imprime só a POSIÇÃO na lista pública de 15/12 (servidoresNomes.lista) e a data — nenhum nome no
    log —, para a prévia dos gabinetes marcar "desligado em DD/MM/AAAA" (decisão do dono de 25/12/2026)."""
    import collections, requests, unicodedata
    sa = lambda t: re.sub(r"[^A-Z0-9 ]", "", unicodedata.normalize("NFKD", str(t or "").upper()).encode("ascii", "ignore").decode()).strip()
    snap = requests.get(f"https://raw.githubusercontent.com/cofreabertoms/cofre-aberto-ms/{sha}/dados/camara_municipal.json", timeout=120).json()
    lot, pos = {}, {}
    for i, (nome, cargo, lotacao) in enumerate(snap["servidoresNomes"]["lista"]):
        lot.setdefault(sa(nome), set()).add(lotacao)
        pos.setdefault(sa(nome), i)
    marcados = []
    vers = {sa(v["nome"]) for v in snap["vereadores"]}
    time.sleep(7)
    regs = requests.get("http://45.225.6.93:8079/transparencia/VersaoJson/Pessoal/?Listagem=Servidores&Empresa=1&Ano=2026&ConectarExercicio=2026&MesFinalPeriodo=11",
                        timeout=120, headers={"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)"}).json()
    def val(v):
        return float(str(v).replace(".", "").replace(",", ".")) if isinstance(v, str) and "," in str(v) else float(v or 0)
    tot = collections.Counter(); des = collections.Counter(); s_tot = collections.defaultdict(float); s_des = collections.defaultdict(float)
    sem_lot = ambig = 0
    for x in regs:
        ls = lot.get(sa(x.get("NOME")))
        if not ls:
            sem_lot += 1; continue
        if len(ls) > 1:
            ambig += 1; continue
        l = next(iter(ls))
        tot[l] += 1; s_tot[l] += val(x.get("PROVENTOS"))
        if str(x.get("DATADESLIGAMENTO") or "").strip():
            des[l] += 1; s_des[l] += val(x.get("PROVENTOS"))
            marcados.append((pos[sa(x.get("NOME"))], l, str(x.get("DATADESLIGAMENTO")).strip()[:10]))
    gab = [l for l in tot if sa(l) in vers]
    print(f"\n== folha 11/2026 de hoje × local de trabalho de 15/12: casados {sum(tot.values())} · sem lotação conhecida {sem_lot} · nome repetido {ambig}", flush=True)
    print(f"   gabinetes: {sum(tot[l] for l in gab)} servidores / R$ {sum(s_tot[l] for l in gab):,.2f}; com data de desligamento: {sum(des[l] for l in gab)} / R$ {sum(s_des[l] for l in gab):,.2f}; sem desligados: {sum(tot[l]-des[l] for l in gab)} / R$ {sum(s_tot[l]-s_des[l] for l in gab):,.2f}", flush=True)
    for l in sorted(gab, key=lambda k: -s_tot[k]):
        if des[l] or "RIVERTON" in sa(l):
            print(f"   {l}: {tot[l]} / R$ {s_tot[l]:,.2f} · desligados {des[l]} / R$ {s_des[l]:,.2f} · sem desligados {tot[l]-des[l]} / R$ {s_tot[l]-s_des[l]:,.2f}", flush=True)
    for i, l, dt in sorted(m for m in marcados if sa(m[1]) in vers):
        print(f"   desligado de gabinete: posição {i} na lista de 15/12 · {l} · data {dt}", flush=True)
    d = collections.Counter(str(x.get("DATADESLIGAMENTO") or "")[:7] for x in regs if str(x.get("DATADESLIGAMENTO") or "").strip())
    print(f"   desligamentos por mês (folha inteira): {sorted(d.items())}", flush=True)


def grade(app, anos_seletor):
    caminho = f"/{app}/"
    print(f"\n######## {caminho}", flush=True)
    s = P.Sessao()
    try:
        h = s.abrir(caminho, 2026)
    except Exception as e:
        print(f"   não abriu: {type(e).__name__}: {str(e)[:120]}", flush=True)
        return
    h2 = h.replace("\\/", "/")
    rotulos = re.findall(r"id=[\"']hidden_field_label_([a-z0-9_]+)[\"'][^>]*>(.*?)</t[dh]>", h2, re.S | re.I)
    campos = sorted({c for c in re.findall(r"id_sc_field_([a-z0-9_]+?)_\d+", h2)})
    print(f"   colunas visíveis (campo: rótulo): {[(c, texto(r, 60)) for c, r in rotulos]}", flush=True)
    print(f"   campos nas linhas: {campos}", flush=True)
    decl = sorted(set(re.findall(r"[\"']([a-z][a-z0-9_]{2,40})[\"']\s*:\s*\{[^{}]{0,80}(?:label|visible|type)", h2)))
    print(f"   campos declarados no código da grade: {decl[:80]}", flush=True)
    botoes = sorted({f"{i} ({texto(t, 40)})" for i, t in re.findall(r"id=[\"'](sc_[A-Za-z0-9_]+_(?:top|bot))[\"'][^>]*?(?:title=[\"']([^\"']*)[\"'])?", h2)})
    print(f"   botões: {botoes}", flush=True)
    exp = sorted(set(re.findall(r"\b(xls|xlsx|csv|pdf|xml|json|rtf|word|doc|print|imprimir)\b", h2, re.I)), key=str.lower)
    print(f"   exportações citadas: {exp}", flush=True)
    outras = sorted(set(APP.findall(h2)) - {app})
    print(f"   outras telas citadas pela grade (detalhe/ligadas): {outras}", flush=True)
    onc = sorted({mascara(o)[:160] for o in re.findall(r"onclick=[\"']([^\"']{1,300})", h2)})
    print(f"   ações onclick distintas ({len(onc)}): " + " || ".join(onc[:60]), flush=True)
    fs = re.search(r"<select[^>]*name=[\"']nmgp_fast_search[\"'][^>]*>(.*?)</select>", h2, re.S | re.I)
    if fs:
        print(f"   campos pesquisáveis (busca rápida): {[(v, texto(r, 50)) for v, r in re.findall(r'<option[^>]*value=[\"\']([^\"\']*)[\"\'][^>]*>(.*?)</option>', fs.group(1), re.S | re.I)]}", flush=True)
    filtros = sorted({f"{n} ({len(re.findall(r'<option', r, re.I))} opções)" for n, r in re.findall(r"<select[^>]*name=[\"']([^\"']+)[\"'][^>]*>(.*?)</select>", h2, re.S | re.I)})
    print(f"   filtros (select, sem as opções): {filtros[:20]}", flush=True)
    anos = sorted(set(anos_seletor) | set(int(a) for a in re.findall(r"<option[^>]*value=[\"']?((?:19|20)\d{2})[\"' >]", h2))) or list(range(2026, 2009, -1))
    print(f"   anos a testar: {anos}", flush=True)
    vazios = 0
    for ano in sorted(anos, reverse=True):
        try:
            s.req("POST", "/set_ano_session/", data={"ano": str(ano)})
            hy = s.req("POST", caminho, data={"nmgp_start": "SC"})
        except Exception as e:
            print(f"   {ano}: {type(e).__name__}", flush=True)
            continue
        n = P.total_registros(hy)
        ls = P.linhas(hy)
        datas = sorted(d for r in ls for k, v in r.items() if "data" in k for d in [P.data_iso(v)] if d)
        tot = P.total_geral(hy)
        print(f"   {ano}: registros={n} · datas na 1ª página: {datas[0] + ' → ' + datas[-1] if datas else '—'} · total geral: {tot}", flush=True)
        vazios = vazios + 1 if not n else 0
        if vazios >= 3 and not anos_seletor:
            print("   (3 anos seguidos sem registro — parando)", flush=True)
            break


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--etapas", default="descoberta,navegador,grades")
    a = ap.parse_args()
    apps, anos = set(), []
    if "descoberta" in a.etapas:
        x, anos = descoberta()
        apps |= set(x)
    if "navegador" in a.etapas:
        apps |= navegador()
    grades = sorted({x for x in apps if x.startswith("grid_")} | {"grid_despesa_v2", "grid_diarias", "grid_repasse_duodecimo"})
    if "cronologia" in a.etapas:
        grades = ["cronologia_pagamento"]
    if "detalhes" in a.etapas:
        detalhes()
    if "codigo" in a.etapas:
        codigo()
    if "cronologia2" in a.etapas:
        cronologia2()
    if "detalhe2" in a.etapas:
        for app, det in (("grid_despesa_v2", "form_despesa_detalhada"), ("grid_diarias", "form_diaria_detalhada"),
                         ("grid_repasse_duodecimo", "form_camara_vw_repasse_duodecimo")):
            detalhe(app, det)
    if "cronologia3" in a.etapas:
        cronologia3()
    if "folha" in a.etapas.split(","):
        folha_fiorilli()
    if "desligados" in a.etapas:
        folha_desligados()
    tematicas = sorted(x for x in apps if TEMA.search(x))
    print(f"\n== telas encontradas no total: {sorted(apps)}", flush=True)
    print(f"== telas com tema de interesse (folha, contratos, licitações, verba…): {tematicas}", flush=True)
    if "grades" in a.etapas:
        for g in grades:
            grade(g, anos)
    print("\nFIM", flush=True)


if __name__ == "__main__":
    main()
