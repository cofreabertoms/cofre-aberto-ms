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
