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
assert cg._eh_agente("(C) SECRETARIO MUNICIPAL-AGP-1")
assert cg._eh_agente("(C) DIRETOR-PRESIDENTE-AGP-1")
assert not cg._eh_agente("(C) SECRETARIO EXECUTIVO-AGP-2")
valores = cg.parse_ficha(
    "<table><tr><td>Remuneração Básica Bruto</td><td>R$ 25.511,95</td></tr>"
    "<tr><td>Exercício FC</td><td>R$ 0,00</td></tr>"
    "<tr><td>Deduções Obrigatórias</td><td>R$ 6.823,41</td></tr>"
    "<tr><td>Remuneração após deduções obrigatórias: R$ 18.688,54 *</td></tr></table>")
assert valores["proventos"] == 25511.95 and valores["liquido"] == 18688.54
linhas = cg._linhas_lista(
    "<table><tr><td>ATIVO</td><td>123456</td><td>1</td><td>NOME POLITICO</td>"
    "<td>***.000.000-**</td><td>SECRETARIA</td><td>(C) SECRETARIO MUNICIPAL-AGP-1</td>"
    "<td>NOMEACAO</td><td>10/2026</td><td><a href=\"https://exemplo/servidores/detalhe/x\">Detalhar</a></td></tr></table>")
assert linhas[0]["nome"] == "Nome Politico" and "123456" not in str({k: v for k, v in linhas[0].items() if k != "_ficha"})
print("primeiro escalão CG OK")

# 18/12/2026 (prévia aprovada pelo dono): Prefeituras MS (79) × Primeiro escalão (só secretários)
ROOT = Path(__file__).resolve().parent.parent
idx = (ROOT / "prefeitura-municipal/index.html").read_text(encoding="utf-8")
assert idx.count("<tr data-n") == 79 and "Campo Grande" in idx and "As 79 prefeituras" in idx
esc = (ROOT / "primeiro-escalao-prefeituras/index.html").read_text(encoding="utf-8")
assert ">468<" in esc and ">60 de 79<" in esc and ">19<" in esc
assert esc.count('<details class="esc-cidade"') == 79
assert esc.count("<tr data-n") == 468
assert esc.count("não verificado</span>") == 19 and "Clique numa cidade" in esc and 'id="esc-busca"' in esc
redir = (ROOT / "prefeitos/index.html").read_text(encoding="utf-8")
assert 'url=/prefeitura-municipal/' in redir
mapa = (ROOT / "mapa-site.json").read_text(encoding="utf-8")
assert '"Prefeituras MS"' in mapa and "/primeiro-escalao-prefeituras/" in mapa and '"Prefeitos MS"' not in mapa
print("prefeituras × primeiro escalão OK")
