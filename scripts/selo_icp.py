#!/usr/bin/env python3
"""Selo do ICP por base — mudança só de EXIBIÇÃO aprovada pelo dono em 27/12/2026. A regra e o cálculo do ICP não mudam.

A nota numérica sai da vitrine e fica só em "Sobre → Confiabilidade" (/confiabilidade/ e a aba do painel). Nas outras
páginas, no lugar da nota, um selo por base, com as cores fixas do site:

  verde    "Conferido na fonte"       status verificado / verificado_reforcado, sem divergência aberta nem problema na fonte
  cinza    "Conferência parcial"      status parcial, consistente (só testes internos), pendente (em implantação),
                                       falha_coleta (dado da coleta anterior), sem conferência, ou com problema na fonte
  vermelho "Divergência com a fonte"  status divergencia (divergência aberta) — link para o caso em Confiabilidade

Ao tocar ou passar o mouse: 1 linha com o motivo, a data da última conferência e o link para Sobre → Confiabilidade.
A correspondência está registrada na seção 3.0 do ICP_DOCUMENTACAO.md.
"""
import html, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICP = ROOT / "dados" / "icp.json"
VERDE, CINZA, VERMELHO = "conferido", "parcial", "divergencia"
ROTULO = {VERDE: "Conferido na fonte", CINZA: "Conferência parcial", VERMELHO: "Divergência com a fonte"}
COR = {VERDE: "#22c55e", CINZA: "#9aa0a6", VERMELHO: "#ef4444"}


def estado(b):
    """(selo, motivo de 1 linha, data da última conferência ou None) de uma base de dados/icp.json."""
    st = (b or {}).get("status") or ""
    cob = (b or {}).get("cobertura") or {}
    data = (cob.get("em") or b.get("ultimaTentativa") or "")[:10] or None
    problemas = bool(b.get("problemasNaFonte")) or "problema na fonte" in json.dumps(b.get("pendencias") or [], ensure_ascii=False).lower()
    if st == "divergencia":
        return VERMELHO, (b.get("alerta") or b.get("motivo") or "divergência aberta com a fonte oficial"), data
    if st in ("verificado", "verificado_reforcado") and not problemas:
        return VERDE, "conferido um a um na fonte oficial, sem divergência aberta", data
    if st == "falha_coleta":
        motivo = "a última coleta falhou; vale o dado da coleta anterior"
    elif st == "pendente":
        motivo = "em implantação: ainda sem conferência na fonte"
    elif st == "consistente":
        motivo = "só testes internos: ainda sem conferência na fonte"
    elif problemas:
        motivo = "há caso com problema na fonte (publicações oficiais que não batem), visível em Confiabilidade"
    else:
        motivo = "conferido em parte na fonte" + (f" ({cob['percentual']:.2f}%)".replace(".", ",") if cob.get("calculavel") and cob.get("percentual") is not None else "")
    return CINZA, motivo, data


def selo_base(base_id, bases=None):
    """{tipo, rotulo, motivo, data} do selo da base, sem a nota (cartões de compartilhar e posts do Instagram)."""
    if bases is None:
        bases = (json.loads(ICP.read_text(encoding="utf-8")) if ICP.exists() else {}).get("bases") or {}
    b = bases.get(base_id)
    if not b:
        return None
    s, motivo, data = estado(b)
    return {"tipo": s, "rotulo": ROTULO[s], "motivo": motivo, "data": data}


def _br(d):
    return f"{d[8:10]}/{d[5:7]}/{d[:4]}" if d and len(d) >= 10 else "sem conferência registrada"


def html_selo(base_id, bases=None):
    """Selo em HTML (sem número), com o motivo no title e link para Sobre → Confiabilidade."""
    if bases is None:
        bases = (json.loads(ICP.read_text(encoding="utf-8")) if ICP.exists() else {}).get("bases") or {}
    b = bases.get(base_id)
    if not b:
        return ""
    s, motivo, data = estado(b)
    dica = f"{b.get('nome') or base_id}: {motivo} · última conferência: {_br(data)} · detalhes em Sobre → Confiabilidade"
    simb = {VERDE: "✓", CINZA: "?", VERMELHO: "⚠"}[s]
    return (f'<a class="selo-icp selo-{s}" href="/confiabilidade/{html.escape(base_id)}/" title="{html.escape(dica)}" '
            f'style="display:inline-flex;align-items:center;gap:5px;font-size:.78rem;font-weight:600;color:{COR[s]};'
            f'border:1px solid {COR[s]};border-radius:999px;padding:2px 9px;text-decoration:none">'
            f'<span aria-hidden="true">{simb}</span>{ROTULO[s]}</a>')


if __name__ == "__main__":
    bases = (json.loads(ICP.read_text(encoding="utf-8")) if ICP.exists() else {}).get("bases") or {}
    for k, b in bases.items():
        print(k, *estado(b))
