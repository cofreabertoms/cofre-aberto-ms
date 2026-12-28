#!/usr/bin/env python3
"""Diagnóstico SÓ LEITURA das 3 fontes de condenações ligadas ao cargo (inventário pedido pelo dono em 27/12/2026, item 2b;
regra de processos aprovada em 25/12/2026). Nada é gravado no repositório; o log mostra só ESTRUTURA (código HTTP,
endereço final, formulários e campos, sinal de captcha, links de download, cabeçalho de CSV e contagens agregadas) —
nunca nome, CPF ou linha de registro. 1 acesso a cada 8 s por site, sem paralelo, sem contornar anti-robô.
"""
import collections, csv, io, re, sys, time, zipfile

import requests

UA = {"User-Agent": "CofreAbertoMS/1.0 (transparencia publica; diagnostico so leitura)"}
PAUSA = 8
CAPTCHA = re.compile(r"recaptcha|hcaptcha|captcha|turnstile|bot verification", re.I)


def estrutura(s, url):
    try:
        r = s.get(url, timeout=60)
    except requests.RequestException as e:
        print(f"  {url}: falhou ({type(e).__name__})")
        return None
    t = r.text if "text" in (r.headers.get("content-type") or "") or "html" in (r.headers.get("content-type") or "") else ""
    forms = re.findall(r"<form[^>]*>", t, re.I)
    campos = sorted(set(re.findall(r"<(?:input|select)[^>]*name=[\"']([^\"']+)", t, re.I)))
    links = sorted(set(l for l in re.findall(r"href=[\"']([^\"']+)", t, re.I)
                       if re.search(r"\.(csv|xlsx?|json|zip|pdf)\b|download|dados-?abertos|api", l, re.I)))
    print(f"  {url}: HTTP {r.status_code} → {r.url} | {len(t)} caracteres | captcha: {'SIM' if CAPTCHA.search(t) else 'não'}")
    print(f"    formulários: {len(forms)} {[f[:120] for f in forms[:4]]}")
    print(f"    campos: {campos[:30]}")
    print(f"    links de dados/download ({len(links)}): {links[:25]}")
    return r


def cabecalho_zip(s, url, uf_col="SG_UF", contar=()):
    try:
        r = s.get(url, timeout=600)
    except requests.RequestException as e:
        print(f"  {url}: falhou ({type(e).__name__})")
        return
    print(f"  {url}: HTTP {r.status_code}, {len(r.content)} bytes")
    if r.status_code != 200:
        return
    z = zipfile.ZipFile(io.BytesIO(r.content))
    nomes = z.namelist()
    print(f"    arquivos: {nomes[:40]}")
    alvo = next((n for n in nomes if n.upper().endswith("_MS.CSV")), None) or next((n for n in nomes if n.upper().endswith(".CSV")), None)
    if not alvo:
        return
    with z.open(alvo) as f:
        rd = csv.reader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";")
        cab = next(rd)
        print(f"    {alvo}: colunas ({len(cab)}): {cab}")
        idx = {c: cab.index(c) for c in contar if c in cab}
        cont = {c: collections.Counter() for c in idx}
        n = 0
        for lin in rd:
            n += 1
            for c, i in idx.items():
                if i < len(lin):
                    cont[c][lin[i]] += 1
        print(f"    linhas: {n}")
        for c, k in cont.items():
            print(f"    contagem {c}: {k.most_common(25)}")


def main():
    s = requests.Session(); s.headers.update(UA)
    print("== A) CNJ — Cadastro Nacional de Condenações Cíveis por Ato de Improbidade e Inelegibilidade")
    for u in ("https://www.cnj.jus.br/improbidade_adm/consultar_requerido.php", "https://www.cnj.jus.br/sistemas/cnciai/",
              "https://www.cnj.jus.br/improbidade_adm/visualizar_condenacao.php"):
        estrutura(s, u); time.sleep(PAUSA)
    print("== B) TCE-MS — contas julgadas irregulares")
    for u in ("https://contasirregulares.tce.ms.gov.br/", "https://www.tce.ms.gov.br/consultas"):
        estrutura(s, u); time.sleep(PAUSA)
    print("== C) TSE — dados abertos (MS; só cabeçalho e contagens agregadas)")
    cabecalho_zip(s, "https://cdn.tse.jus.br/estatistica/sead/odsele/motivo_cassacao/motivo_cassacao_2024.zip",
                  contar=("DS_MOTIVO_CASSACAO", "SG_UF"))
    time.sleep(PAUSA)
    cabecalho_zip(s, "https://cdn.tse.jus.br/estatistica/sead/odsele/consulta_cand/consulta_cand_2024.zip",
                  contar=("DS_SITUACAO_CANDIDATURA", "DS_DETALHE_SITUACAO_CAND", "DS_SIT_TOT_TURNO", "DS_CARGO"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
