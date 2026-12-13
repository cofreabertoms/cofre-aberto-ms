#!/usr/bin/env python3
"""Cofre Aberto MS — Piloto TCE-MS de 30 dias, SEM publicar (item 12 aprovado pelo dono em 13/12/2026).

Fonte oficial: Diário Oficial Eletrônico (DOE) do TCE-MS (https://www.tce.ms.gov.br/diario-oficial).
Início do piloto: 14/12/2026. Fim da coleta: 12/01/2027 (30 dias). Depois disso o script
não coleta mais — a avaliação (critério em piloto-tce-ms/README.md) decide se vira bloco
nas páginas, e só com aprovação do dono.

O que grava, só em piloto-tce-ms/ (fora de dados/ e fora do .github/site.txt, ou seja,
não vai para o site): metadados do ato — data, nº do DOE, processo TC, tipo de decisão
(parecer prévio de contas de governo e acórdão de contas de gestão de câmara/prefeitura),
órgão municipal, exercício e link do PDF. NÃO grava ementa, responsável, nome de pessoa
nem CPF: o DOE publica CPF e nome de gestores no texto, e o filtro abaixo descarta
qualquer campo com CPF antes de gravar. A conferência é um a um na avaliação do piloto.
"""
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from datas_cg import hoje as _hoje_cg  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PASTA = ROOT / "piloto-tce-ms"
INICIO = date(2026, 12, 14)
FIM = date(2027, 1, 12)
URL_DOE = "https://www.tce.ms.gov.br/diario-oficial"
CPF_RE = re.compile(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}")
ORGAO_RE = re.compile(
    r"(C[ÂA]MARA MUNICIPAL DE|MUNIC[ÍI]PIO DE|PREFEITURA MUNICIPAL DE)\s+"
    r"([A-ZÀ-Ú][A-ZÀ-Úa-zà-ú' ]{2,40}?)(?=[\n,.;:]|\s+-\s|\s{2,}|$)", re.M)
PROCESSO_RE = re.compile(r"TC[/\s-]*(\d{1,6})[/\s-](\d{4})", re.I)
EXERCICIO_RE = re.compile(r"exerc[íi]cio(?:\s+financeiro)?\s+de\s+(\d{4})", re.I)


def sa(t):
    return unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().upper()


def limpo(valor):
    """Filtro obrigatório: campo com CPF (ou sequência longa de dígitos) nunca é gravado."""
    if valor is None:
        return None
    t = str(valor).strip()
    if CPF_RE.search(t) or re.search(r"\d{9,}", re.sub(r"\D", "", t)) and len(re.sub(r"\D", "", t)) >= 11 \
            and not re.fullmatch(r"TC/\d+/\d{4}", t):
        return None
    return t


def tipo_decisao(trecho_sa):
    if "PARECER PREVIO" in trecho_sa:
        return "parecer prévio (contas de governo)"
    if "ACORDAO" in trecho_sa and "CONTAS" in trecho_sa:
        return "acórdão (contas de gestão)"
    return None


def extrair_atos(texto, doe_numero, doe_data, link):
    """Atos municipais de contas de um DOE já em texto. Só metadados; sem ementa, sem nome, sem CPF."""
    atos, filtrados = [], 0
    # cada ato começa num cabeçalho de decisão; o trecho vai até o próximo cabeçalho
    cabecalhos = [m.start() for m in re.finditer(
        r"(AC[ÓO]RD[ÃA]O|PARECER PR[ÉE]VIO|DECIS[ÃA]O SINGULAR)", texto or "")]
    for i, ini in enumerate(cabecalhos):
        trecho = texto[ini:cabecalhos[i + 1] if i + 1 < len(cabecalhos) else len(texto)]
        tipo = tipo_decisao(sa(trecho[:600]))
        orgao_m = ORGAO_RE.search(trecho[:1500])
        proc_m = PROCESSO_RE.search(trecho[:1500])
        if not tipo or not orgao_m or not proc_m:
            continue
        orgao = limpo(f"{orgao_m.group(1).title()} {orgao_m.group(2).strip().title()}")
        processo = limpo(f"TC/{proc_m.group(1)}/{proc_m.group(2)}")
        exercicio_m = EXERCICIO_RE.search(trecho[:2000])
        if not orgao or not processo:
            filtrados += 1
            continue
        atos.append({"doe": doe_numero, "dataDoe": doe_data, "processo": processo, "tipo": tipo,
                     "orgao": orgao,
                     "exercicio": int(exercicio_m.group(1)) if exercicio_m else None,
                     "link": link})
    return atos, filtrados


def edicoes_da_pagina(html):
    """(número, url) das edições listadas na página do DOE, na ordem da página."""
    out, vistos = [], set()
    for m in re.finditer(r'href="([^"]*(?:diario-oficiais/download\?id=\d+|\.pdf)[^"]*)"', html or ""):
        url = m.group(1)
        if url.startswith("/"):
            url = "https://www.tce.ms.gov.br" + url
        janela = html[max(0, m.start() - 400):m.start() + 400]
        num_m = re.search(r"Di[áa]rio Oficial Eletr[ôo]nico\s+n[ºo°.]?\s*(\d{3,5})", janela)
        numero = int(num_m.group(1)) if num_m else None
        if url not in vistos:
            vistos.add(url)
            out.append((numero, url))
    return out


def main():
    hoje = _hoje_cg()
    if hoje < INICIO:
        print(f"ℹ️ piloto TCE-MS começa em {INICIO.isoformat()} — nada a coletar hoje ({hoje.isoformat()})")
        return
    if hoje > FIM:
        print(f"ℹ️ piloto TCE-MS encerrado em {FIM.isoformat()} — aguardando avaliação, sem coletar")
        return
    import requests
    from pypdf import PdfReader
    import io
    PASTA.mkdir(exist_ok=True)
    estado_p = PASTA / "estado.json"
    estado = json.loads(estado_p.read_text(encoding="utf-8")) if estado_p.exists() else {
        "inicio": INICIO.isoformat(), "fim": FIM.isoformat(), "edicoesVistas": [], "execucoes": []}
    vistas = set(estado.get("edicoesVistas") or [])
    atos_p = PASTA / "atos.jsonl"
    ja = set()
    if atos_p.exists():
        for linha in atos_p.read_text(encoding="utf-8").splitlines():
            if linha.strip():
                a = json.loads(linha)
                ja.add((a.get("doe"), a.get("processo")))
    r = requests.get(URL_DOE, timeout=60, headers={"User-Agent": "CofreAbertoMS/1.0 (piloto TCE-MS)"})
    r.raise_for_status()
    novas, total_atos, total_filtrados = 0, 0, 0
    for numero, url in edicoes_da_pagina(r.text):
        chave = str(numero or url)
        if chave in vistas:
            continue
        vistas.add(chave)
        novas += 1
        try:
            pdf = requests.get(url, timeout=120,
                               headers={"User-Agent": "CofreAbertoMS/1.0 (piloto TCE-MS)"})
            pdf.raise_for_status()
            texto = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(pdf.content)).pages)
        except Exception as exc:  # edição que falhou fica registrada; a próxima execução tenta de novo
            estado.setdefault("erros", []).append(
                {"data": hoje.isoformat(), "doe": numero, "erro": type(exc).__name__})
            vistas.discard(chave)
            continue
        atos, filtrados = extrair_atos(texto, numero, hoje.isoformat(), url)
        total_filtrados += filtrados
        with atos_p.open("a", encoding="utf-8") as fh:
            for a in atos:
                if (a["doe"], a["processo"]) not in ja:
                    fh.write(json.dumps(a, ensure_ascii=False) + "\n")
                    ja.add((a["doe"], a["processo"]))
                    total_atos += 1
    estado["edicoesVistas"] = sorted(vistas)
    estado.setdefault("execucoes", []).append(
        {"data": hoje.isoformat(), "edicoesNovas": novas, "atosNovos": total_atos,
         "camposFiltrados": total_filtrados})
    estado_p.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ piloto TCE-MS ({hoje.isoformat()}): {novas} edição(ões) nova(s), {total_atos} ato(s) "
          f"municipal(is) de contas gravado(s) só em piloto-tce-ms/ (sem publicar, sem nome/CPF)")


if __name__ == "__main__":
    main()
