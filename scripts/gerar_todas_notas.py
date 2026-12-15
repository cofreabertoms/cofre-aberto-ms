#!/usr/bin/env python3
"""
Cofre Aberto MS — todas as notas da cota em MS numa base só (15/12/2026).

Reúne as notas já coletadas das quatro casas com parlamentar de MS:
ALEMS (25 deputados estaduais), Câmara dos Deputados (8 federais de MS),
Senado (3 senadores de MS) e Câmara de Campo Grande (29 vereadores, verba
indenizatória jan–set/2026 lida dos PDFs). Não coleta nada novo: lê os JSONs
da coleta diária e gera dados/todas_notas_cota_ms.json, que alimenta a página
/todas-as-notas-da-cota-ms/ (busca, filtros e ordenação no navegador).

Categoria comum: cada Casa usa nomes próprios de despesa; para comparar,
cada nota entra em UMA categoria comum pela regra de palavras-chave abaixo,
nesta ordem, sobre a categoria da Casa + a descrição da nota (texto nosso,
regra publicada na página). O que não casa fica em "Outros" — nunca é
forçado para uma categoria. A categoria original da Casa continua na nota.

Documento do fornecedor: CNPJ (14 dígitos) como publicado pela fonte;
pessoa física só no formato mascarado ***.ddd.ddd-**; sem documento na
fonte, o campo fica vazio e a página mostra "não verificado".
"""
import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import agora_local as _agora_local_cg  # noqa: E402 — datas em Campo Grande
import json, re, unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
SAIDA = DADOS / "todas_notas_cota_ms.json"

CASAS = [
    # (chave, rótulo, arquivo, lista de parlamentares, campo das notas, período)
    ("alems", "Deputados estaduais (ALEMS)", "deputados_estaduais_ms.json", "vereadores", "despesas", "2026"),
    ("federais", "Deputados federais de MS (Câmara)", "deputados_federais_ms.json", "deputados", "despesas", "2026"),
    ("senadores", "Senadores de MS (Senado)", "senadores_ms.json", "senadores", "notasCeaps", "2026"),
    ("vereadores-cg", "Vereadores de Campo Grande (Câmara CG)", "camara_municipal.json", "vereadores", "despesas", "jan–set/2026"),
]

# Regra da categoria comum (ordem importa; primeira que casa vale).
REGRAS = [
    ("Advocacia", r"advocacia|juridic"),
    ("Divulgação", r"divulgacao|publicidade|redes sociais|grafic|imprensa|midia|site|marketing"),
    ("Veículos e combustível", r"combustiv|lubrificante|posto|locacao de veiculo|locacao de carro|aluguel de carro|veiculo"),
    ("Viagens", r"passagem|hospedagem|locomocao|viagem|taxi|pedagio|estacionamento|hotel"),
    ("Alimentação", r"alimentacao|restaurante|refeicao"),
    ("Consultorias e assessorias", r"consultoria|assessoria|pesquisa|trabalhos tecnicos|contabilidade|contador|parecer"),
    ("Escritório e apoio", r"escritorio|imovel|aluguel|software|internet|telefonia|telefone|material|expediente|postal|correio|assinatura|moveis|equipamento|seguranca|moradia|condominio|energia|agua"),
]
CATEGORIAS_COMUNS = [c for c, _ in REGRAS] + ["Outros"]


def norm(t):
    return unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().lower()


def categoria_comum(categoria_casa, descricao=""):
    texto = norm(f"{categoria_casa} {descricao}")
    for nome, padrao in REGRAS:
        if re.search(padrao, texto):
            return nome
    return "Outros"


def documento(doc):
    """CNPJ como publicado; CPF só mascarado; vazio quando a fonte não informa."""
    bruto = str(doc or "").strip()
    dig = re.sub(r"\D", "", bruto)
    if len(dig) == 14:
        return f"{dig[:2]}.{dig[2:5]}.{dig[5:8]}/{dig[8:12]}-{dig[12:]}"
    if len(dig) == 11:
        return f"***.{dig[3:6]}.{dig[6:9]}-**"
    if "***" in bruto:  # já mascarado na coleta
        return bruto
    if re.fullmatch(r"\d{2}\.\d{3}\.\d{3}/\d{4}-[Xx]{2}", bruto):
        return bruto.upper()
    return ""


def carregar(nome):
    try:
        return json.load(open(DADOS / nome, encoding="utf-8"))
    except Exception:
        return {}


def notas_da_casa(chave, rotulo, arquivo, campo_parl, campo_notas, periodo):
    d = carregar(arquivo)
    parlamentares, notas = [], []
    for p in d.get(campo_parl) or []:
        nome = p.get("nome") or ""
        lista = []
        for n in p.get(campo_notas) or []:
            categoria = n.get("categoria") or n.get("descricao") or ""
            doc = documento(n.get("cnpj") or n.get("cnpjCpfFornecedor") or n.get("cnpjCpf"))
            nota = {
                "casa": chave, "parlamentar": nome, "data": (n.get("data") or "")[:10],
                "categoriaCasa": categoria, "categoriaComum": categoria_comum(categoria, n.get("descricao") or n.get("detalhamento") or ""),
                "fornecedor": (n.get("fornecedor") or "").strip(), "documentoFornecedor": doc,
                "documento": str(n.get("nf") or n.get("doc") or "").strip(),
                "valor": round(float(n.get("valor") or 0), 2),
                "link": n.get("urlPdf") or n.get("urlNotaFiscal") or "",
            }
            lista.append(nota)
            notas.append(nota)
        total = round(sum(x["valor"] for x in lista), 2)
        por_forn = defaultdict(lambda: {"valor": 0.0, "notas": 0, "nome": "", "documento": ""})
        for x in lista:
            k = x["documentoFornecedor"] if len(re.sub(r"\D", "", x["documentoFornecedor"])) == 14 else norm(x["fornecedor"])
            f = por_forn[k]
            f["valor"] += x["valor"]; f["notas"] += 1
            f["nome"] = f["nome"] or x["fornecedor"]; f["documento"] = f["documento"] or x["documentoFornecedor"]
        top = sorted(por_forn.values(), key=lambda f: -f["valor"])[:10]
        for f in top:
            f["valor"] = round(f["valor"], 2)
            f["pct"] = round(f["valor"] / total * 100, 1) if total else 0
        cat_comum, cat_casa, meses = defaultdict(float), defaultdict(float), defaultdict(float)
        for x in lista:
            cat_comum[x["categoriaComum"]] += x["valor"]
            cat_casa[x["categoriaCasa"] or "não verificado"] += x["valor"]
            if len(x["data"]) == 7 or len(x["data"]) == 10:
                meses[x["data"][:7]] += x["valor"]
        parl = {
            "nome": nome, "casa": chave, "casaRotulo": rotulo, "partido": p.get("partido") or "",
            "total": total, "notas": len(lista),
            "maiorFornecedor": top[0] if top else None,
            "topFornecedores": top,
            "categoriasComuns": {k: round(v, 2) for k, v in sorted(cat_comum.items(), key=lambda kv: -kv[1])},
            "categoriasCasa": {k: round(v, 2) for k, v in sorted(cat_casa.items(), key=lambda kv: -kv[1])},
            "meses": {k: round(meses[k], 2) for k in sorted(meses)},
        }
        if chave == "vereadores-cg":
            verba = p.get("verbaIndenizatoria") or {}
            parl["declarado"] = round(float(verba.get("gastoPago2026") or 0), 2)
            parl["diferencaDeclaradoLido"] = round(parl["declarado"] - total, 2)
        parlamentares.append(parl)
    return d, parlamentares, notas


def main():
    casas, parlamentares, notas = [], [], []
    for chave, rotulo, arquivo, campo_parl, campo_notas, periodo in CASAS:
        d, parl, lista = notas_da_casa(chave, rotulo, arquivo, campo_parl, campo_notas, periodo)
        casa = {"chave": chave, "rotulo": rotulo, "periodo": periodo,
                "parlamentares": len(parl), "notas": len(lista),
                "total": round(sum(x["valor"] for x in lista), 2),
                "atualizadoEm": d.get("ultimaAtualizacao") or ""}
        if chave == "vereadores-cg":
            casa["declarado"] = round(sum(p.get("declarado") or 0 for p in parl), 2)
            casa["diferencaDeclaradoLido"] = round(casa["declarado"] - casa["total"], 2)
        casas.append(casa)
        parlamentares += parl
        notas += lista
    notas.sort(key=lambda x: (x["data"], x["valor"]), reverse=True)
    # top fornecedores no conjunto todo (por CNPJ; pessoa física pelo nome, documento mascarado)
    por_forn = defaultdict(lambda: {"valor": 0.0, "notas": 0, "nome": "", "documento": "", "parlamentares": set()})
    for x in notas:
        k = x["documentoFornecedor"] if len(re.sub(r"\D", "", x["documentoFornecedor"])) == 14 else norm(x["fornecedor"])
        f = por_forn[k]
        f["valor"] += x["valor"]; f["notas"] += 1
        f["nome"] = f["nome"] or x["fornecedor"]; f["documento"] = f["documento"] or x["documentoFornecedor"]
        f["parlamentares"].add(x["parlamentar"])
    total_geral = round(sum(x["valor"] for x in notas), 2)
    top_geral = []
    for f in sorted(por_forn.values(), key=lambda f: -f["valor"])[:20]:
        top_geral.append({"nome": f["nome"], "documento": f["documento"], "valor": round(f["valor"], 2),
                          "notas": f["notas"], "parlamentares": len(f["parlamentares"]),
                          "pct": round(f["valor"] / total_geral * 100, 2) if total_geral else 0})
    meses, cat_comum = defaultdict(float), defaultdict(float)
    for x in notas:
        if len(x["data"]) >= 7:
            meses[x["data"][:7]] += x["valor"]
        cat_comum[x["categoriaComum"]] += x["valor"]
    saida = {
        "geradoEm": _agora_local_cg().isoformat(timespec="seconds"),
        "ano": 2026,
        "regraCategoriaComum": ("Uma categoria comum por nota, pela primeira palavra-chave que casa nesta ordem — "
                                "advocacia/jurídico; divulgação/publicidade/redes sociais/gráficos; combustível/veículo; "
                                "passagem/hospedagem/locomoção; alimentação; consultoria/assessoria; escritório/imóvel/"
                                "software/telefonia/material — sobre a categoria da Casa e a descrição da nota. "
                                "O que não casa fica em Outros. A categoria original da Casa continua em cada nota."),
        "casas": casas,
        "totalNotas": len(notas), "totalGeral": total_geral,
        "totalParlamentares": len(parlamentares),
        "categoriasComuns": CATEGORIAS_COMUNS,
        "totalPorCategoriaComum": {k: round(cat_comum.get(k, 0), 2) for k in CATEGORIAS_COMUNS},
        "meses": {k: round(meses[k], 2) for k in sorted(meses)},
        "topFornecedores": top_geral,
        "parlamentares": sorted(parlamentares, key=lambda p: -p["total"]),
        # nota: [casa, parlamentar, data, categoria da Casa, categoria comum, fornecedor,
        #        documento do fornecedor, documento da nota, valor, link do documento]
        "notas": [[x["casa"], x["parlamentar"], x["data"], x["categoriaCasa"], x["categoriaComum"],
                   x["fornecedor"], x["documentoFornecedor"], x["documento"], x["valor"], x["link"]] for x in notas],
    }
    SAIDA.write_text(json.dumps(saida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"✅ todas_notas_cota_ms.json — {len(notas)} notas, {len(parlamentares)} parlamentares, "
          f"R$ {total_geral:,.2f} ({SAIDA.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
