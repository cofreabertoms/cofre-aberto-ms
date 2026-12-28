#!/usr/bin/env python3
"""Diagnóstico SÓ LEITURA (pedido do dono em 28/12/2026, item 3 do pacote de nepotismo cruzado): onde estão a relação de
membros e de comissionados (nome, cargo, lotação, data de nomeação) do TJMS, do MPMS e da Defensoria Pública de MS, e se
os portais respondem do Actions. O log traz só ESTRUTURA (código HTTP, endereço final, captcha, tamanho, links de
pessoal/servidores e endpoints de API achados no código) — nunca nome ou linha de registro. 1 acesso a cada 7 s;
captcha = para.
"""
import re, sys, time
from urllib.parse import urljoin

import requests

UA = {"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica; diagnostico so leitura)"}
PAUSA = 7
CAPTCHA = re.compile(r"g-recaptcha|hcaptcha|bot verification|cf-challenge|turnstile", re.I)
PESSOAL = re.compile(r"pessoal|servidor|membro|magistrad|desembarg|promotor|procurador|defensor|remunera|folha|comissionad|lota", re.I)
ALVOS = {
    "TJMS": ["https://www.tjms.jus.br/", "https://www.tjms.jus.br/transparencia/", "https://www5.tjms.jus.br/transparencia/"],
    "MPMS": ["https://www.mpms.mp.br/transparencia", "https://transparencia.mpms.mp.br/", "https://transparencia.mpms.mp.br/index.htm"],
    "Defensoria": ["https://transparencia.defensoria.ms.def.br/home",
                   "https://intranet.defensoria.ms.def.br/portais/transparencia/home.jsf"],
}


def main():
    s = requests.Session()
    s.headers.update(UA)
    primeiro = True
    for org, urls in ALVOS.items():
        print(f"== {org}")
        for u in urls:
            if not primeiro:
                time.sleep(PAUSA)
            primeiro = False
            try:
                r = s.get(u, timeout=45)
            except requests.RequestException as e:
                print(f"  {u}: sem resposta ({type(e).__name__}) — provável bloqueio fora do Brasil ou fora do ar")
                continue
            t = r.text or ""
            cap = bool(CAPTCHA.search(t))
            print(f"  {u}: HTTP {r.status_code} → {r.url} | {len(t)} caracteres | captcha: {'SIM — parado' if cap else 'não'}")
            if cap:
                break
            links = sorted({urljoin(r.url, h) for h in re.findall(r'href=["\']([^"\'#]+)', t) if PESSOAL.search(h)})[:25]
            print(f"    links de pessoal ({len(links)}): {links}")
            apis = sorted(set(re.findall(r"https?://[a-zA-Z0-9.-]+/[a-zA-Z0-9/_.-]*(?:api|json|rest|servic)[a-zA-Z0-9/_.-]*", t)))[:15]
            if apis:
                print(f"    endpoints citados: {apis}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
