import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import primeiro_escalao as pe

for cargo in ["PREFEITO", "VICE-PREFEITA", "SECRETARIO MUNICIPAL DE SAUDE",
              "SECRETÁRIA DE EDUCAÇÃO", "SECRETARIO DE GOVERNO"]:
    assert pe.eh_primeiro_escalao(cargo), cargo
for cargo in ["SECRETARIO ESCOLAR", "SECRETARIO ADJUNTO", "SUBSECRETARIO DE SAUDE",
              "SECRETARIO EXECUTIVO", "AUXILIAR DE SECRETARIA", "DIRETOR DE SECRETARIA",
              "SECRETARIO DE GABINETE III", "SECRETARIO ADMINISTRATIVO", "SECRETARIA", "SECRETARIA MUNICIPAL DE SAUDE"]:
    assert not pe.eh_primeiro_escalao(cargo), cargo
assert pe.link_ficha({"linkFicha": "https://portal.exemplo/ficha/123"}) 
assert not pe.link_ficha({"linkFicha": "https://portal.exemplo/ficha/12345678901"})
item = pe.item("A", "SECRETARIO MUNICIPAL", 100, 10, 90)
assert "não verificado" in item["contracheque"]
print("primeiro escalão prefeituras OK")

# Campo Grande: filtro descarta servidor comum e identificadores
import coletar_primeiro_escalao_cg as cg
itens = cg.filtrar([
    {"NOME": "Pessoa Política", "CARGO": "SECRETARIA MUNICIPAL DE SAUDE",
     "FUNCAO": "SECRETÁRIA MUNICIPAL DE SAÚDE", "CPF": "000", "MATRICULA": "1"},
    {"NOME": "Servidor Comum", "CARGO": "ANALISTA", "CPF": "000", "MATRICULA": "2"},
])
assert len(itens) == 1 and itens[0]["nome"] == "Pessoa Política"
assert "000" not in str(itens) and "MATRICULA" not in str(itens)
class R404:
    status_code = 404
dados = cg.coletar(get=lambda *a, **k: R404())
assert dados["status"] == "não verificado" and dados["laiPronta"]["texto"]
assert all(x.get("http") == 404 for x in dados["tentativas"])
print("primeiro escalão CG OK")
