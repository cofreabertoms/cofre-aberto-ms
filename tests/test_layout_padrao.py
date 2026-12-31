#!/usr/bin/env python3
"""Layout padrão (melhorias aprovadas pelo dono em 27/12/2026), piloto = 29 vereadores de CG + hub da Câmara de CG:
frase-resumo gerada dos dados, números principais com comparação com a média do grupo, ordem fixa das seções (modelo único),
cores fixas com legenda e contraste no tema escuro, avisos no fim recolhidos e imagem de compartilhamento 1080×1350 gerada."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import layout_padrao as lp  # noqa: E402

erros, oks = [], 0


def ok(c, msg):
    global oks
    if c:
        oks += 1
    else:
        erros.append(msg)


def lum(h):
    h = h.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def contraste(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# cores fixas: contraste AA (4,5:1) nos dois fundos do tema escuro
for nome, cor in (("vermelho", lp.COR_SINAL), ("cinza", lp.COR_NV), ("verde", lp.COR_OK)):
    for fundo in ("#070910", "#0f1117", "#161a23"):
        ok(contraste(cor, fundo) >= 4.5, f"cor {nome} {cor} sem contraste em {fundo}: {contraste(cor, fundo):.2f}")
# significados não se misturam: sinal só vermelho, nada de amarelo nos cartões de sinal
ok(len({lp.COR_SINAL, lp.COR_NV, lp.COR_OK}) == 3, "cores repetidas entre os significados")

cm = json.loads((ROOT / "dados/camara_municipal.json").read_text(encoding="utf-8"))
modelo = [i for i, _ in lp.MODELO_POLITICO]
nomes_modelo = [t for _, t in lp.MODELO_POLITICO]
from PIL import Image  # noqa: E402

for v in cm["vereadores"]:
    sl = re.sub(r"[^a-z0-9]+", "-", __import__("unicodedata").normalize("NFKD", v["nome"]).encode("ascii", "ignore").decode().lower()).strip("-")
    f = ROOT / "vereador" / sl / "index.html"
    if not f.exists():
        erros.append(f"página do vereador {v['nome']} não existe ({sl})")
        continue
    t = f.read_text(encoding="utf-8")
    m = re.search(r"<p class='frase-resumo' data-gerada='dados'>(.*?)</p>", t, re.S)
    ok(bool(m) and "R$" in m.group(1) and "29 vereadores" in m.group(1), f"{v['nome']}: frase-resumo ausente ou sem número")
    if m:
        ok(not re.search(r"demais|absurd|escandal|exagerad|gastou muito|farra|fraude", m.group(1), re.I), f"{v['nome']}: adjetivo na frase-resumo")
        ok(t.index("frase-resumo") < t.index("kpis-principais") < t.index("<section"), f"{v['nome']}: números principais não vêm logo abaixo da frase")
    comps = re.findall(r"<div class='comp'>(.*?)</div>", t)
    ok(len(comps) >= 4 and all(re.search(r"(acima|abaixo|igual).*média dos 29.*de 29", c) for c in comps[:4]),
       f"{v['nome']}: número principal sem comparação com a média e posição")
    secs = re.findall(r"<section class='sec' id='([^']+)' data-secao=", t)
    ok(secs == modelo, f"{v['nome']}: seções fora do modelo: {secs}")
    tits = re.findall(r"<section class='sec' id='[^']+' data-secao='[^']+'><h2>([^<]+)</h2>", t)
    ok(tits == nomes_modelo[1:], f"{v['nome']}: nomes das seções fora do modelo")
    ok("class='legenda-cores'" in t, f"{v['nome']}: sem legenda das cores")
    ok(all(re.search(r"data-motivo='[^']{10,}'", x) for x in re.findall(r"<span class='st-nv'[^>]*>", t)), f"{v['nome']}: 'não verificado' sem motivo")
    sinais = t[t.find("id='sinais'"):t.find("id='condenacoes'")]
    ok("#f5c842" not in sinais, f"{v['nome']}: sinal de atenção em amarelo (deve ser vermelho)")
    corpo = t[t.find("<article"):t.find("id='fontes'")]
    ok("class='aviso'" not in corpo, f"{v['nome']}: aviso longo fora do fim da página")
    ok("<details class='detalhes-fim' id='detalhes'>" in t, f"{v['nome']}: avisos sem o bloco recolhido no fim")
    ok(len(re.findall(r"class='aviso-curto'", t)) <= 2, f"{v['nome']}: mais de 2 linhas curtas no topo")
    img = re.search(r"class='btn compartilhar' data-img='([^']+)'", t)
    ok(bool(img), f"{v['nome']}: sem botão Compartilhar")
    if img:
        arq = ROOT / img.group(1).lstrip("/")
        ok(arq.exists() and Image.open(arq).size == (1080, 1350), f"{v['nome']}: imagem de compartilhar ausente ou fora de 1080×1350")
    n_sin = sinais.count("class='cartao-sinal'")
    ok(len(re.findall(r"Sinal de atenção · nível (alto|médio) · ", sinais)) == n_sin, f"{v['nome']}: sinal sem o nível escrito ao lado")
    ok(sinais.count("Compartilhar este sinal") == n_sin, f"{v['nome']}: sinal de atenção sem botão Compartilhar")
    for im in re.findall(r"data-img='(/cartoes/v/sinal-[^']+)'", t):
        ok((ROOT / im.lstrip("/")).exists(), f"{v['nome']}: imagem do sinal ausente {im}")

hub = (ROOT / "camara-municipal/campo-grande/index.html").read_text(encoding="utf-8")
ok("class='frase-resumo' data-gerada='dados'" in hub and "class='legenda-cores'" in hub, "hub sem frase-resumo ou legenda")
abas = re.findall(r"<section class='aba[^']*' id='([^']+)'", hub)
ok(abas == ["visao-geral", "vereadores", "equipes", "gastos", "diarias", "emendas", "receitas", "atividade", "sinais", "fontes"], f"hub fora do modelo de órgão: {abas}")
_nav = re.search(r"<nav class='abas'>(.*?)</nav>", hub).group(1)
# 31/12/2026 (pedido do dono): atalho "Ranking" (class='atalho') leva à aba Atividade; não é seção nova do modelo
# (primeiro balão e aba inicial da página, pedido do dono de 31/12/2026)
ok(len(re.findall(r"class='atalho(?: on)?'", _nav)) <= 1 and (re.search(r"href='#ranking' class='atalho(?: on)?'", _nav) is not None) == ("atalho" in _nav), "hub: atalho fora do padrão")
nav = re.sub(r"<[^>]+>", "|", re.sub(r"<a [^>]*class='atalho(?: on)?'[^>]*>.*?</a>", "", _nav)).strip("|").split("||")
ok(nav == [t for _, t in lp.MODELO_ORGAO], f"hub: nomes das abas fora do modelo: {nav}")
for ancora in ("verba", "despesas", "duodecimo", "equipes"):
    ok(f"id='{ancora}'" in hub, f"hub: âncora antiga #{ancora} sumiu")
ok(hub.count("class='btn compartilhar'") >= 29, "hub: cartões dos vereadores sem Compartilhar")
ok(len(re.findall(r"média dos 29 vereadores · \d+º de 29", hub)) >= 29, "hub: custo dos cartões sem comparação com a média")

if erros:
    print("\n".join("❌ " + x for x in erros[:40]))
    print(f"❌ layout padrão: {oks} OK · {len(erros)} erro(s)")
    sys.exit(1)
print(f"✅ layout padrão (piloto vereadores CG + hub): {oks} checagens OK")
