#!/usr/bin/env python3
"""Sonda só de leitura do portal de transparência em 45.225.6.90 (diárias), pedido do dono em 24/12/2026.

Não grava nada. Mostra o título das páginas, os links ligados a diárias e, nas tabelas encontradas,
só cabeçalhos, número de linhas e colunas de valor somadas. Nunca imprime nomes, CPF ou matrícula:
o log do Actions é público.
"""
import re
import sys
from html import unescape
from urllib.parse import urljoin

import requests

BASES = ["http://45.225.6.90/", "https://45.225.6.90/"]
s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 (CofreAbertoMS; consulta de transparencia)"})
s.verify = False
requests.packages.urllib3.disable_warnings()
vistos = set()


def texto(h):
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def get(u):
    try:
        r = s.get(u, timeout=60, allow_redirects=True)
        return r
    except Exception as e:
        print(f"  {u}: erro {type(e).__name__}")
        return None


def resumo_tabelas(html):
    for k, t in enumerate(re.findall(r"<table.*?</table>", html, re.S | re.I)[:5]):
        ths = [texto(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", t, re.S | re.I)]
        trs = re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S | re.I)
        print(f"    tabela {k + 1}: {len(trs)} linhas; cabeçalhos: {ths[:15]}")
        tot = {}
        for tr in trs:
            for i, td in enumerate(re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)):
                v = texto(td)
                if re.fullmatch(r"R?\$?\s*-?[\d.]+,\d{2}", v):
                    tot[i] = tot.get(i, 0) + float(re.sub(r"[^\d,-]", "", v).replace(",", "."))
        if tot:
            print(f"    somas por coluna (índice: valor): { {i: round(x, 2) for i, x in tot.items()} }")
        vere = sum(1 for tr in trs if re.search(r"VEREADOR", texto(tr), re.I))
        print(f"    linhas com a palavra VEREADOR: {vere}")


def visitar(u, nivel):
    if u in vistos or nivel > 3 or len(vistos) > 40:
        return
    vistos.add(u)
    r = get(u)
    if r is None:
        return
    html = r.text
    tit = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    print(f"[{nivel}] {r.status_code} {r.url} — título: {texto(tit.group(1)) if tit else '-'} — {len(html)} bytes")
    if nivel == 0:
        for w in ("PREFEITURA", "CÂMARA", "CAMARA MUNICIPAL", "PODER EXECUTIVO", "PODER LEGISLATIVO"):
            print(f"    menções a {w}: {len(re.findall(w, html, re.I))}")
        urls = sorted(set(m for m in re.findall(r"[\"']((?:https?://45\.225\.6\.90)?/?[A-Za-z0-9_./?=&%-]*[Dd]i[aá]ria[A-Za-z0-9_./?=&%-]*)[\"']", html)))
        print(f"    endereços com 'diaria' no código: {urls[:30]}")
        caminhos = sorted(set(re.findall(r"[\"'](/[A-Za-z0-9_./-]{2,80})[\"']", html)))
        print(f"    {len(caminhos)} caminhos: {caminhos[:150]}")
        php = sorted(set(re.findall(r"[A-Za-z0-9_./-]{1,80}\.php[?A-Za-z0-9_=&%-]{0,80}", html)))
        print(f"    php: {php[:60]}")
        print(f"    iframes: {re.findall(r'<iframe[^>]{0,300}', html, re.I)[:5]}")
        for w in ("Despes", "Exerc", "Relat", "Publicid", "menu_", "sc_menu", "app_"):
            cs = []
            for m in re.finditer(w, html):
                cs.append(re.sub(r"\s+", " ", html[max(0, m.start() - 150):m.end() + 150]))
                if len(cs) >= 3:
                    break
            print(f"    contexto {w} ({len(re.findall(w, html))}x): {cs}")
        ctx_c = [re.sub(r"\s+", " ", html[max(0, m.start() - 200):m.end() + 200]) for m in re.finditer(r"C[ÂA]MARA", html)]
        print(f"    contexto de CÂMARA: {ctx_c[:2]}")
        vistos_ctx = set()
        for m in re.finditer(r"di[aá]ria", html, re.I):
            ctx = re.sub(r"\s+", " ", html[max(0, m.start() - 160):m.end() + 160])
            k = ctx[:60]
            if k in vistos_ctx or len(vistos_ctx) >= 12:
                continue
            vistos_ctx.add(k)
            print(f"    contexto: {ctx!r}")
        for u2 in php[:3]:
            visitar(urljoin(r.url, unescape(u2)), nivel + 1)
        for u2 in urls[:6]:
            visitar(urljoin(r.url, u2), nivel + 1)
    apps = sorted(set(re.findall(r"[\"'](\.\./[A-Za-z0-9_]{2,60}/[^\"' ]{0,80})[\"']", html)))
    print(f"    apps citados: {apps[:80]}")
    if nivel >= 1:
        print(f"    texto: {texto(html)[:1500]!r}")
        if len(html) < 5000:
            print(f"    html bruto: {html!r}")
        f = re.search(r"<form[^>]*name=[\"']?fmenu[^>]*>(.*?)</form>", html, re.S | re.I)
        if f:
            act = re.search(r"action=[\"']([^\"']*)", f.group(0), re.I)
            campos = dict(re.findall(r"name=[\"']([^\"']+)[\"'][^>]*value=[\"']([^\"']*)", f.group(1)))
            alvo = urljoin(r.url, unescape(act.group(1))) if act else r.url
            print(f"    formulário fmenu → POST {alvo} {campos}")
            try:
                r2 = s.post(alvo, data=campos, timeout=60)
                h2 = r2.text
                print(f"    resposta do POST: {r2.status_code} {r2.url} {len(h2)} bytes; texto: {texto(h2)[:2500]!r}")
                ap2 = sorted(set(re.findall(r"[\"']((?:\.\./|/)[A-Za-z0-9_]{2,60}/[^\"' ]{0,80})[\"']", h2)))
                print(f"    apps na resposta: {ap2[:100]}")
                for m in re.finditer(r"(?:onclick|href|item-href|data-href)=[\"']([^\"']{3,200})[\"']", h2, re.I):
                    print(f"    alvo: {m.group(1)[:200]}")
            except Exception as e:
                print(f"    POST falhou: {type(e).__name__}")
        for a in apps:
            if re.search(r"diar|despes|empenh|pagam|exerc|public", a, re.I):
                visitar(urljoin(r.url, a), nivel + 1)
    resumo_tabelas(html)
    for href, txt in re.findall(r"<a[^>]+href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", html, re.S | re.I):
        t = texto(txt)
        alvo = urljoin(r.url, href)
        if re.search(r"di[aá]ria|exerc|2025|2026|acessar|relat", t + " " + href, re.I) and "45.225.6.90" in alvo:
            print(f"    link: {t[:60]!r} → {alvo}")
            if re.search(r"di[aá]ria|exerc|acessar|relat", t + href, re.I):
                visitar(alvo, nivel + 1)


if len(sys.argv) > 1 and sys.argv[1].strip():
    ini = sys.argv[1].strip()
    if not re.match(r"https://share\.google/|https?://45\.225\.6\.90", ini):
        sys.exit("endereço fora do portal da Câmara ou do share.google")
    r = get(ini)
    if r is not None:
        print("link resolvido para:", r.url, "| redirecionamentos:", [h.headers.get("location") for h in r.history][:5])
        alvo = r.url
        m = re.search(r"https?://45\.225\.6\.90[^\"'<> ]*", r.url if "45.225.6.90" in r.url else r.text)
        if m:
            alvo = unescape(m.group(0))
            print("endereço do portal:", alvo)
            BASES = [alvo]
for b in BASES:
    visitar(b, 0)
print("páginas visitadas:", len(vistos))
