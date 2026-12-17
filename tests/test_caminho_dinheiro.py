"""Caminho do dinheiro (13/12/2026, item 9 aprovado pelo dono): protótipo Paranaíba + Aral Moreira,
chave CNPJ declarada, etapa ausente = não verificado, percentual só sem mistura de contratos."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import caminho_dinheiro as cd  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


DADOS = {"cidade": "Cidade Teste", "codigoEntidade": "1", "despesas": {"lista": [
    {"data": "2026-03-01", "empenho": "1", "natureza": "339039", "fornecedor": "UM CONTRATO LTDA",
     "documento": "11.111.111/0001-11", "empenhado": 1000.0, "liquidado": 900.0, "pago": 800.0,
     "descricao": "serviço ref. contrato nº 012026"},
    {"data": "2026-03-02", "empenho": "2", "natureza": "339039", "fornecedor": "MISTURA LTDA",
     "documento": "22.222.222/0001-22", "empenhado": 5000.0, "liquidado": 5000.0, "pago": 4500.0,
     "descricao": "serviço"},
    {"data": "2026-03-03", "empenho": "3", "natureza": "319011", "fornecedor": "FOLHA",
     "documento": "33.333.333/0001-33", "empenhado": 9999.0, "liquidado": 9999.0, "pago": 9999.0,
     "descricao": "folha"},
    {"data": "2026-03-04", "empenho": "4", "natureza": "339039", "fornecedor": "PESSOA FISICA",
     "documento": "123.456.789-00", "empenhado": 700.0, "liquidado": 700.0, "pago": 700.0,
     "descricao": "serviço"},
]}}
PNCP = {"cidade": "Cidade Teste", "consultadoEm": "2026-12-13", "prefeitura": {
    "cnpj": "99999999000199", "totalContratos": 2, "contratos": [
        {"numero": "012026", "fornecedor": "UM CONTRATO LTDA", "cnpjFornecedor": "11111111000111",
         "valor": 1000.0, "assinatura": "2026-02-01", "link": "https://pncp.gov.br/x"},
        {"numero": "022026", "fornecedor": "MISTURA LTDA", "cnpjFornecedor": "22222222000122",
         "valor": 2000.0, "assinatura": "2026-02-01", "link": "https://pncp.gov.br/y"}]}}
ls, meta = cd.linhas("prefeitura", DADOS, PNCP)
por = {f["cnpj"]: f for f in ls}
check(por["11111111000111"]["percentualPago"] == 80.0, "um contrato do ano, empenhado cabe: percentual 80%")
check(por["11111111000111"]["citacoes"] == 1, "descrição cita o número: ligação forte contada")
check(por["22222222000122"]["percentualPago"] is None,
      "empenhado acima do contrato: sem percentual (pode incluir outros contratos)")
check("33333333000133" not in por, "natureza de folha fora do recorte")
check(all(len(f["cnpj"]) == 14 for f in ls) and len(ls) == 2, "pessoa física fora; CPF nunca usado")
check(meta["empenhosRecorte"] == 2 and not meta["orgaoSemPncp"], "universo declarado")

ls2, meta2 = cd.linhas("prefeitura", DADOS, {"cidade": "Cidade Teste", "prefeitura": {
    "cnpj": "99999999000199", "totalContratos": 0, "contratos": []}})
check(meta2["orgaoSemPncp"] and all(not f["contratos"] for f in ls2),
      "órgão sem contrato no PNCP: etapa não verificada, caminho começa no empenho")
check(cd.bloco_html("prefeitura", "cidade-teste", None, str, str, str, lambda *a: "", str) == "",
      "sem dados detalhados o bloco não aparece")

# Betha sem CNPJ nos empenhos: não verificado, nunca pago zero (16/12/2026)
DADOS_BETHA = {"cidade": "Cidade Betha", "sistema": "Betha Cloud", "despesas": {"lista": [
    {"data": "2026-03-01", "empenho": "1", "natureza": "339039", "fornecedor": "EMPRESA LTDA",
     "documento": None, "empenhado": 1000.0, "liquidado": 900.0, "pago": 800.0, "descricao": "serviço"}]}}
PNCP_BETHA = {"cidade": "Cidade Betha", "consultadoEm": "2026-12-16", "prefeitura": {
    "cnpj": "99999999000199", "totalContratos": 1, "contratos": [
        {"numero": "012026", "fornecedor": "EMPRESA LTDA", "cnpjFornecedor": "11111111000111",
         "valor": 1000.0, "assinatura": "2026-02-01", "link": None}]}}
ls3, meta3 = cd.linhas("prefeitura", DADOS_BETHA, PNCP_BETHA)
check(meta3["semCnpjNoPortal"] and meta3["empenhosSemCnpj"] == 1 and ls3[0]["percentualPago"] is None,
      "Betha: sem CNPJ no portal, sem percentual")
html3 = cd.bloco_html("prefeitura", "cidade-betha", DADOS_BETHA, lambda x: str(x), lambda v: f"R$ {v}",
                      str, lambda cab, lin: "".join(lin), lambda d: str(d))
# bloco usa registro_pncp(cidade) real; sem registro, ls pode vir vazio mas o rótulo tem de aparecer
check("não verificado" in html3 and "CNPJ do fornecedor" in html3 and "R$ 0" not in html3,
      "Betha: bloco rotula não verificado, sem pago zero")

if erros:
    print(f"\n❌ {len(erros)} falha(s)")
    sys.exit(1)
print("\n✅ caminho do dinheiro ok")
