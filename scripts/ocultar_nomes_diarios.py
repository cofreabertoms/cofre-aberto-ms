#!/usr/bin/env python3
"""Diários oficiais (DOEMS, ASSOMASUL, ALEMS): oculta nome protegido ao lado de "servidor" — 20/12/2026.

Decisão do dono de 20/12/2026: atos de nomeação/exoneração do DOEMS de 18/12 citavam pessoas que estão na lista de
nomes protegidos do site (a mesma do tests/test_nomes_servidores.py). O ato fica inteiro (número, data, página, cargo,
órgão, link oficial); só o nome protegido é trocado por OCULTO. Sem exceção nova no teste de nomes: o teste continua
valendo para estes arquivos e é ele que define a lista (mesmas funções, importadas, sem cópia da regra).

O DIOGRANDE não passa por aqui: tem a exceção própria aprovada em 17/12/2026 (ABA_DIOGRANDE no teste).

Roda em dois lugares: dentro do coletor (diarios_comum.gravar) e no job commit_e_push logo depois de abrir os
artefatos e antes de qualquer gerador (páginas, planilhas, blocos de empresa), com a lista de nomes do dia.
Uso: python3 scripts/ocultar_nomes_diarios.py        (reescreve dados/doems.json, assomasul.json, diario_alems.json)
"""
import importlib.util
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
ARQUIVOS = ("doems.json", "assomasul.json", "diario_alems.json")
OCULTO = "[nome oculto]"
MOTIVO = ("nome de pessoa na lista de nomes protegidos do site, ao lado de \"servidor\": ocultado "
          "(regra de 20/12/2026); o ato completo está no link oficial")

_CACHE = {}


def _teste():
    if "m" not in _CACHE:
        spec = importlib.util.spec_from_file_location("_teste_nomes", ROOT / "tests" / "test_nomes_servidores.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)  # main() fica protegido por __name__: só carrega as funções
        _CACHE["m"] = m
    return _CACHE["m"]


def protegidos():
    """Mesma lista do teste de nomes: protegidos (sócios, servidores, supersalários fora da aba) menos agentes políticos."""
    if "p" not in _CACHE:
        m = _teste()
        ag = m.agentes_politicos()
        trechos = {" ".join(a.split()[i:i + k]) for a in ag for i in range(len(a.split()))
                   for k in range(3, len(a.split()) - i + 1)}

        def contem_agente(n):
            t = n.split()
            return n in trechos or any(" ".join(t[i:i + k]) in ag for i in range(len(t))
                                       for k in range(3, len(t) + 1) if i + k <= len(t))
        _CACHE["p"] = {n for n in (m.nomes_protegidos() | m.nomes_supersalarios_fora_da_aba()) - ag
                       if not contem_agente(n)}
    return _CACHE["p"]


def _padrao(nome):
    """Regex do nome normalizado que casa no texto original (acentos, caixa e espaços/pontuação entre as palavras)."""
    def letra(c):
        variantes = {c, c.lower()}
        for cod in range(0xC0, 0x17F):
            ch = chr(cod)
            if unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode().upper() == c:
                variantes.update({ch, ch.lower(), ch.upper()})
        return "[" + "".join(sorted(re.escape(v) for v in variantes)) + "]"
    palavras = ["".join(letra(c) for c in p) for p in nome.split()]
    return re.compile(r"(?<![A-Za-zÀ-ÿ])" + r"[\W_]+".join(palavras) + r"(?![A-Za-zÀ-ÿ])")


def _troca(v, pads):
    if isinstance(v, str):
        for p in pads:
            v = p.sub(OCULTO, v)
        return v
    if isinstance(v, list):
        return [_troca(x, pads) for x in v]
    if isinstance(v, dict):
        return {k: _troca(x, pads) for k, x in v.items()}
    return v


def ocultar_atos(atos):
    """Oculta, em cada ato que cita "servidor", os nomes protegidos que o teste de nomes apontaria. Devolve quantos atos."""
    m = _teste()
    prot = protegidos()
    if not prot:
        return 0
    maxn = max(len(x.split()) for x in prot)
    n_atos = 0
    for a in atos:
        texto = json.dumps(a, ensure_ascii=False, indent=1)
        if not m.PAL.search(texto):
            continue
        norm_txt = " " + m.norm(texto) + " "
        candidatos = [p for p in prot if f" {p} " in norm_txt]
        achados = [p for p in candidatos if m.achados(texto, {p}, maxn)]
        if not achados:
            continue
        pads = [_padrao(p) for p in sorted(achados, key=len, reverse=True)]
        novo = _troca({k: v for k, v in a.items() if k not in ("id", "data", "edicao", "pagina", "link")}, pads)
        a.update(novo)
        a["nomeOculto"] = MOTIVO
        n_atos += 1
    return n_atos


def ocultar_arquivo(caminho):
    try:
        d = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    n = ocultar_atos(d.get("atos") or [])
    if n:
        Path(caminho).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return n


def main():
    total = 0
    for nome in ARQUIVOS:
        n = ocultar_arquivo(DADOS / nome)
        total += n
        print(f"🔒 {nome}: {n} ato(s) com nome protegido ocultado")
    return 0


if __name__ == "__main__":
    sys.exit(main())
