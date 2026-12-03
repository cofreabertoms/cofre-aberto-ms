"""Cofre Aberto MS — verba indenizatória / ressarcimento por vereador nas câmaras do interior (02/12/2026).

Critério (o mesmo para todas as câmaras): empenho do elemento de despesa 3.3.90.93 ("Indenizações e Restituições",
pelo CÓDIGO do elemento, não pelo nome, que muitas vezes vem vazio) cujo favorecido é um dos vereadores da câmara.
Os portais mostram o valor pago a cada vereador, mas não publicam as notas fiscais.
"""
import re
import unicodedata

TEXTO_NOTAS = "o portal mostra o valor pago a cada vereador, mas não publica as notas fiscais"
TEXTO_SEM = ("não verificado: no portal desta câmara não há empenho de indenização (elemento 3.3.90.93) pago a vereador; "
             "se a câmara paga verba indenizatória, ela não aparece separada por vereador")


def _norm(t):
    return [p for p in re.sub(r"[^A-Z ]", " ", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper()).split()
            if len(p) > 2 and p not in ("DOS", "DAS", "DES")]


def e_indenizacao(x):
    el = re.sub(r"\D", "", str(x.get("elemento") or ""))
    return el.endswith("93") or el == "93" or (x.get("categoria") or "").startswith("Indenizações e Restituições")


def vereador_do_favorecido(fornecedor, vereadores):
    f = set(_norm(fornecedor))
    for v in vereadores:
        p = _norm(v)
        if len(p) >= 2 and p[0] in f and p[-1] in f:
            return v
    return None


def verba_por_vereador(dados):
    """{vereador: {"total": R$, "empenhos": [despesa, ...]}} a partir das despesas da câmara (só o ano da coleta)."""
    ver = [v["nome"] for v in dados.get("vereadores") or []]
    out = {}
    for x in (dados.get("despesasInstitucionais") or {}).get("despesas") or []:
        if not e_indenizacao(x):
            continue
        v = vereador_do_favorecido(x.get("fornecedor"), ver)
        if v:
            d = out.setdefault(v, {"total": 0.0, "empenhos": []})
            d["total"] = round(d["total"] + (x.get("valor") or 0), 2)
            d["empenhos"].append(x)
    for d in out.values():
        d["empenhos"].sort(key=lambda x: x.get("data") or "", reverse=True)
    return out
