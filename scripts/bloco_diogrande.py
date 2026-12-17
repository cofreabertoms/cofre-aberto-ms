#!/usr/bin/env python3
"""Bloco do DIOGRANDE nas páginas de empresa, órgão, prefeito e vereador.

Piloto aprovado pelo dono em 17/12/2026. Ato de pessoal mostra nome, cargo
e órgão do ato oficial (aprovado pelo dono em 17/12/2026), sem CPF. Empresa casa pela raiz do CNPJ;
órgão, pela sigla; prefeito, pelos decretos de crédito (assinados pela
prefeita); vereador, só se o nome aparecer no título/resumo do ato —
sem vínculo inventado.
"""
import html
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).parent.parent
_CACHE = None


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", s).strip()


def dados():
    global _CACHE
    if _CACHE is None:
        try:
            _CACHE = json.loads((ROOT / "dados" / "diogrande.json").read_text(encoding="utf-8"))
        except Exception:
            _CACHE = {"atos": [], "edicoes": []}
    return _CACHE


def brl(v):
    return "R$ " + f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def data_br(iso):
    a, m, d = str(iso or "")[:10].split("-") if iso else ("", "", "")
    return f"{d}/{m}/{a}" if a else "não verificado"


def linha(a):
    valor = brl(a["valor"]) if a.get("valor") else "não verificado"
    sinais = "".join(f"<br><small>{html.escape(s)}</small>" for s in a.get("sinais") or [])
    nv = "".join(f"<br><small>não verificado: {html.escape(s)}</small>" for s in a.get("naoVerificado") or [])
    return (f"<tr><td>{data_br(a['data'])}<br><small>DIOGRANDE n. {a['edicao']}, p. {a['pagina']}</small></td>"
            f"<td>{html.escape(a['rotulo'])}</td>"
            f"<td>{html.escape(a['titulo'])}"
            + (f"<br><small>{html.escape(a['resumo'][:200])}</small>" if a.get("resumo") else "")
            + "".join(f"<br><small>{html.escape(x['nome'])} — {html.escape(x.get('cargo') or 'cargo não verificado')}</small>"
                      for x in a.get("pessoas") or [] if isinstance(x, dict))
            + sinais + nv + "</td>"
            f"<td>{html.escape(a.get('orgao') or 'não verificado')}</td>"
            f"<td style='text-align:right'>{valor}</td>"
            f"<td><a href='{html.escape(a['link'])}' target='_blank' rel='noopener'>PDF oficial, p. {a['pagina']}</a></td></tr>")


def bloco(atos, titulo="Atos no Diário Oficial de Campo Grande (DIOGRANDE)", limite=30):
    if not atos:
        return ""
    atos = sorted(atos, key=lambda a: a["data"], reverse=True)
    linhas = "".join(linha(a) for a in atos[:limite])
    return f"""<h2 id="diogrande">{html.escape(titulo)}</h2>
<p>{len(atos)} ato(s) localizado(s) nas edições coletadas do DIOGRANDE. Valor que o extrato
não rotula fica <strong>não verificado</strong>; nomeação/exoneração mostra nome e cargo
do ato oficial, sem CPF. Veja todos em <a href="/diario-oficial-campo-grande/">Diário Oficial de
Campo Grande</a>.</p>
<div style="overflow-x:auto"><table><thead><tr><th>Data / edição</th><th>Tipo</th><th>Ato</th>
<th>Órgão</th><th style="text-align:right">Valor</th><th>Fonte</th></tr></thead>
<tbody>{linhas}</tbody></table></div>"""


def _atos_arquivo(nome):
    try:
        return json.loads((ROOT / "dados" / nome).read_text(encoding="utf-8")).get("atos") or []
    except Exception:
        return []


def da_empresa(raiz_cnpj):
    raiz = re.sub(r"\D", "", str(raiz_cnpj or ""))[:8]
    def casa(a):
        return any(re.sub(r"\D", "", c)[:8] == raiz for c in a.get("cnpjs") or [])
    partes = [bloco([a for a in dados().get("atos") or [] if casa(a)])]
    for arquivo, titulo in [("assomasul.json", "Atos no Diário Oficial dos Municípios (ASSOMASUL)"),
                            ("doems.json", "Atos no Diário Oficial do Estado (DOEMS)")]:
        partes.append(bloco([a for a in _atos_arquivo(arquivo) if casa(a)], titulo))
    return "".join(partes)


def do_orgao(sigla):
    return bloco([a for a in dados().get("atos") or [] if a.get("orgao") == sigla])


def do_prefeito():
    return bloco([a for a in dados().get("atos") or [] if a["tipo"] == "decreto-credito"],
                 "Decretos de crédito no Diário Oficial (DIOGRANDE)")


def do_vereador(nome):
    n = _norm(nome)
    return bloco([a for a in dados().get("atos") or []
                  if n and n in _norm(a["titulo"] + " " + (a.get("resumo") or ""))])
