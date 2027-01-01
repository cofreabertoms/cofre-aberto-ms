#!/usr/bin/env python3
"""Quedas de fonte registradas em docs/OPERACAO.md (pedido do dono, 28/12/2026).

Na tabela "Fontes fora do ar, velhas ou bloqueadas", a linha da queda pode trazer marcas entre crases:
  `passo: <nome do passo da coleta>`  → a reserva do GitHub não refaz o job só por esse passo (fica a tentativa diária)
  `monitor: <id da fonte no monitoramento>` → no Testar site, a "falha de coleta" dessa fonte vira aviso por até
                                             7 dias contados da data de registro (1ª coluna); depois volta a ser falha.
  `verificar: <id> até MM/AAAA` → no job "verificar" da coleta, o atraso dessa base vira aviso enquanto o dado mais
                                  recente for exatamente o mês registrado (pedido do dono, 01/01/2027). Dado mais velho
                                  que o registrado (problema nosso) ou atraso não registrado continua falha.
A página continua mostrando a data do dado (nada muda no site nem no ICP).
"""
import re
from datetime import date, timedelta
from pathlib import Path

OPERACAO = Path(__file__).resolve().parent.parent / "docs" / "OPERACAO.md"
DIAS_AVISO = 7


def quedas(texto=None):
    """[{'desde': date, 'fonte': str, 'passos': [..], 'monitor': [..]}] da seção de fontes fora do ar."""
    if texto is None:
        try:
            texto = OPERACAO.read_text(encoding="utf-8")
        except OSError:
            return []
    sec = re.split(r"^## Fontes fora do ar.*$", texto, maxsplit=1, flags=re.M)
    if len(sec) < 2:
        return []
    corpo = re.split(r"^## ", sec[1], maxsplit=1, flags=re.M)[0]
    out = []
    for ln in corpo.splitlines():
        m = re.match(r"^\|\s*(\d{2})/(\d{2})/(\d{4})\s*\|\s*([^|]+)\|", ln)
        if not m:
            continue
        out.append({"desde": date(int(m[3]), int(m[2]), int(m[1])), "fonte": m[4].strip(),
                    "passos": re.findall(r"`passo:\s*([^`]+?)\s*`", ln), "monitor": re.findall(r"`monitor:\s*([^`]+?)\s*`", ln),
                    "verificar": re.findall(r"`verificar:\s*(\S+)\s+até\s+(\d{2}/\d{4})\s*`", ln)})
    return out


def passos_em_queda(texto=None):
    return {p for q in quedas(texto) for p in q["passos"]}


def monitor_em_aviso(hoje, texto=None):
    """{id da fonte: (desde, até)} das quedas registradas há no máximo DIAS_AVISO dias."""
    out = {}
    for q in quedas(texto):
        ate = q["desde"] + timedelta(days=DIAS_AVISO)
        if q["desde"] <= hoje <= ate:
            for fid in q["monitor"]:
                out[fid] = (q["desde"], ate)
    return out


def atraso_registrado(base, mes_ano, texto=None):
    """Data de registro (date) se o atraso da base até mes_ano ("MM/AAAA") está registrado como atraso da fonte; senão None."""
    for q in quedas(texto):
        for b, m in q.get("verificar", []):
            if b == base and m == mes_ano:
                return q["desde"]
    return None
