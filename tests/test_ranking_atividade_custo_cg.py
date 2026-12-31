#!/usr/bin/env python3
"""Ranking de atividade e custo — vereadores de Campo Grande, 2025–2026 (pedido do dono de 31/12/2026). Confere: formato
neutro (sem "melhor", coroa ou vencedor), posição de cada vereador em cada critério, Requerimentos e Emendas pagas
"não verificado" enquanto a base não fecha (Emendas só com pago casado ≥ 80%), tabela ordenável e uma imagem
1080×1350 por vereador com todas as posições."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import ranking_atividade_custo_cg as rkc  # noqa: E402
import gerar_hub_camara_cg as hub  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
PROIBIDO = re.compile(r"melhor|pior|campe[ãa]o|vencedor|👑|🏆|🥇|coroa", re.I)

cm, at, pt, rk, dpv = hub.dados()
pos, n_por = rkc.posicoes(rk)
crit = rkc.criterios()
check(len(rk) == 29, "29 vereadores no ranking")
check(all(pos[n][k] is None or 1 <= pos[n][k] <= n_por[k] for n in rk for k, *_ in crit), "posições entre 1 e N em todos os critérios")
check(all(sum(1 for n in rk if pos[n][k] == 1) >= 1 for k, *_ in crit), "cada critério tem um 1º (maior valor)")
mx = max(rk, key=lambda n: rk[n]["custo"])
check(pos[mx]["custo"] == 1, "1º = maior valor também no custo (regra do layout padrão)")
check([k for k, *_ in crit][:6] == ["rpp", "leis", "projetos", "pontos", "custo", "req"], "critérios: custo-benefício, leis, projetos, pontos, custo médio mensal, requerimentos")
import requerimentos_cg  # noqa: E402
rq = requerimentos_cg.contagem()
mxr = max((n for n in rk if not n.startswith("Papy")), key=lambda n: (rq.get(n) or {"total": 0})["total"])
check(pos[mxr]["req"] == 1, "requerimentos: 1º = mais requerimentos")
check(rkc.valores(rk["Papy"])["req"] == 0 and "Mesa" in rkc.nota_req(rk["Papy"]["nome"]), "Papy: requerimentos da Mesa fora do total individual")
check(rkc.nota_req("Carlão") == "repetidos: não verificado", "Carlão: repetidos não verificado")
mn = min((n for n in rk if rk[n].get("rpp")), key=lambda n: rk[n]["rpp"])
check(pos[mn]["rpp"] == 1, "custo-benefício: 1º = menor R$ por ponto (ordem pedida pelo dono em 31/12/2026)")
for n in list(rk)[:3]:
    lin = rkc.linhas_imagem(n, rk, pos, n_por)
    check(any(ok and c.startswith("Requerimentos") for ok, c, *_ in lin), f"{n}: imagem com a posição em requerimentos")
    check(len([1 for ok, *_ in lin if ok]) == sum(1 for k, *_ in crit if rkc.valores(rk[n])[k] is not None), f"{n}: imagem com todas as posições")
cas, tot, frac = rkc.cobertura_emendas()
if frac < rkc.COBERTURA_MIN_EMENDAS:
    check(not rkc.emendas_ok() and "emendas" not in [k for k, *_ in crit], f"Emendas pagas fora do ranking com pago casado em {cas} de {tot}")
orig = rkc.emendas_ok
rkc.emendas_ok = lambda: True
check("emendas" in [k for k, *_ in rkc.criterios()], "com pago casado ≥ 80% a coluna Emendas pagas entra")
rkc.emendas_ok = orig

page = (ROOT / "camara-municipal/campo-grande/index.html").read_text(encoding="utf-8")
m = re.search(r"<div id='ranking'>.*?</div><section|<div id='ranking'>.*", page, re.S)
sec = page[page.index("<div id='ranking'>"):page.index("</section>", page.index("<div id='ranking'>"))] if "<div id='ranking'>" in page else ""
check(bool(sec), "hub tem o bloco #ranking na aba Atividade")
check(rkc.TITULO in sec, "título do ranking na página")
check(not PROIBIDO.search(re.sub(r"<[^>]+>", " ", sec)), "texto neutro: sem melhor/pior/campeão/vencedor/coroa")
check("table class='ord' id='t-ranking'" in sec and sec.count("data-v=") > 29 * 5, "tabela ordenável com valor por célula")
check(sec.count("<tr>") >= 29, "uma linha por vereador")
prim = re.search(r"<tbody><tr><td class='num' data-v='(\d+)'>", sec)
check(bool(prim) and prim.group(1) == "1", "tabela abre no 1º em custo-benefício")
check("com assunto repetido" in sec and "repetidos: não verificado" in sec and "repet." in sec, "requerimentos com a nota de assunto repetido (curta na célula, completa no título)")
check("Requerimento mede volume, não qualidade" in sec and "O que o ranking não mede" in sec, "metodologia curta: o que mede e o que não mede")
check("DIOGRANDE" in sec and "Fontes oficiais" in sec, "fontes e data na página")
try:
    from PIL import Image
    imgs = [ROOT / f"cartoes/v/ranking-cg-{rkc.slug(n)}.jpg" for n in rk]
    check(all(p.exists() for p in imgs), "imagem de cada vereador gerada")
    check(all(Image.open(p).size == (1080, 1350) for p in imgs if p.exists()), "imagens 1080×1350")
except ImportError:
    pass
for x in oks:
    print("✓", x)
for x in erros:
    print("✗", x)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
