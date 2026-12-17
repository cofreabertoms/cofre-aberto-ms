"""Despesas de cada vereador nas câmaras do interior (13/12/2026, pedido do dono: igual à Câmara de CG).

Só é despesa de um vereador o empenho cujo favorecido é o próprio vereador; folha agregada e gasto
institucional não são atribuídos a ninguém. Sem CPF, sem nome de servidor.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import camaras_verba as cvb  # noqa: E402

DADOS = {
    "vereadores": [{"nome": "MARIA EXEMPLO SILVA"}, {"nome": "JOAO EXEMPLO SOUZA"}],
    "despesasInstitucionais": {"despesas": [
        {"data": "2026-02-02", "fornecedor": "MARIA EXEMPLO SILVA", "elemento": "14",
         "categoria": "Diárias — Civil", "valor": 1000.0, "empenho": "10", "descricao": "diária"},
        {"data": "2026-03-02", "fornecedor": "MARIA EXEMPLO SILVA", "elemento": "93",
         "categoria": "Indenizações e Restituições", "valor": 500.0, "empenho": "20", "descricao": "verba"},
        {"data": "2026-03-05", "fornecedor": "JOAO EXEMPLO SOUZA", "elemento": "33",
         "categoria": "Passagens e Despesas com Locomoção", "valor": 300.0, "empenho": "21", "descricao": "passagem"},
        {"data": "2026-03-23", "fornecedor": "FOLHA DE PAGAMENTO DOS VEREADORES", "elemento": "11",
         "categoria": "Vencimentos e Vantagens Fixas — Pessoal Civil", "valor": 9000.0,
         "pago": 9000.0, "empenhado": 9000.0, "descricao": "FOLHA - COMPETÊNCIA 03/2026."},
        {"data": "2026-03-23", "fornecedor": "EMPRESA EXEMPLO LTDA", "elemento": "39",
         "categoria": "Outros Serviços de Terceiros — Pessoa Jurídica", "valor": 7000.0, "descricao": "contrato"},
    ]},
}


def test_atribui_so_favorecido_vereador():
    d = cvb.despesas_por_vereador(DADOS)
    assert set(d) == {"MARIA EXEMPLO SILVA", "JOAO EXEMPLO SOUZA"}
    assert d["MARIA EXEMPLO SILVA"]["total"] == 1500.0
    assert d["MARIA EXEMPLO SILVA"]["porCategoria"] == {"Diárias": 1000.0, "Verba indenizatória": 500.0}
    assert d["MARIA EXEMPLO SILVA"]["porMes"] == {"2026-02": 1000.0, "2026-03": 500.0}
    assert d["JOAO EXEMPLO SOUZA"]["porCategoria"] == {"Passagens e locomoção": 300.0}


def test_folha_agregada_sem_atribuicao():
    f = cvb.folha_agregada(DADOS)
    assert list(f) == ["FOLHA DE PAGAMENTO DOS VEREADORES"]
    assert f["FOLHA DE PAGAMENTO DOS VEREADORES"]["totalPago"] == 9000.0
    assert f["FOLHA DE PAGAMENTO DOS VEREADORES"]["ultimoPago"]["competencia"] == "2026-03"


def test_aral_moreira_dados_reais():
    d = json.load(open(ROOT / "dados" / "camaras" / "aral-moreira.json", encoding="utf-8"))
    desp = cvb.despesas_por_vereador(d)
    assert len(desp) == 9
    # só diárias são atribuíveis; verba indenizatória não aparece separada por vereador
    assert all(set(x["porCategoria"]) == {"Diárias"} for x in desp.values())
    assert round(sum(x["total"] for x in desp.values()), 2) == 678661.74
    folha = cvb.folha_agregada(d)
    assert folha["FOLHA DE PAGAMENTO DOS VEREADORES"]["ultimoPago"]["pago"] == 68489.6
    assert folha["FOLHA DE PAGAMENTO DO PRESIDENTE"]["ultimoPago"]["pago"] == 8561.2
    # notas fiscais de cada vereador (13/12/2026): o portal de Aral Moreira não publica verba nem notas
    # separadas por vereador ("Outros Documentos" vazio; 209 empenhos de vereador, todos diárias, sem nota
    # vinculada às 211 liquidações) — fica "não verificado", com o caminho da LAI, sem inventar nota
    assert "não verificado" in d["naoVerificado"]["notasFiscais"]
    assert "Lei de Acesso à Informação" in cvb.TEXTO_NOTAS_SEM_VERBA
    assert "Lei de Acesso à Informação" in cvb.TEXTO_NOTAS


def test_pago_puro_e_trava_de_nome():
    # 16/12/2026 (Dourados, erro nosso): empenho não pago não entra pelo empenhado;
    # favorecido truncado casa com 3+ palavras únicas; "ANA PAULA" + outro sobrenome não casa
    dados = {"vereadores": [{"nome": "LIANDRA ANA BRAMBILLA DA SILVA"},
                            {"nome": "ANA PAULA BENITEZ FERNANDES"},
                            {"nome": "LAUDIR ANTONIO MUNARETTO"}],
             "despesasInstitucionais": {"despesas": [
                 {"data": "2026-02-04", "fornecedor": "LIANDRA ANA BRAMBILLA", "elemento": "93",
                  "categoria": "Indenizações", "valor": 1000.0, "pago": 1000.0, "empenhado": 1000.0},
                 {"data": "2026-03-01", "fornecedor": "ANA PAULA OUTRA PESSOA", "elemento": "14",
                  "categoria": "Diárias", "valor": 8750.0, "pago": 8750.0, "empenhado": 8750.0},
                 {"data": "2026-04-01", "fornecedor": "LAUDIR ANTONIO MUNARETTO", "elemento": "14",
                  "categoria": "Diárias", "valor": 6650.0, "pago": None, "empenhado": 6650.0},
                 {"data": "2026-05-01", "fornecedor": "LAUDIR ANTONIO MUNARETTO", "elemento": "14",
                  "categoria": "Diárias", "valor": 29450.0, "pago": 29450.0, "empenhado": 29450.0},
             ]}}
    d = cvb.despesas_por_vereador(dados)
    assert d["LIANDRA ANA BRAMBILLA DA SILVA"]["total"] == 1000.0, "favorecido truncado tem de casar"
    assert "ANA PAULA BENITEZ FERNANDES" not in d, "alias curto não casa outra pessoa"
    assert d["LAUDIR ANTONIO MUNARETTO"]["porCategoria"]["Diárias"] == 29450.0, "diária é pago puro"
    assert d["LAUDIR ANTONIO MUNARETTO"]["totalEmpenhado"] == 36100.0


if __name__ == "__main__":
    test_atribui_so_favorecido_vereador()
    test_folha_agregada_sem_atribuicao()
    test_aral_moreira_dados_reais()
    test_pago_puro_e_trava_de_nome()
    print("✅ despesas por vereador (câmaras do interior): 4 testes OK")
