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
    tematicas = sorted(x for x in apps if TEMA.search(x))
    print(f"\n== telas encontradas no total: {sorted(apps)}", flush=True)
    print(f"== telas com tema de interesse (folha, contratos, licitações, verba…): {tematicas}", flush=True)
    if "grades" in a.etapas:
        for g in grades:
            grade(g, anos)
    print("\nFIM", flush=True)


if __name__ == "__main__":
    main()
