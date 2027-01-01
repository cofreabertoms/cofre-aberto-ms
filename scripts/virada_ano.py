#!/usr/bin/env python3
"""Virada do ano nas bases que filtram pelo ano corrente (pedido do dono, 01/01/2027).

Enquanto o ano novo não tiver registro na fonte, a base publica o ano anterior com o aviso
"dados de 2026; 2027 ainda sem registros na fonte" — nunca página vazia. Quando entra o 1º registro do ano novo, a base
passa a mostrar o ano novo, e o ano anterior continua acessível em dados/ano_anterior/<arquivo>.

Uso no coletor, no lugar de SAIDA.write_text(json.dumps(novo)):
    virada_ano.gravar(SAIDA, novo, tem_dados=<o ano novo tem registro?>, ano=ANO)
"""
import json
from pathlib import Path

DADOS = Path(__file__).resolve().parent.parent / "dados"
PASTA = "ano_anterior"


def aviso(ano):
    return f"dados de {ano - 1}; {ano} ainda sem registros na fonte"


def _ler(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return None


def arquivo_anterior(saida):
    saida = Path(saida)
    return saida.parent / PASTA / saida.name


def gravar(saida, novo, tem_dados, ano, indent=None):
    """Grava `novo` (ano `ano`) ou, se o ano novo ainda não tem registro, o ano anterior com o aviso. Devolve o que gravou."""
    saida = Path(saida)
    arq = arquivo_anterior(saida)
    atual = _ler(saida)
    # guarda a última versão completa do ano anterior (não a cópia com aviso, que já é ela)
    if isinstance(atual, dict) and atual.get("ano") == ano - 1 and not atual.get("anoSemRegistros"):
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_text(saida.read_text(encoding="utf-8"), encoding="utf-8")
    anterior = _ler(arq)
    tem_anterior = isinstance(anterior, dict) and anterior.get("ano") == ano - 1
    rel = f"dados/{PASTA}/{saida.name}"
    if tem_dados or not tem_anterior:
        out = dict(novo)
        if tem_anterior:
            out["anoAnterior"] = {"ano": ano - 1, "arquivo": rel}
    else:
        out = dict(anterior)
        out["anoSemRegistros"] = ano
        out["avisoAno"] = aviso(ano)
        out["arquivoAnoAnterior"] = rel
        if novo.get("ultimaAtualizacao"):  # a coleta rodou hoje (a fonte foi consultada); o dado é o do ano anterior
            out["ultimaAtualizacaoAnoAnterior"] = anterior.get("ultimaAtualizacao")
            out["ultimaAtualizacao"] = novo["ultimaAtualizacao"]
    saida.write_text(json.dumps(out, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":")),
                     encoding="utf-8")
    return out
