#!/usr/bin/env python3
"""Bloco das emendas impositivas municipais na página de cada vereador de CG.

15/12/2026 (aprovado pelo dono): autor -> entidade -> valor indicado, do anexo
da LOA 2026 no Diogrande com as leis de alteração (vale o ato mais recente).
Pago por emenda fica "não verificado" com o motivo (exportação do MROSC sem
modalidade/número da emenda; empenhos da Prefeitura não separam emenda). Sem nome de servidor comum; sem CPF.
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
O valor <strong>pago</strong> de cada emenda está <strong>não verificado</strong>: o cruzamento
com o Monitoramento de Emendas da Prefeitura (15/12/2026) não fechou nenhum dos 320 itens sem
ambiguidade — a execução de 2026 é quase toda emenda de 2025 da legislatura anterior e o pago de
quem bate com a cota de 2026 vem agregado por autor, sem rateio por item. Veja todas em <a href="/emendas-vereadores-campo-grande/">Emendas dos
vereadores de Campo Grande</a>.</p>
<div style="overflow-x:auto"><table><thead><tr><th>Nº</th><th>Entidade / texto da emenda</th>
<th>Área</th><th style="text-align:right">Indicado</th><th>Pago</th></tr></thead>
<tbody>{linhas}</tbody></table></div>"""


_CACHE_INT = None


def dados_interior():
    global _CACHE_INT
    if _CACHE_INT is None:
        try:
            _CACHE_INT = json.loads((ROOT / "dados" / "emendas_vereadores_interior.json").read_text(encoding="utf-8"))
        except Exception:
            _CACHE_INT = {"cidades": []}
    return _CACHE_INT


def cidade_interior(slug):
    for c in dados_interior().get("cidades") or []:
        if c.get("slug") == slug:
            return c
    return None


def _tabela_interior(itens):
    linhas = "".join(
        f"<tr><td>{html.escape(str(r['numero']))}</td>"
        f"<td>{html.escape(r.get('entidade') or 'não verificado — entidade não localizada na fonte')}"
        f"<br><small>{html.escape((r.get('texto') or '')[:220])}</small></td>"
        f"<td>{html.escape(r.get('area') or 'não verificado')}</td>"
        f"<td style='text-align:right'>{brl(r['valor']) if r.get('valor') is not None else 'não verificado'}</td>"
        f"<td>{brl(r['pago']) if r.get('pago') is not None else 'não verificado'}</td></tr>"
        for r in itens)
    return ("<div style='overflow-x:auto'><table><thead><tr><th>Nº</th><th>Entidade / texto da emenda</th>"
            "<th>Área</th><th style='text-align:right'>Indicado</th><th>Pago</th></tr></thead>"
            f"<tbody>{linhas}</tbody></table></div>")


def bloco_interior(slug, nome):
    """Bloco na página do vereador do interior (leva 1: Corumbá, Sidrolândia)."""
    c = cidade_interior(slug)
    if not c:
        return ""
    n = _norm(nome)
    itens = [r for r in c.get("itens") or [] if _norm(r.get("vereador")) == n]
    if not itens:
        # suplente/autor sem página individual ou nome divergente: não inventa vínculo
        return ""
    conhecidos = [r for r in itens if r.get("valor") is not None]
    total = sum(r["valor"] for r in conhecidos)
    saude = sum(r["valor"] for r in conhecidos if r.get("saude"))
    return f"""<h2 id="emendas-impositivas">Emendas impositivas municipais de 2026</h2>
<p>{html.escape(nome)} tem {len(itens)} emendas impositivas registradas em {html.escape(c['cidade'])} em 2026,
somando <strong>{brl(total)}</strong> nos itens com valor localizado ({len(conhecidos)} de {len(itens)}),
sendo {brl(saude)} para a saúde pela classificação da fonte. Item sem valor/entidade localizado e o
pago que não fecha por termo ou empenho identificado ficam <strong>não verificados</strong>, com o motivo
na página de cobertura. Veja todas em <a href="/emendas-vereadores-interior/">Emendas dos vereadores
do interior</a>.</p>
{_tabela_interior(itens)}"""


def bloco_camara(slug):
    """Resumo na página da câmara do interior."""
    c = cidade_interior(slug)
    if not c:
        return ""
    itens = c.get("itens") or []
    conhecidos = [r for r in itens if r.get("valor") is not None]
    total = sum(r["valor"] for r in conhecidos)
    return f"""<h2 id="emendas-impositivas">Emendas impositivas dos vereadores em 2026</h2>
<p>{html.escape(c.get('nota') or '')}</p>
<p>{len(itens)} itens registrados, {brl(total)} nos itens com valor localizado. Autor, entidade,
indicado e pago (ou o motivo do não verificado) em
<a href="/emendas-vereadores-interior/">Emendas dos vereadores do interior</a>.</p>"""
