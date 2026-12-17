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
