#!/usr/bin/env python3
"""Bloco das emendas impositivas municipais na página de cada vereador de CG.

15/12/2026 (aprovado pelo dono): autor -> entidade -> valor indicado, do anexo
da LOA 2026 no Diogrande com as leis de alteração (vale o ato mais recente).
Pago por emenda fica "não verificado" com o motivo (MROSC 403; empenhos da
Prefeitura não separam emenda). Sem nome de servidor comum; sem CPF.
"""
import html
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_CACHE = None


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]", " ", s).strip()


def dados():
    global _CACHE
    if _CACHE is None:
        try:
            _CACHE = json.loads((ROOT / "dados" / "emendas_vereadores_cg.json").read_text(encoding="utf-8"))
        except Exception:
            _CACHE = {"itens": []}
    return _CACHE


def brl(v):
    return "R$ " + f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def do_vereador(nome):
    n = _norm(nome)
    return [r for r in dados().get("itens") or [] if _norm(r.get("vereador")) == n]


def bloco(nome):
    itens = do_vereador(nome)
    if not itens:
        return ""
    total = sum(r["valor"] for r in itens)
    saude = sum(r["valor"] for r in itens if "SAUDE" in _norm(r.get("area")))
    linhas = "".join(
        f"<tr><td>{html.escape(str(r['numero']))}</td>"
        f"<td>{html.escape(r.get('entidade') or 'não verificado — entidade não destacada no texto da emenda')}"
        f"<br><small>{html.escape((r.get('texto') or '')[:220])}</small></td>"
        f"<td>{html.escape(r.get('area') or 'não verificado')}</td>"
        f"<td style='text-align:right'>{brl(r['valor'])}</td>"
        f"<td>não verificado</td></tr>"
        for r in itens)
    return f"""<h2 id="emendas-impositivas">Emendas impositivas municipais de 2026</h2>
<p>{html.escape(nome)} indicou <strong>{brl(total)}</strong> em {len(itens)} emendas impositivas
na LOA 2026, sendo {brl(saude)} para a área da saúde (a regra é metade da cota para saúde).
O valor <strong>pago</strong> de cada emenda está <strong>não verificado</strong>: a plataforma
MROSC respondeu 403 em 15/12/2026 e os empenhos publicados da Prefeitura não separam o que é
emenda impositiva. Veja todas em <a href="/emendas-vereadores-campo-grande/">Emendas dos
vereadores de Campo Grande</a>.</p>
<div style="overflow-x:auto"><table><thead><tr><th>Nº</th><th>Entidade / texto da emenda</th>
<th>Área</th><th style="text-align:right">Indicado</th><th>Pago</th></tr></thead>
<tbody>{linhas}</tbody></table></div>"""
