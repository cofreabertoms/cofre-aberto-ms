#!/usr/bin/env python3
"""Nomeações cruzadas — atos de pessoal dos Diários Oficiais já coletados (pedido do dono em 30/12/2026; só fila privada).

Lê os atos que os coletores dos diários já gravaram (DIOGRANDE, DOEMS, Diário da ALEMS e Diário dos Municípios/
Assomasul) e devolve, para cada pessoa nomeada, exonerada ou designada: tipo, nome, cargo, órgão, data, título, link
da página do ato e a autoria (quem assinou).
* Autoria INFERIDA pelo tipo do ato (ex.: decreto "PE" = prefeito(a) de Campo Grande; "ATO ...-PRES." = presidente da
  ALEMS; "DECRETO P" = governador) fica "não verificada" — serve de pista, não conta como autoria identificada.
* Autoria VERIFICADA só quando a página do PDF oficial mostra o bloco de assinatura (nome em maiúsculas seguido do
  cargo de quem assina), e só é buscada para os atos ligados a casos (poucas páginas, 1 acesso a cada 5 s).
* Nome sem extração segura no coletor ("naoVerificado") fica fora — nunca se completa um nome por adivinhação.
Nenhum CPF ou matrícula é lido ou gravado.
"""
import io
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
TIPOS = {"nomeacao": "nomeação/designação", "exoneracao": "exoneração"}
FONTES = (("diogrande.json", "DIOGRANDE"), ("doems.json", "DOEMS"), ("diario_alems.json", "Diário da ALEMS"),
          ("assomasul.json", "Diário dos Municípios (Assomasul)"))
CARGO_ASSINA = re.compile(r"(PREFEIT[OA]\b[^\n]{0,40}|GOVERNADOR[A]?\b[^\n]{0,40}|PRESIDENTE\b[^\n]{0,60}|DEFENSOR[A]?\s+P[ÚU]BLIC[OA][- ]GERAL"
                          r"[^\n]{0,30}|PROCURADOR[A]?[- ]GERAL[^\n]{0,40}|SECRET[ÁA]RI[OA]\b[^\n]{0,60}|DIRETOR[A]?[- ]PRESIDENTE[^\n]{0,40})", re.I)


def _norm(t):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()).strip()


def _j(p, padrao=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def autoria_inferida(fonte, titulo, orgao, municipio=None):
    """Quem provavelmente assinou, pelo tipo do ato. Sempre 'não verificada'."""
    t = _norm(titulo)
    if fonte == "DIOGRANDE":
        if t.startswith("DECRETO"):
            return "Prefeito(a) de Campo Grande"
        return f"titular de {orgao}" if orgao and orgao != "None" else None
    if fonte == "DOEMS":
        if t.startswith("DECRETO"):
            return "Governador(a) de MS"
        m = re.search(r"PORTARIA\s*\"?.?\s*\w?\"?\s*([A-Z]{2,10})\b", t)
        return f"titular de {m.group(1)}" if m else None
    if fonte == "Diário da ALEMS":
        if "PRES" in t:
            return "Presidente da ALEMS"
        if re.search(r"\bMD\b|MESA", t):
            return "Mesa Diretora da ALEMS"
        return None
    if fonte.startswith("Diário dos Municípios"):
        return f"Prefeito(a) de {municipio}" if municipio else None
    return None


def _arquivos(dados, hist_dir):
    for arq, fonte in FONTES:
        yield fonte, _j(dados / arq, {}) or {}
    if hist_dir and Path(hist_dir).is_dir():   # coleta retroativa desde 01/01/2023 (aprovada pelo dono em 30/12/2026; só fila)
        rot = {"diogrande": "DIOGRANDE", "doems": "DOEMS"}
        for p in sorted(Path(hist_dir).glob("*/*.json")):
            if p.parent.name in rot:
                yield rot[p.parent.name], _j(p, {}) or {}


def carregar_atos(dados=DADOS, hist_dir=None):
    """[{fonte, tipo, nome, cargo, orgao, data, titulo, link, autoria, autoriaSituacao}] dos diários coletados
    (e da coleta retroativa em `hist_dir` ou na variável ATOS_HIST_DIR), sem repetir o mesmo ato."""
    import os
    hist_dir = hist_dir or os.environ.get("ATOS_HIST_DIR")
    out, vistos = [], set()
    for fonte, d in _arquivos(dados, hist_dir):
        for a in d.get("atos") or []:
            if a.get("tipo") not in TIPOS:
                continue
            pessoas = a.get("pessoas") or ([{"nome": a.get("nome"), "cargo": None}] if a.get("nome") else [])
            for p in pessoas:
                nome = str(p.get("nome") or "").strip()
                if not nome or len(nome.split()) < 2 or re.search(r"GABINETE|SECRETARIA|PREFEITURA|SERVIDORES", _norm(nome)):
                    continue  # coletor não separou o nome (lista coletiva, órgão no lugar do nome): fica fora
                orgao = a.get("orgaoNome") or a.get("orgao") or p.get("orgao")
                chave = (fonte, _norm(nome), a.get("data") or p.get("data"), a["tipo"])
                if chave in vistos:
                    continue
                vistos.add(chave)
                out.append({"fonte": fonte, "tipo": TIPOS[a["tipo"]], "nome": nome,
                            "cargo": p.get("cargo") or _cargo_do_resumo(a.get("resumo")),
                            "orgao": None if str(orgao) == "None" else orgao, "municipio": a.get("municipio"),
                            "data": a.get("data") or p.get("data"), "titulo": a.get("titulo"), "link": a.get("link"),
                            "autoria": autoria_inferida(fonte, a.get("titulo"), orgao, a.get("municipio")),
                            "autoriaSituacao": "não verificada (inferida pelo tipo do ato)"})
    return out


def _cargo_do_resumo(resumo):
    m = re.search(r"cargo (?:em comissão )?de ([^,.;]{3,80})", str(resumo or ""), re.I)
    return m.group(1).strip() if m else None


def indice(atos):
    """{nome completo normalizado: [atos]} (mais recente primeiro)."""
    import gerar_paginas_notas_camara_cg as regra
    idx = {}
    for a in sorted(atos, key=lambda x: str(x.get("data") or ""), reverse=True):
        idx.setdefault(regra._nome_completo(a["nome"]), []).append(a)
    return idx


def verificar_autoria(ato, sessao=None, pausa=5):
    """Lê a página do PDF do ato e procura o bloco de assinatura (nome em maiúsculas + cargo de quem assina) depois do
    nome da pessoa. Achou: autoriaSituacao = 'verificada no PDF'. Não achou ou erro: fica como estava."""
    link = ato.get("link") or ""
    m = re.search(r"#page=(\d+)", link)
    if not link or not m:
        return ato
    try:
        import requests
        from pypdf import PdfReader
        time.sleep(pausa)
        s = sessao or requests.Session()
        r = s.get(link.split("#")[0], timeout=90, headers={"User-Agent": "CofreAbertoMS/1.0 (transparencia publica)"})
        r.raise_for_status()
        pag = int(m.group(1)) - 1
        leitor = PdfReader(io.BytesIO(r.content))
        texto = "\n".join(leitor.pages[i].extract_text() or "" for i in range(pag, min(pag + 2, len(leitor.pages))))
    except Exception:  # noqa: BLE001
        return ato
    i = _norm(texto).find(_norm(ato["nome"]))
    trecho = texto[max(0, i):] if i >= 0 else texto
    for mm in re.finditer(r"\n\s*([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-ZÁÉÍÓÚÂÊÔÃÕÇ .'-]{6,70})\s*\n\s*" + CARGO_ASSINA.pattern, trecho, re.I):
        nome_ass = re.sub(r"\s+", " ", mm.group(1)).strip()
        if nome_ass.isupper() and len(nome_ass.split()) >= 2:
            return {**ato, "autoria": f"{nome_ass.title()} ({mm.group(2).strip().title()})", "autoriaSituacao": "verificada no PDF"}
    return ato
