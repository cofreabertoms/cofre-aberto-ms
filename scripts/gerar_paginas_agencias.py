#!/usr/bin/env python3
"""Cofre Aberto MS — "Agências e estatais de MS" (pedido do dono, 11/12/2026).

Uma página por unidade da administração indireta do Estado (autarquias, fundações e a estatal dependente) em
/agencias-e-estatais/<sigla>/ e o índice /agencias-e-estatais/. Junta só dados oficiais já coletados:
  dados/agencias_estatais.json   gasto do ano por grupo de despesa e por credor (Portal da Transparência de MS)
  dados/supersalarios.json       pessoas na folha e folha bruta do mês (só totais; nenhum nome)
  dados/governo_ms.json          diárias pagas no ano por órgão (só totais)
  dados/governo_ms_contratos.json contratos publicados no Portal (fornecedor = empresa, nunca pessoa física)
Credor pessoa física nunca aparece: só CNPJ de empresa privada, e CPF completado com zeros fica fora (cpf_com_zeros).
Uso: python3 scripts/gerar_paginas_agencias.py
"""
import json, re, sys, unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gerar_paginas_parlamentares import ANO, DADOS, ROOT, RODAPE, SITE, brl, cabecalho, compacto, e, escreve_se_mudou, milhar  # noqa: E402
from gerar_paginas_municipios import CSS_EXTRA, slug  # noqa: E402
import gerar_fornecedores_leves as fl  # noqa: E402

PASTA = ROOT / "agencias-e-estatais"
URL = "/agencias-e-estatais/"
TITULO = "Agências e estatais de MS"

# código da unidade gestora → (sigla, nome por extenso). Tipo sai do nome (Fundação / Empresa / Autarquia).
UNIDADES = {
    770202: ("AGEPREV", "Agência de Previdência Social de Mato Grosso do Sul"),
    790201: ("AGESUL", "Agência Estadual de Gestão de Empreendimentos"),
    310202: ("AGEPEN", "Agência Estadual de Administração do Sistema Penitenciário"),
    290204: ("UEMS", "Fundação Universidade Estadual de Mato Grosso do Sul"),
    310201: ("DETRAN", "Departamento Estadual de Trânsito de MS"),
    790203: ("AGEHAB", "Agência de Habitação Popular de Mato Grosso do Sul"),
    830205: ("IAGRO", "Agência Estadual de Defesa Sanitária Animal e Vegetal"),
    830206: ("AGRAER", "Agência de Desenvolvimento Agrário e Extensão Rural"),
    850201: ("FCMS", "Fundação de Cultura de Mato Grosso do Sul"),
    830204: ("IMASUL", "Instituto de Meio Ambiente de Mato Grosso do Sul"),
    270201: ("FUNSAU", "Fundação Serviços de Saúde de MS"),
    830207: ("FUNDECT", "Fundação de Apoio ao Desenvolvimento do Ensino, Ciência e Tecnologia"),
    510201: ("AGEMS", "Agência Estadual de Regulação de Serviços Públicos"),
    510204: ("FERTEL", "Fundação Estadual Jornalista Luiz Chagas de Rádio e TV Educativa"),
    830201: ("AEM-MS", "Agência Estadual de Metrologia"),
    850203: ("FUNDESPORTE", "Fundação de Desporto e Lazer de MS"),
    830208: ("FUNTRAB", "Fundação do Trabalho de Mato Grosso do Sul"),
    850202: ("FUNDTUR", "Fundação de Turismo de MS"),
    830202: ("JUCEMS", "Junta Comercial do Estado de Mato Grosso do Sul"),
    770201: ("ESCOLAGOV", "Fundação Escola de Governo de Mato Grosso do Sul"),
    290205: ("FADEB/MS", "Fundação de Apoio e Desenvolvimento à Educação Básica"),
    830203: ("MS MINERAL", "Empresa de Gestão de Recursos Minerais"),
}
# estatais que não dependem do orçamento do Estado: não aparecem nas despesas do Portal de MS
NAO_DEPENDENTES = [("MSGÁS", "Companhia de Gás do Estado de Mato Grosso do Sul"),
                   ("SANESUL", "Empresa de Saneamento de Mato Grosso do Sul")]

CSS = """.busca{width:100%;max-width:420px;padding:10px 12px;border-radius:10px;border:1px solid var(--border);background:var(--card,transparent);color:inherit;margin:6px 0 14px}
table.lst td small{display:block;color:var(--ink-caption,#9aa3b2);font-size:.76rem}
.ag-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:14px 0 18px}
.ag-card{border:1px solid var(--border);border-radius:12px;padding:12px 14px;background:var(--surface-2,transparent)}
.ag-card b{display:block;font-size:1.15rem;margin-top:2px}.ag-card span{font-size:.78rem;color:var(--ink-caption,#9aa3b2)}
.ag-barra{height:8px;border-radius:4px;background:#199e70;margin-top:4px}
.ag-tipo{display:inline-block;font-size:.72rem;padding:2px 8px;border-radius:99px;border:1px solid var(--border);margin-left:6px;vertical-align:2px}
.ag-ok{color:#199e70}.ag-div{color:#d95926}"""
BUSCA = ("<input class=\"busca\" type=\"search\" placeholder=\"buscar órgão…\" oninput=\"var q=this.value.normalize('NFD')"
         ".replace(/[\\u0300-\\u036f]/g,'').toLowerCase();document.querySelectorAll('.lst tbody tr').forEach(function(t){t.style.display="
         "t.dataset.n.indexOf(q)>-1?'':'none'})\">")


def J(rel):
    try:
        return json.load(open(DADOS / rel, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def tipo(nome):
    n = nome.upper()
    return "Fundação" if n.startswith("FUNDA") else "Empresa estatal dependente" if n.startswith("EMPRESA") else "Autarquia"


def sl(sigla):
    return slug(sigla.replace("/", " "))


def data_br(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso and len(iso) >= 10 else ""


def breadcrumb(*itens):
    return {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": SITE + u}
                                                           for i, (n, u) in enumerate((("Início", "/"),) + itens)]}


def fornecedores(cred, nomes, tipos, lista, n=15):
    """Maiores credores empresa privada (CNPJ). Fora: entes públicos, folha, bancos e CPF completado com zeros."""
    out = []
    for c in cred:
        nome = fl.sem_cpf(nomes.get(c["cnpj"]) or "")
        if tipos.get(c["cnpj"]) != "fornecedor" or not nome or c["pago"] <= 0:
            continue
        raiz = c["cnpj"][:8]
        if fl.cpf_com_zeros({c["cnpj"]}, nome) or fl.publico(raiz, {c["cnpj"]}, nome):
            continue
        out.append({**c, "nome": nome, "link": f"/empresa/{raiz}/" if raiz in lista or (ROOT / "empresa" / raiz).is_dir() else ""})
        if len(out) == n:
            break
    return out


def pct(v, sinal=False):
    return (f"{v:+.1f}" if sinal else f"{v:.1f}").replace(".", ",") + "%"


def link(x):
    return f"<a href='{x['link']}'>{e(x['nome'])}</a>" if x["link"] else e(x["nome"])


def tabela(cab, linhas):
    th = "".join(f"<th class='num'>{h[1:]}</th>" if h.startswith("#") else f"<th>{h}</th>" for h in cab)
    return f"<div class='tabela-wrap'><table class='lst'><thead><tr>{th}</tr></thead><tbody>{''.join(linhas)}</tbody></table></div>"


def montar():
    ag = J("agencias_estatais.json")
    gov, ss, ct = J("governo_ms.json"), J("supersalarios.json"), J("governo_ms_contratos.json")
    if not ag.get("unidades"):
        print("⚠️ dados/agencias_estatais.json ausente — páginas de agências não geradas")
        return []
    folha = {o.get("sigla"): o for o in ss.get("orgaosGoverno", []) if o.get("sigla") and o.get("sigla") != "SAD"}
    diar = {d["orgao"]: d for d in ((gov.get("diarias") or {}).get("porOrgao") or [])}
    sig_ct = {str(o["codigo"]): o["sigla"] for o in ct.get("orgaos", [])}
    res_ct = {str(o["codigo"]): o for o in ct.get("orgaos", [])}
    contratos = {}
    for c in ct.get("contratos", []):
        contratos.setdefault(c["orgao"], []).append(c)
    cr = J("governo_ms_credores.json").get("credores") or []
    nomes = {fl.re.sub(r"\D", "", x[0]): x[1] for x in cr}
    tipos = {fl.re.sub(r"\D", "", x[0]): x[4] for x in cr}
    lista = set((J("fornecedores_lista.json").get("raizes") or {}).keys())
    orgaos_idx = J("orgaos_index.json")
    periodo = ag.get("periodo") or ["", ""]
    paginas = []
    for u in ag["unidades"]:
        if u["codigo"] not in UNIDADES:
            continue
        sigla, nome = UNIDADES[u["codigo"]]
        url = f"{URL}{sl(sigla)}/"
        f = folha.get(sigla)
        d = diar.get(sigla)
        cts = sorted(contratos.get(sig_ct.get(str(u["codigo"]), "§"), []), key=lambda c: -(c.get("valor") or 0))
        forn = fornecedores(u.get("credoresCnpj") or [], nomes, tipos, lista)
        pessoal = next((g["pago"] for g in u.get("grupos", []) if "PESSOAL" in g["nome"].upper()), 0.0)
        paginas.append({"codigo": u["codigo"], "sigla": sigla, "nome": nome, "tipo": tipo(nome), "url": url, "u": u, "folha": f,
                        "diarias": d, "contratos": cts, "resumoContratos": res_ct.get(str(u["codigo"])), "forn": forn, "pessoal": pessoal,
                        "salarios": (orgaos_idx.get(sigla) or {}).get("url")})
    total = sum(p["u"].get("totalPago") or 0 for p in paginas)
    for p in paginas:
        p["html"] = pagina(p, ag, periodo, total)
    return paginas


def pagina(p, ag, periodo, total):
    u, f, d = p["u"], p["folha"], p["diarias"]
    sigla, nome = p["sigla"], p["nome"]
    div = u.get("divergencias") or []
    blocos = []
    cards = [("Pago em " + str(ag["ano"]), brl(u.get("totalPago") or 0), f"empenhado: {brl(u.get('totalEmpenhado') or 0)}"),
             ("Pessoal e encargos", brl(p["pessoal"]), "pago no ano (inclui aposentadorias quando o órgão paga)"),
             ("Pessoas na folha", milhar(f["pessoas"]) if f else "—", f"folha de {f['mes']}" if f else "folha não separada no portal"),
             ("Diárias de viagem", brl(d["valor"]) if d else "—", f"{milhar(d['trechos'])} trechos" if d else "nenhuma no portal de diárias")]
    blocos.append("<div class='ag-cards'>" + "".join(f"<div class='ag-card'><span>{e(a)}</span><b>{b}</b><span>{e(c)}</span></div>" for a, b, c in cards) + "</div>")
    # para onde foi o dinheiro
    gr = [g for g in u.get("grupos", []) if g["pago"] > 0]
    tot = u.get("totalPago") or 1
    blocos.append("<h2>Para onde foi o dinheiro</h2>" + tabela(["Grupo de despesa", "#Pago", "#Parte"], [
        f"<tr><td>{e(g['nome'].capitalize())}<div class='ag-barra' style='width:{max(2, round(100 * g['pago'] / tot))}%'></div></td>"
        f"<td class='num'>{brl(g['pago'])}</td><td class='num'>{pct(100 * g['pago'] / tot)}</td></tr>" for g in gr]))
    el = [x for x in u.get("elementos", []) if x["pago"] > 0][:10]
    if el:
        blocos.append("<h3 style='font-size:.95rem'>Maiores itens de despesa</h3>" + tabela(["Elemento de despesa", "#Pago"], [
            f"<tr><td>{e(x['nome'])}</td><td class='num'>{brl(x['pago'])}</td></tr>" for x in el]))
    # pessoal
    if f:
        folha_mes = (f.get("totalBase") or 0) + (f.get("totalOutras") or 0)
        blocos.append(f"<h2>Pessoal</h2><p><strong>{milhar(f['pessoas'])}</strong> pessoas na folha de {e(f['mes'])}, com folha bruta de "
                      f"<strong>{brl(folha_mes)}</strong> no mês e média bruta de {brl(f['mediaBruta'])}. No ano, o órgão pagou "
                      f"{brl(p['pessoal'])} em pessoal e encargos."
                      + (" A folha da AGEPREV inclui aposentados e pensionistas do Estado." if sigla == "AGEPREV" else "")
                      + (f" <a href='{p['salarios']}'>Ver salários e quem passa do teto →</a>" if p["salarios"] else "") + "</p>")
    else:
        blocos.append(f"<h2>Pessoal</h2><p>No ano, o órgão pagou {brl(p['pessoal'])} em pessoal e encargos. A folha de pagamento do Portal não "
                      "traz este órgão separado, então o número de pessoas fica <em>não verificado</em>.</p>")
    # diárias
    if d:
        blocos.append(f"<h2>Diárias</h2><p><strong>{brl(d['valor'])}</strong> em {milhar(d['trechos'])} trechos de viagem pagos em {ag['ano']}, "
                      "segundo a consulta de diárias do Portal da Transparência de MS (só o total do órgão; quem viajou fica no Portal).</p>")
    else:
        blocos.append("<h2>Diárias</h2><p>Nenhuma diária deste órgão aparece na consulta de diárias do Portal da Transparência de MS neste ano.</p>")
    # fornecedores
    if p["forn"]:
        blocos.append(f"<h2>Maiores fornecedores</h2><p>Empresas que mais receberam do órgão em {ag['ano']} (valor pago). Ficam fora entes públicos, "
                      "folha, bancos e pessoas físicas.</p>" + tabela(["Empresa", "#Pago no ano"], [
                          f"<tr><td>{link(x)}</td>"
                          f"<td class='num'>{brl(x['pago'])}</td></tr>" for x in p["forn"]]))
    # contratos
    cts, resumo = p["contratos"], p["resumoContratos"]
    if cts or resumo:
        por_num = {}
        for c in cts:  # o Portal repete o contrato uma vez por fornecedor (consórcio): junta numa linha
            k = (c.get("numero"), c.get("valor"), c.get("inicio"))
            nome_f = fl.sem_cpf(c.get("fornecedor") or "") if len(c.get("cnpj") or "") == 14 and not fl.cpf_com_zeros({c["cnpj"]}, c.get("fornecedor") or "") else "Pessoa física"
            if k in por_num:
                por_num[k]["nomes"].append(nome_f)
            else:
                por_num[k] = {**c, "nomes": [nome_f]}
        linhas = []
        for c in sorted(por_num.values(), key=lambda c: -(c.get("valor") or 0))[:10]:
            ini_v, val = c.get("valorInicial") or 0, c.get("valor") or 0
            ad = f" · valor inicial {brl(ini_v)} ({pct((val - ini_v) / ini_v * 100, sinal=True)})" if ini_v and abs(val - ini_v) > 0.01 else ""
            linhas.append(f"<tr><td>{e('; '.join(dict.fromkeys(c['nomes'])))}<small>{e((c.get('modalidade') or '').capitalize())} · nº {e(str(c.get('numero') or ''))}"
                          f" · vigência {data_br(c.get('inicio'))} a {data_br(c.get('fim'))}{ad}</small></td><td class='num' style='white-space:nowrap'>{brl(val)}</td></tr>")
        txt = (f"{milhar(resumo['contratos'])} contratos do exercício de {ANO} no Portal da Transparência de MS, somando {brl(resumo['valor'])}"
               if resumo else f"{milhar(len(por_num))} contratos no Portal da Transparência de MS")
        blocos.append(f"<h2>Contratos</h2><p>{txt}. Os maiores, com o valor atual (já com aditivos):</p>" + tabela(["Fornecedor", "#Valor atual"], linhas))
    else:
        blocos.append("<h2>Contratos</h2><p>Nenhum contrato deste órgão aparece na consulta de contratos do Portal da Transparência de MS.</p>")
    # conferência
    conf = ("<span class='ag-ok'>✓ As somas conferem</span>: o total por credor e por grupo de despesa bate centavo a centavo com o total do órgão "
            "no Portal, e com o valor pago que o Cofre já publica no painel do Governo MS.") if not div else (
            "<span class='ag-div'>⚠ Divergência na fonte</span>: " + "; ".join(e(x) for x in div) + ". O número fica como está no Portal; não é ajustado.")
    blocos.append(f"<p class='aviso'>{conf} Este tema ainda não entra no índice de confiabilidade (ICP): é uma checagem de totais, não "
                  f"uma conferência registro a registro.</p>")
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "GovernmentOrganization", "name": nome, "alternateName": sigla, "url": SITE + p["url"],
         "parentOrganization": {"@type": "GovernmentOrganization", "name": "Governo do Estado de Mato Grosso do Sul"}},
        breadcrumb((TITULO, URL), (sigla, p["url"]))]}
    desc = (f"{sigla} ({nome}): {brl(u.get('totalPago') or 0)} pagos em {ag['ano']}, pessoal, diárias, maiores fornecedores e contratos, "
            "pelo Portal da Transparência de MS.")
    return cabecalho(f"{sigla}: quanto gasta em {ag['ano']} e com quem | Cofre Aberto MS", desc, p["url"], None, jsonld,
                     tipo="website").replace("</style>", CSS_EXTRA + CSS + "</style>", 1) + f"""
<p class="breadcrumb"><a href="/">Início</a> / <a href="{URL}">{TITULO}</a> / {e(sigla)}</p>
<article><h1>{e(sigla)} <span class='ag-tipo'>{e(p['tipo'])}</span></h1>
<p class="cargo" style="margin-bottom:6px">{e(nome)} — {brl(u.get('totalPago') or 0)} pagos de {data_br(periodo[0])} a {data_br(periodo[1])},
{pct(100 * (u.get('totalPago') or 0) / total)} do que as {len(UNIDADES)} agências, autarquias e fundações pagaram no período.</p>
{''.join(blocos)}
<p class="aviso">Fonte: <a href="{e(ag.get('fonteUrl') or '')}" target="_blank" rel="noopener">Portal da Transparência do Estado de MS</a>
(despesas por órgão e por credor, folha de pagamento, diárias e contratos), consultado em {data_br((u.get('consultadoEm') or '')[:10])}.
Veja as <a href="{URL}">outras agências e estatais</a> e o <a href="/cofre-aberto-ms.html#aba=governo-ms">painel do Governo MS</a>.</p></article>""" + RODAPE


def indice(paginas, ag):
    total = sum(p["u"].get("totalPago") or 0 for p in paginas)
    linhas, itens = [], []
    for p in sorted(paginas, key=lambda p: -(p["u"].get("totalPago") or 0)):
        n = unicodedata.normalize("NFD", p["sigla"] + " " + p["nome"]).encode("ascii", "ignore").decode().lower()
        linhas.append(f"<tr data-n='{e(n)}'><td><a href='{p['url']}'>{e(p['sigla'])}</a><small>{e(p['nome'])} · {e(p['tipo'])}</small></td>"
                      f"<td class='num'>{brl(p['u'].get('totalPago') or 0)}</td>"
                      f"<td class='num'>{milhar(p['folha']['pessoas']) if p['folha'] else '—'}</td>"
                      f"<td class='num'>{compacto(p['diarias']['valor']) if p['diarias'] else '—'}</td>"
                      f"<td class='num'>{milhar(p['resumoContratos']['contratos']) if p['resumoContratos'] else '—'}</td></tr>")
        itens.append({"@type": "ListItem", "position": len(itens) + 1, "name": f"{p['sigla']} — {p['nome']}", "url": SITE + p["url"]})
    ok = sum(1 for p in paginas if not p["u"].get("divergencias"))
    periodo = ag.get("periodo") or ["", ""]
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "ItemList", "name": TITULO, "numberOfItems": len(itens), "itemListElement": itens}, breadcrumb((TITULO, URL))]}
    est = (J("pncp_estatais.json").get("estatais") or {})
    por_sigla = {x["sigla"]: x for x in est.values()}

    def item_nd(s, n):
        x = por_sigla.get(s)
        if x and x.get("totalContratos") is not None:
            return (f"<li><a href='{URL}{x['slug']}/'><strong>{e(s)}</strong></a> — {e(n)}: "
                    + (f"{milhar(x['totalContratos'])} contratos no PNCP</li>" if x["totalContratos"] else "nenhum contrato publicado no PNCP</li>"))
        return f"<li><strong>{e(s)}</strong> — {e(n)}: ainda não coletada</li>"
    nd = "".join(item_nd(s, n) for s, n in NAO_DEPENDENTES)
    return cabecalho(f"{TITULO}: quanto gastam em {ag['ano']} | Cofre Aberto MS",
                     f"As {len(paginas)} agências, autarquias, fundações e estatais do Governo de MS (Detran, Agesul, Agepen, Iagro, Agems e outras): "
                     f"gasto em {ag['ano']}, pessoal, diárias, maiores fornecedores e contratos.", URL, None, jsonld,
                     tipo="website").replace("</style>", CSS_EXTRA + CSS + "</style>", 1) + f"""
<p class="breadcrumb"><a href="/">Início</a> / {TITULO}</p>
<article><h1>{TITULO}</h1>
<p>As {len(paginas)} agências, autarquias, fundações e a estatal que dependem do orçamento do Estado pagaram <strong>{brl(total)}</strong>
de {data_br(periodo[0])} a {data_br(periodo[1])}. Cada página mostra para onde foi o dinheiro, o pessoal (só totais), as diárias, os
maiores fornecedores e os contratos, tudo pelo Portal da Transparência de MS.</p>
{BUSCA}
{tabela(["Órgão", "#Pago no ano", "#Pessoas na folha", "#Diárias", "#Contratos"], linhas)}
<p class="aviso">Conferência de totais: em {ok} de {len(paginas)} órgãos a soma por credor e por grupo de despesa bate centavo a centavo com o total
do Portal e com o valor que o Cofre já publica no painel do Governo MS. Este tema ainda não entra no índice de confiabilidade (ICP).</p>
<h2>Estatais que não dependem do orçamento</h2>
<p>Estas empresas do Estado se sustentam com a própria receita e não aparecem nas despesas do Portal da Transparência de MS. Os números delas
vêm do PNCP (só contratos; gastos e pessoal ficam no portal de cada empresa e ainda não foram coletados):</p><ul>{nd}</ul>
<p class="aviso">Fonte: Portal da Transparência do Estado de MS (despesas por órgão e por credor, folha, diárias e contratos). Pessoas físicas
nunca aparecem pelo nome nestas páginas. Veja também o <a href="/cofre-aberto-ms.html#aba=governo-ms">painel do Governo MS</a> e a lista de
<a href="/orgao/">salários por órgão</a>.</p></article>""" + RODAPE


def pagina_estatal(x, fonte):
    url = f"{URL}{x['slug']}/"
    cts = x.get("contratos") or []
    linhas = []
    for c in cts[:20]:
        forn = "Pessoa física" if not c.get("cnpjFornecedor") or fl.cpf_com_zeros({c["cnpjFornecedor"]}, c.get("fornecedor") or "") else fl.sem_cpf(c.get("fornecedor") or "")
        lk = f" · <a href='{e(c['link'])}' target='_blank' rel='noopener'>ver no PNCP</a>" if c.get("link") else ""
        linhas.append(f"<tr><td>{e(forn)}<small>{e((c.get('objeto') or '')[:160])}</small><small>{e(c.get('tipo') or 'Contrato')} · nº {e(str(c.get('numero') or ''))}"
                      f" · assinado em {data_br(c.get('assinatura'))}{lk}</small></td><td class='num' style='white-space:nowrap'>{brl(c.get('valor') or 0)}</td></tr>")
    total = x.get("totalContratos")
    corpo = (f"<p><strong>{milhar(total)}</strong> contratos publicados no PNCP desde {data_br(x['desde'][:4] + '-' + x['desde'][4:6] + '-' + x['desde'][6:])}. "
             "Os mais recentes:</p>" + tabela(["Fornecedor e objeto", "#Valor"], linhas)) if total else (
             f"<p>Nenhum contrato desta empresa aparece no PNCP desde {data_br(x['desde'][:4] + '-' + x['desde'][4:6] + '-' + x['desde'][6:])}"
             + (" (a empresa está cadastrada no PNCP" + (f" e publicou {milhar(x['licitacoes'])} licitações" if x.get("licitacoes") else ", sem licitações publicadas") + ")"
                if x.get("cadastradaNoPncp") else " (a empresa não aparece no cadastro de órgãos do PNCP)")
             + ". As estatais seguem a Lei 13.303/2016 e não estão entre os órgãos que a Lei 14.133/2021 obriga a publicar no PNCP; os contratos "
             "delas ficam no portal da própria empresa, que ainda não é coletado.</p>")
    if x.get("erro"):
        corpo += f"<p class='aviso'>A última leitura do PNCP ficou incompleta ({e(x['erro'])}); a lista pode estar parcial.</p>"
    jsonld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "name": x["nome"], "alternateName": x["sigla"], "url": SITE + url},
        breadcrumb((TITULO, URL), (x["sigla"], url))]}
    return url, cabecalho(f"{x['sigla']}: contratos no PNCP | Cofre Aberto MS",
                          f"{x['sigla']} ({x['nome']}): contratos publicados no Portal Nacional de Contratações Públicas, com fornecedor, objeto e valor.",
                          url, None, jsonld, tipo="website").replace("</style>", CSS_EXTRA + CSS + "</style>", 1) + f"""
<p class="breadcrumb"><a href="/">Início</a> / <a href="{URL}">{TITULO}</a> / {e(x['sigla'])}</p>
<article><h1>{e(x['sigla'])} <span class='ag-tipo'>Estatal não dependente</span></h1>
<p class="cargo" style="margin-bottom:6px">{e(x['nome'])} — empresa do Estado que se sustenta com a própria receita: não aparece nas despesas do
Portal da Transparência de MS. Gastos, pessoal e diárias ficam no portal da própria empresa e ainda não foram coletados.</p>
<h2>Contratos</h2>{corpo}
<p class="aviso">Fonte: <a href="https://pncp.gov.br" target="_blank" rel="noopener">PNCP — Portal Nacional de Contratações Públicas</a>,
consultado em {data_br((x.get('consultadoEm') or '')[:10])}. Fornecedor pessoa física aparece só como "pessoa física". Este tema ainda não entra
no índice de confiabilidade (ICP). Veja as <a href="{URL}">outras agências e estatais</a>.</p></article>""" + RODAPE


def urls():
    ag = J("agencias_estatais.json")
    est = [f"{URL}{x['slug']}/" for x in (J("pncp_estatais.json").get("estatais") or {}).values() if x.get("totalContratos") is not None]
    return [URL] + [f"{URL}{sl(UNIDADES[u['codigo']][0])}/" for u in ag.get("unidades", []) if u["codigo"] in UNIDADES] + est


def main():
    paginas = montar()
    if not paginas:
        return
    ag = J("agencias_estatais.json")
    PASTA.mkdir(exist_ok=True)
    mudou, validos = 0, set()
    for p in paginas:
        c = PASTA / sl(p["sigla"]) / "index.html"
        validos.add(c.parent)
        mudou += escreve_se_mudou(c, p["html"])
    est = J("pncp_estatais.json")
    for x in (est.get("estatais") or {}).values():
        if x.get("totalContratos") is None:
            continue
        url, h = pagina_estatal(x, est)
        c = PASTA / x["slug"] / "index.html"
        validos.add(c.parent)
        mudou += escreve_se_mudou(c, h)
    for d in PASTA.iterdir():
        if d.is_dir() and d not in validos:
            for f in d.iterdir():
                f.unlink()
            d.rmdir()
    mudou += escreve_se_mudou(PASTA / "index.html", indice(paginas, ag))
    print(f"✅ {len(paginas)} páginas de agências e estatais ({mudou} alteradas) + índice {URL}")


if __name__ == "__main__":
    main()
