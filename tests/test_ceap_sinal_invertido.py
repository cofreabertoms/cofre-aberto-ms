"""CEAP federal: sinal invertido do vlrLiquido no arquivo anual e na API (passagens do SIGEPA mantêm o sinal).

Em 23/12/2026 o arquivo anual da Câmara passou a vir invertido como a API (desde nov/2026): o total de MS caiu para
-R$ 3,2 mi e a proteção da publicação segurou os dados dos deputados federais desde 21/12. Este teste garante que a
coleta detecta a inversão no arquivo e na API pela própria resposta, e que um arquivo normal não é invertido."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import coletar_dados as cd

def linha(desc, doc, liq):
    return {"txtDescricao": desc, "vlrDocumento": doc, "vlrLiquido": liq}

invertido = [linha("TELEFONIA", "229,48", "-229,48"), linha("DIVULGAÇÃO DA ATIVIDADE PARLAMENTAR", "5600.0", "-5600.0"),
             linha("COMBUSTÍVEIS E LUBRIFICANTES", "200", "-200"), linha("PASSAGEM AÉREA - SIGEPA", "-71.26", "-71.26")]
normal = [linha("TELEFONIA", "229,48", "229,48"), linha("DIVULGAÇÃO DA ATIVIDADE PARLAMENTAR", "5600.0", "5600.0"),
          linha("COMBUSTÍVEIS E LUBRIFICANTES", "200", "-20"), linha("PASSAGEM AÉREA - SIGEPA", "1308.65", "1308.65")]
erros = []
if not cd.arquivo_invertido(invertido):
    erros.append("arquivo anual invertido não foi detectado")
if cd.arquivo_invertido(normal):
    erros.append("arquivo anual normal foi tratado como invertido (um estorno isolado não inverte o arquivo)")
api = [{"tipoDespesa": "TELEFONIA", "valorDocumento": 700.86, "valorLiquido": -700.86},
       {"tipoDespesa": "PASSAGEM AÉREA - SIGEPA", "valorDocumento": 1308.65, "valorLiquido": 1308.65}]
if not cd.api_invertida(api):
    erros.append("API invertida não foi detectada")
if cd._valor_api(api[0], True) != 700.86 or cd._valor_api(api[1], True) != 1308.65:
    erros.append("valor da API: comum deve ser invertido e passagem do SIGEPA mantida")
assert not erros, "\n".join(erros)
print("OK sinal invertido da CEAP: arquivo anual e API detectados, passagens do SIGEPA mantidas")
