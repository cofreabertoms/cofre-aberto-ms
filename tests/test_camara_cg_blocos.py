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
# Anexo oficial das notas da verba (20/12/2026): link visível na página e no painel,
# para o portal oficial (o PDF só abre dentro da sessão dele; sem chave de acesso publicada).
ok("anexo oficial (" in fonte and "45.225.6.93:8079/transparencia/" in fonte,
   "página do vereador sem link do anexo oficial da nota")
ok("anexo oficial (" in painel and "45.225.6.93:8079/transparencia/" in painel,
   "painel sem link do anexo oficial da nota")
ok("MostrarPDF" not in fonte and "ChaveAcesso" not in fonte and "MostrarPDF" not in painel,
   "link do anexo expõe sessão/chave do portal")
print("FALHAS:", falhas if falhas else "nenhuma")
sys.exit(1 if falhas else 0)
