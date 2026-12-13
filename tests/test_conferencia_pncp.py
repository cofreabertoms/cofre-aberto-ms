"""Conferência PNCP × portal (13/12/2026, itens 2 e 3 aprovados pelo dono): indicador à parte por cidade,
sem mudar nota; divergência provada = problema na fonte, sem teto de 40."""
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import conferencia_pncp as cp  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


HOJE = date(2026, 12, 13)
EMP = [{"data": "2026-01-23", "empenho": "285", "fornecedor": "MAB LTDA", "descricao": "aquisição de computadores secretaria",
        "cnpj": "50247672000174", "empenhado": 41400.0},
       {"data": "2026-01-23", "empenho": "54", "fornecedor": "BERNARDI LTDA", "descricao": "papelaria expediente almoxarifado central",
        "cnpj": "06980587000129", "empenhado": 5.0},
       {"data": "2026-02-01", "empenho": "90", "fornecedor": "X LTDA", "descricao": "serviço qualquer",
        "cnpj": "11111111000111", "empenhado": 1000.0}]
REG = {"cidade": "Cidade Teste", "prefeitura": {"cnpj": "1", "totalContratos": 3, "coletaCompleta": True, "contratos": [
    {"numero": "285", "tipo": "Empenho", "objeto": "aquisição de computadores secretaria", "fornecedor": "MAB",
     "cnpjFornecedor": "50247672000174", "valor": 414.0, "assinatura": "2026-01-28", "link": "https://pncp.gov.br/x"},
    {"numero": "54", "tipo": "Empenho", "objeto": "materiais de limpeza hospital municipal", "fornecedor": "BERNARDI",
     "cnpjFornecedor": "06980587000129", "valor": 1380.0, "assinatura": "2026-01-20", "link": None},
    {"numero": "91", "tipo": "Contrato (termo inicial)", "objeto": "serviço qualquer", "fornecedor": "X",
     "cnpjFornecedor": "11111111000111", "valor": 1000.0, "assinatura": "2026-02-02", "link": None}]}}
ind = cp.indicador_cidade("prefeitura", REG, EMP, "2026-12-13", HOJE)
check(ind["categorias"].get("divergencia_provada") == 1 and ind["divergenciasProvadas"][0]["valorPortal"] == 41400.0
      and ind["divergenciasProvadas"][0]["classificacao"] == "problema na fonte",
      "mesmo empenho, mesmo objeto, valores diferentes = divergência provada (problema na fonte)")
check(ind["naoVerificado"].get("empenho_de_outra_entidade") == 1,
      "número igual com objeto diferente (outra entidade/fundo) = não verificado, nunca divergência")
check(ind["confere"] == 1 and ind["universo"] == 2, "soma ao fornecedor igual ao contrato confere; universo sem o não verificado")
ind2 = cp.indicador_cidade("prefeitura", REG, EMP, "2026-01-01", HOJE)
check(ind2.get("motivoNaoVerificado") and ind2["universo"] == 0, "portal desatualizado = não verificado com motivo")

# dados reais: São Gabriel do Oeste tem as 2 divergências provadas conhecidas; câmaras, nenhuma
inds = cp.indicadores(HOJE)
divs = inds["prefeitura"]["divergenciasProvadas"]
check({(d["cidade"], d["empenho"]) for d in divs} >= {("São Gabriel do Oeste", "285"), ("São Gabriel do Oeste", "287")},
      f"divergências provadas reais incluem São Gabriel 285/287 ({[(d['cidade'], d['empenho']) for d in divs]})")
check(not inds["camara"]["divergenciasProvadas"], "câmaras: nenhuma divergência provada nos dados de hoje")
txt = cp.texto_indicador(inds["prefeitura"]["porCidade"]["SAO GABRIEL DO OESTE"], lambda n: str(n))
check("indicador à parte" in txt and "problema na fonte" in txt and "fraude" not in txt.lower(),
      "texto do indicador por cidade: à parte, problema na fonte, sem a palavra proibida")

# ICP: o indicador entra como aviso e não muda nota/peso/nível (a função só devolve texto)
import gerar_icp as gicp  # noqa: E402
aviso = gicp.pncp_indicador("prefeitura")
check(aviso and "não entra na nota" in aviso and "problema na fonte" in aviso and "teto" in aviso,
      "aviso do ICP: indicador à parte, problema na fonte sem teto de divergência")

pag = (ROOT / "prefeitura-municipal" / "sao-gabriel-do-oeste" / "index.html").read_text(encoding="utf-8")
check("Problema na fonte" in pag and "R$ 414,00" in pag and "R$ 41.400,00" in pag
      and "R$ 3.395,00" in pag and "R$ 1.099,90" in pag,
      "página de São Gabriel do Oeste mostra os 2 casos como problema na fonte, com os dois valores")

print(f"\n{'✅' if not erros else '❌'} conferência PNCP: {len(erros)} erro(s)")
sys.exit(1 if erros else 0)
