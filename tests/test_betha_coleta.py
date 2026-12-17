"""Coleta Betha (14/12/2026, expansão do interior, piloto Dourados): trava de entidade, filtro de CPF e
de nome de servidor, natureza pelo filtro mascaraElemento, CEAP como empenho de indenização e páginas.
Fixtures sem dados pessoais reais; nenhum acesso à rede."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import coletar_betha as cb  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


# trava de entidade pelo nome
check(cb.entidade_e_prefeitura("MUNICIPIO DE DOURADOS", "Dourados"), "MUNICIPIO DE DOURADOS é a prefeitura")
check(not cb.entidade_e_prefeitura("FUNDO MUNICIPAL DE SAUDE DE DOURADOS", "Dourados"),
      "fundo não passa como prefeitura")
check(not cb.entidade_e_prefeitura("CAMARA MUNICIPAL DE DOURADOS", "Dourados"),
      "câmara não passa como prefeitura")
check(cb.entidade_e_camara("CAMARA MUNICIPAL DE DOURADOS", "Dourados"), "câmara confirmada pelo nome")
check(not cb.entidade_e_camara("MUNICIPIO DE DOURADOS", "Dourados"), "prefeitura não passa como câmara")
check(cb.e_rpps("INSTITUTO DE PREVIDENCIA DE DOURADOS"), "previdência própria reconhecida")

# CPF nunca sai: nome de MEI, documento de pessoa física e texto livre
check(cb.limpa_nome("FULANO DE TAL 12345678901") == "FULANO DE TAL", "CPF colado no nome do MEI sai")
check(cb.limpa_nome("EMPRESA LTDA 12.345.678/0001-90") == "EMPRESA LTDA", "CNPJ no nome sai do nome")
check(cb.documento("12345678901") == "***.***.***-**", "documento de pessoa física mascarado sem dígito")
check(cb.documento("12345678000190") == "12.345.678/0001-90", "CNPJ formatado fica")
check(cb.documento("123456") is None, "documento parcial da fonte não é publicado")
check(cb.documento_credor({"credor": {"nomeCredor": "EMPRESA LTDA", "cnpjCredor": "12345678000190"}})
      == "12.345.678/0001-90", "CNPJ do credor capturado se a consulta trouxer")
check(cb.documento_credor({"credor": {"nomeCredor": "PESSOA", "cpfCredor": "12345678901"}}) is None,
      "CPF do credor nunca é capturado")
check(cb.documento_credor({"credor": {"nomeCredor": "EMPRESA LTDA"}}) is None,
      "sem documento na consulta, fica sem CNPJ (não verificado)")
check("123.456.789-01" not in (cb.limpa_texto("pagamento ao CPF 123.456.789-01") or ""),
      "CPF no texto livre é mascarado")

# item de prefeitura: descrição de pessoal não é gravada (histórico traz nome de servidor)
item = cb.item_prefeitura({"dataEmpenho": "2026-03-01", "numeroEmpenho": 7,
                           "credor": {"nomeCredor": "SERVIDOR EXEMPLO"}, "valorEmpenho": 100.0,
                           "valorLiquidadoEmpenho": 100.0, "valorPagoEmpenho": 90.0,
                           "historicoEmpenho": "DIARIA DO SERVIDOR EXEMPLO"}, "339014")
check(item["descricao"] is None and item["natureza"] == "339014", "empenho de diária sem descrição gravada")
item2 = cb.item_prefeitura({"dataEmpenho": "2026-03-01", "numeroEmpenho": 8,
                            "credor": "EMPRESA EXEMPLO LTDA", "valorEmpenho": 200.0,
                            "valorLiquidadoEmpenho": 0, "valorPagoEmpenho": 0,
                            "historicoEmpenho": "MATERIAL DE CONSUMO"}, "339030")
check(item2["fornecedor"] == "EMPRESA EXEMPLO LTDA" and item2["descricao"] == "MATERIAL DE CONSUMO",
      "credor como texto (diárias) e descrição de material ficam")

# natureza por máscara: contagem confere e empenho sem máscara não some
class BethaFalsa:
    def __init__(self):
        self.regs = {("33903001000000",): [{"numeroEmpenho": 1, "dataEmpenho": "2026-01-05",
                                            "credor": {"nomeCredor": "A"}, "valorEmpenho": 10.0}],
                     ("33903901000000",): [{"numeroEmpenho": 2, "dataEmpenho": "2026-01-06",
                                            "credor": {"nomeCredor": "B"}, "valorEmpenho": 20.0}]}

    def total_filtro(self, cid, filtro):
        return 3  # um empenho sem máscara na fonte

    def valores_filtro(self, cid, campo):
        return ["33903001000000", "33903901000000"]

    def registros_filtro(self, cid, filtro, **kw):
        if "mascaraElemento" in filtro:
            return self.regs.get(tuple(filtro["mascaraElemento"]), []), 1
        todos = [r for v in self.regs.values() for r in v]
        todos.append({"numeroEmpenho": 3, "dataEmpenho": "2026-01-07",
                      "credor": {"nomeCredor": "C"}, "valorEmpenho": 30.0})
        return todos, 3


avisos = []
out, total = cb.empenhos_por_natureza(BethaFalsa(), 1, ["MUNICIPIO DE EXEMPLO"], avisos, "prefeitura")
check(total == 3 and len(out) == 3, "empenho sem natureza não some da coleta")
check(sorted(n or "sem" for _r, n in out) == ["339030", "339039", "sem"],
      "natureza de 6 dígitos vem da máscara do elemento")
check(any("sem natureza" in a for a in avisos), "empenho sem natureza gera aviso visível")

# piloto Dourados gravado: esquema, CEAP rotulada e nenhum CPF
pref = json.load(open(ROOT / "dados" / "prefeituras" / "dourados.json", encoding="utf-8"))
cam = json.load(open(ROOT / "dados" / "camaras" / "dourados.json", encoding="utf-8"))
check(pref["sistema"] == "Betha Cloud" and pref["despesas"]["empenhos"] > 1000,
      "prefeitura de Dourados coletada (Betha)")
check(cam["temDadosFinanceiros"] and (cam.get("ceap") or {}).get("quantidade", 0) > 0,
      "câmara de Dourados com financeiro e CEAP")
check("empenhos de indenização" in (cam.get("naoVerificado") or {}).get("notasFiscais", ""),
      "CEAP rotulada como empenho de indenização, notas não verificadas")
import re  # noqa: E402
for nome, d in (("prefeitura", pref), ("câmara", cam)):
    txt = json.dumps(d, ensure_ascii=False)
    check(not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", txt) and not re.search(r'"\d{11}"', txt),
          f"nenhum CPF no arquivo da {nome} de Dourados")
check(all(not x.get("favorecido") for x in pref["diarias"]["lista"]
          if not cb.PREF_RE.match(x.get("cargo") or "")),
      "diária de prefeitura só tem nome de prefeito/vice")
check(all("fiscal" not in c for c in (pref.get("contratos") or {}).get("lista") or []),
      "contrato sem o fiscal (servidor comum)")

# páginas do piloto
html_pref = (ROOT / "prefeitura-municipal" / "dourados" / "index.html").read_text(encoding="utf-8")
html_cam = (ROOT / "camara-municipal" / "dourados" / "index.html").read_text(encoding="utf-8")
check("Notas fiscais recebidas" in html_pref and "Contratos no portal" in html_pref,
      "página da prefeitura de Dourados com notas recebidas e contratos")
check("empenhos de indenização por vereador" in html_cam and "não como notas fiscais individuais" in html_cam,
      "página da câmara rotula a CEAP como empenho de indenização")

# 16/12/2026 (item 3): Nova Andradina — folha mensal do agrupador + quadro ativo rotulado
na = json.load(open(ROOT / "dados" / "prefeituras" / "nova-andradina.json", encoding="utf-8"))
check(len((na.get("folha") or {}).get("porMes") or {}) == 12,
      "Nova Andradina com folha mensal de 12 meses (agrupador Betha)")
qa = (na.get("folha") or {}).get("quadroAtivo") or {}
check(qa.get("servidores", 0) > 1000 and qa.get("remuneracaoContratual", 0) > 0
      and sum(v["servidores"] for v in (qa.get("porVinculo") or {}).values()) == qa["servidores"],
      "quadro ativo de Nova Andradina só em totais por vínculo")
check("folha" not in (na.get("naoVerificado") or {}),
      "folha de Nova Andradina não fica não verificada com a fonte publicando o mês")
txt_na = json.dumps(na, ensure_ascii=False)
check(not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", txt_na)
      and not re.search(r'"\d{11}"', txt_na), "nenhum CPF no arquivo de Nova Andradina")
html_na = (ROOT / "prefeitura-municipal" / "nova-andradina" / "index.html").read_text(encoding="utf-8")
check("Quadro ativo — remuneração contratual" in html_na
      and "não é a folha de pagamento do mês" in html_na
      and "Folha de pagamento em" in html_na,
      "página de Nova Andradina rotula quadro ativo e folha mensal separados")

sys.exit(1 if erros else 0)
