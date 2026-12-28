#!/usr/bin/env python3
"""Diagnóstico SÓ LEITURA do TCE-MS para o piloto de nepotismo cruzado (pedido do dono em 28/12/2026). Procura onde
estão: a lista oficial de conselheiros, conselheiros substitutos e procuradores do MP de Contas; a folha/servidores
do portal de transparência; e o Diário Oficial do TCE (nomeações com data). O log traz só ESTRUTURA: código HTTP,
endereço final, captcha (se houver, PARA), títulos, links e endpoints de API encontrados no código da página, e
quantas linhas cada consulta devolve — nunca nome ou linha de registro. 1 acesso a cada 7 s, sem paralelo.
"""
import re, sys, time
from urllib.parse import urljoin

import requests

UA = {"User-Agent": "CofreAbertoMS/1.0 (transparencia publica; diagnostico so leitura)"}
PAUSA = 7
CAPTCHA = re.compile(r"recaptcha|hcaptcha|g-recaptcha|turnstile|bot verification|captcha", re.I)
INTERESSE = re.compile(r"conselh|procurador|minist[eé]rio p[uú]blico de contas|substitut|auditor|servidor|folha|remunera|"
                       r"transpar|di[aá]rio|doe|nomea|pessoal|quadro|lota", re.I)
URLS = [
    "https://www.tce.ms.gov.br/composicao",
    "https://www.tce.ms.gov.br/composicao",
    "https://www.tce.ms.gov.br/conselheiros",
    "https://www.tce.ms.gov.br/institucional/composicao",
    "https://transparencia.tce.ms.gov.br/",
    "https://doe.tce.ms.gov.br/",
    "https://www.tce.ms.gov.br/diario-oficial",
]
_parou = False


def get(s, url):
    global _parou
    if _parou:
        return None
    time.sleep(PAUSA)
    try:
        r = s.get(url, timeout=60)
    except requests.RequestException as e:
        print(f"  {url}: falhou ({type(e).__name__})")
        return None
    # captcha só conta em página (HTML/JSON devolvido ao robô); o pacote JavaScript do site cita "captcha" no código de
    # formulários e não é um bloqueio ao acesso
    js = url.split("?")[0].endswith(".js") or "javascript" in (r.headers.get("content-type") or "")
    if not js and CAPTCHA.search(r.text or ""):
        print(f"  {url}: HTTP {r.status_code} — CAPTCHA/anti-robô encontrado: diagnóstico PARADO aqui")
        _parou = True
        return None
    return r


def main():
    s = requests.Session(); s.headers.update(UA)
    vistos_js = set()
    for url in URLS:
        r = get(s, url)
        if r is None:
            continue
        t = r.text or ""
        titulo = re.search(r"<title[^>]*>(.*?)</title>", t, re.S | re.I)
        links = sorted({urljoin(r.url, h) for h in re.findall(r"href=[\"']([^\"'#]+)", t, re.I)})
        bons = [l for l in links if INTERESSE.search(l)]
        print(f"== {url}: HTTP {r.status_code} → {r.url} | {len(t)} caracteres | título: {(titulo.group(1).strip() if titulo else '')[:80]!r}")
        print(f"   links de interesse ({len(bons)}): {bons[:40]}")
        jss = re.findall(r"<script[^>]+src=[\"']([^\"']+\.js[^\"']*)", t, re.I) + re.findall(r"href=[\"']([^\"']+\.js)[\"']", t, re.I)
        jss = [j for j in jss if not re.search(r"vlibras|flowbite|bootstrap|widget|polyfill|gtag|googletag", j)]
        for js in jss[:12]:
            u = urljoin(r.url, js)
            if u in vistos_js or "googletag" in u or "gtag" in u:
                continue
            vistos_js.add(u)
            rj = get(s, u)
            if rj is None:
                continue
            apis = sorted({a for a in re.findall(r"[\"'`](https?://[^\"'`\s]+|/?(?:api|portal-services)/[^\"'`\s]+|/[a-z\-]+/(?:listar|lista|buscar|pesquisa|consulta)[^\"'`\s]*)[\"'`]", rj.text)
                           if INTERESSE.search(a) or "api" in a or "portal-services" in a})
            rotas = sorted({a for a in re.findall(r"[\"'`](/[A-Za-z0-9_\-/{}$.]{3,80})[\"'`]", rj.text)
                            if re.search(r"servid|remunera|folha|pessoal|conselh|composi|membro|autoridad|gabinet|cargo|nomea|lota|diario", a, re.I)})
            print(f"   js {u.split('/')[-1][:50]}: {len(rj.text)} caracteres; endpoints ({len(apis)}): {apis[:40]}; rotas ({len(rotas)}): {rotas[:60]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
