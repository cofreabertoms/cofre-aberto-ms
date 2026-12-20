#!/usr/bin/env python3
"""Identidade estável das notas da verba da Câmara CG e URL da página própria.

O PDF oficial só abre dentro da sessão do portal (sem link direto e sem chave
publicável). A página própria de cada nota mostra a imagem da página oficial
da prestação onde a nota está discriminada, gerada por
gerar_imagens_notas_camara_cg.py. Sem CPF: página com CPF detectado não vira
imagem (ver o gerador de imagens).
"""
import hashlib, json, re, unicodedata
from pathlib import Path

ROOT = Path(__file__).parent.parent
PASTA_IMAGENS = ROOT / "notas-camara-cg"


def slug(txt):
    t = unicodedata.normalize("NFD", txt or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def _base_id(vereador, nota):
    origem = nota.get("origem") or {}
    bruto = json.dumps([
        slug(vereador), nota.get("data"), nota.get("fornecedor"), nota.get("cnpj"),
        nota.get("valor"), nota.get("nf"), nota.get("ato"), nota.get("competencia"),
        origem.get("pdf"), origem.get("pagina"),
    ], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()[:12]


def anotar_paginas(vereadores):
    """Grava nota['paginaNota'] em cada despesa, na ordem dos dados.

    Notas idênticas em todos os campos ganham sufixo de ocorrência (-2, -3…),
    sempre na mesma ordem, para a URL não mudar entre coletas.
    """
    vistos = {}
    for v in vereadores or []:
        for nota in v.get("despesas") or []:
            base = _base_id(v.get("nome"), nota)
            vistos[base] = vistos.get(base, 0) + 1
            ident = base if vistos[base] == 1 else f"{base}-{vistos[base]}"
            nota["paginaNota"] = f"/vereador/{slug(v.get('nome'))}/nota/{ident}/"
    return vereadores


def imagem_da_nota(nota):
    """Caminho público da imagem da página oficial, ou None sem origem/imagem."""
    origem = nota.get("origem") or {}
    if not origem.get("pdf") or not origem.get("pagina"):
        return None
    nome = f"{origem['pdf']}-p{int(origem['pagina']):03d}.webp"
    return f"/notas-camara-cg/{nome}" if (PASTA_IMAGENS / nome).exists() else None
