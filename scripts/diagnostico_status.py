#!/usr/bin/env python3
"""Cofre Aberto MS — diagnóstico só de status (25/12/2026, pedido do dono): responde? em qual endereço? com que formato?

Para cada URL de URLS (separadas por espaço), um acesso por vez, no mínimo DIAG_RITMO (7) segundos entre acessos ao
mesmo site; captcha/anti-robô = para naquele site e anota. Imprime SÓ: código HTTP, endereço final, tipo de conteúdo,
tamanho, título da página e a FORMA do JSON (lista/objeto, quantidade, nomes dos campos) — nunca valores, porque o log
do Actions é público (folha e despesas trazem nome e documento de pessoas). Não grava nada no repositório.
"""
import json, os, re, time, urllib.parse
import requests

RITMO = float(os.environ.get("DIAG_RITMO") or 7)
ANTIROBO = re.compile(r"bot verification|recaptcha|hcaptcha|cf-chl|just a moment|checking your browser|attention required|"
                      r"one moment, please|captcha", re.I)
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (CofreAbertoMS; transparencia publica; diagnostico)"
ULT, BLOQ = {}, set()


def forma_json(txt):
    try:
        d = json.loads(txt)
    except ValueError:
        return None
    if isinstance(d, list):
        campos = sorted(d[0].keys()) if d and isinstance(d[0], dict) else []
        return f"lista com {len(d)} itens; campos: {campos[:40]}"
    if isinstance(d, dict):
        partes = []
        for k, v in list(d.items())[:25]:
            partes.append(f"{k}:{type(v).__name__}" + (f"[{len(v)}]" if isinstance(v, (list, dict)) else ""))
        return "objeto {" + ", ".join(partes) + "}"
    return type(d).__name__


def main():
    for url in (os.environ.get("URLS") or "").split():
        host = urllib.parse.urlparse(url).netloc
        if host in BLOQ:
            print(f"== {url}\n   não acessado: o site já mostrou anti-robô nesta execução", flush=True)
            continue
        espera = RITMO - (time.monotonic() - ULT.get(host, -1e9))
        if espera > 0:
            time.sleep(espera)
        t = time.monotonic()
        print(f"== {url}", flush=True)
        try:
            r = S.get(url, timeout=(10, 90), allow_redirects=True)
            ULT[host] = time.monotonic()
            ct = r.headers.get("content-type", "")
            txt = r.text if ("text" in ct or "json" in ct or not ct) else ""
            tit = re.search(r"<title[^>]*>(.*?)</title>", txt, re.I | re.S)
            bloq = ANTIROBO.search(txt[:20000]) if txt else None
            if bloq:
                BLOQ.add(host)
            print(f"   HTTP {r.status_code} · {len(r.content)} bytes · {round(time.monotonic() - t, 1)} s · {ct[:40]}", flush=True)
            if r.url != url:
                print(f"   endereço final: {r.url}", flush=True)
            if tit:
                print(f"   título: {re.sub(r'\s+', ' ', tit.group(1)).strip()[:100]}", flush=True)
            if bloq:
                print(f"   ⚠️ anti-robô/captcha ({bloq.group(0)}): parou neste site", flush=True)
            ops = re.findall(r'<option[^>]*value=["\']?(\d{1,3})["\']?[^>]*>([^<]{2,80})</option>', txt or "", re.I)
            if ops:  # seletor de entidade dos portais Fiorilli (nomes de órgãos públicos)
                print(f"   entidades no seletor: {[(v, re.sub(r'\d{6,}', '•••', t.strip())) for v, t in list(dict.fromkeys(ops))[:15]]}", flush=True)
            fj = forma_json(txt) if txt else None
            if fj:
                print(f"   JSON: {fj}", flush=True)
            elif r.status_code >= 400 and txt:
                limpo = re.sub(r"\s+", " ", re.sub(r"(?is)<(script|style).*?</\1>|<[^>]+>", " ", txt)).strip()
                limpo = re.sub(r"\d{3}[.\s]?\d{3}[.\s]?\d{3}[-\s]?\d{2}", "•••", limpo)  # nenhum número com cara de CPF
                print(f"   texto do erro: {limpo[:300]}", flush=True)
        except Exception as e:
            ULT[host] = time.monotonic()
            print(f"   erro: {type(e).__name__}: {str(e)[:160]}", flush=True)


if __name__ == "__main__":
    main()
