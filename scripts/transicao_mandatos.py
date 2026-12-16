#!/usr/bin/env python3
"""Cofre Aberto MS — transição de mandatos 2027, item 2 (pedido do dono): histórico por legislatura nas páginas.

  - "mandatos" de cada parlamentar de MS (dados/mandatos.json, coletar_mandatos.py): tabela com legislatura,
    início, fim e situação.
  - Quem sai em 31/01/2027 (mandato termina e não está entre os eleitos de 2026 para o mesmo cargo): a página continua;
    até 31/01/2027 diz "mandato até 31/01/2027"; a partir de 01/02/2027, "mandato encerrado em 31/01/2027".
    Gastos do período separados por ano e por legislatura (janeiro é da legislatura anterior).
  - Reeleito: a página continua e mostra o novo mandato "toma posse em 01/02/2027".
  - Quem entra (eleito em 2026 sem página na casa): página criada já, só com dados do TSE (partido, patrimônio
    declarado, prestação de contas de campanha) e "toma posse em 01/02/2027" — nenhum ranking, comparação ou gasto.
    Doador pessoa física não aparece pelo nome (só o total). Na posse, a coleta da casa traz o código do parlamentar
    e a página passa a ser a página normal, no mesmo endereço.
"""
import re
import unicodedata
from datetime import date

POSSE = date(2027, 2, 1)
FIM_ATUAL = "2027-01-31"
GRUPO_DO_CARGO = {"Deputado Federal": "federal", "Senador": "senador", "Deputado Estadual": "estadual"}
# apelidos de urna diferentes do nome usado pela casa (conferidos um a um com a lista da ALEMS)
APELIDOS = {"coronel david": "cel. david", "professora gleice jane": "gleice jane barbosa", "caravina": "pedro arlei caravina",
            "lucas de lima do amor sem fim": "lucas de lima", "professor rinaldo modesto": "professor rinaldo"}
TITULOS = {"dr", "dra", "professor", "professora", "coronel", "cel", "capitao", "delegado", "pastor", "do", "da", "de", "dos", "das", "e"}


def norm(t):
    t = unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 .]", " ", t).strip()


def tokens(t):
    return {x for x in re.sub(r"[.]", " ", norm(t)).split() if x not in TITULOS and len(x) > 1}


def legislatura(grupo, d):
    """Legislatura de uma data: federal (Câmara e Senado) 57ª = 01/02/2023–31/01/2027; ALEMS 12ª no mesmo período."""
    d = d if isinstance(d, date) else date.fromisoformat(str(d)[:10])
    if grupo == "vereador":  # câmara municipal: mandato de 1º de janeiro, 4 anos (2025–2028)
        ini = 2025 + 4 * ((d.year - 2025) // 4)
        return f"mandato {ini}–{ini + 3}"
    off = ((d.year - 2023) * 12 + d.month - 2) // 48
    ini = 2023 + 4 * off
    n = (12 if grupo == "estadual" else 57) + off
    return f"{n}ª ({ini}–{ini + 4})"


def casar(lista, eleitos):
    """(reeleitos, novos): reeleitos {(grupo, nome na casa): eleito}; novos [eleito com 'grupo']."""
    reeleitos, novos = {}, []
    atuais = {}
    for p in lista:
        if p.get("ms") and p["grupo"] in ("federal", "senador", "estadual"):
            atuais.setdefault(p["grupo"], []).append(p)
    for el in eleitos:
        g = GRUPO_DO_CARGO.get(el.get("cargo"))
        if not g:
            continue
        alvo = APELIDOS.get(norm(el["nome"]), norm(el["nome"]))
        achou = [p for p in atuais.get(g, []) if norm(p["nome"]) == alvo]
        if not achou:
            te = tokens(el["nome"])
            achou = [p for p in atuais.get(g, []) if te and (te <= tokens(p["nome"]) or tokens(p["nome"]) <= te
                                                             or (p.get("nomeCompleto") and te <= tokens(p["nomeCompleto"])))]
        if len(achou) == 1:
            reeleitos[(g, achou[0]["nome"])] = el
        else:
            novos.append({**el, "grupo": g})
    return reeleitos, novos


def mandato_atual(mandatos):
    return max(mandatos, key=lambda m: m.get("inicio") or "") if mandatos else None


def aviso(p, mandatos, reeleito, hoje):
    """Linha logo abaixo do nome: fim do mandato (quem sai) ou novo mandato (reeleito)."""
    m = mandato_atual(mandatos)
    fim = (m or {}).get("fimPrevisto") or (m or {}).get("fim") or p.get("mandatoFim")
    if reeleito:
        return "<div class='cargo'><b>Reeleito(a) em 2026</b>: novo mandato toma posse em 01/02/2027 (TSE).</div>"
    if fim != FIM_ATUAL:
        return ""
    if hoje >= POSSE:
        return "<div class='cargo'><b>Mandato encerrado em 31/01/2027.</b> A página continua com os gastos do período.</div>"
    return ("<div class='cargo'><b>Mandato até 31/01/2027</b> — não está entre os eleitos de 2026 para este cargo (TSE). "
            "A página continua depois disso, com os gastos do período.</div>")


def br(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso and len(iso) >= 10 else "—"


def bloco_mandatos(mandatos, reeleito, e):
    linhas = [f"<tr><td>{e(m['legislatura'])}</td><td>{br(m.get('inicio'))}</td><td>{br(m.get('fim'))}</td>"
              f"<td>{e((m.get('situacao') or '').capitalize())}{(' · ' + e(m['condicao'])) if m.get('condicao') else ''}</td></tr>"
              for m in sorted(mandatos or [], key=lambda m: m.get("inicio") or "")]
    if reeleito:
        linhas.append("<tr><td>próxima</td><td>01/02/2027</td><td>31/01/2031</td><td>Eleito(a) em 2026 · toma posse em 01/02/2027</td></tr>")
    if not linhas:
        return ""
    fonte = sorted({m.get("fonte") for m in mandatos or [] if m.get("fonte")})
    return ("<h2 id='mandatos'>Mandatos</h2><div class='tabela-wrap'><table><thead><tr><th>Legislatura</th><th>Início</th><th>Fim</th>"
            f"<th>Situação</th></tr></thead><tbody>{''.join(linhas)}</tbody></table></div>"
            f"<p style='font-size:.78rem'>Fonte: {e('; '.join(fonte + (['TSE (eleição de 2026)'] if reeleito else [])))}.</p>")


def gastos_por_legislatura(grupo, por_ano):
    """por_ano: {ano: [12 valores mensais]} → [(ano, legislatura, valor)]; janeiro vai para a legislatura anterior."""
    out = []
    for ano in sorted(por_ano):
        soma = {}
        for i, v in enumerate(por_ano[ano] or []):
            if v:
                k = legislatura(grupo, date(ano, i + 1, 1))
                soma[k] = soma.get(k, 0) + v
        out += [(ano, k, v) for k, v in sorted(soma.items())]
    return out


def bloco_gastos(grupo, por_ano, cota, brl, e):
    linhas = gastos_por_legislatura(grupo, por_ano)
    if not linhas:
        return ""
    return ("<h2 id='por-legislatura'>Gastos por ano e legislatura</h2><div class='tabela-wrap'><table><thead><tr><th>Ano</th><th>Legislatura</th>"
            f"<th class='num'>{e(cota)}</th></tr></thead><tbody>"
            + "".join(f"<tr><td>{a}</td><td>{e(k)}</td><td class='num'>{brl(v)}</td></tr>" for a, k, v in linhas)
            + "</tbody></table></div><p style='font-size:.78rem'>Soma mês a mês dos gastos publicados pela casa; janeiro é da legislatura "
            "anterior (a nova começa em 1º de fevereiro).</p>")


def pagina_eleito(el, g, url, e, brl, compacto):
    """Corpo da página de quem toma posse em 01/02/2027: só dados do TSE, sem ranking, comparação ou gasto."""
    pat = el.get("patrimonio") or []
    barras = "".join(f"<tr><td>{x['ano']}</td><td>{e(x.get('cargo') or '')}</td><td class='num'>{brl(x['patrimonio'])}</td></tr>" for x in pat)
    forn = [f for f in (el.get("fornecedores") or []) if f.get("cnpj") and len(re.sub(r"\D", "", f["cnpj"])) == 14]
    doad = el.get("doadores") or []
    campanha = ""
    if el.get("receitas") is not None or el.get("despesas") is not None:
        campanha = (f"<h2>Prestação de contas da campanha de 2026</h2><p>Receitas declaradas: <strong>{brl(el.get('receitas') or 0)}</strong>. "
                    f"Despesas declaradas: <strong>{brl(el.get('despesas') or 0)}</strong>."
                    + (f" Os {len(doad)} maiores doadores somam {brl(sum(d.get('valor') or 0 for d in doad))} (pessoas físicas: o site não mostra o nome)."
                       if doad else "") + "</p>")
        if forn:
            campanha += ("<h3 style='font-size:.95rem'>Maiores fornecedores da campanha (empresas)</h3><div class='tabela-wrap'><table><thead><tr>"
                         "<th>Empresa</th><th>Despesa</th><th class='num'>Valor</th></tr></thead><tbody>"
                         + "".join(f"<tr><td>{e(f['nome'])}</td><td>{e(f.get('descricao') or '')}</td><td class='num'>{brl(f['valor'])}</td></tr>" for f in forn[:10])
                         + "</tbody></table></div>")
    return f"""<p class="breadcrumb"><a href="/">Início</a> / <a href="/{g['pasta']}/">{e(g['plural'])}</a> / {e(el['nome'])}</p>
<article>
<div class="perfil"><div><h1>{e(el['nome'])}</h1>
<div class="cargo">{e(el['cargo'])} eleito(a) em 2026 por MS · {e(el.get('partido') or 'sem partido')}{f" · {e(el['nomeCompleto'])}" if el.get('nomeCompleto') else ''}</div>
<div class="cargo"><b>Toma posse em 01/02/2027.</b> Até lá, esta página mostra só os dados do TSE.</div></div></div>
<p>{e(el['nome'])} foi eleito(a) {e(el['cargo'].lower())} em 2026 ({e(el.get('situacao') or 'eleito')}, segundo o TSE). Gastos de cota, notas fiscais e
salário entram aqui depois da posse, quando a casa passa a publicar os dados do mandato.</p>
{f"<h2 id='patrimonio'>Patrimônio declarado ao TSE</h2><div class='tabela-wrap'><table><thead><tr><th>Ano</th><th>Candidatura</th><th class='num'>Patrimônio</th></tr></thead><tbody>{barras}</tbody></table></div><p style='font-size:.78rem'>Bens declarados no registro de candidatura, em geral pelo valor de compra, em valores nominais.</p>" if barras else ""}
{campanha}
<p style="margin-top:14px;font-size:.78rem">Fonte: TSE — resultado da eleição de 2026, bens declarados e prestação de contas de campanha. Veja também os
<a href="/{g['pasta']}/">{e(g['plural'].lower())}</a>.</p>
</article>
"""


# ─────────── item 3 (15/12/2026): totais e rankings por ano e por legislatura ───────────
def em_exercicio(periodos, ano, mes):
    """O mês (ano, mes) cruza algum período (inicio, fim ISO) de exercício?"""
    ini_m, fim_m = f"{ano}-{mes:02d}-01", f"{ano}-{mes:02d}-31"
    return any((a or "0000") <= fim_m and (b or "9999") >= ini_m for a, b in periodos)


def linhas_ranking(grupo, pessoas, ano, ultimo_mes=12):
    """pessoas: [{nome, url, partido, mensal: {ano: [12]}, periodos: [(ini, fim)] ou None}] →
    [{nome, url, partido, legislatura, total, meses, media}] — uma linha por pessoa e legislatura em que exerceu no ano.
    Meses de exercício: meses do período de mandato (fonte da casa); sem período conhecido, meses com gasto."""
    out = []
    for p in pessoas:
        m = (p.get("mensal") or {}).get(ano)
        if not m or not any(m):
            continue
        seg = {}
        for i in range(min(12, ultimo_mes)):
            mes = i + 1
            leg = legislatura(grupo, date(ano, mes, 1))
            exerceu = em_exercicio(p["periodos"], ano, mes) if p.get("periodos") else bool(m[i])
            s = seg.setdefault(leg, {"total": 0.0, "meses": 0})
            s["total"] += m[i] or 0
            s["meses"] += 1 if exerceu else 0
        for leg, s in seg.items():
            if s["total"] or s["meses"]:
                meses = max(s["meses"], 1 if s["total"] else 0)
                out.append({**{k: p.get(k) for k in ("nome", "url", "partido")}, "legislatura": leg, "total": round(s["total"], 2),
                            "meses": meses, "media": round(s["total"] / meses, 2) if meses else 0.0})
    return sorted(out, key=lambda x: -x["total"])


JS_ORDENAR = ("<script>function ordRank(b,c){var t=b.closest('section').querySelector('tbody');var r=[].slice.call(t.rows);"
              "r.sort(function(x,y){return y.dataset[c]-x.dataset[c]});r.forEach(function(x,i){x.cells[0].textContent=i+1;t.appendChild(x)});"
              "[].forEach.call(b.parentNode.querySelectorAll('button'),function(z){z.setAttribute('aria-pressed',z===b)})}</script>")


def bloco_ranking(grupo, pessoas, anos, ultimo_mes, cota, e, brl):
    """Ranking por ano (mais recente primeiro), com legislatura, total, meses de exercício e média por mês lado a lado."""
    if not pessoas:
        return ""
    html = ["<h2 id='ranking'>Ranking por ano e legislatura</h2><p>Total, meses de exercício e média por mês lado a lado. "
            "Quem exerceu menos de 3 meses aparece com a marca \"exerceu N meses\" ao lado da média, porque a média de poucos meses "
            "não se compara com a de quem exerceu o ano inteiro. O total da casa soma todos que exerceram no ano."
            + (" Vereadores: a Câmara não publica o período de exercício, então os meses são os meses com verba declarada." if grupo == "vereador" else "")
            + "</p>"]
    for ano in sorted(anos, reverse=True):
        lin = linhas_ranking(grupo, pessoas, ano, ultimo_mes if ano == max(anos) else 12)
        if not lin:
            continue
        por_leg = {}
        for x in lin:
            por_leg[x["legislatura"]] = por_leg.get(x["legislatura"], 0) + x["total"]
        quebra = " · ".join(f"{e(k)}: {brl(v)}" for k, v in sorted(por_leg.items()))
        def linha(i, x):
            nome = f"<a href='{x['url']}'>{e(x['nome'])}</a>" if x.get("url") else e(x["nome"])
            marca = f" <small>(exerceu {x['meses']} {'mês' if x['meses'] == 1 else 'meses'})</small>" if x["meses"] < 3 else ""
            return (f"<tr data-total='{x['total']}' data-media='{x['media']}'><td class='num'>{i + 1}</td>"
                    f"<td>{nome}<small style='display:block;opacity:.7'>{e(x.get('partido') or '')}</small></td><td>{e(x['legislatura'])}</td>"
                    f"<td class='num'>{brl(x['total'])}</td><td class='num'>{x['meses']}</td><td class='num'>{brl(x['media'])}{marca}</td></tr>")
        corpo = "".join(linha(i, x) for i, x in enumerate(lin))
        html.append(f"<section class='rank-ano'><h3>{ano}{' (até o mês atual)' if ano == max(anos) else ''}</h3>"
                    f"<p><strong>Total da casa: {brl(sum(por_leg.values()))}</strong> ({len({x['nome'] for x in lin})} parlamentares que exerceram). "
                    f"Por legislatura: {quebra}.</p>"
                    "<div class='rank-ord'>Ordenar por: <button type='button' aria-pressed='true' onclick=\"ordRank(this,'total')\">total</button> "
                    "<button type='button' aria-pressed='false' onclick=\"ordRank(this,'media')\">média por mês</button></div>"
                    f"<div class='tabela-wrap'><table><thead><tr><th class='num'>#</th><th>Nome</th><th>Legislatura</th><th class='num'>Total ({e(cota)})</th>"
                    f"<th class='num'>Meses de exercício</th><th class='num'>Média por mês</th></tr></thead><tbody>{corpo}</tbody></table></div></section>")
    return "".join(html) + JS_ORDENAR + ("<style>.rank-ord{margin:6px 0 10px;font-size:.85rem}.rank-ord button{border:1px solid var(--border,#444);"
                                        "background:transparent;color:inherit;border-radius:8px;padding:3px 10px;cursor:pointer}"
                                        ".rank-ord button[aria-pressed=true]{background:#199e70;color:#fff;border-color:#199e70}</style>")
