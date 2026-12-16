#!/usr/bin/env python3
"""16/12/2026: Prefeitura CG — contratos do PNCP × SIG (indicador à parte, sinais de atenção)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import conferencia_pncp_cg as p  # noqa: E402

erros = 0


def check(c, msg):
    global erros
    print(("  ✅ " if c else "  ❌ ") + msg)
    erros += 0 if c else 1


def pn(*cs):
    return {"municipios": {"5002704": {"cidade": "Campo Grande", "consultadoEm": "2026-12-16", "prefeitura": {"contratos": list(cs)}}}}


def c(forn, cnpj, valor, data="2026-03-26"):
    return {"fornecedor": forn, "cnpjFornecedor": cnpj, "valor": valor, "assinatura": data, "numero": "1", "link": "https://pncp.gov.br/x"}


site = {"ano": 2026, "contratos": [
    {"fornecedor": "Alfa Ltda", "cnpj": "11.111.111/0001-11", "valor": 100.0, "inicio": "2026-03-26"},
    {"fornecedor": "BETA COMERCIO LTDA", "cnpj": None, "valor": 200.0, "inicio": "2026-03-26"},
    {"fornecedor": "Gama Ltda", "cnpj": None, "valor": 250.0, "inicio": "2026-03-26"},
    {"fornecedor": "Delta Ltda", "cnpj": "44444444000144", "valor": 400.0, "inicio": "2026-01-02"},
]}
r = p.conferir(pn(c("ALFA LTDA", "11111111000111", 100.0), c("Beta Comércio Ltda.", "22222222000122", 200.0),
                  c("GAMA LTDA", "33333333000133", 300.0), c("Delta Ltda", "44444444000144", 400.0),
                  c("Epsilon", "55555555000155", 500.0), c("Pessoa", "12345678901", 50.0),
                  c("Antigo", "66666666000166", 10.0, "2025-05-01")), site)
s = {i["fornecedor"]: i["situacao"] for i in r["itens"]}
check(s.get("ALFA LTDA") == "confere", "CNPJ, valor e data iguais = confere")
check(s.get("Beta Comércio Ltda.") == "site_sem_cnpj", "mesmo nome, data e valor, site sem CNPJ = sinal de atenção (CNPJ não conferido)")
check(s.get("GAMA LTDA") == "valor_diferente", "mesmo fornecedor e data com valor diferente = sinal de atenção")
check(s.get("Delta Ltda") == "ausente_no_site", "mesmo fornecedor em outra data não é casado (sem adivinhação)")
check(s.get("Epsilon") == "ausente_no_site", "contrato do PNCP sem par no portal = ausente")
check("Pessoa" not in s and "Antigo" not in s, "pessoa física e contrato de outro ano ficam fora do universo")
check(r["comparados"] == 5 and len(r["sinaisAtencao"]) == 4, "contagem: 5 comparados, 4 sinais de atenção")
check("1 de 5" in p.texto(r) and "fraude" not in p.texto(r).lower(), "texto neutro com a contagem")
sys.exit(1 if erros else 0)
