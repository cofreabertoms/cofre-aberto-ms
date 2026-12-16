#!/usr/bin/env python3
"""Cofre Aberto MS — Prefeitura de Campo Grande: contratos do PNCP × contratos do SIG-Transparência.

16/12/2026 (decisão do dono de 16/12/2026, item 2): conferência oficial como INDICADOR À PARTE — fonte
independente da coleta (o site lê os contratos no SIG da Prefeitura; o PNCP é outro sistema, nacional),
mostrada no ICP e na página /prefeitura-campo-grande/, SEM mudar nota, peso ou fórmula. As diferenças
aparecem como "sinal de atenção", nunca como acusação.

Critérios, sem tolerância:
- Universo: contratos do PNCP publicados pela Prefeitura (CNPJ 03.501.509/0001-06) com assinatura no ano dos
  contratos do site; fornecedor pessoa jurídica com CNPJ; valor > 0. Pessoa física nunca é cruzada.
- "confere": há no site contrato com o mesmo CNPJ do fornecedor, o mesmo valor (centavo a centavo) e a mesma data
  de início (= assinatura no PNCP).
- "site sem CNPJ": o site tem contrato do mesmo fornecedor (nome igual, sem acento e sem pontuação) com a mesma data,
  mas sem CNPJ — o CNPJ não pode ser conferido (sinal de atenção: lacuna na fonte do site).
- "valor diferente": há no site contrato do mesmo fornecedor (CNPJ ou nome) com a mesma data e valor diferente.
- "ausente no site": nenhum contrato do mesmo fornecedor com a mesma data no site.
Contrato com o mesmo fornecedor em datas diferentes não é casado (sem adivinhação).
"""
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
CNPJ_PREFEITURA = "03501509000106"
IBGE_CG = "5002704"

ROTULOS = {
    "confere": "confere (CNPJ, valor e data iguais)",
    "site_sem_cnpj": "o site não traz o CNPJ do fornecedor (não dá para conferir o CNPJ)",
    "valor_diferente": "valor diferente entre o PNCP e o portal da Prefeitura",
    "ausente_no_site": "contrato do PNCP não encontrado no portal da Prefeitura",
}
SINAIS = ("site_sem_cnpj", "valor_diferente", "ausente_no_site")


def _dig(t):
    return re.sub(r"\D", "", str(t or ""))


def _nome(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()
    t = re.sub(r"[^A-Z0-9 ]", " ", t)
    t = re.sub(r"\b(LTDA|ME|EPP|EIRELI|S A|SA|S/A)\b", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _cent(v):
    try:
        return round(float(v) * 100)
    except (TypeError, ValueError):
        return None


def conferir(pncp=None, contratos=None):
    """Devolve o indicador: {fonte, consultadoEm, ano, comparados, contagem{situação: n}, itens[...]}."""
    pncp = pncp if pncp is not None else json.load(open(DADOS / "pncp_entes.json", encoding="utf-8"))
    contratos = contratos if contratos is not None else json.load(open(DADOS / "prefeitura_contratos.json", encoding="utf-8"))
    mun = (pncp.get("municipios") or {}).get(IBGE_CG) or next(
        (m for m in (pncp.get("municipios") or {}).values() if m.get("cidade") == "Campo Grande"), {})
    pf = mun.get("prefeitura") or {}
    ano = str(contratos.get("ano") or "")
    site = contratos.get("contratos") or []
    itens = []
    for c in pf.get("contratos") or []:
        cnpj = _dig(c.get("cnpjFornecedor"))
        if str(c.get("assinatura") or "")[:4] != ano or len(cnpj) != 14 or not (c.get("valor") or 0) > 0:
            continue
        data = str(c.get("assinatura"))[:10]
        mesma_data = [x for x in site if str(x.get("inicio") or "")[:10] == data]
        por_cnpj = [x for x in mesma_data if _dig(x.get("cnpj")) == cnpj]
        por_nome = [x for x in mesma_data if not _dig(x.get("cnpj")) and _nome(x.get("fornecedor")) == _nome(c.get("fornecedor"))]
        v = _cent(c.get("valor"))
        if any(_cent(x.get("valor")) == v for x in por_cnpj):
            sit, vs = "confere", c.get("valor")
        elif por_cnpj or por_nome:
            iguais = [x for x in por_nome if _cent(x.get("valor")) == v]
            if not por_cnpj and iguais:
                sit, vs = "site_sem_cnpj", iguais[0].get("valor")
            else:
                cand = por_cnpj or por_nome
                sit, vs = "valor_diferente", min(cand, key=lambda x: abs((_cent(x.get("valor")) or 0) - v)).get("valor")
        else:
            sit, vs = "ausente_no_site", None
        itens.append({"numero": c.get("numero"), "assinatura": data, "fornecedor": c.get("fornecedor"), "cnpj": cnpj,
                      "objeto": (c.get("objeto") or "")[:200], "valorPncp": c.get("valor"), "valorSite": vs,
                      "situacao": sit, "rotulo": ROTULOS[sit], "link": c.get("link")})
    cont = {k: sum(1 for i in itens if i["situacao"] == k) for k in ROTULOS}
    return {"fonte": "PNCP — contratos publicados pela Prefeitura de Campo Grande", "consultadoEm": mun.get("consultadoEm"),
            "ano": ano, "comparados": len(itens), "contagem": cont,
            "sinaisAtencao": [i for i in itens if i["situacao"] in SINAIS], "itens": itens}


def texto(ind):
    """Frase única para o ICP e para a página."""
    c = ind["contagem"]
    partes = [f"{c['confere']} de {ind['comparados']} contratos de {ind['ano']} publicados no PNCP iguais ao portal da Prefeitura (CNPJ, valor e data)"]
    if c["site_sem_cnpj"]:
        partes.append(f"{c['site_sem_cnpj']} sem CNPJ no portal")
    if c["valor_diferente"]:
        partes.append(f"{c['valor_diferente']} com valor diferente")
    if c["ausente_no_site"]:
        partes.append(f"{c['ausente_no_site']} não encontrado(s) no portal")
    return "; ".join(partes) + (f" (PNCP lido em {ind['consultadoEm'][8:10]}/{ind['consultadoEm'][5:7]}/{ind['consultadoEm'][:4]})"
                                if ind.get("consultadoEm") else "")


if __name__ == "__main__":
    r = conferir()
    print(texto(r))
    for i in r["sinaisAtencao"]:
        print(" ", i["situacao"], i["assinatura"], i["fornecedor"], i["valorPncp"], i["valorSite"])
