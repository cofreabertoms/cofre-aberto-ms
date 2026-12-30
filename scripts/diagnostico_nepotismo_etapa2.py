#!/usr/bin/env python3
"""Diagnóstico SÓ LEITURA (pedido do dono em 30/12/2026, item 4 do nepotismo cruzado): onde está a lista de comissionados
(nome, cargo, lotação, data de nomeação) da Defensoria Pública de MS, das estatais fora da folha do Governo (Sanesul e
MSGás) e das prefeituras e câmaras de Dourados, Três Lagoas, Corumbá e Ponta Porã, e se respondem do Actions.

O log traz só ESTRUTURA: código HTTP, tamanho, captcha, links de pessoal achados na página, nomes dos campos da folha e a
contagem por tipo de vínculo — nunca nome, matrícula, CPF ou linha de registro. 1 acesso a cada 7 s; captcha = para.
"""
import re, sys, time
from collections import Counter
from urllib.parse import urljoin

import requests

UA = {"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica; diagnostico so leitura)"}
PAUSA = 7
CAPTCHA = re.compile(r"g-recaptcha|hcaptcha|bot verification|cf-challenge|turnstile", re.I)
PESSOAL = re.compile(r"pessoal|servidor|comissionad|cargo|lota|folha|remunera|quadro|empregad|nomea", re.I)
# Fiorilli SCPI (mesmo formato da folha da Câmara de CG): /VersaoJson/Pessoal/?Listagem=Servidores
FIORILLI = [
    ("Prefeitura de Três Lagoas", "http://pmtreslagoas.rcmsuporte.com.br:8079/transparencia", "1"),
    ("Câmara de Três Lagoas", "http://pmtreslagoas.rcmsuporte.com.br:8079/transparenciacm", "1"),
    ("Prefeitura de Corumbá", "http://swb.corumba.ms.gov.br:8079/transparencia", "1"),
    ("Câmara de Corumbá", "http://swb.corumba.ms.gov.br:8079/transparenciacm", "1"),
    ("Prefeitura de Ponta Porã", "https://contabilidade.pontapora.ms.gov.br/transparencia", "1"),
    ("Câmara de Ponta Porã", "https://contabilidade.pontapora.ms.gov.br/transparenciacm", "1"),
]
PAGINAS = {
    "Defensoria Pública de MS": ["https://intranet.defensoria.ms.def.br/portais/transparencia/home.jsf",
                                 "https://transparencia.defensoria.ms.def.br/transparencia/api"],
    "Sanesul": ["https://www.sanesul.ms.gov.br/transparencia", "https://www.sanesul.ms.gov.br/"],
    "MSGás": ["https://www.msgas.com.br/transparencia", "https://www.msgas.com.br/"],
    "Prefeitura de Dourados": ["https://www.dourados.ms.gov.br/", "https://transparencia.dourados.ms.gov.br/"],
    "Câmara de Dourados": ["https://www.camaradourados.ms.gov.br/", "https://www.camaradourados.ms.gov.br/transparencia"],
}
VINCULO = re.compile(r"VINCULO|REGIME|NATUREZA|TIPO", re.I)
DATA = re.compile(r"ADMISS|NOMEA|POSSE|INICIO|DATA", re.I)


def esperar(estado):
    if estado["n"]:
        time.sleep(PAUSA)
    estado["n"] += 1


def pagina(s, nome, urls, estado):
    print(f"== {nome}")
    for u in urls:
        esperar(estado)
        try:
            r = s.get(u, timeout=45)
        except requests.RequestException as e:
            print(f"  {u}: sem resposta ({type(e).__name__})")
            continue
        t = r.text or ""
        if CAPTCHA.search(t):
            print(f"  {u}: HTTP {r.status_code} com captcha — parado aqui")
            return
        links = sorted({urljoin(r.url, h) for h, txt in re.findall(r'href="([^"#]+)"[^>]*>([^<]{0,80})', t, re.I)
                        if PESSOAL.search(h + " " + txt)})[:15]
        print(f"  {u}: HTTP {r.status_code} → {r.url} | {len(t)} caracteres | {r.headers.get('content-type', '')[:40]}")
        print(f"    links de pessoal ({len(links)}): {links}")


def fiorilli(s, nome, base, emp, estado):
    print(f"== {nome} (Fiorilli)")
    url = f"{base}/VersaoJson/Pessoal/?Listagem=Servidores&Empresa={emp}&Ano=2026&ConectarExercicio=2026&MesFinalPeriodo=11"
    esperar(estado)
    try:
        r = s.get(url, timeout=120)
    except requests.RequestException as e:
        print(f"  folha 11/2026: sem resposta ({type(e).__name__})")
        return
    try:
        d = r.json()
    except ValueError:
        print(f"  folha 11/2026: HTTP {r.status_code}, não é JSON ({len(r.text)} caracteres)")
        return
    lst = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list)), []) if isinstance(d, dict) else []
    campos = sorted({k for x in lst[:200] if isinstance(x, dict) for k in x})
    print(f"  folha 11/2026: HTTP {r.status_code} | {len(lst)} registros | campos: {campos}")
    for c in campos:
        if VINCULO.search(c) and not DATA.search(c):
            print(f"    {c}: {Counter(str(x.get(c) or '').strip()[:40] for x in lst).most_common(8)}")
    datas = [c for c in campos if DATA.search(c)]
    print(f"    campos de data: {datas} (preenchidos: {[sum(1 for x in lst if x.get(c)) for c in datas]})")


def main():
    s = requests.Session()
    s.headers.update(UA)
    estado = {"n": 0}
    for nome, base, emp in FIORILLI:
        fiorilli(s, nome, base, emp, estado)
    for nome, urls in PAGINAS.items():
        pagina(s, nome, urls, estado)
    return 0


if __name__ == "__main__":
    sys.exit(main())
