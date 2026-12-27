#!/usr/bin/env python3
"""Honrarias (só exibição) e pago das emendas da LOA 2026 dos vereadores de CG — aprovados pelo dono em 26/12/2026.

Honrarias: projetos de lei de homenagem de 2025–2026 lidos nas atas, com link da ata e sem ementa (pode citar pessoa).
Pago: só empenho cujo histórico cita o número da emenda (LOA 2026); o texto nunca sugere "não pago" — as demais ficam
"ainda sem empenho localizado"; cartão "Pago: R$ Y (X de N emendas)"; método com a época de pagamento e a LOA 2025."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import honrarias_cg  # noqa: E402
import emendas_pagas_cg as epg  # noqa: E402

erros, oks = [], 0


def ok(cond, msg):
    global oks
    if cond:
        oks += 1
    else:
        erros.append(msg)


hub = (ROOT / "camara-municipal/campo-grande/index.html").read_text(encoding="utf-8")
pag = lambda slug: (ROOT / f"vereador/{slug}/index.html").read_text(encoding="utf-8")

# Honrarias
ok(honrarias_cg.resumo("Fábio Rocha").startswith("5 projetos"), "Fábio Rocha deveria ter 5 projetos de homenagem")
ok(honrarias_cg.resumo("Papy").startswith("7 projetos"), "Papy (Epaminondas Neto nas atas) deveria somar 7")
ok(honrarias_cg.resumo("Dr. Victor Rocha") == "nenhum projeto", "Dr. Victor Rocha não tem projeto de homenagem nas atas lidas")
ok("<dt>Honrarias (só exibição)</dt><dd><a href='/vereador/fabio-rocha/#honrarias'>5 projetos" in hub, "cartão do Fábio Rocha sem as honrarias")
ok("não verificado</span></dd></dl>" not in hub.split("Honrarias (só exibição)")[1][:80], "cartão ainda mostra honrarias não verificadas")
fr = pag("fabio-rocha")
sec = fr[fr.find("id='honrarias'"):][:6000] if "id='honrarias'" in fr else fr[fr.find('id="honrarias"'):][:6000]
ok(sec.count("<tr><td>PL ") == 5 and "camara.ms.gov.br/atas/" in sec, "página do Fábio Rocha sem a lista das 5 homenagens com link da ata")
ok("não conta ponto" in sec and "ementa não aparece" in sec, "seção de honrarias sem o aviso de só exibição e de ementa omitida")
ok("Nenhum projeto de homenagem" in pag("dr-victor-rocha"), "página do Dr. Victor Rocha sem a frase de nenhum projeto")

# Pago das emendas
d = json.loads((ROOT / "dados/emendas_vereadores_cg_pagas.json").read_text(encoding="utf-8"))
txt = json.dumps(d, ensure_ascii=False)
ok(not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\*\*\*\d", txt), "dados do pago com número em formato de CPF")
st = [v["status"] for v in d["itens"].values()]
ok(len(st) == 322 and set(st) <= {"confere", "sem_empenho", "nao_verificado"}, "situações inesperadas no pago")
for n, v in d["itens"].items():
    if v["status"] == "confere":
        ok(all(e["url"].startswith("https://sig-transparencia.campogrande.ms.gov.br/despesas/detalhe/") and len(e["cnpj"]) == 14
               and not e["cnpj"].startswith("000") for e in v["empenhos"]), f"emenda {n}: empenho sem link oficial ou beneficiário sem CNPJ")
ok(sorted(n for n, v in d["itens"].items() if v["status"] == "confere") == ["136", "139", "166", "175"], "emendas com empenho localizado mudaram")
ok(epg.resumo_cartao("Jean Ferreira") == "R$ 300.000,00 <small>(2 de 9 emendas)</small>", "cartão do Jean Ferreira fora do texto do dono")
ok("<dt>Pago das emendas 2026</dt><dd>R$ 300.000,00 <small>(2 de 9 emendas)</small>" in hub, "cartão do hub sem o pago no texto do dono")
ok(epg.frase("Jean Ferreira") == "Até 26/12, 2 das 9 emendas de 2026 têm empenho que cita a emenda (R$ 300.000,00 pagos); as demais ainda sem empenho localizado.",
   "frase do pago fora do texto do dono")
jf = pag("jean-ferreira")
ok(epg.frase("Jean Ferreira") in jf and "fim do ano ou no ano seguinte" in jf and "legislatura anterior" in jf, "página do Jean sem a frase ou sem o método")
geral = (ROOT / "emendas-vereadores-campo-grande/index.html").read_text(encoding="utf-8")
ok("4 das 322" in geral and "ainda sem empenho localizado" in geral, "página geral das emendas sem o resumo do pago")
for nome, t in (("hub", hub), ("página geral", geral), ("Jean", jf), ("Dr. Victor Rocha", pag("dr-victor-rocha"))):
    ok(not re.search(r"n[ãa]o pag[oa]s?\b|n[ãa]o foi pag|nunca pag", t, re.I), f"{nome}: texto sugere 'não pago'")

if erros:
    print("\n".join("❌ " + e for e in erros))
    print(f"❌ honrarias e pago das emendas CG: {oks} OK · {len(erros)} erro(s)")
    sys.exit(1)
print(f"✅ honrarias e pago das emendas CG: {oks} checagens OK")
