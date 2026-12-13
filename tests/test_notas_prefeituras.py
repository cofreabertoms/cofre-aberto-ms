#!/usr/bin/env python3
"""Notas fiscais das prefeituras Fiorilli por fornecedor (13/12/2026, pedido do dono a partir de Aral Moreira).

- coleta empenho a empenho (liquidações → notas), só empenho liquidado;
- fornecedor sem CPF (MEI) e sem nome de pessoa em despesa de pessoal/diária;
- conferência notas × liquidações: divergência registrada com os números, sem dizer qual está certo;
- página da prefeitura mostra ranking, cobertura e notas itemizadas por fornecedor.
"""
import json, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
erros = 0


def check(nome, ok, det=""):
    global erros
    print(("✅ " if ok else "❌ ") + nome + ("" if ok else f" — {det}"))
    erros += 0 if ok else 1


import coletar_prefeituras_ms as cp  # noqa: E402
import prefeituras_notas as pn  # noqa: E402

check("CPF colado no nome do MEI sai", pn.limpar_fornecedor("FULANO DE TAL 12345678901", "30") == "FULANO DE TAL")
check("diária não publica nome da pessoa", "FULANO" not in pn.limpar_fornecedor("FULANO DE TAL", "14"))
check("empresa fica como o portal publica", pn.limpar_fornecedor("EMPRESA LTDA", "39") == "EMPRESA LTDA")

# portal sintético: empenho 1 confere, empenho 2 diverge (nota a menos), empenho 3 é diária sem nota, empenho 4 sem liquidado
LIQS = {("1", "1"): [{"LIQ": "1", "VALOR": "100,00"}], ("1", "2"): [{"LIQ": "1", "VALOR": "200,00"}],
        ("1", "3"): [{"LIQ": "1", "VALOR": "300,00"}]}
NOTAS = {("1", "1", "1"): [{"NOTA": "10", "DTLAN": "05/03/2026 00:00:00", "VALOR": "100,00"}],
         ("1", "2", "1"): [{"NOTA": "20", "DTLAN": "06/03/2026 00:00:00", "VALOR": "150,00"}]}


def get_json(url, tentativas=2, timeout=90):
    import re
    emp = re.search(r"intNumeroEmpenho=(\d+)", url).group(1)
    ent = re.search(r"Empresa=(\d+)", url).group(1)
    if "NotasEmpenhoLiquidacao" in url:
        liq = re.search(r"strNumeroLiquidacao=(\d+)", url).group(1)
        return NOTAS.get((ent, emp, liq), [])
    return LIQS.get((ent, emp), [])


def reg(codigo, elemento, fornecedor, liquidado, pago=None):
    return {"CODIGO": codigo, "TPEM": "OR", "CATEGORIA": "3", "GRUPONATUREZA": "3", "MODALIDADE": "90",
            "ELEMENTO": elemento, "NOMEFOR": fornecedor, "CPFFORMATADO": "12.345.678/0001-90",
            "LIQUIDADO": liquidado, "PAGO": pago if pago is not None else liquidado}


entidades = [{"codigo": "1", "nome": "MUNICIPIO DE TESTE", "registros": [
    reg("1", "30", "EMPRESA A LTDA", "100,00"), reg("2", "39", "EMPRESA B 12345678901", "200,00"),
    reg("3", "14", "SERVIDOR FULANO", "300,00"), reg("4", "30", "EMPRESA C LTDA", "0,00")]}]
bloco = pn.coletar_notas("http://portal-teste/transparencia", 2026, entidades, get_json, cp.valor, cp.data_iso, cp.natureza)
check("só empenho liquidado é consultado", bloco["cobertura"]["empenhosLiquidadosConsultados"] == 3, bloco["cobertura"])
check("notas coletadas e somadas", bloco["quantidade"] == 2 and bloco["total"] == 250.0, bloco)
check("CPF do MEI fora do fornecedor", all("12345678901" not in (n["fornecedor"] or "") for n in bloco["lista"]))
check("divergência registrada com os dois números",
      len(bloco["divergencias"]) == 1 and bloco["divergencias"][0]["somaNotas"] == 150.0
      and bloco["divergencias"][0]["somaLiquidacoes"] == 200.0, bloco["divergencias"])
check("cobertura notas × liquidado", bloco["cobertura"]["liquidadoEntidades"] == 600.0
      and abs(bloco["cobertura"]["notasSobreLiquidado"] - 250 / 600) < 0.001, bloco["cobertura"])
forn = pn.por_fornecedor(bloco["lista"])
check("ranking por fornecedor", forn[0][3] == 150.0 and forn[1][3] == 100.0, forn)

# página
import gerar_paginas_prefeituras as gp  # noqa: E402

d = {"cidade": "Teste", "despesas": {"totalEmpenhado": 1000.0, "totalPago": 900.0, "empenhos": 4, "lista": []},
     "diarias": {}, "folha": {}, "naoVerificado": {}, "notasFiscais": bloco}
html = gp.bloco_notas(d)
check("página: bloco de notas com ranking e itemizadas",
      "Notas fiscais por fornecedor" in html and "EMPRESA A LTDA" in html and "Sinal de atenção" in html
      and "12345678901" not in html, html[:400])
check("página: link para a fonte oficial da nota", "NotasEmpenhoLiquidacao_PorNumeroEmpenho" in html)
check("página sem notas não ganha bloco", gp.bloco_notas({"cidade": "X"}) == "")

print(f"\n{'✅ tudo certo' if not erros else f'❌ {erros} erro(s)'}")
sys.exit(1 if erros else 0)
