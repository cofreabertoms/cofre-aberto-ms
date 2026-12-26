"""Coluna trocada não vai ao ar: cada coluna das tabelas da página × fonte estruturada.

Bug de 23/12/2026: requerimentos das atas entraram nas colunas
"Vetos a projetos seus" e "Diárias" (Luiza Ribeiro com 17 diárias, falso).
Este teste lê cada tabela pelo cabeçalho e compara TODAS as colunas, nome a nome,
com dados/atividade_vereadores_cg.json e config/ranking_atividade_cg.json
(contas refeitas aqui, sem importar o gerador).
"""
import html as H
import html as html
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
fonte = json.loads((RAIZ / "dados/atividade_vereadores_cg.json").read_text(encoding="utf-8"))
cfg = json.loads((RAIZ / "config/ranking_atividade_cg.json").read_text(encoding="utf-8"))
pagina = (RAIZ / "camara-municipal/campo-grande/atividade/index.html").read_text(encoding="utf-8")
main = pagina[pagina.index("<main>"):pagina.index("</main>")]

erros = []


def txt(s):
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def tabelas():
    out = {}
    for m in re.finditer(r"<h[23][^>]*>(.*?)</h[23]>(.*?)(?=<h[23]|</section>|$)", main, re.S):
        t = re.search(r"<table>(.*?)</table>", m.group(2), re.S)
        if not t:
            continue
        trs = re.findall(r"<tr>(.*?)</tr>", t.group(1), re.S)
        cab = [txt(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", trs[0], re.S)]
        lin = [[txt(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)] for tr in trs[1:]]
        out[txt(m.group(1))] = (cab, lin)
    return out


def inteiro(n):
    return f"{int(n):,}".replace(",", ".")


def dec(x, c=2):
    return f"{x:,.{c}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def brl(x):
    return "R$ " + dec(x)


T = tabelas()
nomes = list(fonte["base"])
assert len(nomes) == 29, len(nomes)
base, vetos, req = fonte["base"], fonte["vetos"], fonte["requerimentos"]


def por_nome(titulo, col_nome=0):
    cab, lin = T[titulo]
    d = {re.sub(r" ?\(presidência inclui a Mesa\)$", "", l[col_nome]): dict(zip(cab, l)) for l in lin}
    if len(d) != 29:
        erros.append(f"{titulo}: {len(d)} vereadores")
    return d


def confere(titulo, nome, col, esperado, linha):
    if linha.get(col) != esperado:
        erros.append(f"{titulo} / {nome} / {col}: página {linha.get(col)!r} != fonte {esperado!r}")


# 1. Indicações
t = "Indicações nas atas"
for n, l in por_nome(t).items():
    b = base[n]
    confere(t, n, "2025", inteiro(b["indicacoes_2025"]), l)
    confere(t, n, "2026", inteiro(b["indicacoes_2026"]), l)
    confere(t, n, "Total", inteiro(b["indicacoes_2025"] + b["indicacoes_2026"]), l)

# 2. Tabela principal (sem moções e sem diárias)
t = "Projetos, leis, requerimentos e vetos"
cab = T[t][0]
assert not [c for c in cab if "Moç" in c or "Diária" in c], f"tabela principal com moções/diárias: {cab}"
for n, l in por_nome(t).items():
    v = vetos.get(n, {})
    confere(t, n, "Projetos (contam)", inteiro(base[n]["projetos_ranking"]), l)
    confere(t, n, "Projetos de honraria/denominação/data", inteiro(base[n]["projetos_fora"]), l)
    confere(t, n, "Leis particip.", inteiro(base[n]["leis_particip"]), l)
    confere(t, n, "Requerimentos ident.", inteiro(req[n]), l)
    confere(t, n, "Vetos a projetos seus", inteiro(v.get("total", 0)), l)
    confere(t, n, "Veto mantido", inteiro(v.get("mantido", 0)), l)
    confere(t, n, "Veto derrubado", inteiro(v.get("derrubado", 0)), l)
    confere(t, n, "Veto resultado não verificado", inteiro(v.get("não verificado", 0)), l)

# vetos por vereador batem com os itens
for n in nomes:
    itens = [i for i in fonte["veto_itens"] if n in i["autores"]]
    cont = {"total": len(itens)}
    for i in itens:
        cont[i["resultado"]] = cont.get(i["resultado"], 0) + 1
    for k in ("total", "mantido", "derrubado", "não verificado"):
        if cont.get(k, 0) != vetos.get(n, {}).get(k, 0):
            erros.append(f"vetos {n} {k}: itens {cont.get(k, 0)} != resumo {vetos.get(n, {}).get(k, 0)}")
# requerimentos por vereador batem com os itens
for n in nomes:
    c = sum(1 for i in fonte["req_itens"] if n in i["autores"])
    if c != req[n]:
        erros.append(f"requerimentos {n}: itens {c} != resumo {req[n]}")

# 2b. Projetos: o número de cada vereador sai da lista item a item (correção de 23/12/2026)
pit = fonte["projeto_itens"]
for i in pit:
    tp, na = i["projeto"].split(" ")
    if tp not in ("PL", "PLC") or not na.endswith(("/2025", "/2026")):
        erros.append(f"projeto fora de 2025-2026 ou de tipo errado: {i['projeto']}")
    if i["autoria"] != "vereador" and i["autores"]:
        erros.append(f"{i['projeto']}: {i['autoria']} não pode creditar vereador")
if len({i["projeto"] for i in pit}) != len(pit):
    erros.append("projeto repetido na lista item a item")
for n in nomes:
    c = sum(1 for i in pit if i["classe"] == "conta" and n in i["autores"])
    f = sum(1 for i in pit if i["classe"] != "conta" and n in i["autores"])
    if c != base[n]["projetos_ranking"] or c != base[n]["projetos_particip"]:
        erros.append(f"projetos {n}: lista {c} != ranking {base[n]['projetos_ranking']} / tabela {base[n]['projetos_particip']}")
    if f != base[n]["projetos_fora"]:
        erros.append(f"projetos fora {n}: lista {f} != {base[n]['projetos_fora']}")
for proj in ("PL 11.832/2025", "PL 12.561/2026"):
    if not any(i["projeto"] == proj and i["autores"] == ["Delei Pinheiro"] and i["classe"] == "conta" for i in pit):
        erros.append(f"{proj} deveria contar para Delei Pinheiro")
cab, lin = T["Projetos de lei 2025–2026 — item a item"]
if len(lin) != len(pit):
    erros.append(f"projetos item a item: {len(lin)} linhas, fonte {len(pit)}")

# 3. Requerimentos item a item
cab, lin = T["Requerimentos escritos — item a item"]
if len(lin) != len(fonte["req_itens"]) or len({l[0] for l in lin}) != len(lin):
    erros.append(f"requerimentos item a item: {len(lin)} linhas, fonte {len(fonte['req_itens'])}")
itens_req = {i["numero"]: i for i in fonte["req_itens"]}
for l in lin:
    i = itens_req.get(l[0])
    esperado = ", ".join(i["autores"]) if i and i["autores"] else "Mesa Diretora (sem crédito individual)"
    if not i or l[1] != esperado:
        erros.append(f"requerimento {l[0]}: autor {l[1]!r} != {esperado!r}")
for num, aut in (("34/2026", "Jean Ferreira, Marquinhos Trad"), ("113/2026", "Wilson Lands"),
                 ("35/2025", "Jean Ferreira"), ("41/2025", "Luiza Ribeiro")):
    if not any(l[0] == num and l[1] == aut for l in lin):
        erros.append(f"requerimento {num} deveria ser de {aut}")

# 4. Moções
t = "Moções nas atas"
for n, l in por_nome(t).items():
    m = base[n]["mocoes"]
    confere(t, n, "Congratulações", inteiro(m["congratulacao"]), l)
    confere(t, n, "Pesar", inteiro(m["pesar"]), l)
    confere(t, n, "Demais", inteiro(m["demais"]), l)
    confere(t, n, "Total", inteiro(sum(m.values())), l)

# 5. Vetos item a item: uma linha por projeto, resultado igual à fonte, nada de "aprovada"
cab, lin = T["Vetos nas atas — item a item"]
alvos = [l[0] for l in lin]
if len(alvos) != len(set(alvos)) or len(alvos) != len(fonte["veto_itens"]):
    erros.append(f"vetos item a item: {len(alvos)} linhas, {len(set(alvos))} únicas, fonte {len(fonte['veto_itens'])}")
if alvos.count("PL 11.115") != 1:
    erros.append("PL 11.115 deve aparecer uma vez")
res = {i["alvo"]: i["resultado"] for i in fonte["veto_itens"]}
for l in lin:
    if l[3] != res.get(l[0]):
        erros.append(f"veto {l[0]}: resultado {l[3]!r} != fonte {res.get(l[0])!r}")
    if l[3] not in ("mantido", "derrubado", "não verificado"):
        erros.append(f"veto {l[0]}: resultado fora do padrão {l[3]!r}")
for alvo in ("PL 11.433", "PL 11.616", "PL 11.625", "PL 11.767", "PL 11.841", "PLC 1.016"):
    if res.get(alvo) != "não verificado":
        erros.append(f"{alvo} deveria estar não verificado")

# 6. Presença, verba, diárias, emendas e folha
t = "Presença, verba, diárias, emendas e folha"
for n, l in por_nome(t).items():
    b = base[n]
    confere(t, n, "Presença e voto", "não verificado", l)
    confere(t, n, "Verba jan–set/2026 registrada", brl(b["verba_jan_set_2026"]), l)
    confere(t, n, "Verba out–dez/2026", "não verificado", l)
    dpv = fonte["diarias_portal"]["por_vereador"][n]
    for ano in ("2025", "2026"):
        y = dpv[ano]
        esperado = "nenhuma diária no portal" if not y else (
            f"{brl(y['pago'])} ({y['quantidade']:.0f})" if float(y["quantidade"]).is_integer()
            else f"{brl(y['pago'])} ({str(round(y['quantidade'], 1)).replace('.', ',')})")
        confere(t, n, f"Diárias {ano}", esperado, l)
        if y and (not y["pago"] or y["empenhos"] < 1):
            erros.append(f"diárias {ano} de {n}: registro sem valor ou sem empenho (zero sem fonte)")
    confere(t, n, "Gabinete nov/2026 bruto (servidores)",
            f"{brl(b['gabinete_nov_2026']['bruto'])} ({b['gabinete_nov_2026']['servidores']})", l)
    confere(t, n, "Emendas 2026 indicadas (itens)",
            f"{brl(b['emendas_2026_indicadas']['valor'])} ({b['emendas_2026_indicadas']['itens']})", l)
    if "R$ 0,00" in " ".join(l):
        erros.append(f"{n}: zero na tabela de presença/verba/diárias (nunca zero sem fonte)")

# 7. Rankings: contas refeitas a partir da fonte e dos pesos
p = cfg["pesos"]
assert "requerimento_aprovado" not in p, "requerimentos fora do ranking até o censo completo"
assert p == {"lei_sancionada_promulgada": 10, "projeto_apresentado": 2, "veto_derrubado": 2, "indicacao": 0.01,
             "teto_pontos_indicacoes": 30}, f"pesos diferentes dos aprovados em 23/12/2026: {p}"
calc = {}
for n in nomes:
    b = base[n]
    ind = min((b["indicacoes_2025"] + b["indicacoes_2026"]) * p["indicacao"], p["teto_pontos_indicacoes"])
    pts = round(b["leis_credito"] * p["lei_sancionada_promulgada"] + b["projetos_ranking"] * p["projeto_apresentado"]
                + vetos.get(n, {}).get("derrubado", 0) * p["veto_derrubado"] + ind, 2)
    sub = round(fonte["subsidio_mensal_2026"], 2)
    dia = round(fonte["diarias_portal"]["por_vereador"][n]["total_media"] / fonte["diarias_portal"]["media"]["meses"], 2)
    custo = round(sub + round(b["verba_jan_set_2026"] / 9, 2) + b["gabinete_nov_2026"]["bruto"] + dia, 2)
    calc[n] = (pts, ind, sub, custo)
t = "1. Produtividade (mais pontos primeiro)"
for n, l in por_nome(t, 1).items():
    pts, ind, _, _ = calc[n]
    confere(t, n, "Leis (crédito)", dec(base[n]["leis_credito"]), l)
    confere(t, n, "Projetos", inteiro(base[n]["projetos_ranking"]), l)
    confere(t, n, "Vetos derrubados", inteiro(vetos.get(n, {}).get("derrubado", 0)), l)
    confere(t, n, "Indicações", inteiro(base[n]["indicacoes_2025"] + base[n]["indicacoes_2026"]), l)
    confere(t, n, "Pontos de indicação", dec(ind), l)
    confere(t, n, "Pontos", dec(pts, 1), l)
ordem = [re.sub(r" ?\(presidência.*$", "", l[1]) for l in T[t][1]]
if [calc[n][0] for n in ordem] != sorted((calc[n][0] for n in ordem), reverse=True):
    erros.append("produtividade fora de ordem")
t = "2. Custo médio mensal (menor primeiro)"
for n, l in por_nome(t, 1).items():
    pts, ind, sub, custo = calc[n]
    confere(t, n, "Subsídio (média jan–set/2026)", brl(sub), l)
    confere(t, n, "Verba (média jan–set/2026)", brl(round(base[n]["verba_jan_set_2026"] / 9, 2)), l)
    confere(t, n, "Gabinete bruto (nov/2026)", brl(base[n]["gabinete_nov_2026"]["bruto"]), l)
    _dm = fonte["diarias_portal"]["media"]
    _tt = fonte["diarias_portal"]["por_vereador"][n]["total_media"]
    confere(t, n, f"Diárias ({_dm['texto']} ÷ {_dm['meses']} meses)",
            f"{brl(_tt)} ÷ {_dm['meses']} = {brl(round(_tt / _dm['meses'], 2))}" if _tt else "nenhuma no portal", l)
    confere(t, n, "Custo médio mensal", brl(custo), l)
t = "3. Custo-benefício, R$ por ponto (menor primeiro)"
for n, l in por_nome(t, 1).items():
    pts, ind, sub, custo = calc[n]
    confere(t, n, "Custo médio mensal", brl(custo), l)
    confere(t, n, "× 24 meses", brl(round(custo * 24, 2)), l)
    confere(t, n, "Pontos 2025–2026", dec(pts, 1), l)
    confere(t, n, "R$ por ponto", brl(round(custo * 24 / pts, 2)) if pts else "sem pontos", l)

# 8. Aviso fixo e textos que não podem voltar
AVISO = ("Presença, voto nominal e o total de requerimentos não entram porque a Câmara não publica esses "
         "dados por vereador. O ranking mede o que está nas fontes oficiais, não a qualidade do mandato.")
if AVISO not in txt(main):
    erros.append("aviso fixo do ranking ausente")
for proibido in ("NÃO É RANKING", "Req. aprov.", "Pesos aprovados"):
    if proibido in main:
        erros.append(f"texto que não pode voltar: {proibido!r}")

# 9. Leis item a item (24/12/2026): a lista bate com "Leis particip." e com o crédito do ranking
import collections as _c
_part, _cred = _c.Counter(), _c.Counter()
for _i in fonte["lei_itens"]:
    if _i["origem"] == "vereador":
        assert _i["autores"], f"{_i['lei']}: origem vereador sem autor"
    elif _i["autores"]:
        erros.append(f"{_i['lei']}: {_i['origem']} não pode creditar vereador")
    for _a in _i["autores"]:
        _part[_a] += 1
        _cred[_a] += 1 / len(_i["autores"])
for _n, _b in fonte["base"].items():
    if _b["leis_particip"] != _part[_n]:
        erros.append(f"{_n}: Leis particip. {_b['leis_particip']} ≠ {_part[_n]} leis na lista")
    if abs(_b["leis_credito"] - round(_cred[_n], 2)) > 0.005:
        erros.append(f"{_n}: crédito de leis {_b['leis_credito']} ≠ {_cred[_n]:.2f} pela lista")
_linhas = re.findall(r"<tr data-autores=\"([^\"]*)\"", main)
if len(_linhas) != len(fonte["lei_itens"]) or len(_linhas) != fonte["leis_universo"]["total"]:
    erros.append(f"tabela de leis com {len(_linhas)} linhas; dados {len(fonte['lei_itens'])}; universo {fonte['leis_universo']['total']}")
for _n in fonte["base"]:
    _k = sum(1 for _l in _linhas if html.unescape(_n) in html.unescape(_l).split("|"))
    if _k != _part[_n]:
        erros.append(f"{_n}: filtro mostraria {_k} leis, esperado {_part[_n]}")
for _i in fonte["lei_itens"]:
    if _i["ementa"] and re.search(r"denomina", _i["ementa"], re.I):
        erros.append(f"{_i['lei']}: ementa de denominação publicada (pode citar pessoa homenageada)")

assert not erros, "\n".join(erros[:40])
print("OK atividade colunas: todas as colunas de todas as tabelas batem com a fonte, 29/29")
