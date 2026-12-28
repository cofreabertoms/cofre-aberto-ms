#!/usr/bin/env python3
"""Blocos novos da Câmara CG (19/12/2026): não verificado visível, sem CPF, concentração."""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import gerar_paginas_parlamentares as g

falhas = []
def ok(cond, msg):
    if not cond:
        falhas.append(msg)

p = {"grupo": "vereador", "nome": "Maicon Nogueira"}
html = g.bloco_camara_cg(p)
for trecho in ["Diárias", "Presença e votos: não verificado", "Trabalho legislativo",
               "Mesa Diretora, comissões e licenças: não verificado",
               "Pago das emendas: não verificado", "LAI pronta", "legis.camara.ms.gov.br"]:
    ok(trecho in html, f"bloco sem '{trecho}'")
ok(not re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", html), "CPF no bloco")
cam = json.loads((ROOT / "dados/camara_municipal.json").read_text(encoding="utf-8"))
ok("Epaminondas" in cam["presidencia"]["presidente"], "presidente errado")
ele = json.loads((ROOT / "dados/eleicoes.json").read_text(encoding="utf-8"))
com_bens = [x for x in ele["atuais"] if x["chave"].startswith("vereador|")
            and any(s.get("bens") for s in x.get("patrimonio") or [])]
ok(len(com_bens) >= 20, f"bens itemizados só em {len(com_bens)} vereadores")
for x in com_bens:
    for s in x["patrimonio"]:
        if s.get("bens"):
            ok(abs(sum(b["valor"] for b in s["bens"]) - s["patrimonio"]) < 0.02,
               f"soma dos bens diverge: {x['nome']} {s['ano']}")
# Equipe nominal unificada no topo (19/12/2026 20h54): página e painel, sem bloco/nota antigos.
maicon = next(v for v in cam["vereadores"] if v["nome"] == "Maicon Nogueira")
fonte_coletor = (ROOT / "scripts/coletar_verba_camara_cg.py").read_text(encoding="utf-8").upper()
eq_html = g.bloco_equipe({"grupo": "vereador", "nome": "Maicon Nogueira", "gabinete": maicon["gabinete"]})
# 26/12/2026 (aprovado pelo dono em 26/12/2026): os 688 com nome (folha 11/2026 com local de trabalho); a composição atual segue
# "não verificada" (a folha republicada não informa o gabinete) e o aviso continua visível
ok("<th>Nome</th>" in eq_html and "composição atual fica não verificada" in eq_html, "equipe da página sem nome ou sem o aviso de composição não verificada")
# Decisão do dono em 23/12/2026: 2 servidores saem do gabinete do Maicon e ficam "Câmara — lotação a confirmar";
# texto da nota pública trocado por decisão do dono de 27/12/2026 (aguarda a LAI, prazo 12/01/2027).
lac = cam.get("lotacaoAConfirmar") or {}
ok("A folha oficial de 11/2026 registrava 2 servidores neste gabinete (R$ 14.191,66). A lotação foi questionada e aguarda confirmação oficial" in eq_html
   and "decisão do Cofre Aberto MS" not in eq_html and maicon["gabinete"]["numFuncionarios"] == 15
   and len(maicon["gabinete"]["equipe"]) == 15
   and abs(maicon["gabinete"]["gastoPessoalMensal"] - 109241.51) < 0.005
   and abs(sum(x["bruto"] for x in maicon["gabinete"]["equipe"]) - 109241.51) < 0.005, "gabinete Maicon: 15 / R$ 109.241,51 com nota")
ok(lac.get("rotulo") == "Câmara — lotação a confirmar" and lac.get("servidores") == 2 and abs(lac.get("bruto", 0) - 14191.66) < 0.005
   and not any(x.get("nome") for x in lac.get("equipe") or []), "bloco Câmara — lotação a confirmar")
ok(sum(len((v.get("gabinete") or {}).get("equipe") or []) for v in cam["vereadores"]) == cam["resumo"]["totalFuncionariosGabinetes"],
   "lotação a confirmar somou em algum gabinete")
ok("ELIERSON" not in fonte_coletor and "JESSIKA" not in fonte_coletor, "nome de servidor fixo no coletor")
fonte = (ROOT / "scripts/gerar_paginas_parlamentares.py").read_text(encoding="utf-8")
ok(fonte.index("{bloco_equipe(p)}") < fonte.index("{grafico(ev, ANO)}"), "equipe não está no topo da página")
ok(fonte.count("{bloco_equipe(p)}") == 1, "equipe duplicada na página")
painel = (ROOT / "cofre-aberto-ms.html").read_text(encoding="utf-8")
ok("Servidores do gabinete" not in painel, "painel ainda tem o segundo bloco da equipe")
ok("Correção em 16/12/2026: a lista mostrava o nome de cada servidor; agora ficam o cargo e o salário" not in painel,
   "painel ainda tem a nota antiga de 16/12")
ok("<th>Nome</th><th>Cargo</th>" in painel and "x.nome || \"não verificado\"" in painel,
   "painel sem nome/não verificado na equipe")
leve = json.loads((ROOT / "dados/painel/camara_municipal.json").read_text(encoding="utf-8"))
eq_leve = [x for v in leve["vereadores"] for x in v["gabinete"]["equipe"]]
ok(len(eq_leve) == 688 and sum(bool(x.get("nome")) for x in eq_leve) == 688 and sum(bool(x.get("desligadoEm")) for x in eq_leve) == 8,
   "cópia leve do painel sem os 688 nomes e os 8 desligados (26/12/2026)")
# Estrutura da Câmara CG (19/12/2026): 71 identificáveis nome a nome, 120 mistos só por cargo.
est = cam.get("estruturaCamara") or {}
# 21/12/2026: no lugar do número fixo 71 (folha 11/2026), cada identificável tem de estar num cargo que não
# existe em nenhum gabinete da composição, e a lista não pode vir vazia.
_cargos_gab = {str(x.get("cargo") or "").strip().lower() for v in cam.get("vereadores") or []
               for x in (v.get("gabinete") or {}).get("equipe") or []}
ok(len(est.get("identificaveis") or []) > 0, "estrutura sem identificáveis")
ok(all(str(x.get("cargo") or "").strip().lower() not in _cargos_gab for x in est.get("identificaveis") or []),
   "identificável em cargo que também existe nos gabinetes")
# 21/12/2026 (erro nosso): no lugar de um número fixo de um mês (120 era a folha 11/2026), a conta tem de fechar
# e a divisão por cargo tem de usar o mesmo mês da composição dos gabinetes.
n_id = len(est.get("identificaveis") or [])
n_mi = sum(x["foraGabinetes"] for x in est.get("cargosMistos") or [])
ref_comp = (cam.get("gabinetesFonte") or {}).get("referenciaComposicao") or est.get("referencia")
ok(est.get("folha") == (est.get("vereadores") or 0) + (est.get("gabinetes") or 0) + (est.get("foraGabinetes") or 0),
   "estrutura: folha ≠ vereadores + gabinetes + fora dos gabinetes")
if est.get("naoVerificado"):
    ok(not est.get("cargosMistos"), "estrutura não verificada não pode mostrar cargos mistos")
else:
    ok(n_id + n_mi == est.get("foraGabinetes"),
       f"estrutura: identificáveis + cargos mistos ({n_id} + {n_mi}) ≠ fora dos gabinetes ({est.get('foraGabinetes')})")
    ok(est.get("referencia") == ref_comp,
       f"estrutura da folha {est.get('referencia')} com composição dos gabinetes de {ref_comp} (meses misturados)")
    ok(all(x["foraGabinetes"] > 0 for x in est.get("cargosMistos") or []), "cargo misto com contagem zero ou negativa")
fmr = est.get("folhaMaisRecente")
if fmr:
    ok(fmr.get("divisaoPorGabinete") == "não verificada" and fmr.get("referencia") in (est.get("lotacaoNaoVerificada") or ""),
       "folha mais recente sem a divisão marcada como não verificada na nota da página")
# proteção contra contagem negativa (dados fictícios): cargo com menos gente na folha do que nos gabinetes
import importlib.util as _iu  # noqa: E402
_spec = _iu.spec_from_file_location("_cvc", ROOT / "scripts" / "coletar_verba_camara_cg.py")
_cvc = _iu.module_from_spec(_spec)
_spec.loader.exec_module(_cvc)
_atual = {"vereadores": [{"gabinete": {"equipe": [{"cargo": "Assessor X"}, {"cargo": "Assessor X"}]}}]}
_regs = [{"CARGO": "Assessor X", "NOME": "A", "PROVENTOS": "1,00"}, {"CARGO": "Diretor Y", "NOME": "B", "PROVENTOS": "2,00"}]
_e = _cvc.estrutura_camara(_regs, _atual, "CARGO", "PROVENTOS", 12, 2026)
ok(_e.get("naoVerificado") and not _e.get("cargosMistos"), "contagem negativa não vira não verificado")
_atual["referenciaPessoal"] = "novembro/2026"
ok(_cvc._ref_composicao_gabinetes(_atual) == "11/2026", "mês da composição dos gabinetes não reconhecido")
# página do órgão no caso "não verificado" (dados fictícios): âncora mantida, nenhum número de divisão como confirmado
sys.path.insert(0, str(ROOT / "scripts"))
import gerar_paginas_orgaos as _gpo  # noqa: E402
_carregar_orig = _gpo.carregar
_gpo.carregar = lambda nome: ({"estruturaCamara": {"referencia": "12/2026", "folha": 902, "vereadores": 29, "gabinetes": 690,
                                                   "foraGabinetes": 183, "naoVerificado": "motivo de teste",
                                                   "identificaveis": [{"nome": "Fulano Teste", "cargo": "Diretor", "bruto": 1.0}],
                                                   "cargosMistos": []}} if nome == "camara_municipal.json" else _carregar_orig(nome))
_html = _gpo.bloco_estrutura_cg()
_gpo.carregar = _carregar_orig
ok("id='funcionarios-estrutura'" in _html, "página da estrutura não verificada sem a âncora #funcionarios-estrutura")
ok("não verificado" in _html and "motivo de teste" in _html, "página da estrutura não verificada sem o aviso e o motivo")
ok("Outras 0" not in _html and "Cargos mistos fora dos gabinetes" not in _html and "690 nos gabinetes" not in _html
   and "183 fora" not in _html, "página da estrutura não verificada mostra divisão por cargo como confirmada")
ok(all(x.get("nome") and x.get("cargo") and "cpf" not in x and "matricula" not in x
       for x in est.get("identificaveis") or []), "identificável sem nome/cargo ou com CPF/matrícula")
# Página própria de cada nota (20/12/2026): clique na página do vereador e no
# painel abre /vereador/<slug>/nota/<id>/ com a imagem da página oficial da
# prestação. Sem chave/sessão do portal em arquivo público.
ok("ver nota e página oficial" in fonte and "paginaNota" in fonte,
   "página do vereador sem link da página própria da nota")
ok("ver nota e página oficial" in painel and "item.paginaNota" in painel,
   "painel sem link da página própria da nota")
ok("MostrarPDF" not in fonte and "ChaveAcesso" not in fonte and "MostrarPDF" not in painel,
   "link da nota expõe sessão/chave do portal")
import sys as _sys
_sys.path.insert(0, str(ROOT / "scripts"))
from notas_camara_cg import anotar_paginas, imagem_da_nota
_todas = [n for v in anotar_paginas(cam["vereadores"]) for n in v["despesas"]]
ok(all(n.get("paginaNota") for n in _todas), "nota sem página própria")
ok(len({n["paginaNota"] for n in _todas}) == len(_todas), "página de nota duplicada")
_com_origem = [n for n in _todas if (n.get("origem") or {}).get("pagina")]
ok(len(_com_origem) >= 2000, f"notas com origem só {len(_com_origem)}")
for _nome in ("Fábio Rocha", "Maicon Nogueira", "Papy"):
    _v = next(v for v in cam["vereadores"] if v["nome"] == _nome)
    ok(any(imagem_da_nota(n) for n in _v["despesas"]), f"{_nome} sem imagem da página oficial")
    _pag = ROOT / _v["despesas"][0]["paginaNota"].strip("/") / "index.html"
    ok(_pag.exists(), f"página da nota de {_nome} não gerada")
# Contratos vigentes da Câmara CG: rolagem em cima e embaixo sincronizada,
# padrão dos diários oficiais (barra nativa escondida, só quando transborda).
_contratos = _gpo.bloco_contratos_cg()
for _trecho in ("contratos-rolagem-topo", "contratos-rolagem-baixo", "contratos-tabela-wrap",
                "scrollbar-width:none", "scrollLeft=origem.scrollLeft",
                "tabela.scrollWidth>meio.clientWidth+1"):
    ok(_trecho in _contratos, f"contratos vigentes sem '{_trecho}' (rolagem cima/baixo)")
ok(_contratos.index("contratos-rolagem-topo") < _contratos.index("<table")
   < _contratos.index("contratos-rolagem-baixo"), "barra de rolagem fora de cima/baixo da tabela de contratos")
print("FALHAS:", falhas if falhas else "nenhuma")
sys.exit(1 if falhas else 0)
