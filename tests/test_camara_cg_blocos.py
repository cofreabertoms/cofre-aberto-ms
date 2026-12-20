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
eq_html = g.bloco_equipe({"grupo": "vereador", "nome": "Maicon Nogueira", "gabinete": maicon["gabinete"]})
ok("<th>Nome</th>" in eq_html and "não verificado" in eq_html, "equipe da página sem nome/não verificado")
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
ok(len(eq_leve) == 690 and sum(bool(x.get("nome")) for x in eq_leve) == 524,
   "cópia leve do painel sem os 524 nomes restaurados")
# Estrutura da Câmara CG (19/12/2026): 71 identificáveis nome a nome, 120 mistos só por cargo.
est = cam.get("estruturaCamara") or {}
ok(len(est.get("identificaveis") or []) == 71, "estrutura sem os 71 identificáveis")
ok(sum(x["foraGabinetes"] for x in est.get("cargosMistos") or []) == 120, "cargos mistos não somam 120")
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
print("FALHAS:", falhas if falhas else "nenhuma")
sys.exit(1 if falhas else 0)
