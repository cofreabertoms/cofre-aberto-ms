#!/usr/bin/env python3
"""Primeiro escalão das prefeituras (17/12/2026): prefeito, vice e secretários titulares.

Nome só de agente político. Secretário escolar, adjunto, subsecretário, secretário
executivo/auxiliar e cargos administrativos de secretaria não entram: sem confirmação
de titularidade, o registro fica fora e a página mostra a cobertura como não
verificada quando a folha não separa o primeiro escalão.
"""
import re
import unicodedata


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ",
                  unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper())).strip()


PREF_RE = re.compile(r"^(VICE )?PREFEIT[OA]( MUNICIPAL)?$")
_EXCLUI = re.compile(r"\b(ADJUNT[OA]|SUBSECRETARI[OA]|ESCOLAR|ESCOLA|AUXILIAR|EXECUTIV[OA]|ADMINISTRATIV[OA]|GABINETE|MESA|EXPEDIENTE|JUNTA|J S M|GERENTE|DIRETOR|COORDENADOR|ASSESSOR|CHEFE)\b")
_SECRETARIO = re.compile(
    r"^SECRETARI[OA] MUNICIPAL\b.*$|^SECRETARI[OA] (DE|DA|DO|DAS|DOS) (?!GABINETE\b).+$")


def eh_primeiro_escalao(cargo):
    if re.match(r"^\s*SECRETARIA\s+MUNICIPAL\b", cargo or "", re.I):
        return False  # nome do órgão, sem acento; titular é SECRETÁRIA
    c = norm(cargo)
    if PREF_RE.match(c):
        return True
    if _EXCLUI.search(c):
        return False
    return bool(_SECRETARIO.match(c))


def eh_secretario(cargo):
    return eh_primeiro_escalao(cargo) and not eh_prefeito_vice(cargo)


def eh_prefeito_vice(cargo):
    return bool(PREF_RE.match(norm(cargo)))


def ordem(cargo):
    c = norm(cargo)
    return 0 if c.startswith("PREFEIT") else 1 if c.startswith("VICE") else 2


def link_ficha(registro):
    """Link oficial individual (ficha/contracheque) se o registro trouxer um.

    Só https, sem sequência de 11+ dígitos (CPF/matrícula longa) na URL.
    """
    if not isinstance(registro, dict):
        return None
    for k, v in registro.items():
        kn = norm(str(k)).replace(" ", "")
        if not any(x in kn for x in ("LINK", "URL", "FICHA", "CONTRACHEQUE", "DETALHE")):
            continue
        if isinstance(v, str) and v.startswith("https://") and not re.search(r"\d{6,}|\d{3}\.\d{3}\.\d{3}-\d{2}|[Cc][Pp][Ff]=|[Mm]atricula=|[Tt]oken=", v):
            return v
    return None


def item(nome, cargo, proventos, descontos, liquido, orgao=None, registro=None):
    return {"nome": nome, "cargo": (cargo or "").strip().upper(),
            "orgao": (orgao or "").strip() or None,
            "proventos": proventos, "descontos": descontos, "liquido": liquido,
            "linkFonte": link_ficha(registro),
            "contracheque": "link oficial" if link_ficha(registro) else
            "não verificado: o portal publica o valor na folha, sem link individual de ficha/contracheque nesta coleta"}


def ordenar(lista):
    return sorted(lista, key=lambda x: (ordem(x.get("cargo")), x.get("cargo") or "", x.get("nome") or ""))


def prefeito_vice(por_mes):
    return {m: [x for x in lista if eh_prefeito_vice(x.get("cargo"))]
            for m, lista in (por_mes or {}).items()
            if any(eh_prefeito_vice(x.get("cargo")) for x in lista)}
