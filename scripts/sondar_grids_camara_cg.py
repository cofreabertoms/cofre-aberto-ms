#!/usr/bin/env python3
"""Estrutura das telas do portal novo da Câmara de Campo Grande (45.225.6.90), 24/12/2026. Só leitura.

Abre a sessão pelo menu Scriptcase, mostra o JavaScript que abre cada tela (openIframeForm*) e, em
/grid_diarias/ e /grid_despesa_v2/, só cabeçalhos, número de linhas, campos de formulário e links de
exportação. Nunca imprime o conteúdo das linhas (há nomes de pessoas); o log do Actions é público.
"""
import re
from html import unescape
from urllib.parse import urljoin

import requests

B = "http://45.225.6.90"
s = requests.Session()
s.headers.update({"User-Agent": "Mozilla/5.0 (CofreAbertoMS; consulta de transparencia)"})
s.get(B + "/index/", timeout=60)
s.get(B + "/index/menu_form_php.php?sc_item_menu=menu&sc_apl_menu=homepage_blank&sc_apl_link=%2F&sc_usa_grupo=", timeout=60)
h = s.post(B + "/homepage_blank/", data={"nmgp_parms": "nm_run_menu?#?1?@?nm_apl_menu?#?menu?@?script_case_init?#?1",
                                          "script_case_init": "1", "nm_apl_menu": "menu"}, timeout=60).text
for nome in ("openIframeForm", "openIframeFormRepasse", "openIframeFormCronologia", "openIframeFormDiarias"):
    m = re.search(r"function\s+" + nome + r"\s*\([^)]*\)\s*\{(.{0,1500}?)\n\s*\}", h, re.S)
    corpo = re.sub(r"\s+", " ", m.group(1))[:1500] if m else "não achado"
    print(f"JS {nome}: {corpo}")
cards = re.findall(r"<h\d[^>]*>([^<]{2,80})</h\d>", h)
print("títulos dos cartões:", [unescape(x).strip() for x in cards][:30])


def estrutura(url, metodo="get", dados=None):
    try:
        r = s.post(url, data=dados, timeout=90) if metodo == "post" else s.get(url, timeout=90)
    except Exception as e:
        print(f"  {url}: erro {type(e).__name__}")
        return ""
    t = r.text
    tit = re.search(r"<title[^>]*>(.*?)</title>", t, re.S | re.I)
    print(f"  {r.status_code} {r.url} — título: {unescape(tit.group(1)).strip() if tit else '-'} — {len(t)} bytes")
    ths = [re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in re.findall(r"<t[hd][^>]*class=[\"'][^\"']*(?:Label|label|title|Title)[^\"']*[\"'][^>]*>(.*?)</t[hd]>", t, re.S)]
    print(f"    cabeçalhos: {[x for x in ths if x][:30]}")
    print(f"    linhas de dados (tr com classe scGridFieldOdd/Even): {len(re.findall(r'scGridField(?:Odd|Even)', t))}")
    campos = sorted(set(re.findall(r"<(?:input|select)[^>]*name=[\"']([^\"']+)", t)))
    print(f"    campos de formulário: {campos[:60]}")
    opts = re.findall(r"<option[^>]*value=[\"']([^\"']*)[\"'][^>]*>([^<]{0,40})", t)
    print(f"    opções (valor, rótulo): {opts[:40]}")
    exp = sorted(set(re.findall(r"(nm_gp_move\([^)]{0,80}\)|nmgp_opcao[^\"'&]{0,40}|(?:csv|xls|pdf|json|xml)[_a-z]*\.php[^\"' ]{0,60})", t, re.I)))
    print(f"    exportação/opções: {exp[:40]}")
    return t


for app in ("/grid_diarias/", "/grid_despesa_v2/"):
    print(f"== {app}")
    t = estrutura(B + app)
    f = re.search(r"<form[^>]*>(.*?)</form>", t, re.S | re.I)
    if f and "fmenu" in f.group(0):
        act = re.search(r"action=[\"']([^\"']*)", f.group(0))
        campos = dict(re.findall(r"name=[\"']([^\"']+)[\"'][^>]*value=[\"']([^\"']*)", f.group(1)))
        estrutura(urljoin(B + app, act.group(1)) if act else B + app, "post", campos)
