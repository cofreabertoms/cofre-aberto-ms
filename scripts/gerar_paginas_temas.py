#!/usr/bin/env python3
"""
Cofre Aberto MS — páginas estáticas por tema e de perguntas frequentes (para o Google)

O painel (cofre-aberto-ms.html) é uma página só, com abas; o que fica dentro das
abas quase não aparece nas buscas. Este script gera páginas próprias, com título
no formato em que as pessoas pesquisam e números atualizados a cada coleta:

  temas      /governo-ms/, /prefeitura-campo-grande/, /supersalarios-ms/, /shows-pagos-com-dinheiro-publico-ms/,
             /obras-atrasadas-ms/, /publicidade-governo-ms-prefeitura-campo-grande/, /ongs-entidades-dinheiro-publico-ms/, /contador-da-arrecadacao-ms/,
             /auditoria/, /emendas-parlamentares-ms/, /cartao-corporativo-presidente/, /salario-ministros-stf/
  perguntas  /perguntas/<pergunta>/ (quanto ganha o governador, um vereador de CG,
             um deputado..., o que é a cota parlamentar, Emendas Pix, teto) com
             marcação FAQPage, e o índice /perguntas/

Tudo vem dos arquivos de dados/ já coletados. O sitemap é montado por gerar_sitemap.py.
"""

import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora as _agora_cg, agora_local as _agora_local_cg  # noqa: E402,F401 — datas em Campo Grande
import json, re, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gerar_paginas_parlamentares import (ANO, DADOS, HOJE, ROOT, RODAPE, SITE, brl, cabecalho, compacto, data_br, e,  # noqa: E402
                                         escreve_se_mudou, milhar)
from gerar_paginas_municipios import CSS_EXTRA, barras, tabela  # noqa: E402
from cartoes import cartao  # noqa: E402
import bloco_doacao  # noqa: E402

CSS_TEMA = CSS_EXTRA + """
.dest{border:1px solid var(--border);border-radius:12px;padding:14px 16px;background:var(--surface);margin:10px 0}
.dest b{display:block;color:var(--ink);font-size:1rem;line-height:1.4}.dest small{display:block;color:var(--ink-soft);font-size:.86rem;line-height:1.55;margin-top:6px}
.dest .mais{display:inline-block;margin-top:6px;font-size:.8rem}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:14px 0 18px}
.kpi{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:12px 14px}
.kpi b{display:block;font-family:"Sora",sans-serif;font-size:1.25rem;color:var(--ink)}.kpi span{font-size:.76rem;color:var(--ink-soft)}
.resposta{font-size:1.02rem;line-height:1.7;background:var(--surface);border:1px solid var(--border);border-left:3px solid #f5c842;border-radius:10px;padding:14px 16px;margin:12px 0 18px}
.relacionadas{columns:2 260px;font-size:.9rem;line-height:2}.relacionadas a{color:var(--ink)}
.btn-painel{display:inline-block;margin:6px 0 4px;padding:9px 16px;border-radius:999px;background:#f5c842;color:#14120a;font-weight:600;text-decoration:none;font-size:.86rem}
"""
TEMAS, PERGUNTAS = [], []  # (url, título curto) para o sitemap e os links entre as páginas
VEREADOR_CG = []  # (pergunta, resposta) do vereador de CG: a página é o hub /camara-municipal/campo-grande/ (26/12/2026; antes /vereadores-campo-grande.html)
TETO_FAQ = []  # (pergunta, resposta) da página do teto (/salario-ministros-stf/): FAQPage
FAQ_TEMAS = {}  # 26/12/2026: {url: [(pergunta, resposta)]} — FAQPage de outras páginas de tema (shows)


def titulo_artista(nome):
    """'CHITÃOZINHO E XORORÓ' → 'Chitãozinho e Xororó' (o PNCP grava em maiúsculas; a página de cachê usa o nome normal)."""
    if not nome or not nome.isupper():
        return nome
    minus = {"e", "de", "da", "do", "das", "dos", "&"}
    return " ".join(w.lower() if i and w.lower() in minus else w.capitalize() for i, w in enumerate(nome.split()))


def carregar(nome):
    try:
        return json.load(open(DADOS / nome, encoding="utf-8"))
    except Exception:
        return {}


def barras_n(itens):
    """barras com contagem (não valor em reais)"""
    mx = max((v for _, v in itens), default=0) or 1
    return "<div class='barras'>" + "".join(
        f"<div class='barra'><span>{e(n)}</span><div class='t'><div class='f' style='width:{v / mx * 100:.1f}%'></div></div>"
        f"<span class='v'>{milhar(v)}</span></div>" for n, v in itens) + "</div>"


def url_parl(grupo, nome):
    return (carregar("paginas_index.json") or {}).get(f"{grupo}|{nome}")


def lista_parl(grupo, lst):
    """Tabela com nome (link para a página de cada um) e a cota usada no ano."""
    return tabela(["Nome", "#Cota usada no ano"], [
        f"<tr><td>{link_empresa(p['nome'], url_parl(grupo, p['nome']))} <small>{e(p.get('partido') or '')}</small></td>"
        f"<td class='num'>{brl(float(p.get('cotaGastaAno') or 0))}</td></tr>"
        for p in sorted(lst, key=lambda p: -float(p.get("cotaGastaAno") or 0))])


def kpis(itens):
    return "<div class='kpis'>" + "".join(f"<div class='kpi'><b>{v}</b><span>{e(r)}</span></div>" for v, r in itens) + "</div>"


def painel(aba, texto="Ver tudo no painel"):
    return f"<a class='btn-painel' href='/cofre-aberto-ms.html#aba={aba}'>{e(texto)} →</a>"


def links_relacionados(atual):
    if atual == "/apoie/":  # 03/12/2026: a /apoie/ fica sem o "Veja também" (as outras páginas continuam com ele, pelo SEO).
        return ""           # O menu das páginas soltas não depende disto: é montado do mapa do rodapé (nav.mapa-site, embutido.js).
    itens = [(u, t) for u, t in TEMAS + PERGUNTAS if u != atual]
    return "<h2>Veja também</h2><div class='relacionadas'>" + "".join(f"<div><a href='{u}'>{e(t)}</a></div>" for u, t in itens) + "</div>"


def pagina(url, titulo, descricao, h1, corpo, jsonld=None, migalha=None, com_cartao=True, voltar_para=None):
    ld = jsonld or {"@context": "https://schema.org", "@type": "WebPage", "name": h1, "url": SITE + url,
                    "dateModified": HOJE.isoformat(), "inLanguage": "pt-BR"}
    trilha = f"<a href='/'>Início</a> / {migalha + ' / ' if migalha else ''}{e(h1)}"
    # 04/12/2026 (SEO): BreadcrumbList nos dados estruturados, igual à trilha visível
    itens = [("Início", SITE + "/")] + ([("Perguntas", SITE + "/perguntas/")] if migalha and "/perguntas/" in migalha else []) + [(h1, SITE + url)]
    bc = {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(itens)]}
    ld = {"@context": "https://schema.org", "@graph": [{k: v for k, v in ld.items() if k != "@context"}, bc]}
    k = re.search(r"<div class='kpi'><b>(.*?)</b><span>(.*?)</span>", corpo)
    limpa = lambda t: re.sub(r"<[^>]+>", "", t).replace("&amp;", "&")
    num, rot = (limpa(k.group(1)), limpa(k.group(2))) if k else (None, None)
    if not k:  # perguntas: o primeiro valor em reais da resposta e o que vem logo depois dele ("por mês", "em Emendas Pix")
        rsp = re.search(r"<div class='resposta'>(.*?)</div>", corpo, re.S)
        m = re.search(r"(R\$\s?[\d.]+(?:,\d{2})?)\s+([^,.;:]{2,40}?)(?=\s+e\s|[,.;:]|$)", limpa(rsp.group(1))) if rsp else None
        if m:
            num, rot = m.group(1), m.group(2)
    # 10/12/2026: com_cartao=False usa a imagem padrão do site (evita centenas de JPGs nas páginas de cada artista)
    img = None if not com_cartao else cartao("tema-" + (url.strip("/").replace("/", "-") or "inicio"), h1,
                 "Pergunta respondida com dados oficiais" if url.startswith("/perguntas/") and url != "/perguntas/" else "Mato Grosso do Sul",
                 num, rot)
    html = cabecalho(titulo, descricao, url, img, ld, tipo="article", voltar_para=voltar_para).replace("</style>", CSS_TEMA + "</style>", 1)
    html += f"""<p class="breadcrumb">{trilha}</p>
<article><h1>{e(h1)}</h1>
<p class="cargo" style="margin-bottom:6px">Atualizado em {data_br(HOJE.isoformat())} com dados de fontes oficiais.</p>
{corpo}
{{RELACIONADAS}}
</article>""" + RODAPE
    return html


def resumo(t, n=200):
    """Corta no fim de uma palavra, com "…" (antes cortava no meio: "e um gabinete que cu")."""
    t = " ".join(str(t or "").split())
    if len(t) <= n:
        return t
    corte = t[:n].rsplit(" ", 1)[0].rstrip(",;:—- ")
    return corte + "…"


def faq_ld(url, perguntas):
    return {"@context": "https://schema.org", "@type": "FAQPage", "url": SITE + url, "dateModified": HOJE.isoformat(),
            "mainEntity": [{"@type": "Question", "name": p, "acceptedAnswer": {"@type": "Answer", "text": r}} for p, r in perguntas]}


def link_empresa(nome, url):
    return f"<a href='{url}'>{e(nome)}</a>" if url else e(nome)


# ---------------------------------------------------------------- temas
def tema_governo():
    """15/12/2026 (pedido do dono): Governo de MS completo numa página — órgãos,
    mês a mês, busca na lista completa de credores, função e natureza do SICONFI,
    diárias e licitações com busca. Texto e visual nossos."""
    g, gc = carregar("governo_ms.json"), carregar("governo_ms_contratos.json")
    if not g.get("totais"):
        return None
    t, ano = g["totais"], g.get("ano", ANO)
    pe = (g.get("primeiroEscalao") or {}).get("pessoas") or []
    gov = next((p for p in pe if p["cargo"] == "GOVERNADOR"), None)
    forn = sorted((c for c in g.get("credores", []) if c.get("tipo") == "fornecedor"), key=lambda c: -(c.get("pago") or 0))[:15]
    cred = carregar("governo_ms_credores.json")
    from anonimizar_servidores import n_credores_governo
    n_cred_lista = n_credores_governo(cred)  # pessoas físicas agregadas numa linha contam uma a uma (16/12/2026)
    pf_cred = cred.get("pessoasFisicas") or {}
    n_cred_total = g.get("totalCredores") or n_cred_lista
    lic = carregar("governo_ms_licitacoes.json")
    di = g.get("diarias") or {}
    sic = carregar("siconfi_estado.json")
    meses = (g.get("meses") or {}).get(str(ano)) or []
    nomes_mes = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
    corpo = [kpis([(compacto(t["pago"]), f"pagos pelo Governo de MS em {ano}"),
                   (compacto(t["empenhado"]), "empenhados (comprometidos)"),
                   (compacto(t["liquidado"]), "liquidados (entregues/conferidos)"),
                   (str(len(g.get("orgaos") or [])), "órgãos e fundos na tabela completa")]),
             f"<p>Em {ano}, o Governo do Estado de Mato Grosso do Sul pagou <strong>{brl(t['pago'])}</strong>, "
             f"empenhou <strong>{brl(t['empenhado'])}</strong> e liquidou <strong>{brl(t['liquidado'])}</strong>, "
             f"segundo o Portal da Transparência do Estado (coleta de {data_br((g.get('ultimaAtualizacao') or '')[:10])}). "
             f"Abaixo: todos os órgãos, o pago mês a mês, busca na lista completa de quem recebeu, a despesa por "
             f"área e por natureza declarada ao Tesouro, diárias e licitações. Sinal de atenção não indica irregularidade.</p>",
             f"<h2>Todos os órgãos — empenhado, liquidado e pago</h2>"
             f"<p>Os {len(g.get('orgaos') or [])} órgãos e fundos do Estado na consulta do portal, do maior pago para o menor. "
             f"A soma da coluna Pago fecha o total acima.</p>" + tabela(
                 ["Órgão", "#Empenhado", "#Liquidado", "#Pago"],
                 [f"<tr><td>{e(o['orgao'].title())}<br><small>código {e(o.get('codigo'))}</small></td>"
                  f"<td class='num'>{brl(o.get('empenhado'))}</td><td class='num'>{brl(o.get('liquidado'))}</td>"
                  f"<td class='num'>{brl(o.get('pago'))}</td></tr>" for o in g.get("orgaos", [])]),
             "<h2>Pago mês a mês</h2>" + barras(
                 [(f"{nomes_mes[i]}/{str(ano)[2:]}", v or 0) for i, v in enumerate(meses)]) +
             tabela(["Mês", "#Pago"], [f"<tr><td>{nomes_mes[i]}/{ano}</td><td class='num'>{brl(v)}</td></tr>"
                                       for i, v in enumerate(meses)]),
             "<h2>Quem recebeu — busca na lista completa de credores</h2>"
             f"<p>A busca cobre os <strong>{milhar(n_cred_lista)} credores</strong> com pago ou empenhado maior que zero "
             f"em {ano} (fornecedores, folha, repasses a órgãos públicos e bancos, separados pelo tipo). "
             + (f"Os <strong>{milhar(pf_cred.get('credores') or 0)} credores pessoa física</strong> aparecem numa linha só, "
                f"\"Pessoas físicas\", com a soma ({brl(pf_cred.get('pago'))} pagos e {brl(pf_cred.get('empenhado'))} empenhados); "
                f"o nome deles não é publicado. Empresas continuam com nome e CNPJ.</p>" if pf_cred else
                "Documento de pessoa física só aparece mascarado.</p>")
             + (f"<p class='aviso'><small><b>Correção em 16/12/2026:</b> até esta data a lista de credores mostrava o nome "
                f"de cada pessoa física que recebeu do Estado, com o CPF mascarado. Agora as pessoas físicas aparecem só "
                f"agregadas, numa linha com a quantidade e o total. Nenhum valor nem contagem mudou.</small></p>"
                if pf_cred and _hoje_cg().isoformat() <= "2027-03-16" else "") +
             f"<p class='aviso'><strong>Nota de correção e divergência explicada (15/12/2026):</strong> a página dizia "
             f"<strong>{milhar(n_cred_total)} credores</strong> e a lista para baixar tinha <strong>{milhar(n_cred_lista)}</strong>. "
             f"A diferença de <strong>{milhar(n_cred_total - n_cred_lista)}</strong> são credores que o portal devolve com "
             f"<strong>pago e empenhado zerados</strong> no ano: eles entram na contagem bruta da consulta, mas fora da lista "
             f"publicada, que só guarda quem tem valor. Nenhum valor mudou; a contagem da lista é {milhar(n_cred_lista)} e a "
             f"bruta do portal é {milhar(n_cred_total)} — as duas ficam escritas aqui.</p>"
             "<div class='busca-notas'><input id='gv-cred-q' type='search' placeholder='Nome ou CNPJ do credor' "
             "aria-label='Buscar credor'><select id='gv-cred-tipo' aria-label='Tipo de credor'>"
             "<option value=''>Todos os tipos</option><option value='fornecedor'>Fornecedor</option>"
             "<option value='folha'>Folha e previdência</option><option value='publico'>Órgão público</option>"
             "<option value='financeiro'>Banco e dívida</option><option value='pessoas_fisicas'>Pessoas físicas (agregado)</option></select></div>"
             "<p id='gv-cred-resumo'>Toque na busca para carregar a lista completa.</p>"
             "<div class='tabela-wrap'><table><thead><tr><th>Credor</th><th>Documento</th><th>Tipo</th>"
             "<th class='num'>Pago</th><th class='num'>Empenhado</th></tr></thead>"
             "<tbody id='gv-cred-corpo'></tbody></table></div>",
             "<h2>Empresas e fornecedores que mais receberam</h2>" + tabela(["Fornecedor", "CNPJ", "#Pago no ano"], [
                 f"<tr><td>{e(c['credor'])}</td><td>{e(c.get('cnpj') or 'não verificado')}</td>"
                 f"<td class='num'>{brl(c.get('pago'))}</td></tr>" for c in forn])]
    # ---- SICONFI: função/área e natureza/elemento declarados ao Tesouro
    if sic.get("funcoes"):
        st = sic.get("totais") or {}
        corpo.append(
            f"<h2>Despesa por área e por natureza — declaração ao Tesouro (SICONFI)</h2>"
            f"<p>O Estado declara a despesa ao Tesouro Nacional a cada bimestre. A última declaração guardada é a do "
            f"<strong>{sic.get('periodo')}º bimestre de {ano} (até {e(sic.get('mesReferencia'))})</strong>: empenhado "
            f"<strong>{brl(st.get('empenhado'))}</strong>, liquidado <strong>{brl(st.get('liquidado'))}</strong> e pago "
            f"<strong>{brl(st.get('pago'))}</strong> (RREO Anexos 01 e 02, somando despesas intra-orçamentárias).</p>"
            f"<p class='aviso'><strong>Divergência visível, sem reconciliação silenciosa:</strong> o Portal da Transparência "
            f"acima é diário e já inclui os meses seguintes a {e(sic.get('mesReferencia'))}; o SICONFI fecha no bimestre. "
            f"Os dois números medem períodos diferentes e ficam lado a lado — nenhum foi ajustado para fechar com o outro.</p>"
            "<h3>Por função (área do governo)</h3>" + tabela(
                ["Função", "Maiores subfunções", "#Empenhado", "#Liquidado", "#% do empenhado"],
                [f"<tr><td>{e(f['funcao'])}</td><td><small>"
                 + " · ".join(f"{e(s['subfuncao'])} ({compacto(s['empenhado'])})" for s in (f.get("subfuncoes") or [])[:3])
                 + f"</small></td><td class='num'>{brl(f['empenhado'])}</td><td class='num'>{brl(f['liquidado'])}</td>"
                 f"<td class='num'>{str(round(f['empenhado'] / st['empenhado'] * 100, 1) if st.get('empenhado') else 0).replace('.', ',')}%</td></tr>"
                 for f in sic["funcoes"]]) +
            "<h3>Por grupo de natureza</h3>"
            f"<p><small>Escopo: {e(sic.get('gruposEscopo') or '')}.</small></p>" + tabela(
                ["Grupo de natureza", "#Empenhado", "#Liquidado", "#Pago"],
                [f"<tr><td>{e(x['grupo'])}</td><td class='num'>{brl(x.get('empenhado'))}</td>"
                 f"<td class='num'>{brl(x.get('liquidado'))}</td><td class='num'>{brl(x.get('pago'))}</td></tr>"
                 for x in sic.get("gruposNatureza") or []]) +
            f"<h3>Por natureza e elemento (os 20 maiores de {len(sic.get('naturezas') or [])})</h3>"
            f"<p>Empenhado até {e(sic.get('mesReferencia'))} por natureza de despesa completa (MSC orçamentária). "
            f"Lista inteira em <a href='/dados/siconfi_estado.json'>siconfi_estado.json</a>.</p>" + tabela(
                ["Natureza", "Elemento", "#Empenhado"],
                [f"<tr><td>{e(n['natureza'])}</td><td>{e(n['elemento'])}</td>"
                 f"<td class='num'>{brl(n['empenhado'])}</td></tr>" for n in (sic.get("naturezas") or [])[:20]]))
    else:
        corpo.append("<h2>Despesa por área e por natureza — declaração ao Tesouro (SICONFI)</h2>"
                     f"<p><strong>Não verificado:</strong> {e(sic.get('naoVerificado') or 'a declaração do Estado ao Tesouro ainda não foi coletada')}. "
                     "O restante desta página vem do Portal da Transparência do Estado.</p>")
    # ---- diárias
    if di.get("total"):
        corpo.append(
            f"<h2>Diárias e viagens</h2><p>Em {ano}, o Estado pagou <strong>{brl(di['total'])}</strong> em diárias: "
            f"<strong>{milhar(di.get('trechos'))} trechos</strong> de <strong>{milhar(di.get('beneficiarios'))} beneficiários</strong>, "
            f"segundo o Portal da Transparência. Abaixo, por órgão, mês a mês e os maiores beneficiários já publicados "
            f"(lista dos 200 maiores em <a href='/dados/csv/governo_ms_diarias.csv'>CSV</a>; nenhum nome novo além do já publicado).</p>"
            "<h3>Diárias por órgão</h3>" + tabela(
                ["Órgão", "#Trechos", "#Valor"],
                [f"<tr><td>{e(o['orgao'])}</td><td class='num'>{milhar(o.get('trechos'))}</td>"
                 f"<td class='num'>{brl(o.get('valor'))}</td></tr>" for o in di.get("porOrgao") or []]) +
            "<h3>Diárias mês a mês</h3>" + barras(
                [(f"{nomes_mes[i]}/{str(ano)[2:]}", (m or {}).get("valor") or 0)
                 for i, m in enumerate(di.get("meses") or [])]) +
            "<h3>Maiores beneficiários de diárias</h3>" + ("<p><small><b>Correção em 16/12/2026:</b> a lista mostrava o nome e o CPF "
            "mascarado de quem recebeu; agora ficam o cargo, o órgão, os destinos e o valor.</small></p>" if _hoje_cg().isoformat() <= "2027-03-16" else "") + tabela(
                ["Cargo de quem recebeu (sem nome)", "Órgão", "#Trechos", "#Valor", "Destinos mais frequentes"],
                [f"<tr><td>{e(p.get('cargo') or '—')}<br><small>{e(p.get('tipo') or '')}</small></td>"
                 f"<td>{e(p.get('orgao'))}</td><td class='num'>{milhar(p.get('trechos'))}</td>"
                 f"<td class='num'>{brl(p.get('valor'))}</td>"
                 f"<td><small>{e(' · '.join(p.get('destinos') or []))}</small></td></tr>"
                 for p in (di.get("maiores") or [])[:20]]))
    # ---- licitações PNCP com busca e cobertura declarada
    if lic.get("compras"):
        mods = lic.get("modalidades") or []
        orgaos_lic = len({c.get("orgao") for c in lic["compras"]})
        corpo.append(
            f"<h2>Licitações e compras no PNCP — busca</h2>"
            f"<p>Coletamos <strong>{milhar(lic.get('total'))} compras</strong> de <strong>{orgaos_lic} órgãos</strong> da esfera "
            f"estadual de MS publicadas no Portal Nacional de Contratações Públicas em {ano}, nas modalidades abaixo. "
            f"<strong>Cobertura declarada:</strong> só essas modalidades e só órgãos estaduais de MS; compra de outra "
            f"modalidade, de prefeitura/câmara ou ainda não publicada no PNCP fica fora — <strong>não verificado</strong> "
            f"nesta busca, não é zero. Valor homologado só aparece onde o PNCP já publicou o resultado.</p>"
            + tabela(["Modalidade", "#Compras", "#Valor estimado", "#Valor homologado"],
                     [f"<tr><td>{e(m['modalidade'])}</td><td class='num'>{milhar(m.get('compras'))}</td>"
                      f"<td class='num'>{brl(m.get('estimado'))}</td><td class='num'>{brl(m.get('homologado'))}</td></tr>"
                      for m in mods]) +
            "<div class='busca-notas'><input id='gv-lic-q' type='search' placeholder='Objeto, órgão ou número da compra' "
            "aria-label='Buscar licitação'><select id='gv-lic-mod' aria-label='Modalidade'>"
            "<option value=''>Todas as modalidades</option></select>"
            "<select id='gv-lic-sit' aria-label='Situação'><option value=''>Todas as situações</option></select></div>"
            "<p id='gv-lic-resumo'>Toque na busca para carregar as compras coletadas.</p>"
            "<div class='tabela-wrap'><table><thead><tr><th>Data</th><th>Compra</th><th>Objeto</th>"
            "<th class='num'>Estimado</th><th class='num'>Homologado</th><th>Situação</th></tr></thead>"
            "<tbody id='gv-lic-corpo'></tbody></table></div>"
            "<style>.busca-notas{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}"
            ".busca-notas input,.busca-notas select{flex:1 1 160px;padding:9px 11px;border:1px solid var(--border);"
            "border-radius:9px;background:var(--surface);color:var(--ink);font:inherit;font-size:.9rem}</style>"
            + _JS_GOVERNO)
    if gc.get("contratos"):
        corpo.append(f"<h2>Maiores contratos celebrados em {gc.get('ano', ANO)}</h2>" + tabela(["Contrato", "Órgão", "#Valor"], [
            f"<tr><td>{e(c['fornecedor'])}<br><small>nº {e(c.get('numero') or '')} · {e(c.get('modalidade') or '')}</small></td><td>{e(c.get('orgao') or '')}</td>"
            f"<td class='num'>{brl(c['valor'])}</td></tr>" for c in gc["contratos"][:12]]))
    if gov:
        corpo.append(f"<h2>Salário do governador e do secretariado</h2><p>O governador {e(gov['nome'].title())} recebeu <strong>{brl(gov['bruto'])}</strong> brutos "
                     f"({brl(gov['liquido'])} líquidos) em {e(g['primeiroEscalao'].get('competencia', ''))}. "
                     f"<a href='/perguntas/quanto-ganha-o-governador-de-ms/'>Veja quanto ganham o governador, o vice e os secretários →</a></p>")
    corpo.append(bloco_doacao.bloco(bloco_doacao.do_executivo("Governo de MS"), "politico"))
    corpo.append("<p>" + painel("governo-ms", "Despesas, contratos, obras e licitações do Governo no painel") + "</p>")
    corpo.append(f"<p class='aviso'>Fontes: Portal da Transparência do Estado de MS ({e(g.get('fonte') or 'transparencia.ms.gov.br')}), "
                 f"SICONFI/Tesouro Nacional (declaração do Estado, até {e(sic.get('mesReferencia') or 'não verificado')}) e "
                 f"PNCP (licitações). Só Mato Grosso do Sul.</p>")
    return ("/governo-ms/", f"Gastos do Governo de MS em {ano}: órgãos, credores, diárias e licitações | Cofre Aberto MS",
            f"Quanto o Governo de Mato Grosso do Sul pagou em {ano} ({compacto(t['pago'])}): todos os órgãos, busca em "
            f"{milhar(n_cred_lista)} credores, despesa por área e natureza no SICONFI, diárias e licitações do PNCP.",
            f"Gastos do Governo de MS em {ano}", "".join(corpo))


_JS_GOVERNO = r"""<script>
(function(){
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function brl(v){return (v||0).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});}
function norm(s){return String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();}
var ROT={fornecedor:'Fornecedor',folha:'Folha e previdência',publico:'Órgão público',financeiro:'Banco e dívida',pessoas_fisicas:'Pessoas físicas (agregado)'};
var credores=null,compras=null;
function buscarCredores(){
 if(!credores)return;
 var q=norm(document.getElementById('gv-cred-q').value),qd=q.replace(/\D/g,''),
     tipo=document.getElementById('gv-cred-tipo').value;
 var achados=credores.filter(function(c){
  if(tipo&&c[4]!==tipo&&!(tipo==='fornecedor'&&c[4]==='pessoas_fisicas'))return false;
  if(!q)return true;
  return norm(c[1]).indexOf(q)>=0||(qd.length>=3&&String(c[0]).replace(/\D/g,'').indexOf(qd)>=0);
 });
 var pago=achados.reduce(function(s,c){return s+(c[2]||0);},0);
 document.getElementById('gv-cred-resumo').textContent=achados.length.toLocaleString('pt-BR')+
  ' credor(es) · '+brl(pago)+' pagos no filtro (mostrando até 100, do maior pago para o menor).';
 document.getElementById('gv-cred-corpo').innerHTML=achados.slice(0,100).map(function(c){
  return '<tr><td>'+esc(c[1])+'</td><td>'+esc(c[0]||'—')+'</td><td>'+esc(ROT[c[4]]||c[4])+'</td>'+
   '<td class="num">'+brl(c[2])+'</td><td class="num">'+brl(c[3])+'</td></tr>';
 }).join('')||'<tr><td colspan="5">Nenhum credor neste filtro.</td></tr>';
}
function carregarCredores(){
 if(credores!==null)return;credores=[];
 document.getElementById('gv-cred-resumo').textContent='Carregando a lista completa de credores…';
 fetch('/dados/governo_ms_credores.json').then(function(r){return r.json();}).then(function(d){
  credores=(d.credores||[]).slice().sort(function(a,b){return (b[2]||0)-(a[2]||0);});buscarCredores();
 }).catch(function(){document.getElementById('gv-cred-resumo').textContent='Não foi possível carregar os credores agora — não verificado neste momento.';});
}
function buscarLic(){
 if(!compras)return;
 var q=norm(document.getElementById('gv-lic-q').value),
     mod=document.getElementById('gv-lic-mod').value,sit=document.getElementById('gv-lic-sit').value;
 var achadas=compras.filter(function(c){
  if(mod&&c.modalidade!==mod)return false;
  if(sit&&c.situacao!==sit)return false;
  if(!q)return true;
  return norm(c.objeto+' '+c.orgao+' '+c.numero+' '+c.processo).indexOf(q)>=0;
 });
 document.getElementById('gv-lic-resumo').textContent=achadas.length.toLocaleString('pt-BR')+
  ' compra(s) coletada(s) neste filtro (mostrando até 50, das mais recentes).';
 document.getElementById('gv-lic-corpo').innerHTML=achadas.slice(0,50).map(function(c){
  var obj=String(c.objeto||'');if(obj.length>220)obj=obj.slice(0,220)+'…';
  return '<tr><td>'+(c.data?c.data.slice(8)+'/'+c.data.slice(5,7)+'/'+c.data.slice(0,4):'não verificado')+'</td>'+
   '<td>'+esc(c.orgao)+'<br><small>'+esc(c.modalidade)+' · '+esc(c.numero||'')+'</small></td>'+
   '<td><small>'+esc(obj)+'</small>'+(c.link?' <a href="'+esc(c.link)+'" target="_blank" rel="noopener">ver no PNCP</a>':'')+'</td>'+
   '<td class="num">'+(c.estimado!=null?brl(c.estimado):'não verificado')+'</td>'+
   '<td class="num">'+(c.homologado!=null?brl(c.homologado):'não verificado')+'</td>'+
   '<td>'+esc(c.situacao||'não verificado')+'</td></tr>';
 }).join('')||'<tr><td colspan="6">Nenhuma compra coletada neste filtro.</td></tr>';
}
function opcoes(id,valores){var sel=document.getElementById(id);
 valores.forEach(function(v){var o=document.createElement('option');o.value=v;o.textContent=v;sel.appendChild(o);});}
function carregarLic(){
 if(compras!==null)return;compras=[];
 document.getElementById('gv-lic-resumo').textContent='Carregando as compras coletadas…';
 fetch('/dados/governo_ms_licitacoes.json').then(function(r){return r.json();}).then(function(d){
  compras=(d.compras||[]).slice().sort(function(a,b){return String(b.data||'').localeCompare(String(a.data||''));});
  opcoes('gv-lic-mod',Array.from(new Set(compras.map(function(c){return c.modalidade;}))).sort());
  opcoes('gv-lic-sit',Array.from(new Set(compras.map(function(c){return c.situacao;}))).sort());
  buscarLic();
 }).catch(function(){document.getElementById('gv-lic-resumo').textContent='Não foi possível carregar as licitações agora — não verificado neste momento.';});
}
['gv-cred-q','gv-cred-tipo'].forEach(function(id){var el=document.getElementById(id);if(!el)return;
 el.addEventListener('focus',carregarCredores);
 el.addEventListener(id==='gv-cred-q'?'input':'change',function(){carregarCredores();buscarCredores();});});
['gv-lic-q','gv-lic-mod','gv-lic-sit'].forEach(function(id){var el=document.getElementById(id);if(!el)return;
 el.addEventListener('focus',carregarLic);
 el.addEventListener(id==='gv-lic-q'?'input':'change',function(){carregarLic();buscarLic();});});
})();
</script>"""




def _composicao_ss(p):
    """Composição do contracheque na linha (pedido do dono de 16/12/2026): base + o resto, itens quando a fonte separa."""
    rot = "outras e benefícios" if p.get("poder") == "Judiciário" else "eventuais" if p.get("orgaoId") == "governo" else "outros pagamentos"
    itens = sorted(p.get("itens") or [], key=lambda i: -(i.get("valor") or 0))
    txt = f"Contracheque de {e(p.get('mes') or '')}: base {brl(p.get('base'))} + {rot} {brl(p.get('outras'))}"
    if itens:
        txt += " (" + " · ".join(f"{e(i.get('item'))} {brl(i.get('valor'))}" for i in itens[:3]) + (" …" if len(itens) > 3 else "") + ")"
    elif p.get("orgaoId") == "governo":
        txt += " — indenizações, retroativos e férias: não verificado (o portal do Estado não separa)"
    if p.get("desligamento"):
        txt += f" · desligamento em {e(p['desligamento'])} (o mês pode incluir verbas de saída)"
    return txt

def bloco_pncp_cg(pc):
    """16/12/2026 (decisão do dono de 16/12/2026, item 2): contratos do PNCP × portal da Prefeitura, indicador à parte;
    as diferenças são sinal de atenção, sem mudar a nota do ICP."""
    try:
        import conferencia_pncp_cg as pcg
        ind = pcg.conferir(contratos=pc)
    except Exception:
        return ""
    if not ind["comparados"]:
        return ""
    h = ["<h2>Contratos conferidos no PNCP</h2>",
         "<p>O Portal Nacional de Contratações Públicas (PNCP) é um sistema nacional, separado do portal da Prefeitura. "
         f"Comparamos contrato a contrato o que a Prefeitura publicou nos dois: {e(pcg.texto(ind))}. "
         "É um indicador à parte: não muda a nota de confiabilidade.</p>"]
    if ind["sinaisAtencao"]:
        h.append("<p><b>Sinal de atenção:</b> diferenças entre as duas publicações da própria Prefeitura. Não indicam irregularidade; "
                 "podem ser aditivo, item cancelado ou atraso de atualização em um dos portais.</p>")
        h.append(tabela(["Assinatura", "Fornecedor", "#No PNCP", "#No portal da Prefeitura", "Situação"], [
            f"<tr><td>{data_br(x['assinatura'])}</td><td>{e(x['fornecedor'])}</td><td class='num'>{brl(x['valorPncp'])}</td>"
            f"<td class='num'>{brl(x['valorSite']) if x['valorSite'] is not None else 'não encontrado'}</td>"
            f"<td>{e(x['rotulo'])}" + (f" · <a href='{e(x['link'])}' target='_blank' rel='noopener'>ver no PNCP ↗</a>" if x.get("link") else "") + "</td></tr>"
            for x in sorted(ind["sinaisAtencao"], key=lambda x: x["assinatura"], reverse=True)]))
    return "".join(h)


def tema_prefeitura():
    p, pc = carregar("prefeitura.json"), carregar("prefeitura_contratos.json")
    if not p.get("totalDespesas"):
        return None
    ano = p.get("ano", ANO)
    secs = sorted((p.get("porSecretaria") or {}).items(), key=lambda kv: -kv[1])[:12]
    # atalho no topo para a folha nome a nome (aprovado pelo dono em 19/12/2026)
    corpo = ("<a href='/prefeitura-campo-grande/funcionarios/' style='display:flex;justify-content:space-between;align-items:center;gap:16px;margin:0 0 18px;padding:16px 18px;border:1px solid var(--accent,#F4C841);border-radius:12px;background:rgba(245,200,66,.08);color:var(--ink);text-decoration:none'>"
             "<span><strong style='display:block;font-size:1rem'>Servidores da Prefeitura: <span style='color:#F4C841'>ver</span></strong>"
             "<span style='display:block;margin-top:4px;color:var(--ink-soft);font-size:.86rem'>nome, cargo, secretaria e salário · maiores salários primeiro</span></span>"
             "<strong aria-hidden='true' style='color:var(--accent,#F4C841);font-size:1.35rem'>→</strong></a>") + kpis([(compacto(p["totalDespesas"]), f"pagos pela Prefeitura em {ano}"), (milhar(p.get("totalNotasFiscais") or 0), "empenhos com fornecedor"),
                  (milhar(len(pc.get("contratos") or [])), "contratos no portal"), (milhar(len(pc.get("licitacoes") or [])), "licitações")])
    ult = p.get("ultimoEmpenho")
    corpo += (f"<p>A Prefeitura de Campo Grande pagou <strong>{brl(p['totalDespesas'])}</strong> em {ano}, segundo o SIG-Transparência do município."
              + (f" O empenho mais recente publicado é de <strong>{data_br(ult)}</strong> — a Prefeitura publica com atraso." if ult else "") + "</p>")
    corpo += "<h2>Secretarias que mais gastaram</h2>" + barras([(n, v) for n, v in secs])
    oc = p.get("orgaoCentral") or {}
    if oc.get("nota"):  # UGE 0505F (SEMADI): órgão pela página de cada empenho
        corpo += (f"<p><small>{e(oc['nota'][0].upper() + oc['nota'][1:])}."
                  + (f" Classificação por órgão em atualização ({str(oc.get('pctConfirmados')).replace('.', ',')}% dos empenhos da SEMADI confirmados)."
                     if oc.get("emConfirmacao") else "") + "</small></p>")
    if pc.get("fornecedores"):
        corpo += "<h2>Empresas com mais contratos</h2>" + tabela(["Empresa", "#Contratos", "#Valor dos contratos"], [
            f"<tr><td>{e(f['nome'])}</td><td class='num'>{f.get('contratos')}</td><td class='num'>{brl(f.get('valorContratos'))}</td></tr>"
            for f in sorted(pc["fornecedores"], key=lambda f: -(f.get("valorContratos") or 0))[:15]])
    ct = [c for c in pc.get("contratos", []) if str(c.get("compra")) in ("True", "true") or c.get("compra") is True]
    if ct:
        corpo += "<h2>Maiores contratos de compras e serviços</h2>" + tabela(["Contrato", "Início", "#Valor"], [
            f"<tr><td>{e(c['fornecedor'])}<br><small>{e((c.get('objeto') or '')[:140])}</small></td><td>{data_br(c.get('inicio'))}</td><td class='num'>{brl(c['valor'])}</td></tr>"
            for c in sorted(ct, key=lambda c: -float(c['valor'] or 0))[:12]])
    corpo += bloco_pncp_cg(pc)
    esc = carregar("prefeitura_primeiro_escalao.json")
    corpo += "<h2 id=\"primeiro-escalao\">Primeiro escalão — prefeita, vice e secretários</h2>"
    corpo += "<p><a href='/prefeito/campo-grande/'>Prefeita e vice de Campo Grande: salário e atos →</a></p>"
    if esc.get("itens"):
        comp = esc.get('competencia') or ''
        comp_txt = f"{comp[5:]}/{comp[:4]}" if len(comp) == 7 else comp
        corpo += (f"<p>Folha de {e(comp_txt)} da <a href='{e(esc.get('fonte') or '')}' target='_blank' rel='noopener'>"
                  "consulta oficial de remuneração dos servidores ↗</a>, a competência mais recente publicada. "
                  "Prefeita, vice e cargos AGP-1 (secretários municipais, diretores-presidentes e "
                  "procuradora-geral); sem CPF nem matrícula. Líquido é a remuneração após deduções "
                  "obrigatórias, sem descontos pessoais.</p>"
                  + tabela(["Nome", "Cargo e órgão", "#Bruto no mês", "#Deduções obrigatórias", "#Após deduções"], [
                      f"<tr><td>{e(x.get('nome'))}</td><td>{e(x.get('cargo'))}"
                      f"{('<br><small>' + e(x['orgao']) + '</small>') if x.get('orgao') else ''}</td>"
                      f"<td class='num'>{brl(x['proventos']) if x.get('proventos') is not None else 'não verificado'}</td>"
                      f"<td class='num'>{brl(x['descontos']) if x.get('descontos') is not None else 'não verificado'}</td>"
                      f"<td class='num'>{brl(x['liquido']) if x.get('liquido') is not None else 'não verificado'}</td></tr>"
                      for x in esc["itens"]])
                  + "".join(f"<p class='nota-p'><b>Não verificado:</b> {e(x)}</p>"
                            for x in esc.get("naoVerificado") or []))
    else:
        lai = esc.get("laiPronta") or {}
        corpo += (f"<p>Secretários titulares na folha: <b>não verificado</b> — {e(esc.get('motivo') or 'a folha separável por cargo não foi entregue pela fonte oficial nesta coleta')} "
                  f"(conferido em {data_br(esc.get('atualizadoEm') or HOJE.isoformat())}). "
                  f"Fonte oficial: <a href='{e(esc.get('fonte') or 'https://transparencia.campogrande.ms.gov.br/servidores/')}' target='_blank' rel='noopener'>consulta de remuneração dos servidores ↗</a>.</p>")
        if lai.get("texto"):
            corpo += (f"<details><summary><b>LAI pronta</b> para pedir a folha do primeiro escalão</summary>"
                      f"<p>{e(lai['texto'])}</p><p><a href='{e(lai.get('canal') or 'https://sic.campogrande.ms.gov.br/')}' "
                      "target='_blank' rel='noopener'>Protocolar no e-SIC de Campo Grande ↗</a></p></details>")
    corpo += "<p>" + painel("prefeitura", "Empenhos, fornecedores e secretarias no painel") + " " + painel("contratos-cg", "Contratos, licitações e aditivos") + "</p>"
    return ("/prefeitura-campo-grande/", f"Gastos e contratos da Prefeitura de Campo Grande {ano} | Cofre Aberto MS",
            f"Quanto a Prefeitura de Campo Grande gastou em {ano} ({compacto(p['totalDespesas'])}), por secretaria, as empresas com mais contratos e os maiores contratos.",
            f"Gastos e contratos da Prefeitura de Campo Grande em {ano}", corpo)


def tema_presidencia():
    pr = carregar("presidencia.json")
    pp = (pr.get("cartao") or {}).get("porPresidente") or []
    if not pp:
        return None
    at = pp[-1]
    corpo = kpis([(compacto(at["total"]), f"no cartão corporativo de {at['presidente'].split()[0]} ({at['meses']} meses)"),
                  (compacto(at["mediaMensal"]), "média por mês"), (f"{at['sigiloso'] / at['total'] * 100:.0f}%".replace(".", ","), "dos gastos são sigilosos")])
    corpo += "<h2>Cartão corporativo da Presidência por presidente</h2>" + tabela(["Presidente", "Período", "#Total", "#Média mensal", "#Sigiloso"], [
        f"<tr><td>{e(p['presidente'])}</td><td>{p['de'][5:]}/{p['de'][:4]} a {p['ate'][5:]}/{p['ate'][:4]}</td><td class='num'>{brl(p['total'])}</td>"
        f"<td class='num'>{brl(p['mediaMensal'])}</td><td class='num'>{brl(p['sigiloso'])}</td></tr>" for p in pp])
    corpo += "<p>Os valores incluem as despesas da Secretaria de Administração (residências e viagens do presidente), da ABIN e do GSI pagas com o cartão de pagamento do governo federal.</p>"
    corpo += "<p>" + painel("presidencia", "Cartão, viagens, ministros e orçamento no painel") + "</p>"
    return ("/cartao-corporativo-presidente/", "Cartão corporativo do presidente: quanto cada um gastou desde 2013 | Cofre Aberto MS",
            f"Quanto a Presidência gastou no cartão corporativo com cada presidente desde 2013. {at['presidente']}: {compacto(at['total'])} em {at['meses']} meses.",
            "Cartão corporativo do presidente: quanto cada um gastou", corpo)


def tema_teto_stf():
    """28/11/2026 (SEO): /salario-ministros-stf/ voltou como a página do TETO constitucional (36% das impressões no
    Search Console): o subsídio fixado em lei, que é o teto do funcionalismo, e quem em MS recebe acima dele.
    02/12/2026: com a volta do STF (aba Brasil), o contracheque de cada ministro entra nesta mesma página — não há
    outra página do STF, para não duplicar."""
    ss = carregar("supersalarios.json")
    if not ss.get("teto"):
        return None
    teto, ano = ss["teto"], ss.get("ano", ANO)
    r = (f"Em {ano}, o salário (subsídio) de ministro do STF é de {brl(teto)} brutos por mês (fonte: Lei nº 14.520/2023, em vigor desde "
         f"fevereiro de 2025; dados de {quando()}). Esse é também o teto constitucional: nenhum servidor público deveria ganhar mais que isso.")
    corpo = f"<div class='resposta'>{e(r)}</div>" + nota_ss_393()
    corpo += kpis([(brl(teto), f"subsídio de ministro do STF em {ano}"), (brl(teto * 13), "por ano, com o 13º"),
                   (milhar(ss.get("liquidoAcimaTeto") or 0), "pessoas em MS com líquido acima do teto")])
    corpo += (f"<p>O valor vale para os 11 ministros do Supremo Tribunal Federal e é a referência do teto previsto no art. 37, XI, da "
              f"Constituição. Fonte: {e(ss.get('tetoFonte') or 'Lei nº 14.520/2023')}.</p>")
    corpo += (f"<h2>Esse é o teto do funcionalismo — veja quem em MS ganha acima dele</h2>"
              f"<p>Mesmo com o teto, verbas indenizatórias e outros \"penduricalhos\" não entram no limite. No último mês publicado, "
              f"<strong>{milhar(ss.get('liquidoAcimaTeto') or 0)} pessoas</strong> receberam em MS um valor líquido acima de {brl(teto)}, "
              f"e {milhar(ss.get('acimaTeto') or 0)} tiveram o bruto acima do teto, entre {milhar(ss.get('totalPessoas') or 0)} contracheques analisados.</p>"
              f"<p><a class='btn-painel' href='/supersalarios-ms/'>Veja quem recebe acima do teto em MS →</a></p>")
    st = carregar("stf.json")  # 02/12/2026: o STF voltou ao site; o contracheque de cada ministro fica nesta mesma página
    u = ((st.get("remuneracao") or {}).get("ultimoMes")) or {}
    if u.get("ministros"):
        mes = f"{u['mes'][5:]}/{u['mes'][:4]}"
        corpo += (f"<h2>Contracheque de cada ministro do STF em {mes}</h2>"
                  f"<p>O subsídio é o teto, mas o contracheque bruto pode passar dele com outras verbas (férias, 13º, auxílios, indenizações, "
                  f"exercícios anteriores). Valores publicados pelo próprio STF e reunidos pelo DadosJusBr; último mês disponível: {mes}.</p>")
        corpo += tabela(["Ministro(a)", "#Subsídio e vantagens", "#Outras verbas", "#Líquido"], [
            f"<tr><td>{e(m['nome'])}</td><td class='num'>{brl(m['base'])}</td><td class='num'>{brl(m['outras'])}</td><td class='num'>{brl(m['liquido'])}</td></tr>"
            for m in u["ministros"]])
        corpo += "<p>" + painel("stf", "Série mês a mês de cada ministro e despesa com pessoal do STF no painel") + "</p>"
    corpo += ("<p><a href='/perguntas/o-que-e-supersalario-e-teto-constitucional/'>O que é supersalário e qual é o teto do funcionalismo?</a> · "
              "<a href='/perguntas/quanto-ganha-um-senador/'>Quanto ganha um senador?</a></p>")
    TETO_FAQ[:] = [(f"Quanto ganha um ministro do STF em {ano}?", r)]
    if u.get("ministros"):  # 26/12/2026: segunda pergunta do FAQ, o líquido do contracheque (aprovado pelo dono em 26/12/2026)
        liqs = [m["liquido"] for m in u["ministros"]]
        TETO_FAQ.append((f"Quanto um ministro do STF recebe líquido?",
                         f"No contracheque de {u['mes'][5:]}/{u['mes'][:4]}, o líquido dos {len(liqs)} ministros publicados pelo STF foi de "
                         f"{brl(min(liqs))} a {brl(max(liqs))}, porque outras verbas (férias, vantagens pessoais, abono) entram além do subsídio "
                         f"de {brl(teto)} (fonte: STF, reunido pelo DadosJusBr)."))
    # 04/12/2026 (SEO, dono): pergunta + número principal no título; descrição com o dado e a fonte
    lei = ((ss.get("tetoFonte") or "").split("—")[-1].split(", em vigor")[0].strip() or "Lei nº 14.520/2023")
    # 26/12/2026 (SEO, aprovado pelo dono em 26/12/2026): título até 60 e descrição até 155 caracteres, número na frente
    maior_liq = max((m["liquido"] for m in u.get("ministros") or []), default=None)
    extra = (f" Com outras verbas, o maior líquido foi {brl(maior_liq)} ({u['mes'][5:]}/{u['mes'][:4]})." if maior_liq else
             f" Veja o contracheque de cada ministro.")
    return ("/salario-ministros-stf/", f"Salário de ministro do STF em {ano}: {brl(teto)}",
            f"Ministro do STF recebe {brl(teto)} brutos por mês, o teto do funcionalismo.{extra} Fonte: STF.",
            f"Salário dos ministros do STF em {ano}: o teto do funcionalismo", corpo)


def quando():
    """Data da última coleta (dados/status.json), para a 1ª frase das respostas: número + fonte + data (04/12/2026, SEO)."""
    return data_br((carregar("status.json").get("ultimaAtualizacao") or HOJE.isoformat())[:10])


NOTA_MATRICULA_SS = 'Correção em 23/12/2026, válida até 23/03/2027: os dados públicos da aba Supersalários traziam a matrícula funcional de 440 servidores; a matrícula foi retirada (decisão do dono em 23/12/2026). O nome, o cargo, o órgão e os valores continuam, como nos portais oficiais. A conferência com a fonte segue sendo feita pela matrícula, fora do site.'
# nota de correção datada, 90 dias (26/12/2026 a 26/03/2027): erro nosso — a proteção da publicação manteve a base de
# supersalários de 25/12 (coleta de 26/12 reprovada na integridade), mas as páginas de tema já tinham sido geradas com a coleta reprovada
NOTA_SS_393 = ("Correção em 26/12/2026: por algumas horas em 26/12/2026, esta página mostrou 393 pessoas com líquido acima do teto. "
               "Esse número vinha da coleta de supersalários de 26/12/2026, que não passou no teste de integridade (trouxe 1.383 registros, "
               "contra 92.919 da coleta anterior); a base publicada continuou com os dados de 25/12/2026, com 428 pessoas. "
               "A página voltou a usar o número da base publicada.")


def nota_ss_393():
    if _hoje_cg().isoformat() > "2027-03-26":
        return ""
    return ("<p class='correcao' style='font-size:.82rem;color:var(--ink-soft,#9aa0a6);border-left:3px solid var(--border,#3a3f47);"
            f"padding:4px 10px;margin:8px 0 14px'>{e(NOTA_SS_393)}</p>")


def tema_supersalarios():
    ss = carregar("supersalarios.json")
    if not ss.get("teto"):
        return None
    rk = sorted(ss.get("ranking") or [], key=lambda p: -(p.get("liquido") or 0))[:25]
    r0 = (f"Em MS, {milhar(ss.get('liquidoAcimaTeto') or 0)} pessoas receberam salário líquido acima do teto de {brl(ss['teto'])} no último mês "
          f"publicado por cada órgão (fonte: contracheques dos órgãos, folha do próprio TJMS e DadosJusBr; dados de {quando()}).")
    corpo = f"<div class='resposta'>{e(r0)}</div>" + nota_ss_393()
    if _hoje_cg().isoformat() <= "2027-03-23":  # nota de correção datada, 90 dias (decisão do dono em 23/12/2026)
        corpo += f"<p class='aviso'><strong>{e(NOTA_MATRICULA_SS)}</strong></p>"
    corpo += kpis([(brl(ss["teto"]), "teto constitucional (subsídio do STF)"), (milhar(ss.get("liquidoAcimaTeto") or 0), "pessoas com líquido acima do teto"),
                  (milhar(ss.get("acimaTeto") or 0), "com bruto acima do teto"), (milhar(ss.get("totalPessoas") or 0), "contracheques analisados")])
    corpo += ("<p>O teto do funcionalismo é o subsídio de ministro do STF. Mesmo assim, verbas indenizatórias e outros "
              "\"penduricalhos\" fazem muita gente receber mais. Abaixo, os maiores contracheques líquidos do último mês publicado em MS. "
              "Como nos portais oficiais de transparência, a lista traz o nome de cada servidor, com cargo e órgão; CPF não é publicado, nem mascarado.</p>")
    if _hoje_cg().isoformat() <= "2027-03-16":
        corpo += ("<p class='aviso'><small><b>Correção em 16/12/2026:</b> nesta data, por algumas horas, o nome dos servidores que não "
                  "são magistrados nem membros do Ministério Público e do Tribunal de Contas saiu desta lista; voltou no mesmo dia "
                  "(aprovado pelo dono em 16/12/2026). Valores não mudaram.</small></p>")
    corpo += "<h2>Maiores contracheques líquidos</h2>" + tabela(["Nome", "Cargo e órgão", "#Líquido"], [
        f"<tr><td>{e(p.get('nome') or 'Servidor(a) — nome não publicado')}</td><td>{e(p.get('cargo') or '')}<br><small>{e(p.get('orgao') or '')} · {e(p.get('mes') or '')}</small>"
        f"<br><small>{_composicao_ss(p)}</small></td>"
        f"<td class='num'>{brl(p.get('liquido'))}</td></tr>" for p in rk])
    corpo += "<h2>Por órgão</h2>" + tabela(["Órgão", "#Pessoas", "#Líquido acima do teto", "#Maior líquido"], [
        f"<tr><td>{e(o['orgao'])}<br><small>{e(o.get('mes') or '')}</small></td><td class='num'>{milhar(o.get('pessoas') or 0)}</td>"
        f"<td class='num'>{milhar(o.get('liquidoAcimaTeto') or 0)}</td><td class='num'>{brl(o.get('maiorLiquido'))}</td></tr>" for o in ss.get("orgaos", [])])
    tj = next((o for o in ss.get("orgaos", []) if "Anexo I" in (o.get("fonte") or "")), None)
    if tj:  # fonte primária do TJMS (pedido do dono em 28/12/2026)
        cm, cp = tj.get("composicaoMedia") or {}, tj.get("comparacao") or {}
        corpo += f"<h2>TJMS: magistrados em {e(tj.get('mes') or '')}</h2>"
        if cm:
            corpo += tabela(["Parte do contracheque (média por magistrado)", "#Valor"], [
                f"<tr><td>Fixo (subsídio + vantagens pessoais e gratificações)</td><td class='num'>{brl(cm.get('fixo'))}</td></tr>",
                f"<tr><td>Indenizações</td><td class='num'>{brl(cm.get('indenizacoes'))}</td></tr>",
                f"<tr><td>Eventuais do mês (vantagens eventuais)</td><td class='num'>{brl(cm.get('eventuais'))}</td></tr>"])
            corpo += ("<p><small>Vantagens eventuais são pagamentos pontuais (por exemplo, atrasados ou passivos) e podem não se repetir "
                      "nos próximos meses; a natureza de cada pagamento não é informada pela fonte (o Anexo I traz só o total da coluna).</small></p>")
        if cp:
            corpo += tabela(["Comparação", f"#{e(cp.get('mes') or '')}", f"#{e(tj.get('mes') or '')}"], [
                f"<tr><td>Magistrados</td><td class='num'>{milhar(cp.get('pessoas') or 0)}</td><td class='num'>{milhar(tj.get('pessoas') or 0)}</td></tr>",
                f"<tr><td>Média bruta</td><td class='num'>{brl(cp.get('mediaBruta'))}</td><td class='num'>{brl(tj.get('mediaBruta'))}</td></tr>",
                f"<tr><td>Média líquida</td><td class='num'>{brl(cp.get('mediaLiquida'))}</td><td class='num'>{brl(tj.get('mediaLiquida'))}</td></tr>",
                f"<tr><td>Líquido acima do teto</td><td class='num'>{milhar(cp.get('liquidoAcimaTeto') or 0)}</td><td class='num'>{milhar(tj.get('liquidoAcimaTeto') or 0)}</td></tr>"])
            corpo += f"<p><small>{e(cp.get('mes') or '')}: DadosJusBr (contracheques enviados ao CNJ); {e(tj.get('mes') or '')}: folha do próprio TJMS.</small></p>"
        corpo += (f"<p class='aviso'><small>TJMS: folha de {e(tj.get('mes') or '')} publicada pelo próprio tribunal (Anexo I da Resolução CNJ 215), "
                  "no lugar do DadosJusBr, que parou em 09/2026 (fica de reserva). A fonte separa os valores por coluna (subsídio, vantagens pessoais, "
                  "indenizações, vantagens eventuais e gratificações), não rubrica por rubrica; diárias ficam fora do bruto. "
                  "Conferência automática na fonte: não verificado (o portal do TJMS não abre fora do Brasil; o arquivo foi baixado à mão).</small></p>")
    corpo += "<p>" + painel("supersalarios", "Ranking completo e cada penduricalho no painel") + "</p>"
    corpo += "<p class='aviso'>Valores do próprio contracheque publicado pelos órgãos. Receber acima do teto pode ter base legal (verbas indenizatórias, atrasados) — o site mostra os números, não acusa ninguém.</p>"
    return ("/supersalarios-ms/", f"Supersalários em MS {ANO}: quem recebe acima do teto | Cofre Aberto MS",
            f"{milhar(ss.get('liquidoAcimaTeto') or 0)} pessoas receberam líquido acima do teto de {brl(ss['teto'])} em MS: nomes, cargos, órgãos e penduricalhos.",
            f"Supersalários em MS: quem recebe acima do teto", corpo)


def tema_auditoria():
    au = carregar("auditoria.json")
    if not au.get("sinais"):
        return None
    regras, res = au.get("regras") or {}, au.get("resumo") or {}
    fortes = [s for s in au["sinais"] if s.get("nivel") == "forte"][:30]
    corpo = kpis([(milhar(len(au["sinais"])), "sinais de atenção"), (milhar(sum(1 for s in au["sinais"] if s.get("nivel") == "forte")), "de nível forte"),
                  (milhar(au.get("empresasConsultadas") or 0), "empresas checadas na Receita"), (milhar(len(regras)), "testes automáticos")])
    corpo += ("<p>A Auditoria cruza notas fiscais, contratos e pagamentos com a Receita Federal, o TSE, a folha do Estado e as sanções da CGU, "
              "e aponta padrões atípicos. <strong>Sinal de atenção não é acusação</strong> — muitos têm explicação legal.</p>")
    if _hoje_cg().isoformat() <= "2027-03-16":  # nota de correção datada, 90 dias (decisão do dono de 16/12/2026)
        corpo += ("<p class='aviso'><small><b>Correção em 16/12/2026:</b> os sinais \"sócio é servidor público\" e \"acúmulo de cargos\" "
                  "mostravam o nome, o cargo e o órgão de servidores. Essa informação foi retirada: ficam a empresa, o CNPJ, o valor e a frase "
                  "\"sócio é servidor estadual ativo\" (no acúmulo, o cargo e o órgão, sem o nome).</small></p>")
    corpo += "<h2>Sinais por teste</h2>" + barras_n([(regras.get(k, k), v) for k, v in sorted(res.items(), key=lambda kv: -kv[1]) if v])
    corpo += "<h2>Sinais de nível forte</h2>" + "".join(
        f"<div class='dest'><b>{link_empresa(s['titulo'], s.get('paginaEmpresa'))}</b><small>{e(s.get('rotulo') or '')} · {e(resumo(s.get('descricao') or '', 220))}</small></div>"
        for s in fortes)
    corpo += "<p>" + painel("auditoria", "Todos os sinais, com evidências, no painel") + " <a href='/metodologia.html'>Como os testes funcionam</a></p>"
    return ("/auditoria/", "Auditoria automática dos gastos públicos de MS: sinais de atenção | Cofre Aberto MS",
            f"{milhar(len(au['sinais']))} sinais de atenção em empresas que recebem dinheiro público em MS: sócio servidor, empresa punida, doador de campanha, aditivos acima do limite.",
            "Auditoria automática: sinais de atenção nos gastos públicos de MS", corpo)


def tema_emendas():
    em = carregar("emendas_municipios.json")
    if not em.get("totalMS"):
        return None
    ano = em.get("ano", ANO)
    aut = sorted(em.get("autores") or [], key=lambda a: -(a.get("totalMS") or 0))[:20]
    mun = sorted(em.get("municipios") or [], key=lambda m: -(m.get("total") or 0))[:15]
    mi = carregar("municipios_index.json") or {}
    pix = ((em.get("pix") or {}).get("anos") or {}).get(str(ano)) or 0
    corpo = kpis([(compacto(em["totalMS"]), f"em emendas pagas em MS em {ano}"), (compacto(pix), f"em Emendas Pix em {ano}"),
                  (milhar(em.get("totalMunicipios") or 0), "municípios que receberam"), (milhar(em.get("pagamentos") or 0), "pagamentos")])
    corpo += "<h2>Parlamentares que mais destinaram emendas a MS</h2>" + barras([(f"{a['autor']} ({a.get('cargo') or ''})", a.get("totalMS") or 0) for a in aut])
    if mun:
        corpo += "<h2>Municípios que mais receberam</h2>" + tabela(["Município", "#Emendas pagas"], [
            f"<tr><td>{link_empresa(m['municipio'], mi.get(m['municipio']))}</td><td class='num'>{brl(m.get('total'))}</td></tr>"
            for m in mun if m.get("municipio")])
    corpo += "<p><a class='btn-painel' href='/municipio/'>Ver as emendas de cada município →</a> " + painel("emendas", "Emendas no painel") + "</p>"
    return ("/emendas-parlamentares-ms/", f"Emendas parlamentares em MS {ano}: quem mandou e quem recebeu | Cofre Aberto MS",
            f"{compacto(em['totalMS'])} em emendas parlamentares pagas em MS em {ano}: quais deputados e senadores destinaram, os municípios que mais receberam e as Emendas Pix.",
            f"Emendas parlamentares em MS em {ano}", corpo)


def _fim_mes(mm_aaaa):
    """'09/2026' ou '2026-09' → último dia do mês (date)"""
    import calendar
    from datetime import date
    m = re.match(r"(\d{2})/(\d{4})$", mm_aaaa or "") or re.match(r"(\d{4})-(\d{2})$", mm_aaaa or "")
    if not m:
        return None
    a, mes = (int(m[2]), int(m[1])) if "/" in mm_aaaa else (int(m[1]), int(m[2]))
    return date(a, mes, calendar.monthrange(a, mes)[1])


def termometro():
    """Quanto tempo cada órgão leva para publicar: dias desde o dado mais recente publicado x prazo esperado."""
    from datetime import date
    hoje = HOJE if isinstance(HOJE, date) else _hoje_cg()
    MES = {"jan": "01", "fev": "02", "mar": "03", "abr": "04", "mai": "05", "jun": "06", "jul": "07", "ago": "08", "set": "09", "out": "10", "nov": "11", "dez": "12"}
    linhas = []

    def add(orgao, dado, ultimo, prazo, base, obs=""):
        if ultimo is None:
            linhas.append({"orgao": orgao, "dado": dado, "ultimo": None, "dias": None, "prazo": prazo, "base": base, "nivel": "fora", "obs": obs})
            return
        dias = (hoje - ultimo).days
        nivel = "ok" if dias <= prazo else ("atencao" if dias <= 2 * prazo else "ruim")
        linhas.append({"orgao": orgao, "dado": dado, "ultimo": ultimo.isoformat(), "dias": dias, "prazo": prazo, "base": base, "nivel": nivel, "obs": obs})

    iso = lambda t: date.fromisoformat(t[:10]) if t and re.match(r"\d{4}-\d{2}-\d{2}", t) else None
    maxdata = lambda notas: max((iso(n.get("data")) for n in notas if iso(n.get("data"))), default=None)
    rt = "LC 131/2009: despesas em tempo real (até o 1º dia útil seguinte)"
    mensal = "dado mensal: até 45 dias depois do fim do mês"
    p = carregar("prefeitura.json")
    add("Prefeitura de Campo Grande", "despesas (empenhos)", iso(p.get("ultimoEmpenho")), 3, rt)
    g = carregar("governo_ms.json")
    add("Governo do Estado de MS", "despesas", iso(g.get("ultimaAtualizacao")), 3, rt)
    cg = carregar("camara_municipal.json")
    meses = [MES[m] for v in cg.get("vereadores", []) for a in ("mesesAto027", "mesesAto028") for m in ((v.get("verbaIndenizatoria") or {}).get(a) or {}) if m in MES]
    add("Câmara Municipal de Campo Grande", "verba indenizatória dos vereadores", _fim_mes(f"{max(meses)}/{ANO}") if meses else None, 45, mensal)
    est = carregar("deputados_estaduais_ms.json")
    add("Assembleia Legislativa (ALEMS)", "notas da verba indenizatória", maxdata([n for d in est.get("vereadores", []) for n in d.get("despesas") or []]), 45, mensal)
    fed = carregar("deputados_federais_ms.json")
    add("Câmara dos Deputados", "notas da cota parlamentar (CEAP)", maxdata([n for d in fed.get("deputados", []) for n in d.get("despesas") or []]), 45,
        "a Câmara aceita notas até 90 dias depois da despesa", "o atraso aqui é dos deputados, que apresentam as notas depois")
    sen = carregar("senadores_ms.json")
    add("Senado Federal", "notas da cota parlamentar (CEAPS)", maxdata([n for x in sen.get("senadores", []) for n in x.get("notasCeaps") or []]), 45,
        "o Senado aceita notas até 90 dias depois da despesa", "o atraso aqui é dos senadores, que apresentam as notas depois")
    # folhas: a data do próprio portal do órgão quando o site lê de lá (TRT24, TRE-MS); o resto vem da folha dos supersalários
    proprios = {"TRT24": ("TRT24 — Justiça do Trabalho", "trt24_magistrados.json"), "TRE": ("TRE-MS — Justiça Eleitoral", "tre_ms_magistrados.json")}
    for sigla, (nome, arq) in proprios.items():
        m_ = carregar(arq)
        if m_.get("mesReferencia"):
            add(nome, "folha dos magistrados", _fim_mes(m_["mesReferencia"]), 45, mensal)
    for o in carregar("supersalarios.json").get("orgaos", []):
        if o["orgao"].startswith(tuple(proprios)):
            continue
        via = "lida via DadosJusBr, que pode ter atraso próprio" if "DadosJusBr" in (o.get("fonte") or "") else ""
        add(o["orgao"].replace(" (60 maiores)", ""), "folha de pagamento", _fim_mes(o.get("mes")), 45, mensal, via)
    pr = carregar("presidencia.json")
    ser = (pr.get("cartao") or {}).get("serie") or []
    if ser:
        add("Presidência da República (CGU)", "cartão corporativo", _fim_mes(ser[-1]["mes"]), 45, mensal,
            "a CGU publica o cartão com cerca de um mês de atraso")
    import glob
    for f in sorted(glob.glob(str(DADOS / "camaras" / "*.json"))):
        c = json.load(open(f, encoding="utf-8"))
        nome = f"Câmara Municipal de {c.get('cidade')}"
        col = iso(c.get("ultimaAtualizacao"))
        if not c.get("temDadosFinanceiros"):
            linhas.append({"orgao": nome, "dado": "despesas e diárias", "ultimo": None, "dias": None, "prazo": 3, "base": rt, "nivel": "fora",
                           "obs": "o portal não publica dados financeiros em formato aberto"})
        elif col and (hoje - col).days > 7:
            linhas.append({"orgao": nome, "dado": "despesas e diárias", "ultimo": col.isoformat(), "dias": (hoje - col).days, "prazo": 3, "base": rt,
                           "nivel": "fora", "obs": f"o portal não responde desde {data_br(col.isoformat())}"})
        else:
            linhas.append({"orgao": nome, "dado": "despesas e diárias", "ultimo": col.isoformat() if col else None, "dias": 0, "prazo": 3, "base": rt,
                           "nivel": "ok", "obs": "portal no ar e atualizado"})
    # 15/12/2026 (auditoria): órgão sem arquivo de coleta ou sem resposta na última rodada também
    # aparece no termômetro, com o motivo — antes só entrava quem tinha arquivo em dados/camaras.
    ja = {x["orgao"] for x in linhas}
    for arq_status, rotulo in (("camaras_status.json", "Câmara Municipal de {}"),
                               ("prefeituras_status.json", "Prefeitura Municipal de {}")):
        st = carregar(arq_status)
        regs = next((v for v in st.values() if isinstance(v, dict)), {})
        for v in regs.values():
            if not isinstance(v, dict) or v.get("situacao") in (None, "no_ar"):
                continue
            nome = rotulo.format(v.get("cidade"))
            if nome in ja:
                continue
            ja.add(nome)
            linhas.append({"orgao": nome, "dado": "despesas e diárias", "ultimo": (v.get("ultimaColetaOk") or "")[:10] or None,
                           "dias": v.get("diasSemResposta"), "prazo": 3, "base": rt, "nivel": "fora",
                           "obs": (v.get("motivo") or "sem resposta na última coleta")[:220]})
    ordem = {"fora": 0, "ruim": 1, "atencao": 2, "ok": 3}
    linhas.sort(key=lambda x: (ordem[x["nivel"]], -(x["dias"] or 0)))
    escreve_se_mudou(DADOS / "termometro.json", json.dumps({"geradoEm": HOJE.isoformat(), "orgaos": linhas}, ensure_ascii=False, indent=1))
    return linhas


def tema_termometro():
    ls = termometro()
    if not ls:
        return None
    rot = {"ok": ("🟢", "Em dia"), "atencao": ("🟡", "Atrasado"), "ruim": ("🔴", "Muito atrasado"), "fora": ("⚫", "Fora do ar ou não publica")}
    cont = {k: sum(1 for x in ls if x["nivel"] == k) for k in rot}
    obs = lambda x: f"<br><small>{e(x['obs'])}</small>" if x.get("obs") else ""
    corpo = kpis([(f"{rot[k][0]} {cont[k]}", rot[k][1]) for k in ("ok", "atencao", "ruim", "fora")])
    corpo += ("<p>Quanto tempo cada órgão leva para publicar seus gastos. A lei exige que as despesas sejam publicadas <strong>em tempo real</strong> "
              "(Lei Complementar 131/2009: até o primeiro dia útil seguinte); folhas de pagamento e notas de verba são mensais. "
              "O termômetro mostra há quantos dias está o dado mais recente que cada órgão publicou, medido pela coleta automática do site.</p>")
    corpo += tabela(["Órgão", "O que publica", "Último dado", "#Dias", "Situação"], [
        f"<tr><td><b>{e(x['orgao'])}</b>{obs(x)}</td><td>{e(x['dado'])}<br><small>{e(x['base'])}</small></td>"
        f"<td>{data_br(x['ultimo']) if x['ultimo'] else '—'}</td><td class='num'>{x['dias'] if x['dias'] is not None else '—'}</td>"
        f"<td>{rot[x['nivel']][0]} {rot[x['nivel']][1]}</td></tr>" for x in ls])
    corpo += ("<p class='aviso'>🟢 dentro do prazo · 🟡 até o dobro do prazo · 🔴 mais que o dobro · ⚫ portal fora do ar ou sem dados abertos. "
              "Atraso de publicação é falta de transparência, não prova de irregularidade. Se um órgão publicou e o site não captou, "
              "<a href='/metodologia.html'>avise-nos</a>.</p>")
    return ("/termometro-da-transparencia/", f"Termômetro da transparência: quem publica os gastos em dia em MS | Cofre Aberto MS",
            f"Quanto tempo cada órgão de MS leva para publicar seus gastos: {cont['ok']} em dia, {cont['atencao'] + cont['ruim']} atrasados e {cont['fora']} fora do ar ou sem dados abertos.",
            "Termômetro da transparência", corpo)


COR_VOTO = {"SIM": "#2dd4a0", "NÃO": "#ff7a7a", "NAO": "#ff7a7a", "ABSTENÇÃO": "#f5c842", "OBSTRUÇÃO": "#f5c842", "VOTOU": "#8b95aa"}


NOME_VOTO = {"AP": "ausente (atividade parlamentar)", "P-NRV": "presente, sem voto", "VOTOU": "votou (secreto)", "LS": "licença saúde",
             "LP": "licença particular", "MIS": "ausente (missão oficial)", "NCOM": "não compareceu", "REP": "ausente (representação)", "LAP": "licença"}


def celula_voto(v):
    c = COR_VOTO.get((v or "").upper())
    nome = NOME_VOTO.get((v or "").upper(), v or chr(8212))
    return f"<td style='text-align:center'>{f'<b style=color:{c}>{e(v)}</b>' if c else f'<small>{e(nome)}</small>'}</td>"


def assunto(v):
    res = {1: "aprovado", 0: "rejeitado"}.get(v.get("aprovacao")) if v.get("aprovacao") is not None else (v.get("resultado") or "").lower()
    return (f"<b>{e(v.get('proposicao') or '')}</b> {e(v.get('ementa') or '')}"
            f"<br><small>{e(v.get('descricao') or '')}{' · ' + e(res) if res and res not in (v.get('descricao') or '').lower() else ''}</small>")


def quadro_votos(q, chave, grupo, idx, titulo):
    """Tabela: cada votação nominal (assunto) × voto de cada parlamentar de MS. As 20 mais recentes abertas, o resto em 'ver todas'."""
    quem, vs = q.get(chave) or {}, q.get("votacoes") or []
    if not quem or not vs:
        return ""
    ids = list(quem)
    cab = "".join(f"<th style='text-align:center'>{link_empresa(quem[i].split()[0] if len(quem[i].split()[0]) > 3 else ' '.join(quem[i].split()[:2]), idx.get(grupo + '|' + quem[i]))}</th>" for i in ids)
    lin = lambda v: f"<tr><td>{data_br(v.get('data'))}</td><td style='min-width:260px'>{assunto(v)}</td>{''.join(celula_voto(v['votos'].get(i)) for i in ids)}</tr>"
    tab = lambda linhas: f"<div class='tabela-wrap'><table><thead><tr><th>Data</th><th>Assunto e o que foi votado</th>{cab}</tr></thead><tbody>{linhas}</tbody></table></div>"
    html = f"<h2>{e(titulo)}</h2><p>{len(vs)} votações nominais, da mais recente para a mais antiga. — = não votou.</p>" + tab("".join(lin(v) for v in vs[:20]))
    if len(vs) > 20:
        html += f"<details><summary>Ver todas as {len(vs)} votações</summary>{tab(''.join(lin(v) for v in vs[20:]))}</details>"
    return html


def tema_votacoes():
    d = carregar("votacoes.json")
    ps = [x for x in d.get("parlamentares", []) if x.get("nominais")]
    if not ps:
        return None
    ano, idx = d.get("ano", ANO), carregar("paginas_index.json") or {}
    casa = {"federal": "Deputado(a) federal", "senador": "Senador(a)"}
    corpo = ("<p>Quantas votações nominais do plenário cada deputado federal e senador de MS votou em " + str(ano) + ". A votação nominal é "
             "aquela em que o voto de cada parlamentar fica registrado; as simbólicas não registram quem votou. No Senado, \"presente sem voto\" "
             "é quem estava no plenário mas não votou (por exemplo, presidindo a sessão), e ausências justificadas são licença, missão ou atividade parlamentar.</p>")
    for g, titulo in (("federal", "Deputados federais de MS — Câmara"), ("senador", "Senadores de MS — Senado")):
        gs = sorted((x for x in ps if x["grupo"] == g), key=lambda x: -(x["participacao"] or 0))
        if not gs:
            continue
        corpo += f"<h2>{titulo} ({gs[0]['nominais']} votações nominais em {ano})</h2>" + tabela(
            ["Parlamentar", "#Votou", "#Não votou", "#Participação"] + (["#Presente sem voto", "#Ausência justificada"] if g == "senador" else []), [
                f"<tr><td>{link_empresa(x['nome'], idx.get(g + '|' + x['nome']))}</td><td class='num'>{x['votou']}</td>"
                f"<td class='num'>{x['nominais'] - x['votou']}</td><td class='num'><b>{str(x['participacao']).replace('.', ',')}%</b></td>"
                + (f"<td class='num'>{x.get('presenteSemVoto') or 0}</td><td class='num'>{x.get('justificadas') or 0}</td>" if g == "senador" else "") + "</tr>"
                for x in gs])
    corpo += quadro_votos(d.get("quadroCamara") or {}, "deputados", "federal", idx, "Como votou cada deputado federal de MS")
    corpo += quadro_votos(d.get("quadroSenado") or {}, "senadores", "senador", idx, "Como votou cada senador de MS")
    corpo += "<p>Em cada página de parlamentar estão todas as votações dele, com o assunto e o voto.</p>"
    corpo += f"<p class='aviso'>Fonte: {e(d.get('fonte') or '')}. Atualizado a cada coleta.</p>"
    return ("/presenca-votacoes-parlamentares-ms/", f"Presença nas votações: deputados federais e senadores de MS {ano} | Cofre Aberto MS",
            f"Quantas votações nominais cada deputado federal e senador de MS votou em {ano}, com o voto de cada um nas últimas votações.",
            f"Presença nas votações: deputados federais e senadores de MS em {ano}", corpo)


APOIE_NIVEIS = [(5, "Fiscal", "Ajuda a manter o site no ar."),
                (15, "Fiscal ativo", "Ajuda a coletar os dados todo dia."),
                (30, "Fiscal de MS", "Ajuda a levar o site às cidades do interior."),
                (50, "Guardião do cofre", "Ajuda a criar novas ferramentas de fiscalização.")]


def apoie_config():
    """Lê o interruptor e o link de apoie-config.js (fonte única, também lida pelo navegador)."""
    t = (ROOT / "apoie-config.js").read_text(encoding="utf-8") if (ROOT / "apoie-config.js").exists() else ""
    link = re.search(r'link:\s*"([^"]+)"', t)
    return bool(re.search(r"apoie:\s*true", t)), (link.group(1) if link else "https://apoia.se/cofreabertoms")


def tema_apoie():
    _, link = apoie_config()
    niveis = "".join(f"<div class='nivel'><b>R$ {v}<small>/mês</small></b><span>{e(n)}</span><p>{e(d)}</p></div>" for v, n, d in APOIE_NIVEIS)
    corpo = f"""<style>.apoie-cta{{display:inline-flex;align-items:center;gap:8px;background:#f5c842;color:#14120a!important;border-radius:10px;padding:12px 20px;font-weight:700;font-size:.95rem;margin:4px 0 8px}}
.apoie-cta:hover{{text-decoration:none;filter:brightness(1.05)}}
.niveis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:1px;background:var(--border);border:1px solid var(--border);border-radius:14px;overflow:hidden;margin:8px 0 14px}}
.nivel{{background:var(--surface);padding:16px}}.nivel b{{display:block;font-family:"Sora",sans-serif;font-size:1.35rem;font-weight:800;color:var(--amber)}}
.apoie-lista{{padding-left:1.3em;margin:0 0 14px;max-width:740px}}.apoie-lista li{{font-size:.93rem;color:var(--ink-soft);line-height:1.7;margin-bottom:4px}}.apoie-lista b{{color:var(--ink)}}
.nivel b small{{font-size:.75rem;color:var(--ink-caption);font-weight:600;margin-left:2px}}.nivel span{{display:block;font-weight:600;color:var(--ink);margin:4px 0 2px}}.nivel p{{font-size:.84rem;margin:0}}</style>
<div class="resposta">O Cofre Aberto MS é independente: não tem dono político e não cobra pelos dados.
Ele funciona com o trabalho de quem acredita que o dinheiro público tem de ser visível para todos. Se o site é útil para você, ajude a mantê-lo.</div>
<h2>Apoie pelo Apoia.se</h2>
<p>O apoio é mensal, pelo Apoia.se, uma plataforma brasileira de financiamento coletivo. Escolha um dos níveis abaixo.</p>
<p class="apoie-on" style="display:none"><a class="apoie-cta apoie-link" href="{e(link)}" target="_blank" rel="noopener">Apoiar no Apoia.se →</a></p>
<p class="aviso apoie-off">A campanha no Apoia.se abre em breve.</p>
<h2>Níveis de apoio</h2>
<div class="niveis">{niveis}</div>
<h2>Para onde vai o dinheiro</h2>
<ul class="apoie-lista"><li>Manter o site no ar: domínio, hospedagem e serviços do robô que coleta os dados.</li>
<li>Consertar rápido quando um portal oficial muda sem aviso.</li>
<li>Conferir os dados e investigar divergências, incluindo pedidos pela Lei de Acesso à Informação.</li>
<li>Chegar ao interior: câmaras e prefeituras dos outros municípios de MS.</li>
<li>Criar novos testes na auditoria automática.</li></ul>
<h2>Nosso compromisso</h2>
<ul class="apoie-lista"><li><b>Os dados continuam abertos e gratuitos para todos, apoiando ou não.</b></li>
<li><b>Quem apoia não tem acesso antecipado nem influência sobre o que é publicado.</b></li></ul>
<p>Outras formas de ajudar: compartilhe o <a href="/boletim/">boletim semanal</a>, mande sugestões e correções pelo WhatsApp e indique o site para jornalistas.</p>"""
    return ("/apoie/", "Apoie o Cofre Aberto MS — transparência independente | Cofre Aberto MS",
            "Ajude a manter o Cofre Aberto MS: um site independente que mostra o dinheiro público de Mato Grosso do Sul. Apoie pelo Apoia.se.",
            "Apoie o Cofre Aberto MS", corpo)



# ---------------------------------------------------------------- temas das abas de fiscalização
def _cnpj_link(nome, cnpj):
    pag = (carregar("empresas_index.json") or {})
    return link_empresa(nome, f"/empresa/{cnpj[:8]}/" if cnpj and cnpj[:8] in pag else None)


def tema_pca():
    """15/12/2026 (aprovado pelo dono): planos de contratações anuais (PCA) dos órgãos de MS no PNCP."""
    d = carregar("pca_ms.json")
    if not d.get("orgaos"):
        return None
    ano = d.get("ano", ANO + 1)
    com = [o for o in d["orgaos"] if o.get("itens")]
    nao_pub = [o for o in d["orgaos"] if not o.get("itens") and o.get("naoPublicado")]
    sem = [o for o in d["orgaos"] if not o.get("itens") and not o.get("naoPublicado")]
    corpo = [f"<p>O que os órgãos públicos de Mato Grosso do Sul <b>planejam comprar em {ano}</b>, segundo os "
             "Planos de Contratações Anuais publicados no Portal Nacional de Contratações Públicas (PNCP). "
             "<b>Plano não é gasto</b>: é a intenção de compra registrada antes do ano começar — o valor é "
             "estimado, pode mudar, e item planejado pode nunca virar licitação, empenho ou pagamento. "
             "Serve para olhar antes de o dinheiro sair.</p>",
             kpis([(compacto(d.get("totalPlanejado") or 0), f"planejados para {ano} nos planos localizados"),
                   (f"{milhar(d.get('orgaosComPlano') or 0)} de {milhar(d.get('orgaosConsultados') or 0)}",
                    "órgãos de MS com plano localizado no PNCP"),
                   (milhar(d.get("totalItens") or 0), "itens planejados (a lista de cada órgão mostra os 100 de maior valor)"),
                   (milhar(d.get("itensComSinal") or 0), "itens com sinal de atenção de digitação")])]
    if com:
        corpo.append("<h2>Órgãos com plano publicado</h2><p>Total planejado por órgão, somando os itens do "
                     "plano como estão no PNCP. Item com valor impossível (total de R$ 100 milhões ou mais, "
                     "ou unitário de R$ 10 milhões ou mais) continua na soma para bater com a fonte, marcado "
                     "como sinal de atenção de provável erro de digitação, com o peso dele no total do órgão "
                     "declarado na tabela de itens.</p>" + tabela(
            ["Órgão", "Cidade", "#Itens", "#Total planejado", "#Itens com sinal"],
            [f"<tr><td>{e(o['nome'])}</td><td>{e(o.get('cidade') or '')}</td>"
             f"<td class='num'>{milhar(o.get('itensNoPlano') or len(o['itens']))}</td>"
             f"<td class='num'>{brl(o.get('totalPlanejado'))}</td>"
             f"<td class='num'>{milhar(o.get('itensComSinal') or 0)}</td></tr>" for o in com[:60]]))
        maiores = sorted((dict(it, orgao=o["nome"]) for o in com for it in o["itens"]),
                         key=lambda x: -(x.get("valorTotal") or 0))[:40]
        corpo.append("<h2>Maiores itens planejados</h2>" + tabela(
            ["Item", "Órgão", "#Quantidade", "#Valor estimado", "Sinal"],
            [f"<tr><td>{e((it.get('descricao') or 'item sem descrição na fonte')[:160])}</td>"
             f"<td>{e(it['orgao'])}</td>"
             f"<td class='num'>{milhar(it['quantidade']) if isinstance(it.get('quantidade'), (int, float)) else 'não verificado'}</td>"
             f"<td class='num'>{brl(it.get('valorTotal')) if it.get('valorTotal') is not None else 'não verificado'}</td>"
             f"<td>{'sinal de atenção: provável erro de digitação (' + str(it.get('pesoNoOrgao')).replace('.', ',') + '% do plano do órgão)' if it.get('sinalDigitacao') else '—'}</td></tr>"
             for it in maiores]))
    else:
        corpo.append("<h2>Planos localizados</h2><p><b>Não verificado</b> nesta primeira publicação: nenhum "
                     "plano foi lido ainda. A consulta órgão a órgão entra no rodízio da coleta diária e esta "
                     "página passa a mostrar os itens assim que o PNCP responder. Órgão sem plano localizado "
                     "não significa que não planeja comprar nada.</p>")
    if nao_pub:
        def _dm(x):
            return f"{x[8:10]}/{x[5:7]}" if x and len(x) >= 10 else "?"
        corpo.append(f"<h2>Ainda não publicado pelo órgão ({milhar(len(nao_pub))})</h2><p>O PNCP responde, para estes "
                     f"órgãos, que não há plano de contratações de {d.get('ano')} cadastrado. A data é a da nossa "
                     "conferência na fonte.</p>" + tabela(
            ["Órgão", "Cidade", "Situação"],
            [f"<tr><td>{e(o['nome'])}</td><td>{e(o.get('cidade') or '')}</td>"
             f"<td>Ainda não publicado pelo órgão (conferido em {_dm(o.get('consultadoEm'))})</td></tr>"
             for o in sorted(nao_pub, key=lambda o: o['nome'])]))
    if sem:
        corpo.append(f"<h2>Órgãos sem plano localizado ({milhar(len(sem))})</h2><p>Estes órgãos ficam como "
                     "<b>não verificado</b>, com o motivo registrado na coleta — ausência de plano no PNCP não "
                     "é prova de que o órgão não tem plano. Os primeiros da lista:</p>" + tabela(
            ["Órgão", "Cidade", "Motivo"],
            [f"<tr><td>{e(o['nome'])}</td><td>{e(o.get('cidade') or '')}</td>"
             f"<td>{e(o.get('naoVerificado') or 'não verificado')}</td></tr>" for o in sem[:40]]))
    corpo.append(f"<p class='nota'>Fonte: {e(d.get('fonte') or 'PNCP')}. Só órgãos de MS: prefeituras e câmaras "
                 "com código IBGE iniciado em 50 e órgãos estaduais que já publicam no PNCP. A ligação entre "
                 "item planejado e contrato assinado, quando existir, será só por chave exata do PNCP — "
                 "semelhança de descrição não vira vínculo.</p>")
    titulo = f"O que MS planeja comprar em {ano}: planos de contratações dos órgãos no PNCP | Cofre Aberto MS"
    desc = (f"Planos de Contratações Anuais (PCA) de {ano} dos órgãos de Mato Grosso do Sul no PNCP: "
            f"{milhar(d.get('orgaosComPlano') or 0)} órgãos com plano localizado, "
            f"{compacto(d.get('totalPlanejado') or 0)} planejados. Plano não é gasto.")
    return ("/planos-de-compras-ms/", titulo, desc,
            f"O que MS planeja comprar em {ano}", "".join(corpo))


def tema_alertas_interior():
    """13/12/2026 (item 10 aprovado pelo dono): alertas de contrato do interior, critério seguro."""
    d = carregar("alertas_contratos_interior.json")
    if not d.get("a1"):
        return None
    ano, cr = d.get("ano", ANO), d.get("criterios") or {}
    org = d.get("orgaosDetalhados") or {}

    def link_cidade(ente, slug, cidade):
        pasta = "prefeitura-municipal" if ente == "prefeitura" else "camara-municipal"
        rot = "Prefeitura" if ente == "prefeitura" else "Câmara"
        return f"<a href='/{pasta}/{slug}/'>{rot} de {e(cidade)}</a>"

    def secao(titulo, criterio, intro, cab, linhas):
        return (f"<h2>{e(titulo)}</h2><p><b>Critério:</b> {e(criterio)}.</p><p>{intro}</p>"
                + (tabela(cab, linhas) if linhas else "<p>Nenhum caso no critério nesta coleta.</p>"))

    corpo = [f"<p>Sinais de atenção nos contratos e empenhos das {milhar(org.get('prefeitura') or 0)} prefeituras e "
             f"{milhar(org.get('camara') or 0)} câmaras do interior com portal coletado, em {ano}, por critérios "
             "objetivos escritos em cada bloco. <b>Nenhum deles indica irregularidade</b>: são pontos para olhar "
             "a fonte oficial, que está linkada em cada linha. Fornecedor só pessoa jurídica; sem CPF e sem nome "
             "de servidor.</p>",
             kpis([(milhar(d["a1"]["total"]), "contratos sem empenho do fornecedor (A1)"),
                   (milhar(d["a3camara"]["total"]), "dispensa/inexigibilidade em câmara ≥ R$ 50 mil (A3)"),
                   (milhar(d["a6"]["total"]), "empenhos antigos sem pagamento (A6)"),
                   (milhar(len(d["a9"]["prefeituraZero"])), "prefeituras com zero contrato no PNCP (A9)")])]
    corpo.append(secao(
        "Contrato sem empenho do fornecedor", cr.get("a1", ""),
        f"{milhar(d['a1']['total'])} contratos somando {brl(d['a1']['valor'])}. Nas prefeituras, só entram os "
        "contratos já guardados pelo site — a coleta completa ainda está em rodízio, então a lista pode crescer. "
        "Os 30 maiores:",
        ["Órgão", "Fornecedor", "Assinatura", "#Valor", "Documento"],
        [f"<tr><td>{link_cidade(x['ente'], x['slug'], x['cidade'])}</td><td class='f'>{e(x['fornecedor'])}</td>"
         f"<td>{data_br(x.get('assinatura'))}</td><td class='num'>{brl(x['valor'])}</td>"
         f"<td>{('<a href=' + chr(39) + e(x['link']) + chr(39) + ' target=_blank rel=noopener>PNCP ↗</a>') if x.get('link') else '—'}</td></tr>"
         for x in d["a1"]["itens"][:30]]))
    corpo.append(secao(
        "Dispensa e inexigibilidade nas câmaras", cr.get("a3camara", ""),
        f"{milhar(d['a3camara']['total'])} contratações somando {brl(d['a3camara']['valor'])} "
        "(valor homologado quando publicado; senão, o estimado, marcado na tabela). Os 30 maiores:",
        ["Câmara", "Modalidade", "Objeto", "#Valor", "Documento"],
        [f"<tr><td>{link_cidade('camara', x['slug'], x['cidade'])}</td><td>{e(x['modalidade'])}</td>"
         f"<td class='f'>{e(x['objeto'])}</td><td class='num'>{brl(x['valor'])}<small>{e(x['valorTipo'])}</small></td>"
         f"<td>{('<a href=' + chr(39) + e(x['link']) + chr(39) + ' target=_blank rel=noopener>PNCP ↗</a>') if x.get('link') else '—'}</td></tr>"
         for x in d["a3camara"]["itens"][:30]]))
    corpo.append(secao(
        "Dispensa e inexigibilidade citadas na descrição (prefeituras)", cr.get("a3prefeitura", ""),
        f"{milhar(d['a3prefeitura']['empenhos'])} empenhos somando {brl(d['a3prefeitura']['pago'])} pagos em "
        f"{milhar(d['a3prefeitura']['orgaos'])} prefeituras. <b>Citado na descrição do empenho</b> — texto livre "
        "do portal, não é a modalidade oficial da contratação:",
        ["Prefeitura", "#Empenhos que citam", "#Pago"],
        [f"<tr><td>{link_cidade('prefeitura', x['slug'], x['cidade'])}</td>"
         f"<td class='num'>{milhar(x['empenhos'])}</td><td class='num'>{brl(x['pago'])}</td></tr>"
         for x in d["a3prefeitura"]["itens"][:30]]))
    corpo.append(secao(
        "Aditivo citado no empenho", cr.get("a4", ""),
        f"{milhar(d['a4']['empenhos'])} empenhos somando {brl(d['a4']['pago'])} pagos em "
        f"{milhar(d['a4']['orgaos'])} órgãos. Aditivo é a alteração de um contrato já assinado; o alerta é "
        "a citação na descrição, para conferir o contrato original na fonte:",
        ["Órgão", "#Empenhos que citam", "#Pago"],
        [f"<tr><td>{link_cidade(x['ente'], x['slug'], x['cidade'])}</td>"
         f"<td class='num'>{milhar(x['empenhos'])}</td><td class='num'>{brl(x['pago'])}</td></tr>"
         for x in d["a4"]["itens"][:30]]))
    corpo.append(secao(
        "Fornecedor concentrado no órgão", cr.get("a5", ""),
        f"{milhar(d['a5']['orgaos'])} órgãos têm um fornecedor com 15% ou mais do pago em compras, serviços "
        "e obras. Concentração pode ter explicação simples (combustível, energia, publicidade); é sinal para olhar:",
        ["Órgão", "Maior fornecedor", "#Pago ao fornecedor", "#% do recorte"],
        [f"<tr><td>{link_cidade(x['ente'], x['slug'], x['cidade'])}</td>"
         f"<td class='f'>{_cnpj_link(x['fornecedor'], x.get('cnpj'))}</td>"
         f"<td class='num'>{brl(x['pago'])}</td><td class='num'>{str(x['percentual']).replace('.', ',')}%</td></tr>"
         for x in d["a5"]["itens"][:30]]))
    corpo.append(secao(
        "Mesmo fornecedor em muitas cidades", "mesmo CNPJ pago em 4 ou mais cidades do interior coletado",
        f"{milhar(d['a5']['totalRecorrentes'])} fornecedores recebem de 4 ou mais cidades. Os que atendem mais cidades:",
        ["Fornecedor", "#Cidades"],
        [f"<tr><td class='f'>{_cnpj_link(x['fornecedor'], x.get('cnpj'))}</td>"
         f"<td class='num'>{milhar(x['cidades'])}</td></tr>" for x in d["a5"]["recorrentes"][:20]]))
    corpo.append(secao(
        "Empenho antigo sem pagamento", cr.get("a6", ""),
        f"{milhar(d['a6']['total'])} empenhos somando {brl(d['a6']['empenhado'])} empenhados e nada pago na "
        "coleta. Inclui obra em andamento e contrato em execução — sinal de atenção, não erro. Os 30 maiores:",
        ["Órgão", "Data", "Fornecedor", "#Empenhado"],
        [f"<tr><td>{link_cidade(x['ente'], x['slug'], x['cidade'])}</td><td>{data_br(x.get('data'))}</td>"
         f"<td class='f'>{e(x['fornecedor'])}<small>{e(x['descricao'])}</small></td>"
         f"<td class='num'>{brl(x['empenhado'])}</td></tr>" for x in d["a6"]["itens"][:30]]))
    a9 = d["a9"]
    corpo.append(
        f"<h2>Órgão sem contrato no PNCP</h2><p><b>Critério:</b> {e(cr.get('a9', ''))}.</p>"
        f"<p><b>{milhar(len(a9['prefeituraZero']))} prefeituras com zero contrato</b> publicado no Portal Nacional "
        f"de Contratações Públicas: {e(', '.join(a9['prefeituraZero']))}.</p>"
        f"<p><b>{milhar(len(a9['camaraZero']))} câmaras com zero contrato</b> no PNCP"
        + (f" e <b>{milhar(len(a9['camaraNaoEncontrada']))} não encontrada(s)</b>: "
           + "; ".join(f"{e(x['cidade'])} ({e(x.get('motivo') or 'não verificado')})"
                       for x in a9["camaraNaoEncontrada"]) if a9["camaraNaoEncontrada"] else "")
        + ". Contrato que não está no PNCP não entra na conferência registro por registro do site "
          "(não verificado) — a ausência é da publicação, não prova de que não exista contrato.</p>")
    corpo.append(
        f"<h2>Pago ao fornecedor acima dos contratos guardados</h2><p><b>Critério:</b> {e(cr.get('a2', ''))}.</p>"
        f"<p class='aviso'><b>Ressalva, antes de qualquer leitura:</b> {e(d['a2']['ressalva'])}</p>"
        f"<p>{milhar(d['a2']['total'])} fornecedores neste critério, só em órgãos com a coleta de contratos "
        "completa. Os 30 maiores pela diferença:</p>"
        + tabela(["Órgão", "Fornecedor", "#Contratos guardados", "#Soma dos contratos", "#Pago no ano"],
                 [f"<tr><td>{link_cidade(x['ente'], x['slug'], x['cidade'])}</td>"
                  f"<td class='f'>{_cnpj_link(x['fornecedor'], x.get('cnpj'))}</td>"
                  f"<td class='num'>{milhar(x['contratos'])}</td>"
                  f"<td class='num'>{brl(x['totalContratos'])}</td>"
                  f"<td class='num'>{brl(x['pago'])}</td></tr>" for x in d["a2"]["itens"][:30]]))
    if d.get("a7"):
        corpo.append(secao(
            "Dispensa repetida para o mesmo fornecedor", cr.get("a7", ""),
            f"{milhar(d['a7']['total'])} casos somando {brl(d['a7']['valor'])} pagos. "
            "<b>Citado na descrição do empenho</b> — texto livre do portal, não é a modalidade oficial. Os 30 maiores:",
            ["Órgão", "Fornecedor", "#Empenhos", "#Pago"],
            [f"<tr><td>{link_cidade(x['ente'], x['slug'], x['cidade'])}</td>"
             f"<td class='f'>{_cnpj_link(x['fornecedor'], x.get('cnpj'))}</td>"
             f"<td class='num'>{milhar(x['empenhos'])}</td><td class='num'>{brl(x['pago'])}</td></tr>"
             for x in d["a7"]["itens"][:30]]))
    if d.get("a8"):
        corpo.append(secao(
            "Empenhos fatiados em 30 dias", cr.get("a8", ""),
            f"{milhar(d['a8']['total'])} casos somando {brl(d['a8']['valor'])} empenhados na janela. "
            "Compra recorrente (combustível, merenda, material) pode explicar — é sinal para olhar o objeto. Os 30 maiores:",
            ["Órgão", "Fornecedor", "#Empenhos em 30 dias", "#Empenhado na janela"],
            [f"<tr><td>{link_cidade(x['ente'], x['slug'], x['cidade'])}</td>"
             f"<td class='f'>{_cnpj_link(x['fornecedor'], x.get('cnpj'))}</td>"
             f"<td class='num'>{milhar(x['empenhos'])}</td><td class='num'>{brl(x['empenhado'])}</td></tr>"
             for x in d["a8"]["itens"][:30]]))
    if d.get("a10"):
        corpo.append(secao(
            "Empresa recém-criada recebendo do órgão", cr.get("a10", ""),
            f"{milhar(d['a10']['total'])} casos somando {brl(d['a10']['valor'])} pagos, entre os "
            f"{milhar(d['a10'].get('cnpjsConsultados') or 0)} CNPJs já consultados na Receita Federal — "
            "fornecedor fora dessa consulta fica <b>não verificado</b> neste critério. Os 30 maiores:",
            ["Órgão", "Fornecedor", "Abertura do CNPJ", "#Pago no ano"],
            [f"<tr><td>{link_cidade(x['ente'], x['slug'], x['cidade'])}</td>"
             f"<td class='f'>{_cnpj_link(x['fornecedor'], x.get('cnpj'))}</td>"
             f"<td>{data_br(x.get('abertura'))}</td><td class='num'>{brl(x['pago'])}</td></tr>"
             for x in d["a10"]["itens"][:30]]))
    if d.get("a12"):
        corpo.append(secao(
            "Aditivo com percentual alto citado", cr.get("a12", ""),
            f"{milhar(d['a12']['total'])} empenhos citam aditivo de 25% ou mais na descrição. "
            "O percentual é o citado no texto do portal, não conferido no contrato original. Os 30 maiores percentuais:",
            ["Órgão", "Fornecedor", "#% citado", "#Empenhado"],
            [f"<tr><td>{link_cidade(x['ente'], x['slug'], x['cidade'])}</td>"
             f"<td class='f'>{_cnpj_link(x['fornecedor'], x.get('cnpj'))}<small>{e(x['descricao'])}</small></td>"
             f"<td class='num'>{str(x['percentual']).replace('.', ',')}%</td>"
             f"<td class='num'>{brl(x['empenhado'])}</td></tr>"
             for x in d["a12"]["itens"][:30]]))
    if d.get("a11"):
        corpo.append(secao(
            "Sócio da empresa é servidor público", cr.get("a11", ""),
            f"{milhar(d['a11']['total'])} casos somando {brl(d['a11']['valor'])} pagos por órgãos do interior a "
            "empresas cujo sócio é servidor estadual ativo, confirmado por nome e 6 dígitos do CPF "
            f"(folha do Estado de {e(d['a11'].get('mesFolhaEstado') or '—')} × Receita Federal). Ser sócio não é "
            "irregularidade: servidor pode ser cotista; o sinal é para olhar se ele administra a empresa ou "
            "decide a contratação. <b>Não verificado:</b> " + e(d["a11"].get("naoVerificado") or "")
            + ("<br><small><b>Correção em 16/12/2026:</b> até esta data o bloco mostrava o nome, o cargo e o órgão do "
               "servidor; essa informação foi retirada. Ficam a empresa, o CNPJ, o valor e o sinal.</small>"
               if _hoje_cg().isoformat() <= "2027-03-16" else ""),
            ["Órgão que pagou", "Empresa", "Sinal", "#Pago no ano"],
            [f"<tr><td>{link_cidade(x['ente'], x['slug'], x['cidade'])}</td>"
             f"<td class='f'>{_cnpj_link(x['fornecedor'], x.get('cnpj'))}</td>"
             f"<td>sócio é servidor estadual ativo</td>"
             f"<td class='num'>{brl(x['pago'])}</td></tr>"
             for x in d["a11"]["itens"][:30]]))
    corpo.append("<p class='nota'>Fontes: PNCP (contratos e contratações) e portais de transparência das "
                 "prefeituras e câmaras coletadas. Os critérios são objetivos e estão escritos em cada bloco; "
                 "sinal de atenção não indica irregularidade. Campo Grande tem os alertas próprios na página "
                 "da prefeitura.</p>")
    titulo = f"Alertas de contratos do interior de MS em {ano}: {milhar(d['a1']['total'])} contratos sem empenho | Cofre Aberto MS"
    desc = (f"Sinais de atenção por critério objetivo em {ano}: contrato sem empenho, dispensa e inexigibilidade, "
            "aditivo citado, fornecedor concentrado, empenho antigo sem pagamento e órgão sem contrato no PNCP.")
    return ("/alertas-de-contratos-ms/", titulo, desc,
            "Alertas de contratos do interior de MS", "".join(corpo))


def tema_advocacia_consultoria():
    """13/12/2026 (item 11 aprovado pelo dono): advocacia, consultoria e assessoria no interior."""
    d = carregar("advocacia_consultoria_interior.json")
    if not d.get("grupos"):
        return None
    ano, org = d.get("ano", ANO), d.get("orgaosDetalhados") or {}
    g = d["grupos"]
    corpo = [f"<p>Quanto as {milhar(org.get('prefeitura') or 0)} prefeituras e {milhar(org.get('camara') or 0)} "
             f"câmaras do interior com portal coletado pagaram em {ano} a escritórios e empresas de "
             f"<b>advocacia, consultoria e assessoria</b>: <b>{brl(d['totalPago'])}</b> no total, pelo nome do "
             "fornecedor. Campo Grande e o Governo do Estado ficam fora deste recorte. Sinal de atenção não "
             "indica irregularidade: é o tema reunido, com o critério à vista, para conferir na fonte.</p>",
             kpis([(brl(d["totalPago"]), "pago aos três grupos no interior"),
                   (brl(g["advocacia"]["pago"]), f"advocacia/jurídico · {milhar(g['advocacia']['cnpjs'])} CNPJs · {milhar(g['advocacia']['cidades'])} cidades"),
                   (brl(g["consultoria"]["pagoNomeServico"]), "consultoria nome+serviço"),
                   (brl(g["assessoria"]["pagoNomeServico"]), "assessoria nome+serviço")]),
             f"<p><b>Critério de classificação:</b> {e(d.get('criterio') or '')} A coluna \"só pelo nome\" inclui, "
             "por exemplo, empresa de engenharia e consultoria paga por obra; a coluna \"nome+serviço\" exige "
             "também a natureza de serviço. Os dois totais ficam lado a lado para a diferença não sumir.</p>",
             tabela(["Grupo", "#Pago (só pelo nome)", "#Pago (nome+serviço)", "#Empenhado", "#CNPJs", "#Cidades",
                     "#Prefeituras", "#Câmaras"],
                    [f"<tr><td>{e(v['rotulo'])}</td><td class='num'>{brl(v['pago'])}</td>"
                     f"<td class='num'>{brl(v['pagoNomeServico'])}</td><td class='num'>{brl(v['empenhado'])}</td>"
                     f"<td class='num'>{milhar(v['cnpjs'])}</td><td class='num'>{milhar(v['cidades'])}</td>"
                     f"<td class='num'>{brl(v['prefeitura'])}</td><td class='num'>{brl(v['camara'])}</td></tr>"
                     for v in g.values()])]
    for chave, titulo in (("advocacia", "Maiores escritórios de advocacia"),
                          ("consultoria", "Maiores consultorias"),
                          ("assessoria", "Maiores assessorias")):
        corpo.append(f"<h2>{titulo}</h2><p>Soma do pago em todas as cidades e órgãos do recorte, por CNPJ. "
                     "Os 20 maiores:</p>" + tabela(
            ["Fornecedor", "#Pago", "#Empenhado", "#Cidades", "#Órgãos", "#Empenhos"],
            [f"<tr><td class='f'>{_cnpj_link(x['nome'], x.get('cnpj'))}</td>"
             f"<td class='num'>{brl(x['pago'])}</td><td class='num'>{brl(x['empenhado'])}</td>"
             f"<td class='num'>{milhar(x['nCidades'])}</td><td class='num'>{milhar(x['nOrgaos'])}</td>"
             f"<td class='num'>{milhar(x['empenhos'])}</td></tr>" for x in d["porGrupo"][chave]]))
    corpo.append("<h2>Peso no órgão</h2><p>Advocacia + consultoria + assessoria como parte de tudo o que o órgão "
                 "pagou no recorte coletado. Os 20 órgãos com maior peso:</p>" + tabela(
        ["Órgão", "#Pago aos três grupos", "#Pago pelo órgão", "#Peso"],
        [f"<tr><td><a href='/{'prefeitura-municipal' if x['ente'] == 'prefeitura' else 'camara-municipal'}/{x['slug']}/'>"
         f"{'Prefeitura' if x['ente'] == 'prefeitura' else 'Câmara'} de {e(x['cidade'])}</a></td>"
         f"<td class='num'>{brl(x['pagoGrupos'])}</td><td class='num'>{brl(x['pagoOrgao'])}</td>"
         f"<td class='num'>{str(x['percentual']).replace('.', ',')}%</td></tr>" for x in d["pesoOrgao"]]))
    corpo.append("<p class='nota'>Fonte: portais de transparência das prefeituras (entidade principal, sem os "
                 "fundos) e câmaras coletadas. A classificação é pelo nome do fornecedor, não pelo objeto do "
                 "contrato: empresa com \"consultoria\" no nome paga por obra entra no total \"só pelo nome\" e "
                 "sai do \"nome+serviço\". Fornecedor só pessoa jurídica; sem CPF.</p>")
    titulo = f"Advocacia e consultoria no interior de MS em {ano}: {compacto(d['totalPago'])} pagos | Cofre Aberto MS"
    desc = (f"Escritórios de advocacia, consultorias e assessorias pagos por prefeituras e câmaras do interior "
            f"de MS em {ano}: {brl(d['totalPago'])}, com critério de classificação e ranking por CNPJ.")
    return ("/advocacia-e-consultoria-ms/", titulo, desc,
            "Advocacia, consultoria e assessoria no interior de MS", "".join(corpo))


def tema_gastos_tema():
    """15/12/2026 (aprovado pelo dono): gastos por tema amplo, pelo CNAE principal da empresa."""
    d = carregar("gastos_tema.json")
    if not d.get("temas"):
        return None
    ano, cov = d.get("ano", ANO), d.get("cobertura") or {}
    temas = sorted(d["temas"].items(), key=lambda kv: -kv[1]["pago"])
    rot_univ = {"governo": "Governo do Estado", "campo_grande": "Prefeitura de Campo Grande",
                "interior": "Interior (prefeituras e câmaras coletadas)"}
    corpo = [f"<p>Quanto o poder público de Mato Grosso do Sul pagou em {ano} a empresas de cada "
             "<b>tema amplo</b> — software, limpeza e vigilância, combustível, alimentação e outros — "
             "classificando cada fornecedor pela <b>atividade principal (CNAE) registrada na Receita "
             "Federal</b>. Atividade da empresa não prova o objeto comprado: empresa de software paga por "
             "outra coisa entra em software. A regra de cada tema está escrita na tabela, e correção é "
             "aceita. Sinal de atenção não indica irregularidade.</p>",
             kpis([(compacto(d["totalEmTemas"]), "pagos a empresas dos temas abaixo (piso, ver cobertura)"),
                   (compacto(temas[0][1]["pago"]), f"maior tema: {temas[0][1]['rotulo'].lower()}"),
                   (f"{str((cov.get('interior') or {}).get('pctComCnae')).replace('.', ',')}%",
                    "do pago no interior já tem CNAE consultado"),
                   (milhar(len(temas)), "temas, sem dupla contagem")]),
             "<h2>Cobertura — o que este total não alcança</h2><p>Cada fornecedor entra em no máximo um "
             "tema, pelo CNAE principal; CNAE secundário não classifica. Fornecedor <b>sem CNAE "
             "consultado fica não verificado</b> e fora dos temas — no interior a consulta ao cadastro da "
             "Receita avança em rodízio na coleta diária, então o total do interior é piso e cresce a "
             "cada coleta. Governo do Estado entra pelos maiores credores fornecedores listados; "
             "interior, pela entidade principal das prefeituras e câmaras com portal coletado.</p>" +
             tabela(["Universo", "#Pago no recorte", "#Com CNAE consultado", "#Em algum tema", "#Não verificado (sem CNAE)"],
                    [f"<tr><td>{e(rot_univ.get(u, u))}</td><td class='num'>{brl(c['pagoRecorte'])}</td>"
                     f"<td class='num'>{brl(c['pagoComCnae'])} ({str(c['pctComCnae']).replace('.', ',')}%)</td>"
                     f"<td class='num'>{brl(c['pagoEmTema'])}</td>"
                     f"<td class='num'>{brl(c['pagoSemCnae'])}</td></tr>"
                     for u, c in cov.items()]),
             "<h2>Temas</h2>" + tabela(
                 ["Tema", "Regra de classificação", "#Pago", "#Empresas", "#Governo", "#Campo Grande", "#Interior"],
                 [f"<tr><td>{e(v['rotulo'])}</td><td><small>{e(v['regra'])}</small></td>"
                  f"<td class='num'>{brl(v['pago'])}</td><td class='num'>{milhar(v['cnpjs'])}</td>"
                  f"<td class='num'>{brl(v['porUniverso'].get('governo'))}</td>"
                  f"<td class='num'>{brl(v['porUniverso'].get('campo_grande'))}</td>"
                  f"<td class='num'>{brl(v['porUniverso'].get('interior'))}</td></tr>"
                  for _k, v in temas])]
    for chave, v in temas:
        if not d["porTema"].get(chave):
            continue
        corpo.append(f"<h2>{e(v['rotulo'])} — maiores empresas</h2>" + tabela(
            ["Empresa", "Atividade principal (Receita)", "#Pago", "#Cidades"],
            [f"<tr><td class='f'>{_cnpj_link(x['nome'], x.get('cnpj'))}</td>"
             f"<td><small>{e(x.get('cnaeDesc') or 'não verificado')}</small></td>"
             f"<td class='num'>{brl(x['pago'])}</td><td class='num'>{milhar(x['nCidades'])}</td></tr>"
             for x in d["porTema"][chave][:10]]))
    corpo.append("<p class='nota'>Fontes: Portal da Transparência do Estado (maiores credores), "
                 "SIG-Transparência da Prefeitura de Campo Grande, portais das prefeituras e câmaras do "
                 "interior coletadas e cadastro de CNPJ da Receita Federal (CNAE principal). Só pessoa "
                 "jurídica; sem CPF. Temas já detalhados em página própria — shows, advocacia e "
                 "consultoria, publicidade e aluguéis — continuam valendo pelo critério deles.</p>")
    titulo = f"Gastos por tema em MS em {ano}: software, combustível, limpeza e mais | Cofre Aberto MS"
    desc = (f"Quanto o Governo de MS, Campo Grande e o interior pagaram em {ano} por tema amplo "
            f"(CNAE da empresa): {compacto(d['totalEmTemas'])} nos temas, com cobertura e regra declaradas.")
    return ("/gastos-por-tema-ms/", titulo, desc,
            f"Gastos por tema em MS em {ano}", "".join(corpo))


def tema_todas_notas():
    """15/12/2026 (pedido do dono): todas as notas da cota em MS numa página só,
    com busca e filtros. Dados de dados/todas_notas_cota_ms.json (gerar_todas_notas.py),
    texto e visual nossos."""
    d = carregar("todas_notas_cota_ms.json")
    if not d.get("notas"):
        return None
    ano = d.get("ano", ANO)
    cg = next((c for c in d["casas"] if c["chave"] == "vereadores-cg"), {})
    corpo = [f"<p>Todas as notas da cota dos parlamentares de Mato Grosso do Sul reunidas numa busca só: "
             f"<strong>{milhar(d['totalNotas'])} notas</strong> de <strong>{d['totalParlamentares']} parlamentares</strong> "
             f"(25 deputados estaduais, 8 deputados federais, 3 senadores e 29 vereadores de Campo Grande), "
             f"somando <strong>{brl(d['totalGeral'])}</strong> nas notas lidas. Cada nota mostra parlamentar, data, "
             f"categoria da Casa, categoria comum, fornecedor, documento e valor — com o link do documento "
             f"quando a fonte publica. Sinal de atenção não indica irregularidade.</p>",
             kpis([(milhar(d["totalNotas"]), "notas da cota reunidas"),
                   (brl(d["totalGeral"]), "somados nas notas lidas"),
                   (str(d["totalParlamentares"]), "parlamentares de MS"),
                   (milhar(len(d["notas"])), "notas pesquisáveis abaixo")]),
             "<h2>Totais por Casa</h2>" + tabela(
                 ["Casa", "Período das notas", "#Parlamentares", "#Notas", "#Total nas notas lidas"],
                 [f"<tr><td>{e(c['rotulo'])}</td><td>{e(c['periodo'])}</td><td class='num'>{c['parlamentares']}</td>"
                  f"<td class='num'>{milhar(c['notas'])}</td><td class='num'>{brl(c['total'])}</td></tr>"
                  for c in d["casas"]]),
             (f"<p class='aviso'><strong>Vereadores de Campo Grande — divergência visível:</strong> as notas são de "
              f"<strong>jan–set/{ano}</strong>, lidas dos PDFs da Câmara. O total <strong>declarado</strong> pela Câmara "
              f"no período é <strong>{brl(cg.get('declarado'))}</strong> e o total das <strong>notas lidas</strong> é "
              f"<strong>{brl(cg.get('total'))}</strong> — diferença de <strong>{brl(cg.get('diferencaDeclaradoLido'))}</strong> "
              f"ainda não reconciliada nota a nota. Os dois números ficam lado a lado; nenhum foi ajustado para fechar. "
              f"Outubro em diante: <strong>não verificado</strong>, porque a prestação publicada e lida vai até setembro.</p>"
              if cg else ""),
             "<h2>Categoria comum — regra publicada</h2>"
             f"<p>Cada Casa nomeia a despesa do seu jeito. Para comparar, cada nota entra em <b>uma</b> categoria comum "
             f"pela regra escrita aqui: {e(d.get('regraCategoriaComum') or '')} A categoria original da Casa continua "
             f"visível em cada nota da busca.</p>" +
             barras(sorted(d["totalPorCategoriaComum"].items(), key=lambda kv: -kv[1])),
             "<h2>Mês a mês (pela data da nota)</h2>" +
             barras([(f"{k[5:]}/{k[:4]}", v) for k, v in d["meses"].items()]) +
             "<p><small>Nota com data de novembro/dezembro do ano anterior entra no mês da própria data; "
             "a competência declarada pela Casa pode ser do ano corrente.</small></p>",
             "<h2>Fornecedores que mais receberam da cota</h2>" + tabela(
                 ["Fornecedor", "Documento", "#Notas", "#Parlamentares", "#Total", "#% do total"],
                 [f"<tr><td>{e(f['nome'])}</td><td>{e(f['documento'] or 'não verificado')}</td>"
                  f"<td class='num'>{milhar(f['notas'])}</td><td class='num'>{f['parlamentares']}</td>"
                  f"<td class='num'>{brl(f['valor'])}</td><td class='num'>{str(f['pct']).replace('.', ',')}%</td></tr>"
                  for f in d["topFornecedores"]]),
             "<h2>Cada parlamentar</h2><p>Total nas notas lidas, número de notas e quanto do total foi para o "
             "maior fornecedor (concentração). Toque num nome para ver categorias, mês a mês e os 10 maiores "
             "fornecedores dele.</p>" + tabela(
                 ["Parlamentar", "Casa", "#Notas", "#Total lido", "Maior fornecedor", "#Concentração"],
                 [f"<tr><td><a href='#busca-notas' data-parl=\"{e(p['nome'])}\" data-casa=\"{e(p['casa'])}\">{e(p['nome'])}</a> "
                  f"<small>{e(p.get('partido') or '')}</small></td><td><small>{e(p['casaRotulo'])}</small></td>"
                  f"<td class='num'>{milhar(p['notas'])}</td><td class='num'>{brl(p['total'])}</td>"
                  f"<td><small>{e((p.get('maiorFornecedor') or {}).get('nome') or 'não verificado')}</small></td>"
                  f"<td class='num'>{str((p.get('maiorFornecedor') or {}).get('pct', '')).replace('.', ',')}%</td></tr>"
                  for p in d["parlamentares"]]),
             "<div id='detalhe-parl'></div>",
             "<h2 id='busca-notas'>Buscar nas notas</h2>"
             "<p>Busque por parlamentar, fornecedor, CNPJ ou número do documento. Filtre por Casa, categoria "
             "comum e mês, e ordene por data ou valor. Documento de pessoa física só aparece mascarado. "
             "Onde a fonte não publica o documento da nota (senadores, vereadores de CG e passagens aéreas "
             "federais), a coluna mostra <strong>não verificado</strong> com o motivo.</p>"
             "<div class='busca-notas'>"
             "<input id='bn-q' type='search' placeholder='Parlamentar, fornecedor, CNPJ ou documento' aria-label='Buscar nas notas'>"
             "<select id='bn-casa' aria-label='Casa'><option value=''>Todas as Casas</option></select>"
             "<select id='bn-cat' aria-label='Categoria comum'><option value=''>Todas as categorias</option></select>"
             "<select id='bn-mes' aria-label='Mês'><option value=''>Todos os meses</option></select>"
             "<select id='bn-ordem' aria-label='Ordenar'><option value='data-desc'>Data: mais recentes</option>"
             "<option value='data-asc'>Data: mais antigas</option><option value='valor-desc'>Valor: maiores</option>"
             "<option value='valor-asc'>Valor: menores</option></select></div>"
             "<p id='bn-resumo'>Carregando as notas…</p>"
             "<div class='tabela-wrap'><table><thead><tr><th>Data</th><th>Parlamentar</th><th>Fornecedor</th>"
             "<th>Categoria</th><th class='num'>Valor</th><th>Documento</th></tr></thead>"
             "<tbody id='bn-corpo'></tbody></table></div>"
             "<p><button id='bn-mais' type='button' hidden>Mostrar mais notas</button></p>"
             "<style>.busca-notas{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}"
             ".busca-notas input,.busca-notas select{flex:1 1 160px;padding:9px 11px;border:1px solid var(--border);"
             "border-radius:9px;background:var(--surface);color:var(--ink);font:inherit;font-size:.9rem}"
             "#bn-mais{padding:9px 16px;border:1px solid var(--border);border-radius:999px;background:var(--surface);"
             "color:var(--ink);font:inherit;font-weight:600;cursor:pointer}</style>"
             + _JS_TODAS_NOTAS,
             "<p class='aviso'>Fontes: Portal da Transparência da ALEMS (notas com PDF), Câmara dos Deputados "
             "(CEAP, documento quando publicado), Senado Federal (CEAPS, sem link do documento na fonte — "
             "não verificado) e Câmara Municipal de Campo Grande (PDFs da verba indenizatória jan–set, sem link "
             "por nota — não verificado). Só parlamentares de MS. Base completa para baixar: "
             "<a href='/dados/todas_notas_cota_ms.json'>todas_notas_cota_ms.json</a>.</p>"]
    titulo = f"Todas as notas da cota em MS em {ano}: {milhar(d['totalNotas'])} notas pesquisáveis | Cofre Aberto MS"
    desc = (f"Busque nas {milhar(d['totalNotas'])} notas da cota de deputados estaduais, federais, senadores e "
            f"vereadores de Campo Grande: {brl(d['totalGeral'])} em notas lidas, por parlamentar, fornecedor e categoria.")
    return ("/todas-as-notas-da-cota-ms/", titulo, desc,
            f"Todas as notas da cota em MS em {ano}", "".join(corpo))


_JS_TODAS_NOTAS = r"""<script>
(function(){
var CASAS={},NOTAS=[],PARL=[],limite=100,filtradas=[];
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function brl(v){return v.toLocaleString('pt-BR',{style:'currency',currency:'BRL'});}
function dataBR(s){return s&&s.length===10?s.slice(8)+'/'+s.slice(5,7)+'/'+s.slice(0,4):'não verificado';}
function norm(s){return String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();}
function opcoes(id,valores,rotulo){var sel=document.getElementById(id);valores.forEach(function(v){var o=document.createElement('option');o.value=v[0];o.textContent=rotulo?rotulo(v):v[1];sel.appendChild(o);});}
function aplicar(){
 var q=norm(document.getElementById('bn-q').value),qd=q.replace(/\D/g,'');
 var casa=document.getElementById('bn-casa').value,cat=document.getElementById('bn-cat').value,
     mes=document.getElementById('bn-mes').value,ordem=document.getElementById('bn-ordem').value;
 filtradas=NOTAS.filter(function(n){
  if(casa&&n[0]!==casa)return false;
  if(cat&&n[4]!==cat)return false;
  if(mes&&n[2].slice(0,7)!==mes)return false;
  if(!q)return true;
  var texto=norm(n[1]+' '+n[5]+' '+n[3]+' '+n[7]);
  return texto.indexOf(q)>=0||(qd.length>=3&&n[6].replace(/\D/g,'').indexOf(qd)>=0);
 });
 var campo=ordem.indexOf('valor')===0?8:2,dir=ordem.slice(-4)==='desc'?-1:1;
 filtradas.sort(function(a,b){return (a[campo]<b[campo]?-1:a[campo]>b[campo]?1:0)*dir;});
 limite=100;render();
}
function render(){
 var total=filtradas.reduce(function(s,n){return s+n[8];},0);
 document.getElementById('bn-resumo').textContent=filtradas.length.toLocaleString('pt-BR')+' nota(s) · '+brl(total)+' no filtro atual.';
 document.getElementById('bn-corpo').innerHTML=filtradas.slice(0,limite).map(function(n){
  var doc=n[9]?'<a href="'+esc(n[9])+'" target="_blank" rel="noopener">ver documento</a>':'<small>não verificado: a fonte não publica o link desta nota</small>';
  return '<tr><td>'+dataBR(n[2])+'</td><td>'+esc(n[1])+'<br><small>'+esc(CASAS[n[0]]||n[0])+'</small></td>'+
   '<td>'+esc(n[5])+'<br><small>'+esc(n[6]||'documento do fornecedor não verificado')+(n[7]?' · doc. '+esc(n[7]):'')+'</small></td>'+
   '<td><small>'+esc(n[4])+'<br>'+esc(n[3])+'</small></td><td class="num">'+brl(n[8])+'</td><td>'+doc+'</td></tr>';
 }).join('')||'<tr><td colspan="6">Nenhuma nota neste filtro.</td></tr>';
 document.getElementById('bn-mais').hidden=filtradas.length<=limite;
}
function detalhe(nome,casa){
 var p=PARL.filter(function(x){return x.nome===nome&&x.casa===casa;})[0];if(!p)return;
 function lista(obj){return Object.keys(obj||{}).map(function(k){return '<li>'+esc(k)+': '+brl(obj[k])+'</li>';}).join('');}
 var top=(p.topFornecedores||[]).map(function(f){return '<li>'+esc(f.nome)+' ('+esc(f.documento||'não verificado')+'): '+brl(f.valor)+' · '+String(f.pct).replace('.',',')+'% · '+f.notas+' nota(s)</li>';}).join('');
 var decl=p.declarado!=null?'<p>Declarado pela Câmara (jan–set): '+brl(p.declarado)+' · notas lidas: '+brl(p.total)+' · diferença: '+brl(p.diferencaDeclaradoLido)+' (divergência visível, sem ajuste).</p>':'';
 document.getElementById('detalhe-parl').innerHTML='<div class="dest"><b>'+esc(p.nome)+' — '+esc(p.casaRotulo)+'</b>'+
  '<small>'+p.notas.toLocaleString('pt-BR')+' notas · '+brl(p.total)+' nas notas lidas</small>'+decl+
  '<p><strong>Categorias comuns</strong></p><ul>'+lista(p.categoriasComuns)+'</ul>'+
  '<p><strong>Tipos de despesa da Casa</strong></p><ul>'+lista(p.categoriasCasa)+'</ul>'+
  '<p><strong>Mês a mês</strong></p><ul>'+lista(p.meses)+'</ul>'+
  '<p><strong>10 maiores fornecedores</strong></p><ol>'+top+'</ol></div>';
 document.getElementById('bn-q').value=p.nome;aplicar();
}
fetch('/dados/todas_notas_cota_ms.json').then(function(r){return r.json();}).then(function(d){
 d.casas.forEach(function(c){CASAS[c.chave]=c.rotulo;});
 NOTAS=d.notas;PARL=d.parlamentares;
 opcoes('bn-casa',d.casas.map(function(c){return[c.chave,c.rotulo];}));
 opcoes('bn-cat',d.categoriasComuns.map(function(c){return[c,c];}));
 opcoes('bn-mes',Object.keys(d.meses).sort().map(function(m){return[m,m.slice(5)+'/'+m.slice(0,4)];}));
 ['bn-q','bn-casa','bn-cat','bn-mes','bn-ordem'].forEach(function(id){
  document.getElementById(id).addEventListener(id==='bn-q'?'input':'change',aplicar);});
 document.getElementById('bn-mais').addEventListener('click',function(){limite+=200;render();});
 document.querySelectorAll('[data-parl]').forEach(function(a){
  a.addEventListener('click',function(){detalhe(a.getAttribute('data-parl'),a.getAttribute('data-casa'));});});
 aplicar();
}).catch(function(){document.getElementById('bn-resumo').textContent='Não foi possível carregar as notas agora — não verificado neste momento. Tente recarregar a página.';});
})();
</script>"""


def bloco_ranking_transparencia():
    """Ranking de transparência das câmaras e prefeituras do interior (aprovado pelo dono em 16/12/2026):
    duas posições separadas, sem nota única; explicação em 2 linhas e data dos dados."""
    try:
        import ranking_transparencia as rkt
        rk = rkt.calcular()
    except Exception:
        return ""
    hoje = _hoje_cg().strftime("%d/%m/%Y")
    h = [f"<h2 id='transparencia'>Ranking de transparência</h2>"
         f"<p><b>Itens publicados</b>: quantos itens básicos o portal publica (câmara: despesas, subsídio, contratos, vereadores e, só se paga verba a vereador, as notas dessa verba; prefeitura: despesas, diárias, folha, contratos e subsídio do prefeito e do vice), em proporção dos que se aplicam.<br>"
         f"<b>Dados em dia</b>: há quantos dias está a despesa mais recente publicada. São duas listas separadas, sem nota única; empate divide a posição e portal fora do ar vai para o fim. Dados da coleta de {hoje}.</p>"]
    for tipo, pasta, nome in (("camara", "camara-municipal", "Câmaras"), ("prefeitura", "prefeitura-municipal", "Prefeituras")):
        ls = sorted(rk.get(tipo, {}).values(), key=lambda x: (x["posItens"], x["posEmDia"], x["cidade"]))
        if not ls:
            continue
        h.append(f"<details><summary>{nome} do interior ({len(ls)})</summary>" + tabela(
            ["Cidade", "#Itens publicados", "#Posição (itens)", "#Dias desde a última despesa", "#Posição (em dia)"],
            [f"<tr><td><a href='/{pasta}/{x['slug']}/'>{e(x['cidade'])}</a></td>"
             f"<td class='num'>{x['publicados']} de {x['aplicaveis']}</td><td class='num'>{x['posItens']}º</td>"
             f"<td class='num'>{'fora do ar' if x['fora'] else (x['dias'] if x['dias'] is not None else 'não verificado')}</td>"
             f"<td class='num'>{x['posEmDia']}º</td></tr>" for x in ls]) + "</details>")
    return "".join(h)


def tema_ranking_cidades():
    """13/12/2026 (item 13 aprovado pelo dono): ranking entre cidades por critério separado."""
    d = carregar("ranking_cidades.json")
    if not d.get("prefeituraPorHabitante"):
        return None
    pref, cam = d["prefeituraPorHabitante"], d["camaraPorHabitante"]
    lim, dia = d["limitesCamaras"], d["diariasPorVereador"]
    ano_d = d.get("anoDiarias", ANO)

    def tab_hab(lista, pasta, rotulo):
        return tabela(["#", "Cidade", "#População (IBGE 2024)", "#Despesa 2025 (SICONFI)", "#Por habitante"],
                      [f"<tr><td>{i + 1}</td><td><a href='/{'prefeitura-campo-grande' if x['slug'] == 'campo-grande' else pasta + '/' + x['slug']}/'>{e(x['cidade'])}</a></td>"
                       f"<td class='num'>{milhar(x['populacao']) if x['populacao'] else 'não verificado'}</td>"
                       f"<td class='num'>{brl(x['despesa2025']) if x['despesa2025'] else 'não verificado'}</td>"
                       f"<td class='num'>{brl(x['porHabitante']) if x['porHabitante'] else 'não verificado'}</td></tr>"
                       for i, x in enumerate(lista)])

    rot_res = {"confere": "confere", "sinal": "sinal de atenção", "nao_verificado": "não verificado"}
    corpo = [
        "<p>Ranking entre as cidades de MS <b>por critério separado, sem nota única</b> somando tudo: cada "
        "lista tem universo, ano e fonte escritos, e cidade sem dado aparece como <b>não verificado</b> no fim, "
        "nunca zerada. Ranking é sinal de atenção para olhar, não nota de qualidade da gestão — cidade "
        "pequena com receita própria alta, por exemplo, distorce o gasto por habitante, por isso a população "
        "fica ao lado do valor.</p>",
        kpis([(f"{brl(pref[0]['porHabitante'])}/hab", f"maior despesa de prefeitura: {pref[0]['cidade']} (2025)"),
              (f"{brl(cam[0]['porHabitante'])}/hab", f"maior despesa de câmara: {cam[0]['cidade']} (2025)"),
              (milhar(sum(1 for x in lim if x["resultado29A"] == "sinal")),
               "câmaras acima do limite do art. 29-A (sinal)"),
              (brl(dia[0]["porVereador"]), f"diárias por vereador: {dia[0]['cidade']} ({ano_d})")]),
        f"<h2>Nível 1 — Despesa da prefeitura por habitante (2025)</h2><p>Despesa liquidada do Executivo "
        f"(com os fundos) declarada ao Tesouro Nacional (SICONFI 2025) dividida pela população estimada do "
        f"IBGE para 2024. Universo: {milhar(len(pref))} cidades.</p>" + tab_hab(pref, "prefeitura-municipal", "Prefeitura"),
        f"<h2>Nível 1 — Despesa da câmara por habitante (2025)</h2><p>Mesma conta para o Legislativo "
        f"(SICONFI 2025 ÷ IBGE 2024). Universo: {milhar(len(cam))} câmaras — Campo Grande fica fora, com "
        "bases próprias.</p>" + tab_hab(cam, "camara-municipal", "Câmara"),
        "<h2>Nível 1 — Limites constitucionais da câmara (2025)</h2><p>Uso do limite do art. 29-A da "
        "Constituição (despesa total da câmara) e do art. 29-A, §1º (folha sobre o repasse), calculados do "
        f"SICONFI 2025 e da população. Universo: {milhar(len(lim))} câmaras. Acima de 100% é sinal de "
        "atenção, com a conta na página de cada câmara.</p>" + tabela(
            ["#", "Câmara", "#Uso do limite 29-A", "Resultado", "#Folha/repasse (§1º)", "Resultado"],
            [f"<tr><td>{i + 1}</td><td><a href='/camara-municipal/{x['slug']}/'>{e(x['cidade'])}</a></td>"
             f"<td class='num'>{str(x['usoLimite29A']).replace('.', ',') + '%' if x['usoLimite29A'] is not None else 'não verificado'}</td>"
             f"<td>{e(rot_res.get(x['resultado29A'], x['resultado29A'] or 'não verificado'))}</td>"
             f"<td class='num'>{str(x['usoFolhaRepasse']).replace('.', ',') + '%' if x['usoFolhaRepasse'] is not None else 'não verificado'}</td>"
             f"<td>{e(rot_res.get(x['resultadoFolha'], x['resultadoFolha'] or 'não verificado'))}</td></tr>"
             for i, x in enumerate(lim)]),
        f"<h2>Nível 2 — Diárias por vereador ({ano_d}, parcial)</h2><p>Só as {milhar(len(dia))} câmaras com "
        "portal coletado — é ranking parcial e rotulado, não das 78. Câmara sem diária separada por vereador "
        "na coleta entra como não verificado, nunca como \"gasta pouco\". A data da coleta fica ao lado "
        "(câmara fora do ar congela na última coleta que funcionou).</p>" + tabela(
            ["#", "Câmara", "#Vereadores", f"#Diárias {ano_d}", "#Por vereador", "Coletado em"],
            [f"<tr><td>{i + 1}</td><td><a href='/camara-municipal/{x['slug']}/'>{e(x['cidade'])}</a></td>"
             f"<td class='num'>{milhar(x['vereadores'])}</td>"
             f"<td class='num'>{brl(x['totalDiarias']) if x['totalDiarias'] is not None else 'não verificado'}</td>"
             f"<td class='num'>{brl(x['porVereador']) if x['porVereador'] is not None else 'não verificado'}</td>"
             f"<td>{data_br(x.get('coletadoEm'))}</td></tr>" for i, x in enumerate(dia)]),
        bloco_ranking_transparencia(),
        "<h2>O que não entra no ranking</h2><p>Subsídio de vereador: 64 das 78 câmaras estão não verificadas "
        "neste critério, então rankear seria comparar o incomparável. Pago da prefeitura por habitante pelo "
        "portal: a coleta detalhada é só da entidade principal, sem os fundos, e o recorte muda por cidade — "
        "para gasto por habitante vale o SICONFI (nível 1), que cobre todas.</p>",
        "<p class='nota'>Fontes: SICONFI/Tesouro Nacional (despesa 2025), IBGE (população estimada 2024), "
        "limites calculados pelo site a partir dessas fontes e portais das câmaras coletadas (diárias). "
        "Valores de 2025 fechados não se misturam com o ano parcial das diárias.</p>"]
    titulo = f"Ranking das cidades de MS: despesa por habitante em 2025 ({pref[0]['cidade']} lidera) | Cofre Aberto MS"
    desc = ("Despesa de prefeitura e de câmara por habitante (SICONFI 2025 ÷ IBGE 2024), limites "
            "constitucionais das câmaras e diárias por vereador, por critério separado e sem nota única.")
    return ("/ranking-das-cidades-ms/", titulo, desc,
            "Ranking das cidades de MS por critério", "".join(corpo))


def tema_shows():
    d = carregar("shows.json")
    if not d.get("shows"):
        return None
    ano, sh = d.get("ano", ANO), d["shows"]
    top = sh[0]
    cidades = [r for r in d.get("ranking", []) if r["esfera"] == "M"]
    est = next((r for r in d.get("ranking", []) if r["esfera"] == "E"), None)
    corpo = kpis([(compacto(d["valorShows"]), f"em cachês de shows em {ano}"), (milhar(d["totalShows"]), "shows contratados"),
                  (compacto(top["valor"]), f"maior cachê — {top.get('artista') or 'show'}"), (milhar(len(d.get("ranking", []))), "cidades e órgãos contratantes")])
    corpo += (f"<div class='resposta'>Em {ano}, o Governo de Mato Grosso do Sul e as prefeituras, câmaras e fundos municipais do estado contrataram "
              f"<strong>{milhar(d['totalShows'])} shows</strong>, somando <strong>{brl(d['valorShows'])}</strong> em cachês, sem licitação "
              f"(inexigibilidade para artista, permitida pela Lei 14.133/2021). O maior cachê foi de <strong>{e(top.get('artista') or 'um show')}</strong>: "
              f"{brl(top['valor'])}{', em ' + e(top['cidade']) if top.get('cidade') else ''}.</div>")
    cidx = carregar("cache_index.json") or {}  # páginas de cachê por artista (gerar_paginas_cache.py)
    art = lambda x, nome: (f"<a href='{cidx[x.get('chaveArtista')]}'>{e(nome)}</a>" if x.get("chaveArtista") in cidx else e(nome))
    corpo += ("<p><a href='/cache/'>Cachê de cada artista em MS: total pago e todos os contratos →</a></p>" if cidx else "")
    corpo += "<h2>Os maiores cachês</h2>" + tabela(["Artista", "Evento", "Cidade", "#Cachê"], [
        f"<tr><td>{art(x, x.get('artista') or x['objeto'][:80])}</td><td>{e(x.get('evento') or '—')}</td><td>{e(x.get('cidade') or '—')}</td>"
        f"<td class='num'><a href='{x['link']}' rel='nofollow noopener' target='_blank'>{brl(x['valor'])}</a></td></tr>" for x in sh[:25]])
    corpo += "<h2>Cidades que mais gastaram com shows</h2>" + tabela(["Cidade", "#Shows", "#Gasto", "#Por habitante"], [
        f"<tr><td>{e(r['nome'])}</td><td class='num'>{r['shows']}</td><td class='num'>{brl(r['valor'])}</td>"
        f"<td class='num'>{brl(r['porHabitante']) if r.get('porHabitante') else '—'}</td></tr>" for r in cidades[:20]])
    if est:
        corpo += (f"<p>O <strong>Governo do Estado</strong> (Fundação de Cultura, Fundação de Turismo e Secretaria de Turismo, Esporte e Cultura) "
                  f"contratou {milhar(est['shows'])} shows, somando {brl(est['valor'])}.</p>")
    rep = d.get("artistasEmVariosOrgaos") or []
    if rep:
        corpo += "<h2>O mesmo artista, preços diferentes</h2><p>Quanto cada órgão pagou pelo mesmo artista em " + str(ano) + ":</p>" + tabela(
            ["Artista", "#Contratações", "#Menor cachê", "#Maior cachê"],
            [f"<tr><td>{art({'chaveArtista': r.get('chave')}, r['artista'])}</td><td class='num'>{r['contratacoes']}</td><td class='num'>{brl(r['menor'])}</td><td class='num'>{brl(r['maior'])}</td></tr>" for r in rep[:15]])
    corpo += "<p>" + painel("shows", "Todos os shows, com busca por artista, cidade e evento") + "</p>"
    corpo += f"<p class='aviso'>Fonte: {e(d['fonte'])}. A Prefeitura de Campo Grande não publica essas contratações no PNCP.</p>"
    # 26/12/2026 (SEO, aprovado pelo dono em 26/12/2026): número na frente, FAQ
    nome_top = titulo_artista(top.get("artista") or "um show")
    FAQ_TEMAS["/shows-pagos-com-dinheiro-publico-ms/"] = [(f"Quanto MS gastou com shows em {ano}?",
        f"Em {ano}, o Governo de MS e as prefeituras, câmaras e fundos municipais contrataram {milhar(d['totalShows'])} shows, somando "
        f"{brl(d['valorShows'])} em cachês, sem licitação (inexigibilidade, Lei 14.133/2021). O maior cachê foi de {nome_top}: {brl(top['valor'])} "
        f"(fonte: contratos publicados no PNCP).")]
    return ("/shows-pagos-com-dinheiro-publico-ms/", f"{compacto(d['valorShows'])} em shows pagos por MS em {ano}: {milhar(d['totalShows'])} cachês",
            f"Governo de MS e prefeituras pagaram {compacto(d['valorShows'])} em {milhar(d['totalShows'])} shows em {ano}, sem licitação. "
            f"Maior cachê: {nome_top}, {compacto(top['valor'])}. Veja cada contrato.",
            f"Shows pagos com dinheiro público em MS em {ano}", corpo)


def tema_obras():
    d = carregar("obras.json")
    if not d.get("obras"):
        return None
    r = d["resumo"]
    venc = sorted((o for o in d["obras"] if "vencida" in o["marcas"]), key=lambda o: -o["diasVencida"])
    lent = sorted((o for o in d["obras"] if "lenta" in o["marcas"]), key=lambda o: -(o["valor"] or 0))
    corpo = kpis([(f"{d['comProblema']['obras']} de {d['abertas']['obras']}", "obras do Estado em andamento com sinal de atraso"),
                  (milhar(r["vencida"]["obras"]), f"com prazo vencido ({compacto(r['vencida']['valor'])})"),
                  (milhar(r["lenta"]["obras"]), f"com andamento muito lento ({compacto(r['lenta']['valor'])})"),
                  (milhar(r["dobrada"]["obras"]), "com prazo mais que dobrado por aditivos")])
    corpo += (f"<div class='resposta'>Das {d['abertas']['obras']} obras do Governo de Mato Grosso do Sul em andamento, <strong>{d['comProblema']['obras']}</strong> "
              f"têm algum sinal de atraso, somando {brl(d['comProblema']['valor'])} em contratos: {r['vencida']['obras']} com o prazo vencido sem terminar, "
              f"{r['lenta']['obras']} com andamento muito lento, {r['paralisada']['obras']} que já ficaram paralisadas e {r['dobrada']['obras']} com o prazo "
              f"mais que dobrado por aditivos. Os dados são os que o próprio Estado publica.</div>")
    fmt = lambda o: (f"<tr><td>{e(o['orgao'])} {e(o.get('numero') or '')}<br><small>{e((o.get('objeto') or '')[:140])}</small></td>"
                     f"<td>{e(o.get('municipios') or '—')}</td><td>{e(o.get('fornecedor') or '—')}</td><td class='num'>{o['executado']:.0f}%</td>"
                     f"<td class='num'>{brl(o['valor'])}</td></tr>")
    if venc:
        corpo += "<h2>Obras com o prazo vencido e longe de terminar</h2>" + tabela(["Obra", "Cidade", "Empresa", "#Executado", "#Valor"], [fmt(o) for o in venc[:20]])
    if lent:
        corpo += "<h2>Obras com andamento muito lento</h2>" + tabela(["Obra", "Cidade", "Empresa", "#Executado", "#Valor"], [fmt(o) for o in lent[:15]])
    pf = d.get("prefeitura") or {}
    if pf.get("obras"):
        par = [o for o in pf["obras"] if "paralisada" in o["marcas"]]
        corpo += (f"<h2>Prefeitura de Campo Grande</h2><p>Dos {pf['total']['obras']} contratos de obra da Prefeitura, <strong>{pf['resumo']['paralisada']['obras']} "
                  f"estão marcados como paralisados</strong> pela própria Prefeitura ({brl(pf['resumo']['paralisada']['valor'])} em contratos) e "
                  f"{pf['resumo']['vencida']['obras']} estão com a vigência vencida e menos de 90% pago. A Prefeitura não publica o percentual executado.</p>"
                  + tabela(["Obra paralisada", "Empresa", "#Valor", "#Pago"], [
                      f"<tr><td>{e((o.get('objeto') or '')[:140])}</td><td>{e(o.get('fornecedor') or '—')}</td><td class='num'>{brl(o['valorTotal'])}</td>"
                      f"<td class='num'>{o.get('pctPago') or 0:.0f}%</td></tr>" for o in par[:15]]))
    inter = d.get("interior") or {}
    if inter.get("total"):
        sinais = [o for o in inter["obras"] if o["marcas"]]
        corpo += (f"<h2>Prefeituras do interior</h2><p>Nos contratos de obra das prefeituras do interior "
                  f"publicados no PNCP ({inter['total']['obras']} contratos em {inter['total']['cidades']} cidades, "
                  f"{brl(inter['total']['valor'])}), <strong>{inter['comProblema']['obras']} têm sinal de atenção</strong> "
                  f"({brl(inter['comProblema']['valor'])}): contrato assinado há mais de um ano e nenhum empenho de "
                  f"2026 ao fornecedor naquela prefeitura. O PNCP coletado não traz situação, vigência nem percentual "
                  f"executado — isso fica <strong>não verificado</strong> e não afirmamos obra parada: pode ter "
                  f"terminado, ser paga por fundo municipal ou ser lacuna nossa. Só entra contrato cujo objeto é "
                  f"execução de obra; assessoria, aquisição de material, elaboração de projeto e locação ficam fora.</p>"
                  + tabela(["Cidade", "Obra (contrato PNCP)", "Empresa", "#Valor"], [
                      f"<tr><td>{e(o['cidade'])}</td><td>{e((o.get('objeto') or '')[:130])}<br><small>assinado em {e(o.get('assinatura') or 'não verificado')}</small></td>"
                      f"<td>{e(o.get('fornecedor') or '—')}</td><td class='num'>{brl(o['valor'])}</td></tr>" for o in sinais[:20]])
                  + barras_n([(c["nome"], c["obras"]) for c in inter["porCidade"][:12]]))
    corpo += "<h2>Cidades com mais obras atrasadas</h2>" + barras_n([(c["nome"], c["obras"]) for c in d["porCidade"][:12]])
    corpo += "<h2>Empresas com mais obras atrasadas</h2>" + barras_n([(c["nome"], c["obras"]) for c in d["porEmpresa"][:12]])
    corpo += "<p>" + painel("obras", "Todas as obras, com filtros e busca") + "</p>"
    corpo += f"<p class='aviso'>Fonte: {e(d['fonte'])}. Atraso pode ter causa justificada (chuva, desapropriação, projeto); é um ponto para perguntar ao Estado.</p>"
    return ("/obras-atrasadas-ms/", f"Obras atrasadas e paradas do Governo de MS em {ANO} | Cofre Aberto MS",
            f"{d['comProblema']['obras']} obras do Governo de MS em andamento têm sinal de atraso: prazo vencido, andamento lento, paralisação ou prazo dobrado. Veja quais, onde e quem executa.",
            "Obras atrasadas e paradas do Governo de MS", corpo)


def tema_publicidade():
    d = carregar("publicidade.json")
    if not d.get("agencias"):
        return None
    ano, tot = d.get("ano", ANO), d["estado"]["total"] + d["prefeitura"]["total"]
    corpo = kpis([(compacto(tot), f"pagos a agências de publicidade em {ano}"), (compacto(d["estado"]["total"]), "pelo Governo de MS"),
                  (compacto(d["prefeitura"]["total"]), "pela Prefeitura de Campo Grande"), (milhar(len(d["agencias"])), "agências pagas")])
    corpo += (f"<div class='resposta'>Em {ano}, o Governo de Mato Grosso do Sul pagou <strong>{brl(d['estado']['total'])}</strong> a agências de publicidade, "
              f"propaganda e marketing, e a Prefeitura de Campo Grande pagou <strong>{brl(d['prefeitura']['total'])}</strong> em serviços de publicidade e "
              f"propaganda. É o dinheiro das campanhas e anúncios oficiais em TV, rádio, internet, jornais e outdoors.</div>")
    corpo += "<h2>Quanto cada agência recebeu</h2>" + tabela(["Agência", "#Governo de MS", "#Prefeitura de CG", "#Total"], [
        f"<tr><td>{_cnpj_link(a['nome'], a.get('cnpj'))}</td><td class='num'>{brl(a['estado']) if a['estado'] else '—'}</td>"
        f"<td class='num'>{brl(a['prefeitura']) if a['prefeitura'] else '—'}</td><td class='num'>{brl(a['total'])}</td></tr>" for a in d["agencias"][:20]])
    pm = [m for m in d["prefeitura"]["porMes"] if m["valor"]]
    if pm:
        corpo += "<h2>Prefeitura de Campo Grande: publicidade mês a mês</h2>" + barras([(m["rotulo"], m["valor"]) for m in pm])
    corpo += "<p>" + painel("publicidade", "Agências, órgãos e pagamentos um a um no painel") + "</p>"
    corpo += (f"<p class='aviso'>Fontes: {e(d['estado']['fonte'])}; {e(d['prefeitura']['fonte'])}. Em ano de eleição estadual, a lei eleitoral proíbe publicidade "
              f"institucional do governo estadual nos três meses antes da eleição e limita o gasto do primeiro semestre (Lei 9.504/1997, art. 73).</p>")
    return ("/publicidade-governo-ms-prefeitura-campo-grande/", f"Quanto o Governo de MS e a Prefeitura de Campo Grande gastam com publicidade em {ano} | Cofre Aberto MS",
            f"{compacto(tot)} pagos a agências de publicidade em {ano}: {compacto(d['estado']['total'])} pelo Governo de MS e {compacto(d['prefeitura']['total'])} pela Prefeitura de CG. Veja cada agência.",
            f"Gastos com publicidade do Governo de MS e da Prefeitura de Campo Grande em {ano}", corpo)


def tema_entidades():
    d = carregar("entidades.json")
    if not d.get("entidades"):
        return None
    ano = d.get("ano", ANO)
    corpo = kpis([(compacto(d["total"]), f"pagos a entidades sem fins lucrativos em {ano}"), (compacto(d["estado"]), "pelo Governo de MS"),
                  (compacto(d["prefeitura"]), "pela Prefeitura de Campo Grande"), (compacto(d["emendas"]), "em emendas parlamentares")])
    corpo += (f"<div class='resposta'>Em {ano}, <strong>{milhar(d['quantidade'])} entidades sem fins lucrativos</strong> — hospitais filantrópicos, "
              f"Organizações Sociais que administram unidades de saúde, APAEs, fundações, institutos e associações — receberam <strong>{brl(d['total'])}</strong> "
              f"do Governo de MS, da Prefeitura de Campo Grande e de emendas parlamentares.</div>")
    corpo += "<h2>Por área de atuação</h2>" + barras([(a["area"], a["valor"]) for a in d["areas"]])
    corpo += "<h2>As entidades que mais receberam</h2>" + tabela(["Entidade", "Cidade", "#Governo de MS", "#Prefeitura de CG", "#Emendas", "#Total"], [
        f"<tr><td>{link_empresa(x['nome'], x.get('pagina'))}<br><small>{e(x['area'])}</small></td><td>{e((x.get('municipio') or '').title())}</td>"
        f"<td class='num'>{brl(x['estado']) if x['estado'] else '—'}</td><td class='num'>{brl(x['prefeitura']) if x['prefeitura'] else '—'}</td>"
        f"<td class='num'>{brl(x['emendas']) if x['emendas'] else '—'}</td><td class='num'>{brl(x['total'])}</td></tr>" for x in d["entidades"][:30]])
    em = sorted((x for x in d["entidades"] if x["emendas"]), key=lambda x: -x["emendas"])[:12]
    if em:
        corpo += "<h2>Entidades que receberam emendas parlamentares</h2>" + tabela(["Entidade", "Parlamentares", "#Emendas"], [
            f"<tr><td>{e(x['nome'])}</td><td>{e(', '.join(a for a, _ in x['autoresEmendas'][:4]))}</td><td class='num'>{brl(x['emendas'])}</td></tr>" for x in em])
    corpo += "<p>" + painel("entidades", "Todas as entidades, com dirigentes e quem pagou") + "</p>"
    c = d.get("consignacoes") or {}
    corpo += (f"<p class='aviso'>Entidade: natureza jurídica no cadastro da Receita Federal (associação, fundação privada, organização religiosa, Organização Social, "
              f"Sistema S). Ficaram fora dos totais {c.get('quantidade', 0)} associações e caixas de servidores, como a Cassems ({brl(c.get('valor', 0))}): "
              f"o que o Estado paga a elas é, em geral, o repasse de descontos em folha.</p>")
    return ("/ongs-entidades-dinheiro-publico-ms/", f"ONGs e entidades que recebem dinheiro público em MS em {ano} | Cofre Aberto MS",
            f"{compacto(d['total'])} pagos em {ano} a {milhar(d['quantidade'])} ONGs, associações, fundações e Organizações Sociais pelo Governo de MS, pela Prefeitura de CG e por emendas.",
            f"ONGs e entidades que recebem dinheiro público em MS em {ano}", corpo)


def tema_arrecadacao():
    d = carregar("receitas.json")
    ents = d.get("entes") or {}
    if not ents:
        return None
    MESES_ = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
    ano = d.get("ano", ANO)

    def ytd(e_, k):
        return sum(v.get(k) or 0 for m, v in e_["meses"].items() if m.startswith(str(ano)))

    es, cg = ents.get("estado"), ents.get("cg")
    ult = (es or cg)["ultimoMes"]
    rot = f"{MESES_[int(ult[5:]) - 1]}/{ult[:4]}"
    tot = (ytd(es, "impostos") if es else 0) + (ytd(cg, "impostos") if cg else 0)
    corpo = kpis([(compacto(tot), f"em impostos até {rot}"), (compacto(ytd(es, "impostos")) if es else "—", "Governo de MS (ICMS, IPVA, ITCD…)"),
                  (compacto(ytd(cg, "impostos")) if cg else "—", "Prefeitura de CG (IPTU, ISS, ITBI…)"), (compacto(ytd(es, "icms")) if es else "—", "só de ICMS")])
    corpo += (f"<div class='resposta'>Até {rot}, o Governo de Mato Grosso do Sul e a Prefeitura de Campo Grande arrecadaram <strong>{brl(tot)}</strong> em impostos "
              f"em {ano}, segundo os relatórios oficiais enviados ao Tesouro Nacional. No painel, o Contador da arrecadação MS mostra uma estimativa ao vivo do total no ano.</div>")
    if es:
        corpo += "<h2>Governo de MS: imposto por imposto</h2>" + tabela(["Imposto", f"#{ano} (até {rot})"], [
            f"<tr><td>{n}</td><td class='num'>{brl(ytd(es, k))}</td></tr>" for k, n in (("icms", "ICMS"), ("ipva", "IPVA"), ("itcd", "ITCD"), ("irrf", "IRRF"),
                                                                                       ("impostos", "Total de impostos"), ("fpe", "FPE (repasse da União)"))])
    if cg:
        corpo += "<h2>Prefeitura de Campo Grande: imposto por imposto</h2>" + tabela(["Imposto", f"#{ano} (até {rot})"], [
            f"<tr><td>{n}</td><td class='num'>{brl(ytd(cg, k))}</td></tr>" for k, n in (("iptu", "IPTU"), ("iss", "ISS"), ("itbi", "ITBI"), ("irrf", "IRRF"),
                                                                                       ("impostos", "Total de impostos"), ("icms", "Cota do ICMS (do Estado)"), ("fpm", "FPM (repasse da União)"))])
    if es:
        corpo += "<h2>ICMS mês a mês</h2>" + barras([(f"{MESES_[int(m[5:]) - 1][:3]}/{m[2:4]}", v.get("icms") or 0) for m, v in sorted(es["meses"].items())[-12:]])
    corpo += "<p>" + painel("arrecadacao", "Contador da arrecadação MS ao vivo e tabelas mês a mês") + "</p>"
    corpo += f"<p class='aviso'>Fonte: {e(d['fonte'])}. O Estado e a Prefeitura publicam esse relatório a cada dois meses, até 30 dias após o fim do bimestre.</p>"
    return ("/contador-da-arrecadacao-ms/", f"Contador da arrecadação MS: quanto MS e Campo Grande arrecadaram em impostos em {ano} | Cofre Aberto MS",
            f"{compacto(tot)} em impostos até {rot}: ICMS, IPVA e ITCD do Governo de MS e IPTU, ISS e ITBI de Campo Grande, mês a mês. Fonte: Tesouro Nacional.",
            f"Contador da arrecadação MS: impostos arrecadados em {ano}", corpo)


def tema_receita_municipios():
    # Plano item 3 (15/12/2026): receita de cada município (DCA/SICONFI, ano fechado).
    try:
        d = carregar("receita_municipios.json")
    except Exception:
        return None
    ms = [v for v in (d.get("municipios") or {}).values() if v.get("fpm") is not None]
    if not ms:
        return None
    ano = ms[0].get("ano")
    ms.sort(key=lambda v: -(v.get("receitaTotal") or 0))
    tot = sum(v.get("receitaTotal") or 0 for v in ms)
    corpo = kpis([(compacto(tot), f"receita total dos 79 municípios em {ano}"),
                  (compacto(sum(v.get("fpm") or 0 for v in ms)), "de FPM (União)"),
                  (compacto(sum(v.get("icms") or 0 for v in ms)), "de cota do ICMS (Estado)"),
                  (compacto(sum(v.get("ipva") or 0 for v in ms)), "de cota do IPVA (Estado)")])
    corpo += (f"<div class='resposta'>Em {ano}, as 79 prefeituras de Mato Grosso do Sul arrecadaram <strong>{brl(tot)}</strong>. "
              "A maior parte não vem de imposto da cidade: vem de repasse da União (FPM) e do Estado (cota do ICMS e do IPVA) "
              "e do FUNDEB, o fundo da educação. A tabela mostra, cidade por cidade, de onde veio o dinheiro.</div>")
    corpo += "<h2>Receita de cada município</h2>" + tabela(
        ["Município", "#Receita total", "#FPM", "#ICMS", "#IPVA", "#FUNDEB"],
        [f"<tr><td>{e(v['cidade'])}</td><td class='num'>{brl(v.get('receitaTotal') or 0)}</td>"
         f"<td class='num'>{brl(v.get('fpm') or 0)}</td><td class='num'>{brl(v.get('icms') or 0)}</td>"
         f"<td class='num'>{brl(v.get('ipva') or 0)}</td><td class='num'>{brl(v.get('fundeb') or 0)}</td></tr>" for v in ms])
    ms12 = [v for v in ms if (v.get("ultimos12m") or {}).get("receitaTotal12m") is not None]
    if ms12:
        ms12.sort(key=lambda v: -v["ultimos12m"]["receitaTotal12m"])
        def comp(v, chave):
            c = (v["ultimos12m"].get("componentes12m") or {}).get(chave)
            return brl(c) if c is not None else "não verificado"
        corpo += "<h2>Últimos 12 meses correntes</h2>" + tabela(
            ["Município", "#Receita total 12 meses", "#FPM", "#ICMS", "#IPVA", "#FUNDEB", "Até"],
            [f"<tr><td>{e(v['cidade'])}</td><td class='num'>{brl(v['ultimos12m']['receitaTotal12m'])}</td>"
             f"<td class='num'>{comp(v, 'fpm')}</td><td class='num'>{comp(v, 'icms')}</td>"
             f"<td class='num'>{comp(v, 'ipva')}</td><td class='num'>{comp(v, 'fundeb')}</td>"
             f"<td>{e(v['ultimos12m']['mesReferencia'])}</td></tr>" for v in ms12])
        corpo += ("<p class='aviso'>Receita total dos últimos 12 meses pelo RREO-Anexo 01 do SICONFI "
                  "(receitas exceto intra-orçamentárias, soma móvel dos bimestres). FPM, ICMS, IPVA e FUNDEB "
                  "vêm do Anexo 03; município que entrega o relatório simplificado só publica esse anexo no "
                  "fechamento do semestre, por isso o componente pode ter referência anterior ao total — "
                  "a coluna Até é a referência do total de cada município.</p>")
    corpo += (f"<p class='aviso'>Fonte: {e(d.get('fonte',''))}, ano de {ano} (último ano fechado; município pequeno não entrega "
              "o relatório bimestral de receita, por isso o ano fechado é a base que cobre os 79). Emendas e convênios entram "
              "na receita total como transferência; o destino de cada emenda está na página de emendas parlamentares. "
              "Valores brutos realizados, como cada prefeitura declarou ao Tesouro Nacional.</p>")
    return ("/receita-dos-municipios-ms/", f"Receita dos municípios de MS em {ano}: FPM, ICMS, IPVA e FUNDEB cidade por cidade | Cofre Aberto MS",
            f"Quanto cada uma das 79 prefeituras de MS arrecadou em {ano} e de onde veio: FPM, cota do ICMS, IPVA e FUNDEB. Fonte: Tesouro Nacional (SICONFI).",
            f"Receita dos municípios de MS em {ano}", corpo)


def tema_fiscalizacao_interior():
    # Plano itens 4-10 (15/12/2026): fiscalização do interior com dados já coletados.
    try:
        d = carregar("fiscalizacao_interior.json")
    except Exception:
        return None
    o = d.get("obras") or {}
    if not o:
        return None
    corpo = kpis([(compacto(o.get("totalPago") or 0), "pagos em obras pelas prefeituras do interior em 2026"),
                  (str(o.get("cidades") or 0), "cidades com empenho de obra"),
                  (str(len(o.get("pagoSemLiquidacao") or [])), "empenhos de obra pagos acima do liquidado")])
    corpo += "<h2>Obras: quanto cada prefeitura pagou</h2>" + tabela(
        ["Município", "#Pago em obras em 2026"],
        [f"<tr><td>{e(v['cidade'])}</td><td class='num'>{brl(v['pago'])}</td></tr>" for v in (o.get("porCidade") or [])[:30]])
    if o.get("porFornecedor"):
        corpo += "<h2>Obras: empresas que mais receberam</h2>" + tabela(
            ["Empresa", "#Pago em obras em 2026"],
            [f"<tr><td>{e(v.get('fornecedor') or '')}</td><td class='num'>{brl(v['pago'])}</td></tr>"
             for v in o["porFornecedor"]])
    if o.get("pagoSemLiquidacao"):
        corpo += "<h2>Sinal de atenção: obra paga acima do liquidado</h2>" + tabela(
            ["Município", "Empresa", "#Pago", "#Liquidado"],
            [f"<tr><td>{e(v['cidade'])}</td><td>{e(v.get('fornecedor') or '')}</td>"
             f"<td class='num'>{brl(v.get('pago') or 0)}</td><td class='num'>{brl(v.get('liquidado') or 0)}</td></tr>"
             for v in o["pagoSemLiquidacao"]])
    fo = d.get("folha") or {}
    if fo.get("porCidade"):
        corpo += "<h2>Folha das prefeituras: servidores e média por servidor</h2>" + tabela(
            ["Município", "#Servidores", "#Proventos no mês", "#Média por servidor"],
            [f"<tr><td>{e(v['cidade'])}</td><td class='num'>{v['servidores']}</td>"
             f"<td class='num'>{brl(v['proventos'])}</td><td class='num'>{brl(v['media'])}</td></tr>"
             for v in fo["porCidade"][:30]])
        corpo += f"<p class='aviso'>{e(fo.get('nota',''))}" + (
            f" Sem folha coletada nesta rodada: {e(', '.join(fo['semFolhaColetada']))} — não verificado."
            if fo.get("semFolhaColetada") else "") + "</p>"
    em = d.get("empresas") or {}
    if em.get("variasPrefeituras"):
        corpo += "<h2>Empresa que recebe de várias prefeituras</h2>" + tabela(
            ["Empresa", "#Prefeituras", "#Pago em 2026"],
            [f"<tr><td>{e(v.get('fornecedor') or '')}</td><td class='num'>{v['cidades']}</td>"
             f"<td class='num'>{brl(v['pago'])}</td></tr>" for v in em["variasPrefeituras"]])
    if em.get("situacaoNaoAtiva"):
        corpo += "<h2>Sinal de atenção: situação cadastral não ativa recebendo</h2>" + tabela(
            ["Empresa", "Situação na Receita", "#Prefeituras", "#Pago em 2026"],
            [f"<tr><td>{e(v.get('fornecedor') or '')}</td><td>{e(v.get('situacao') or '')}</td>"
             f"<td class='num'>{v['cidades']}</td><td class='num'>{brl(v['pago'])}</td></tr>"
             for v in em["situacaoNaoAtiva"]])
        corpo += f"<p class='aviso'>{e(em.get('nota',''))}</p>"
    sa = em.get("sancionadas") or {}
    if sa.get("porEmpresa"):
        corpo += "<h2>Sinal de atenção: empresa sancionada paga durante a sanção</h2>" + tabela(
            ["Empresa", "Sanção (CEIS/CNEP)", "Quem pagou no interior", "#Pago na vigência"],
            [f"<tr><td>{e(v.get('fornecedor') or '')}<br><small>{e(v['cnpj'])}</small></td>"
             f"<td>{'<br>'.join(e(s['categoria'] + ' — ' + str(s.get('orgao') or '') + ' (' + str(s.get('uf') or '') + '), ' + str(s.get('inicio') or '') + ' a ' + str(s.get('fim') or 'sem prazo') + ('; vale para o pagador' if s.get('valeParaPagador') else '; vale para outro ente')) for s in v['sancoes'])}</td>"
             f"<td>{'<br>'.join(e(o['orgao'] + ': ' + brl(o['pago'])) for o in v['orgaos'][:4])}</td>"
             f"<td class='num'>{brl(v['pago'])}</td></tr>" for v in sa["porEmpresa"]])
        corpo += f"<p class='aviso'>{e(sa.get('nota',''))}</p>"
    ms = em.get("mesmoSocio") or {}
    if ms.get("porConjunto"):
        corpo += "<h2>Mesmo sócio em várias empresas que recebem do interior</h2>" + tabela(
            ["Empresas com sócio em comum", "#Sócios em comum", "#Pago no interior em 2026"],
            [f"<tr><td>{'<br>'.join(e(x['fornecedor'] + ' (' + x['cnpj'] + '): ' + brl(x['pago'])) for x in v['empresas'])}</td>"
             f"<td class='num'>{v['sociosEmComum']}</td><td class='num'>{brl(v['total'])}</td></tr>"
             for v in ms["porConjunto"]])
        corpo += f"<p class='aviso'>{e(ms.get('nota',''))}</p>"
    pr = d.get("precos") or {}
    if pr.get("produtos"):
        corpo += "<h2>Preço fora da curva entre cidades</h2>" + tabela(
            ["Produto", "#Compras", "#Mediana em MS", "#Maior preço", "#Vezes a mediana", "Onde foi o maior"],
            [f"<tr><td>{e(v['produto'])}</td><td class='num'>{v.get('compras') or 0}</td>"
             f"<td class='num'>{brl(v['mediana'])}</td><td class='num'>{brl(v.get('maior') or 0)}</td>"
             f"<td class='num'>{str(v['razao']).replace('.', ',')}x</td><td>{e(v.get('cidadeMaior') or '')}</td></tr>"
             for v in pr["produtos"][:15]])
        corpo += (f"<p class='aviso'>{e(pr.get('nota',''))} Base de preços atualizada em "
                  f"{e(data_br(str(pr.get('atualizadoEm',''))[:10]))}: {milhar(pr.get('totalPrecos') or 0)} preços "
                  f"comparados em {pr.get('totalProdutos') or len(pr['produtos'])} produtos.</p>")
    li = d.get("limitesPrefeitura") or {}
    if li.get("porCidade"):
        corpo += "<h2>Limite de pessoal das prefeituras (54% da receita)</h2>" + tabela(
            ["Município", "#Pessoal sobre a receita", "Período declarado"],
            [f"<tr><td>{e(v['cidade'])}</td><td class='num'>{str(v['percentualRCL']).replace('.', ',')}%</td>"
             f"<td>{e(str(v.get('periodo') or ''))} de {v.get('ano') or ''}</td></tr>" for v in li["porCidade"][:20]])
        corpo += f"<p class='aviso'>{e(li.get('nota',''))}</p>"
    mn = li.get("minimos") or {}
    if mn.get("porCidade"):
        corpo += "<h2>Saúde, educação e FUNDEB: os mínimos constitucionais</h2>" + tabela(
            ["Município", "#Saúde (mín. 15%)", "#Educação (mín. 25%)", "#FUNDEB profissionais (mín. 70%)", "Referência"],
            [f"<tr><td>{e(v['cidade'])}</td><td class='num'>{str(v['saude']).replace('.', ',')}%</td>"
             f"<td class='num'>{str(v.get('educacao')).replace('.', ',')}%</td>"
             f"<td class='num'>{str(v.get('fundeb')).replace('.', ',')}%</td>"
             f"<td>{v['bimestre']}º bimestre de {v['ano']}</td></tr>" for v in mn["porCidade"]])
        corpo += f"<p class='aviso'>{e(mn.get('nota',''))}</p>"
    dv = li.get("endividamento") or {}
    if dv.get("porCidade"):
        corpo += "<h2>Endividamento das prefeituras (limite de 120% da receita)</h2>" + tabela(
            ["Município", "#Dívida líquida", "#Sobre a receita", "Período declarado"],
            [f"<tr><td>{e(v['cidade'])}</td><td class='num'>{brl(v['dcl'])}</td>"
             f"<td class='num'>{str(v.get('percentualRCL')).replace('.', ',')}%</td>"
             f"<td>{e(str(v.get('periodo') or ''))} de {v.get('ano') or ''}</td></tr>" for v in dv["porCidade"]])
        corpo += f"<p class='aviso'>{e(dv.get('nota',''))}</p>"
    em9 = d.get("emendas") or {}
    if em9.get("porMunicipio"):
        corpo += "<h2>Emenda parlamentar por município</h2>" + tabela(
            ["Município", f"#Pago em {em9.get('ano') or ''}", "Maior autor"],
            [f"<tr><td>{e(v['cidade'])}</td><td class='num'>{brl(v.get('total') or 0)}</td>"
             f"<td>{e(v.get('maiorAutor') or '')}</td></tr>" for v in em9["porMunicipio"]])
        corpo += f"<p class='aviso'>{e(em9.get('nota',''))}</p>"
    po = em9.get("ponta") or {}
    if po.get("exemplosComCodigo"):
        corpo += "<h2>Emenda até a ponta: empenho que cita o código da emenda</h2>" + tabela(
            ["Município", "Emenda", "Autor", "Empresa", "#Empenhado", "#Pago"],
            [f"<tr><td>{e(v['cidade'])}</td><td>{e(v['emenda'])}</td><td>{e(v.get('autor') or '')}</td>"
             f"<td>{e(v.get('fornecedor') or '')}</td><td class='num'>{brl(v.get('empenhado') or 0)}</td>"
             f"<td class='num'>{brl(v.get('pago') or 0)}</td></tr>" for v in po["exemplosComCodigo"]])
        corpo += (f"<p class='aviso'>{po.get('empenhosCitamEmenda')} empenhos do interior citam emenda na "
                  f"descrição ({brl(po.get('empenhado') or 0)} empenhados); só {po.get('comCodigoDaEmenda')} "
                  f"trazem o código da emenda, que são os da tabela. {brl(po.get('pagoAFundos') or 0)} das "
                  f"emendas foram pagos a fundos municipais, fora da coleta da entidade principal — a ponta "
                  f"desses fundos, pela fonte de recurso do empenho, está no bloco seguinte.</p>")
    pn = em9.get("pontaNova") or {}
    if pn.get("registros"):
        ef = pn.get("emFundos") or {}
        corpo += "<h2>Emenda até a ponta: fonte de recurso do empenho, incluindo os fundos</h2>"
        corpo += (f"<p class='aviso'>{milhar(pn['registros'])} registros da ponta em "
                  f"{pn.get('cidadesComRegistro')} cidades ({brl(pn.get('empenhado') or 0)} empenhados, "
                  f"{brl(pn.get('pago') or 0)} pagos), coletados em {e(str(pn.get('geradoEm') or '')[:10])} "
                  f"em {pn.get('cidadesOk')} de {pn.get('cidadesTotal')} prefeituras do interior. "
                  f"Nos fundos municipais: {milhar(ef.get('registros') or 0)} registros, "
                  f"{brl(ef.get('pago') or 0)} pagos. Com o código da emenda: "
                  f"{milhar(pn.get('comCodigoEmenda') or 0)}; com autor identificado pelo código: "
                  f"{milhar(pn.get('comAutorIdentificado') or 0)}. "
                  f"{milhar(pn.get('compativeisSemVinculo') or 0)} empenhos citam emenda sem código nem "
                  f"fonte de emenda: compatíveis, sem vínculo provado. {e(pn.get('nota',''))}</p>")
        if pn.get("porCidade"):
            corpo += tabela(
                ["Município", "#Registros da ponta", "#Empenhado", "#Pago"],
                [f"<tr><td>{e(v['cidade'])}</td><td class='num'>{milhar(v['registros'])}</td>"
                 f"<td class='num'>{brl(v['empenhado'])}</td><td class='num'>{brl(v['pago'])}</td></tr>"
                 for v in pn["porCidade"]])
        if pn.get("maioresRegistros"):
            corpo += "<h3>Maiores registros da ponta (quem recebeu)</h3>" + tabela(
                ["Município", "Entidade", "Quem recebeu", "Tipo de emenda", "#Empenhado", "#Pago"],
                [f"<tr><td>{e(v['cidade'])}</td><td>{e(v.get('entidade') or '')}</td>"
                 f"<td>{e(v.get('fornecedor') or '')}"
                 + (f"<br><small>{e(v['aviso'])}</small>" if v.get("aviso") else "")
                 + f"</td><td>{e(v.get('tipoEmenda') or '')}"
                 + (f"<br><small>{e(v['codigoEmenda'])} — {e(v.get('autor') or '')}</small>"
                    if v.get("codigoEmenda") else "")
                 + f"</td><td class='num'>{brl(v.get('empenhado') or 0)}</td>"
                 f"<td class='num'>{brl(v.get('pago') or 0)}</td></tr>"
                 for v in pn["maioresRegistros"]])
        if pn.get("naoVerificadas"):
            corpo += ("<p class='aviso'>Ponta não verificada nesta coleta: " + e("; ".join(
                f"{v['cidade']} ({v.get('sistema')}) — {v.get('motivo') or 'sem motivo registrado'}"
                for v in pn["naoVerificadas"])) + "</p>")
        tg = pn.get("transferegovPix") or {}
        if tg.get("planos"):
            corpo += "<h2>Emenda Pix: plano de ação e de trabalho no Transferegov</h2>"
            corpo += (f"<p class='aviso'>{milhar(tg['planos'])} planos de ação de Transferência Especial "
                      f"de MS em {em9.get('ano') or ''} ({tg.get('municipiosComPlano')} municípios), "
                      f"{brl(tg.get('valorTotal') or 0)} no total e {brl(tg.get('empenhadoFederal') or 0)} "
                      f"empenhados pela União; {milhar(tg.get('semPlanoTrabalho') or 0)} sem plano de "
                      f"trabalho publicado. Situação do plano de trabalho: "
                      + e("; ".join(f"{k}: {v}" for k, v in (tg.get("porSituacaoPlanoTrabalho") or {}).items()))
                      + f". {e(tg.get('nota',''))}</p>")
            if pn.get("maioresPlanosPix"):
                corpo += tabela(
                    ["Município", "Autor", "Emenda", "Objeto", "Plano de trabalho", "#Valor do plano"],
                    [f"<tr><td>{e(v.get('cidade') or 'Estado/beneficiário sem município casado')}</td>"
                     f"<td>{e(v.get('autor') or '')}</td><td>{e(v.get('codigoEmenda') or '')}</td>"
                     f"<td>{e(v.get('objeto') or '')}</td>"
                     f"<td>{e(v.get('situacaoPlanoTrabalho') or 'não verificado — sem plano de trabalho publicado')}</td>"
                     f"<td class='num'>{brl(v.get('valorTotal') or 0)}</td></tr>"
                     for v in pn["maioresPlanosPix"]])
    lc = d.get("licitacoes") or {}
    if lc.get("porEnte"):
        corpo += "<h2>Licitações e contratos declarados no PNCP</h2>" + tabela(
            ["Município", "Órgão", "#Contratos declarados", "#Valor declarado", "Coleta completa"],
            [f"<tr><td>{e(v['cidade'])}</td><td>{e(v['ente'])}</td><td class='num'>{v['contratos']}</td>"
             f"<td class='num'>{brl(v['valor'])}</td><td>{'sim' if v['coletaCompleta'] else 'rodízio em andamento'}</td></tr>"
             for v in lc["porEnte"]])
        if lc.get("semContratoDeclarado"):
            corpo += ("<p class='aviso'>Sem contrato declarado no PNCP nesta rodada: " +
                      e(", ".join(f"{v['ente']} de {v['cidade']}" for v in lc["semContratoDeclarado"])) +
                      " — sinal de atenção, pode ser rodízio incompleto.</p>")
        lp = lc.get("licitacoesPrefeitura") or {}
        if lp.get("porCidade"):
            corpo += (f"<h3>Licitações das prefeituras no PNCP ({lp.get('lidas')} de {lp.get('total')} prefeituras lidas)</h3>"
                      + tabela(["Município", "#Licitações e contratações diretas", "#Valor homologado declarado", "Lidas em"],
                               [f"<tr><td>{e(v['cidade'])}</td><td class='num'>{milhar(v['licitacoes'])}</td>"
                                f"<td class='num'>{brl(v['valorHomologado'])}</td><td>{e(data_br(v.get('lidasEm')))}</td></tr>"
                                for v in lp["porCidade"]]))
        if lp.get("semLeitura"):
            corpo += ("<p class='aviso'>Licitações ainda não lidas no rodízio, não verificado: " +
                      e(", ".join(lp["semLeitura"])) + ".</p>")
        corpo += f"<p class='aviso'>{e(lc.get('nota',''))}</p>"
    mu = d.get("mudancas") or {}
    if mu.get("portaisParados"):
        corpo += "<h2>Portal parado ou sem resposta</h2>" + tabela(
            ["Órgão", "Município", "Situação", "Desde"],
            [f"<tr><td>{e(v['ente'])}</td><td>{e(v.get('cidade') or '')}</td><td>{e(v['status'])}</td>"
             f"<td>{e(str(v.get('desde') or '')[:10])}</td></tr>" for v in mu["portaisParados"]])
        corpo += f"<p class='aviso'>{e(mu.get('nota',''))}</p>"
    corpo += f"<p class='aviso'>{e(o.get('nota',''))} Fonte: portais de transparência das prefeituras, coleta de {e(d.get('geradoEm',''))}.</p>"
    return ("/fiscalizacao-do-interior-ms/", "Fiscalização do interior de MS: obras pagas cidade por cidade | Cofre Aberto MS",
            "Quanto cada prefeitura do interior de MS pagou em obras em 2026 e os sinais de atenção, com fonte oficial.",
            "Fiscalização do interior de MS", corpo)


# Endereços antigos que mudaram: a página antiga continua existindo e manda o visitante para a nova (links antigos não
# quebram). Saem do sitemap e do índice dos buscadores (noindex + canonical para a nova).
REDIRECIONA = {"/auditoria/": ("/pente-fino/", "Sinais de alerta"), "/alertas-de-contratos-ms/": ("/pente-fino/", "Sinais de alerta"), "/impostometro-ms/": ("/contador-da-arrecadacao-ms/", "Contador da arrecadação MS"),
               # 28/11/2026 (SEO): a pergunta do salário de vereador foi juntada à página principal dos vereadores de CG
               "/perguntas/quanto-ganha-um-vereador-de-campo-grande/": ("/camara-municipal/campo-grande/", "Câmara Municipal de Campo Grande")}
# /cartao-corporativo-presidente/ redirecionou para /governo-ms/ de 28/11 a 02/12/2026; voltou a ser a página da Presidência


def pagina_redireciona(novo, nome):
    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Página movida para {e(nome)} | Cofre Aberto MS</title>
<meta name="robots" content="noindex, follow"><link rel="canonical" href="{SITE}{novo}">
<meta http-equiv="refresh" content="0; url={novo}">
<script>location.replace({json.dumps(novo)} + location.search + location.hash);</script>
<style>body{{font-family:system-ui,sans-serif;background:#0d0f14;color:#e8e6df;display:grid;place-items:center;min-height:100vh;margin:0;padding:16px}}a{{color:#f5c842}}</style>
</head><body><p>Esta página mudou de endereço: <a href="{novo}">{e(nome)}</a>.</p></body></html>
"""


# ---------------------------------------------------------------- páginas institucionais (termos de uso, privacidade)
ZAP = "https://wa.me/5567982095384"


def paginas_institucionais():
    termos = f"""<p>Estes termos valem para o site <b>cofreabertoms.com.br</b> (o "Cofre Aberto MS"), um projeto independente de transparência,
sem vínculo com nenhum órgão público, partido ou candidato. Ao usar o site, você concorda com eles.</p>
<h2>1. O que o site faz</h2>
<p>O Cofre Aberto MS reúne, organiza e explica dados <b>públicos</b> sobre o uso do dinheiro público em Mato Grosso do Sul, coletados
automaticamente de fontes oficiais (portais da transparência, APIs e relatórios de órgãos públicos). Cada página indica a fonte e, sempre que
possível, o link para conferir o dado na origem. A lista completa de fontes e as limitações de cada uma estão na
<a href="/metodologia.html">Metodologia</a>.</p>
<h2>2. Natureza dos dados</h2>
<ul><li>Os dados são reproduzidos <b>como os órgãos publicam</b>. Erros, atrasos ou omissões da fonte oficial podem aparecer aqui; quando sabemos, avisamos.</li>
<li>Totais, rankings, estimativas (como o Contador da arrecadação) e cruzamentos são <b>cálculos do site</b> a partir desses dados, com o método explicado na Metodologia.</li>
<li>O site <b>não substitui</b> os documentos oficiais. Para uso jurídico, administrativo ou jornalístico, confira o documento na fonte.</li></ul>
<h2>3. Sinais de atenção não são acusação</h2>
<p>A Auditoria e as abas de fiscalização apontam <b>padrões atípicos</b> definidos por regras objetivas e públicas. Um sinal de atenção
<b>não é acusação, prova ou indício de crime</b>: muitos têm explicação legal. O site não afirma que nenhuma pessoa ou empresa cometeu irregularidade.</p>
<h2>4. Correções e direito de resposta</h2>
<p>Se você encontrou um erro, ou é citado e quer contestar ou explicar um dado, escreva pelo <a href="{ZAP}" target="_blank" rel="noopener">WhatsApp (67) 98209-5384</a> ou pelo e-mail <a href="mailto:cofreabertoms@gmail.com">cofreabertoms@gmail.com</a>,
de preferência com o documento ou link da fonte oficial. Respondemos em até <b>7 dias</b>. Todo erro confirmado é corrigido e registrado na
<a href="/metodologia.html#correcoes">lista de correções</a>; explicações de quem é citado podem ser publicadas junto do dado.</p>
<h2 id="licenca">5. Uso do conteúdo e licença</h2>
<p><b>Dados:</b> as planilhas e arquivos de dados do Cofre Aberto MS estão sob a licença <a href="https://creativecommons.org/licenses/by/4.0/deed.pt-br" target="_blank" rel="noopener">Creative Commons Atribuição 4.0 (CC BY 4.0)</a>:
qualquer pessoa pode usar, copiar e adaptar, inclusive em reportagens, pesquisas e trabalhos comerciais, <b>desde que cite "Cofre Aberto MS (cofreabertoms.com.br)"</b>
e a fonte oficial. Os dados de origem são públicos e pertencem aos órgãos que os publicam; a licença vale para a compilação, a organização e as análises feitas aqui.
O formato de citação está no <a href="/press.html#citar">Kit de imprensa</a>.</p>
<p><b>Código, layout, logotipo e textos:</b> © 2026 Cofre Aberto MS, <b>todos os direitos reservados</b> (Leis 9.610/1998 e 9.609/1998). Não é permitido copiar
ou reproduzir o site ou o código, no todo ou em parte, para montar outro site sem autorização por escrito. Pedidos pelo WhatsApp (67) 98209-5384 ou pelo e-mail <a href="mailto:cofreabertoms@gmail.com">cofreabertoms@gmail.com</a>.</p>
<h2>6. Links para outros sites</h2>
<p>O site aponta para portais oficiais e outros sites. Não respondemos pelo conteúdo, pela disponibilidade nem pelas políticas desses sites.</p>
<h2>7. Responsabilidade</h2>
<p>Trabalhamos para que os dados estejam corretos e atualizados, mas não garantimos que estejam livres de erros ou disponíveis o tempo todo.
O uso das informações é de responsabilidade de quem as usa.</p>
<h2>8. Privacidade</h2>
<p>Como tratamos os dados de quem visita o site e das pessoas que aparecem nos dados públicos: veja a página <a href="/privacidade/">Privacidade e LGPD</a>.</p>
<h2>9. Alterações e lei aplicável</h2>
<p>Estes termos podem ser atualizados; a data da versão em vigor fica no topo da página. Valem as leis brasileiras, e fica eleito o foro de Campo Grande/MS.</p>"""
    priv = f"""<p>Esta página explica, em linguagem simples, como o Cofre Aberto MS trata dados pessoais, conforme a Lei Geral de Proteção de Dados
(LGPD, Lei 13.709/2018).</p>
<h2>1. Quem é o responsável</h2>
<p>O responsável pelo tratamento é o projeto Cofre Aberto MS. Pedidos sobre dados pessoais (inclusive ao encarregado) podem ser feitos pelo
<a href="{ZAP}" target="_blank" rel="noopener">WhatsApp (67) 98209-5384</a> ou pelo e-mail <a href="mailto:cofreabertoms@gmail.com">cofreabertoms@gmail.com</a>.</p>
<h2>2. Dados de quem visita o site</h2>
<ul><li>O site <b>não pede cadastro</b> e não coleta nome, e-mail ou telefone de quem visita.</li>
<li>Usamos o <b>Google Analytics</b> para contar visitas e saber quais páginas são mais úteis — <b>só se você aceitar</b> no aviso de cookies.
O endereço IP é anonimizado e nenhum dado é vendido ou usado para publicidade. Se você recusar, nenhum cookie de análise é gravado.</li>
<li>Para mudar a escolha, apague os dados deste site no seu navegador; o aviso aparece de novo.</li>
<li>O provedor que hospeda o site (GitHub Pages) pode registrar dados técnicos de acesso, como o IP, por motivos de segurança.</li></ul>
<h2>3. Dados de pessoas que aparecem no site</h2>
<p>O site mostra dados de <b>agentes públicos</b> (parlamentares, governador, secretários, magistrados, servidores), de <b>sócios e dirigentes</b>
de empresas e entidades que recebem dinheiro público e de <b>beneficiários de pagamentos públicos</b> (como diárias), tal como os órgãos publicam.</p>
<ul><li><b>De onde vêm:</b> de fontes oficiais de acesso público — portais da transparência, folhas de pagamento publicadas, cadastro de CNPJ da
Receita Federal, prestação de contas eleitorais do TSE, portais da Câmara, do Senado e da CGU.</li>
<li><b>Para quê:</b> transparência e controle social do uso do dinheiro público, a mesma finalidade pela qual os órgãos os publicam
(Lei de Acesso à Informação, Lei 12.527/2011).</li>
<li><b>Base legal:</b> dados tornados públicos pelos próprios órgãos e de acesso público (LGPD, art. 7º, §§ 3º e 4º), tratados para a
finalidade de interesse público que justificou a publicação. O Supremo Tribunal Federal decidiu que a divulgação do nome e da remuneração de
servidores públicos é legítima (Tema 483 da repercussão geral).</li></ul>
<h2>4. O que o site não publica</h2>
<ul><li><b>CPF</b> de pessoa física, nem completo nem com parte dos dígitos (desde 25/12/2026 aparece só como ***.***.***-**, mesmo
quando a fonte publica o CPF mascarado com alguns dígitos), endereço residencial, telefone ou e-mail pessoal de ninguém.</li>
<li>Dados de saúde, religião, orientação sexual, filiação sindical ou outros <b>dados sensíveis</b>, nem dados de crianças e adolescentes.</li>
<li><b>Suspeitas sem base objetiva:</b> o site não aponta parentesco por sobrenome nem faz acusações; os sinais da Auditoria seguem regras
públicas e não são acusação.</li></ul>
<h2>5. Seus direitos</h2>
<p>Se você aparece nos dados, pode pedir <b>confirmação e acesso</b> aos dados exibidos sobre você, <b>correção</b> de dado incompleto, inexato
ou desatualizado, e <b>explicação</b> sobre de onde vem cada informação. Como os dados são públicos na origem, a correção definitiva costuma
depender do órgão que os publicou; nesse caso, indicamos o caminho e registramos a divergência. Respondemos em até <b>15 dias</b>.</p>
<h2>6. Compartilhamento e guarda</h2>
<p>Não vendemos nem cedemos dados. Os dados públicos ficam disponíveis para download nos <a href="/metodologia.html#dados-abertos">dados abertos</a>,
com a mesma origem. As informações são atualizadas conforme as fontes oficiais e substituídas quando o órgão corrige ou retira a publicação.</p>
<h2>7. Alterações</h2>
<p>Esta política pode ser atualizada; a data da versão em vigor fica no topo da página.</p>"""
    return [("/termos/", "Termos de uso e aviso legal | Cofre Aberto MS",
             "Termos de uso do Cofre Aberto MS: natureza dos dados, sinais de atenção não são acusação, correções e direito de resposta, uso do conteúdo.",
             "Termos de uso e aviso legal", termos),
            ("/privacidade/", "Privacidade e LGPD | Cofre Aberto MS",
             "Como o Cofre Aberto MS trata dados pessoais (LGPD): dados de quem visita, dados públicos de agentes públicos, o que não publicamos e seus direitos.",
             "Privacidade e LGPD", priv)]

# ---------------------------------------------------------------- perguntas
def perguntas():
    out = []
    g, cg, est, fed, sen, ss, st, em = (carregar(n) for n in ("governo_ms.json", "camara_municipal.json", "deputados_estaduais_ms.json",
                                                               "deputados_federais_ms.json", "senadores_ms.json", "supersalarios.json", "stf.json",
                                                               "emendas_municipios.json"))
    pe = (g.get("primeiroEscalao") or {})
    pessoas = pe.get("pessoas") or []
    gov = next((p for p in pessoas if p["cargo"] == "GOVERNADOR"), None)
    vice = next((p for p in pessoas if p["cargo"] == "VICE-GOVERNADOR"), None)
    if gov:
        sec = [p for p in pessoas if p["cargo"] not in ("GOVERNADOR", "VICE-GOVERNADOR")]
        r = (f"O governador de Mato Grosso do Sul, {gov['nome'].title()}, recebeu {brl(gov['bruto'])} brutos e {brl(gov['liquido'])} líquidos "
             f"em {pe.get('competencia')} (fonte: folha de pagamento do Governo do Estado no Portal da Transparência; dados de {quando()}). "
             f"No ano, a soma já chega a {brl(gov.get('somaAno'))}.")
        corpo = f"<div class='resposta'>{e(r)}</div>"
        corpo += "<h2>Primeiro escalão do Governo de MS (governador, vice, secretários e ex-governadores)</h2>" + tabela(["Nome", "Cargo e órgão", "#Bruto", "#Líquido"], [
            f"<tr><td>{e(p['nome'].title())}</td><td>{e(p['cargo'])}<br><small>{e(p['orgao'])}</small></td><td class='num'>{brl(p['bruto'])}</td><td class='num'>{brl(p['liquido'])}</td></tr>"
            for p in pessoas])
        out.append(("quanto-ganha-o-governador-de-ms", "Quanto ganha o governador de MS?", r, corpo, "governo-ms",
                    f"O governador de MS recebeu {brl(gov['bruto'])} brutos em {pe.get('competencia')}. Veja o vice e os secretários. "
                    f"Fonte: folha do Governo de MS (Portal da Transparência).",
                    f"Quanto ganha o governador de MS em {ANO}: salário de {brl(gov['bruto'])} | Cofre Aberto MS"))
    vs = cg.get("vereadores") or []
    if vs:
        sal = float(vs[0].get("salarioBase") or 0)
        cota = (vs[0].get("verbaIndenizatoria") or {}).get(f"cotaAnual{ANO}") or 0
        pessoal = sum((v.get("gabinete") or {}).get("gastoPessoalMensal") or 0 for v in vs) / len(vs)
        r = (f"Um vereador de Campo Grande recebe subsídio de {brl(sal)} por mês. Além disso, cada um tem até {brl(cota)} por ano de verba indenizatória "
             f"(combustível, divulgação, assessoria) e um gabinete que custa em média {brl(pessoal)} por mês em salários de assessores.")
        corpo = f"<div class='resposta'>{e(r)}</div><h2>Quanto cada vereador já usou da verba em {ANO}</h2>" + tabela(["Vereador", "#Verba usada no ano"], [
            f"<tr><td>{link_empresa(v['nome'], url_parl('vereador', v['nome']))} "
            f"<small>{e(v.get('partido') or '')}</small></td><td class='num'>{brl((v.get('verbaIndenizatoria') or {}).get(f'gastoPago{ANO}'))}</td></tr>"
            for v in sorted(vs, key=lambda v: -((v.get('verbaIndenizatoria') or {}).get(f'gastoPago{ANO}') or 0))])
        # 28/11/2026: a resposta mora em /vereadores-campo-grande.html (a página daqui redireciona); fica só no índice /perguntas/
        VEREADOR_CG[:] = [("Quanto ganha um vereador de Campo Grande?", r)]
    ds = est.get("vereadores") or []
    if ds:
        sal = float(ds[0].get("salarioBase") or 0)
        cota = (ds[0].get("verbaIndenizatoria") or {}).get(f"cotaAnual{ANO}") or 0
        r = (f"Em {ANO}, um deputado estadual de Mato Grosso do Sul recebe subsídio bruto de {brl(sal)} por mês (fonte: ALEMS, Lei Estadual 6.016/2022; "
             f"dados de {quando()}). Cada um também pode usar até {brl(cota)} por ano "
             f"de verba indenizatória da Assembleia Legislativa (ALEMS) para despesas do mandato, com nota fiscal.")
        corpo = f"<div class='resposta'>{e(r)}</div><p><a href='/deputado-estadual/'>Veja quanto cada deputado estadual gastou →</a></p>"
        out.append(("quanto-ganha-um-deputado-estadual-de-ms", "Quanto ganha um deputado estadual de MS?", r, corpo, "deputados-estaduais",
                    f"Deputado estadual de MS recebe {brl(sal)} brutos por mês em {ANO}, mais até {brl(cota)} por ano de verba indenizatória. "
                    f"Fonte: ALEMS (Lei Estadual 6.016/2022).",
                    f"Quanto ganha um deputado estadual de MS em {ANO}: salário de {brl(sal)} | Cofre Aberto MS"))
    dfs = fed.get("deputados") or []
    if dfs:
        sal = float(dfs[0].get("salarioBase") or 0)
        media = sum(d.get("cotaGastaAno") or 0 for d in dfs) / len(dfs)
        r = (f"Em {ANO}, um deputado federal recebe salário bruto de {brl(sal)} por mês (fonte: Câmara dos Deputados, Decreto Legislativo 172/2022; "
             f"dados de {quando()}). Além disso, tem a cota parlamentar (CEAP) para despesas "
             f"do mandato; os {len(dfs)} deputados federais de MS usaram em média {brl(media)} da cota em {ANO}.")
        # nota de correção por 90 dias (27/11/2026 a 25/02/2027; corrigida em 16/12/2026: estava 28/11, dia de UTC)
        nota = ("<p class='correcao' style='font-size:.82rem;color:var(--ink-soft,#9aa0a6);border-left:3px solid var(--border,#3a3f47);padding:4px 10px;margin:8px 0 14px'>"
                "Correção em 27/11/2026: esta página publicava R$ 41.650,92, valor de 2023. O salário correto em 2026 é R$ 46.366,19 "
                "(Decreto Legislativo nº 172/2022, em vigor desde fevereiro de 2025).</p>") if HOJE.isoformat() <= "2027-02-25" else ""
        corpo = (f"<div class='resposta'>{e(r)}</div>{nota}<h2>Os {len(dfs)} deputados federais de MS e a cota usada em {ANO}</h2>" + lista_parl("federal", dfs)
                 + "<p><a href='/deputado-federal/'>Veja quanto cada deputado federal gastou →</a></p>")
        out.append(("quanto-ganha-um-deputado-federal", "Quanto ganha um deputado federal?", r, corpo, "deputados",
                    f"Deputado federal recebe {brl(sal)} brutos por mês, mais a cota parlamentar (CEAP). Os {len(dfs)} de MS usaram em média "
                    f"{compacto(media)} em {ANO}. Fonte: Câmara.",
                    f"Salário de deputado federal em {ANO}: {brl(sal)}"))
    sub_sen = st.get("subsidio") or ss.get("teto")  # stf.json saiu em 18/11/2026; o subsídio de senador é o mesmo valor do teto
    if sub_sen:
        sens = sen.get("senadores") or []
        r = (f"Em {ANO}, um senador recebe salário bruto de {brl(sub_sen)} por mês, o mesmo valor do teto do funcionalismo (fonte: Senado Federal, "
             f"Decreto Legislativo 172/2022; dados de {quando()}). "
             f"Também tem a cota para despesas do mandato (CEAPS): os {len(sens)} senadores de MS já usaram "
             f"{brl(sum(float(s.get('cotaGastaAno') or 0) for s in sens))} em {ANO}.")
        corpo = (f"<div class='resposta'>{e(r)}</div><h2>Os {len(sens)} senadores de MS e a cota usada em {ANO}</h2>" + lista_parl("senador", sens)
                 + "<p><a href='/senador/'>Veja quanto cada senador gastou →</a> · <a href='/salario-ministros-stf/'>O teto do funcionalismo em "
                 f"{ANO}</a></p>")
        out.append(("quanto-ganha-um-senador", "Quanto ganha um senador?", r, corpo, "senadores",
                    f"Senador recebe {brl(sub_sen)} brutos por mês, igual ao teto, mais a cota (CEAPS). Os {len(sens)} de MS já usaram "
                    f"{compacto(sum(float(s.get('cotaGastaAno') or 0) for s in sens))} da cota em {ANO}. Fonte: Senado Federal.",
                    f"Salário de senador em {ANO}: {brl(sub_sen)} por mês"))
    if ss.get("teto"):
        r = (f"Em MS, {milhar(ss.get('liquidoAcimaTeto') or 0)} pessoas receberam líquido acima do teto de {brl(ss['teto'])} no último mês publicado "
             f"(fonte: contracheques dos órgãos e DadosJusBr; dados de {quando()}). Supersalário é quando um servidor público recebe acima do teto "
             f"constitucional (o subsídio de ministro do STF); quase sempre isso acontece por verbas indenizatórias e outros \"penduricalhos\", "
             f"que não entram no limite.")
        corpo = (f"<div class='resposta'>{e(r)}</div>" + nota_ss_393()
                 + "<p><a href='/supersalarios-ms/'>Veja quem recebe acima do teto em MS →</a></p>")
        out.append(("o-que-e-supersalario-e-teto-constitucional", "O que é supersalário e qual é o teto do funcionalismo?", r, corpo, "supersalarios",
                    f"{milhar(ss.get('liquidoAcimaTeto') or 0)} pessoas em MS tiveram líquido acima do teto de {brl(ss['teto'])} no último mês. "
                    f"Entenda o que é supersalário e veja os órgãos. Fonte: folhas e DadosJusBr.",
                    f"Supersalário em MS: {milhar(ss.get('liquidoAcimaTeto') or 0)} acima do teto de {brl(ss['teto'])}"))
    r = ("A cota parlamentar é um valor mensal que deputados e senadores podem usar para pagar despesas do mandato — passagens, combustível, "
         "aluguel de escritório, divulgação, consultorias — com reembolso mediante nota fiscal. Na Câmara dos Deputados se chama CEAP, no Senado CEAPS, "
         "e nas Assembleias e Câmaras Municipais costuma se chamar verba indenizatória. Ela é separada do salário.")
    _cota_ms = (sum(float(d.get("cotaGastaAno") or 0) for d in (fed.get("deputados") or []) + (sen.get("senadores") or []))
                + sum((d.get("verbaIndenizatoria") or {}).get(f"gastoPago{ANO}") or 0 for d in (est.get("vereadores") or []) + (cg.get("vereadores") or [])))
    r = (r.split(". ", 1)[0] + f". Em {ANO}, os parlamentares de MS já usaram {brl(_cota_ms)} (fonte: Câmara dos Deputados, Senado, ALEMS e "
         f"Câmara de CG; dados de {quando()}). " + r.split(". ", 1)[1])
    corpo = f"<div class='resposta'>{e(r)}</div><p>No Cofre Aberto MS cada nota fiscal aparece com fornecedor, CNPJ e valor: " \
            f"<a href='/vereador/'>vereadores de CG</a>, <a href='/deputado-estadual/'>deputados estaduais</a>, <a href='/deputado-federal/'>deputados federais</a> e <a href='/senador/'>senadores</a>.</p>"
    cota_ms = (sum(float(d.get("cotaGastaAno") or 0) for d in (fed.get("deputados") or []) + (sen.get("senadores") or []))
               + sum((d.get("verbaIndenizatoria") or {}).get(f"gastoPago{ANO}") or 0 for d in (est.get("vereadores") or []) + (cg.get("vereadores") or [])))
    out.append(("o-que-e-a-cota-parlamentar", "O que é a cota parlamentar?", r, corpo, "deputados",
                f"O que é a cota parlamentar (CEAP, CEAPS, verba indenizatória). Parlamentares de MS já usaram {compacto(cota_ms)} em {ANO}. "
                f"Fonte: Câmara, Senado, ALEMS e Câmara de CG.",
                f"Cota parlamentar: {compacto(cota_ms)} gastos em MS em {ANO} | Cofre Aberto MS"))
    pix = ((em.get("pix") or {}).get("anos") or {}).get(str(em.get("ano", ANO))) or 0
    r = ("Emendas Pix (transferências especiais) são emendas parlamentares que mandam dinheiro direto para o caixa da prefeitura ou do Estado, "
         "sem convênio nem projeto definido antes. Por isso são mais rápidas e mais difíceis de fiscalizar."
         + (f" Em {em.get('ano', ANO)}, MS recebeu {brl(pix)} em Emendas Pix (fonte: Portal da Transparência da CGU; dados de {quando()})." if pix else ""))
    corpo = f"<div class='resposta'>{e(r)}</div><p><a href='/municipio/'>Veja quanto cada município de MS recebeu →</a></p>"
    ano_em = em.get("ano", ANO)
    out.append(("o-que-sao-emendas-pix", "O que são Emendas Pix?", r, corpo, "emendas",
                (f"Emendas Pix vão direto para o caixa da prefeitura, sem convênio. MS recebeu {compacto(pix)} em {ano_em}. "
                 f"Fonte: Portal da Transparência (CGU).") if pix else
                "O que são as Emendas Pix (transferências especiais), por que são difíceis de fiscalizar e quanto MS recebeu.",
                *([f"Emendas Pix: MS recebeu {compacto(pix)} em {ano_em} | Cofre Aberto MS"] if pix else [])))
    return out


MESES_FOLHA = {"janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7, "agosto": 8,
               "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}


MESES_NOME = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def valor_folha(meses_vals):
    """{mês: valor} → (texto do valor, rótulo, faixa?). Valor mais frequente quando aparece em pelo menos metade dos meses;
    senão a faixa (mín.–máx.), sem escolher um valor que a folha não confirma."""
    from collections import Counter
    vals = [round(v, 2) for v in meses_vals.values() if v and v > 0]
    if not vals:
        return None
    v, n = Counter(vals).most_common(1)[0]
    if n * 2 >= len(vals):
        return brl(v), f"valor bruto em {n} de {len(vals)} meses da folha de {ANO}", False
    return f"de {brl(min(vals))} a {brl(max(vals))}", f"valor bruto que varia mês a mês na folha de {ANO}", True


def perguntas_prefeitos():
    """10/12/2026 (aprovado pelo dono em 04/12): "Quanto ganha o prefeito de <cidade>?" com a folha da prefeitura (coleta
    prefeituras-ms). Fica de fora a prefeitura sem prefeito com valor na folha mais recente (ex.: Pedro Gomes, com R$ 0,00;
    Coxim, sem o prefeito na folha). Aviso quando a folha mais recente é antiga (Aral Moreira, agosto)."""
    out = []
    pasta = DADOS / "prefeituras"
    for arq in sorted(pasta.glob("*.json")) if pasta.exists() else []:
        c = carregar(f"prefeituras/{arq.name}") or {}
        cidade_, sl = c.get("cidade"), arq.stem
        pv = ((c.get("folha") or {}).get("prefeitoVice")) or {}
        if not cidade_ or not pv:
            continue
        meses = sorted(pv, key=lambda m: int(m))
        ult = meses[-1]
        eh_vice = lambda x: "VICE" in str(x.get("cargo") or "").upper()
        pref_ult = [x for x in pv[ult] if not eh_vice(x) and (x.get("proventos") or 0) > 0]
        if not pref_ult:
            continue  # prefeito sem valor (ou fora) da folha mais recente: não confirmado, fica de fora
        nome_pref = pref_ult[0].get("nome") or ""
        vals_p = {m: x["proventos"] for m in meses for x in pv[m] if not eh_vice(x) and x.get("nome") == nome_pref}
        vals_v = {m: x["proventos"] for m in meses for x in pv[m] if eh_vice(x)}
        vp = valor_folha(vals_p)
        if not vp:
            continue
        vv = valor_folha(vals_v)
        mes_ult = MESES_NOME[int(ult) - 1]
        coleta = data_br((c.get("ultimaAtualizacao") or "")[:10])
        fonte = f"folha de pagamento da Prefeitura Municipal de {cidade_}, portal de transparência; dados de {coleta}"
        nome_t = " ".join(w if len(w) <= 2 or w.lower() in ("da", "de", "do", "das", "dos") else w.capitalize() for w in nome_pref.lower().split())
        r = (f"Em {ANO}, o salário bruto de prefeito de {cidade_} ({nome_t}) é {vp[0]} por mês ({vp[1]}; fonte: {fonte}).")
        if vp[2]:
            r += " A folha não diz o motivo da diferença entre os meses (13º, férias ou outras verbas), então o site mostra os valores como o portal publica."
        if vv:
            r += f" O salário bruto de vice-prefeito é {vv[0]} ({vv[1]})."
        elif vals_v:
            r += " O cargo de vice-prefeito aparece na folha com R$ 0,00 (motivo não informado pela fonte)."
        aviso = ""
        mes_coleta = int((c.get("ultimaAtualizacao") or "0000-12")[5:7] or 12)
        if mes_coleta - int(ult) >= 2:  # folha com mais de um mês de atraso em relação à coleta
            aviso = (f"<p class='aviso'><b>Folha mais recente: {mes_ult}.</b> O portal da prefeitura não publicou a folha dos meses seguintes "
                     f"até a coleta de {coleta}.</p>")
        linhas = []
        for m in meses:
            p_ = next((x for x in pv[m] if not eh_vice(x)), None)
            v_ = next((x for x in pv[m] if eh_vice(x)), None)
            linhas.append(f"<tr><td>{MESES_NOME[int(m) - 1].capitalize()}</td><td class='num'>{brl(p_['proventos']) if p_ else '—'}</td>"
                          f"<td class='num'>{brl(v_['proventos']) if v_ else '—'}</td></tr>")
        corpo = (f"<div class='resposta'>{e(r)}</div>{aviso}<h2>Prefeito e vice na folha de {ANO}, mês a mês</h2>"
                 + tabela(["Mês", "#Prefeito (bruto)", "#Vice-prefeito (bruto)"], linhas)
                 + "<p>Valor bruto (proventos) de cada mês, como a folha publicada pela prefeitura traz. Pode incluir 13º, férias e "
                   "outras verbas do mês.</p>"
                 + f"<p><a href='/prefeitura-municipal/{sl}/'>Gastos da Prefeitura de {e(cidade_)} →</a> · "
                   f"<a href='/municipio/{sl}/'>{e(cidade_)}: emendas e transferências →</a></p>")
        out.append((f"quanto-ganha-o-prefeito-de-{sl}", f"Quanto ganha o prefeito de {cidade_}?", r, corpo, "pg-municipios",
                    f"Salário bruto de prefeito de {cidade_} (MS) em {ANO}: {vp[0]} por mês, segundo a folha da prefeitura. "
                    f"Fonte: portal de transparência da Prefeitura Municipal.",
                    f"Quanto ganha o prefeito de {cidade_} em {ANO}: {vp[0]} | Cofre Aberto MS"))
    return out


def perguntas_cidades():
    """04/12/2026 (SEO, aprovado pelo dono): "Quanto ganha um vereador de <cidade>?" só onde o subsídio está confirmado na folha
    da câmara (subsidioMensal com referenciaFolha, sem "não verificado"). Avisos: fonte fora do ar (folha antiga), parte dos
    vereadores sem subsídio na folha e valores diferentes entre vereadores. Devolve itens no formato de perguntas()."""
    from collections import Counter
    from gerar_paginas_municipios import slug as _slug
    st = (carregar("camaras_status.json").get("camaras") or {})
    out = []
    for arq in sorted((DADOS / "camaras").glob("*.json")):
        c = carregar(f"camaras/{arq.name}") or {}
        cidade, sl = c.get("cidade"), arq.stem
        if not cidade:
            continue
        ver = [v for v in c.get("vereadores") or [] if not v.get("exVereador")]
        conf = [v for v in ver if v.get("subsidioMensal") and v.get("referenciaFolha") and not v.get("naoVerificadoSubsidio")]
        if "subsidio" in (c.get("naoVerificado") or {}) or not conf:
            # 05/12/2026: página já publicada e folha sem subsídio confirmado nesta coleta (ex.: Bonito, folha não respondeu em
            # 04/12) — a página fica, sem valor e com "não verificado" e o motivo; nunca o valor antigo sem aviso
            if (ROOT / "perguntas" / f"quanto-ganha-um-vereador-de-{sl}").is_dir():
                coleta = data_br((c.get("ultimaAtualizacao") or "")[:10])
                mot = (c.get("naoVerificado") or {}).get("subsidio") or "não verificado: a folha publicada pela câmara não traz o subsídio dos vereadores"
                mot = mot.removeprefix("não verificado: ")
                r = (f"Não verificado na coleta de {coleta}: {mot}. O site não mostra o subsídio dos vereadores de {cidade} até a folha "
                     f"voltar a responder (fonte: portal de transparência da Câmara Municipal de {cidade}).")
                corpo = (f"<div class='resposta'>{e(r)}</div>"
                         f"<p><a href='/camara-municipal/{sl}/'>Gastos da Câmara Municipal de {e(cidade)} →</a> · "
                         f"<a href='/municipio/{sl}/'>{e(cidade)}: emendas e transferências →</a></p>")
                out.append((f"quanto-ganha-um-vereador-de-{sl}", f"Quanto ganha um vereador de {cidade}?", r, corpo, "camaras-ms",
                            f"Subsídio dos vereadores de {cidade} não verificado: a folha da Câmara não respondeu na coleta de {coleta}. "
                            f"Fonte: portal de transparência da Câmara Municipal.",
                            f"Quanto ganha um vereador de {cidade} em {ANO}? | Cofre Aberto MS", "nao_verificado"))
            continue
        cont = Counter(round(float(v["subsidioMensal"]), 2) for v in conf)
        sub, n_sub = cont.most_common(1)[0]
        outros = sorted(x for x in cont if x != sub)
        mes = conf[0]["referenciaFolha"].split("-")[-1].strip().lower()
        coleta = data_br((c.get("ultimaAtualizacao") or "")[:10])
        fonte = f"folha de {mes} da Câmara Municipal de {cidade}, portal de transparência; dados de {coleta}"
        if not outros and len(conf) == len(ver):
            r = f"Em {ANO}, cada um dos {len(ver)} vereadores de {cidade} recebe subsídio de {brl(sub)} brutos por mês (fonte: {fonte})."
        elif not outros:
            r = (f"Em {ANO}, o subsídio de vereador de {cidade} é de {brl(sub)} brutos por mês (fonte: {fonte}). {len(conf)} dos {len(ver)} "
                 f"vereadores aparecem na folha com esse valor; " + ("para o outro, a folha publicada não traz o subsídio." if len(ver) - len(conf) == 1
                 else f"para os outros {len(ver) - len(conf)}, a folha publicada não traz o subsídio."))
        elif n_sub * 2 <= len(conf):  # sem maioria: faixa, com cada valor e quantos recebem (nada de "valor do cargo")
            vals = sorted(cont.items())
            r = (f"Na folha de {mes} de {ANO}, os vereadores de {cidade} receberam de {brl(vals[0][0])} a {brl(vals[-1][0])} brutos "
                 f"(fonte: {fonte}): " + "; ".join(f"{brl(v)} para {n} vereador{'es' if n > 1 else ''}" for v, n in vals)
                 + ". A folha não diz o motivo da diferença (cargo na Mesa Diretora, 13º ou outras verbas), então o site mostra os valores como o portal publica."
                 + (f" Para {len(ver) - len(conf)} dos {len(ver)} vereadores, a folha publicada não traz o subsídio." if len(conf) < len(ver) else ""))
        else:
            r = (f"Em {ANO}, o subsídio mais comum dos vereadores de {cidade} é de {brl(sub)} brutos por mês, pago a {n_sub} dos {len(conf)} "
                 f"vereadores que aparecem na folha (fonte: {fonte}). Na mesma folha também há " + " e ".join(brl(x) for x in outros)
                 + " (a folha não diz o motivo da diferença; os valores aparecem como o portal publica)."
                 + (f" Para {len(ver) - len(conf)} dos {len(ver)} vereadores, a folha publicada não traz o subsídio." if len(conf) < len(ver) else ""))
        s = st.get(sl) or {}
        aviso = ""
        if s.get("situacao") in ("fora_do_ar", "sem_resposta"):
            aviso = (f"<p class='aviso'><b>Fonte fora do ar desde {data_br((s.get('semRespostaDesde') or '')[:10])}.</b> O portal da câmara não responde; "
                     f"o valor acima é da folha de {mes}, a última que o site conseguiu ler.</p>")
        linhas = [f"<tr><td>{e(v['nome'].title())}</td><td class='num'>{brl(v.get('subsidioMensal')) if v in conf else 'não informado na folha'}</td>"
                  f"<td class='num'>{brl(v.get(f'totalDiarias{ANO}')) if v.get(f'totalDiarias{ANO}') else '—'}</td></tr>"
                  for v in sorted(ver, key=lambda v: v["nome"])]
        corpo = (f"<div class='resposta'>{e(r)}</div>{aviso}<h2>Os vereadores de {e(cidade)} em {ANO}</h2>"
                 + tabela(["Vereador(a)", "#Subsídio mensal (folha)", f"#Diárias em {ANO}"], linhas)
                 + f"<p><a href='/camara-municipal/{sl}/'>Gastos da Câmara Municipal de {e(cidade)} →</a> · "
                   f"<a href='/municipio/{sl}/'>{e(cidade)}: emendas e transferências →</a></p>")
        faixa = n_sub * 2 <= len(conf) and outros
        valor_txt = f"de {brl(min(cont))} a {brl(max(cont))}" if faixa else brl(sub)
        out.append((f"quanto-ganha-um-vereador-de-{sl}", f"Quanto ganha um vereador de {cidade}?", r, corpo, "camaras-ms",
                    f"Vereador de {cidade} recebe {valor_txt} brutos por mês em {ANO}, segundo a folha de {mes} da Câmara. "
                    f"Fonte: portal de transparência da Câmara Municipal.",
                    f"Quanto ganha um vereador de {cidade} em {ANO}: {valor_txt} | Cofre Aberto MS"))
    return out


def main():
    temas = [t for t in (tema_apoie(), tema_termometro(), tema_votacoes(), tema_governo(), tema_prefeitura(), tema_supersalarios(), tema_teto_stf(), tema_presidencia(), tema_emendas(), tema_advocacia_consultoria(), tema_ranking_cidades(), tema_shows(), tema_obras(), tema_publicidade(), tema_entidades(), tema_arrecadacao(), tema_receita_municipios(), tema_fiscalizacao_interior(), tema_pca(), tema_gastos_tema(), tema_todas_notas()) if t]
    pergs = perguntas()
    cidades = perguntas_cidades()  # 04/12/2026: vereador de cada cidade (só subsídio confirmado na folha)
    prefeitos = perguntas_prefeitos()  # 10/12/2026: prefeito de cada cidade do interior (folha da prefeitura)
    # Apoie desligado (apoie: false em apoie-config.js): a página continua existindo, mas sai dos "Veja também" (e do sitemap, em gerar_sitemap.py)
    apoie_on = apoie_config()[0]
    TEMAS[:] = [(u, h1) for u, _, _, h1, _ in temas if apoie_on or u != "/apoie/"]
    PERGUNTAS[:] = [(f"/perguntas/{s}/", p) for s, p, *_ in pergs]
    paginas = []
    for url, tit, desc, h1, corpo in temas:
        ld = faq_ld(url, TETO_FAQ) if url == "/salario-ministros-stf/" and TETO_FAQ else (faq_ld(url, FAQ_TEMAS[url]) if FAQ_TEMAS.get(url) else None)
        paginas.append((url, pagina(url, tit, desc, h1, corpo, ld)))
    for url, tit, desc, h1, corpo in paginas_institucionais():  # não entram no "Veja também"
        html = pagina(url, tit, desc, h1, corpo).replace("com dados de fontes oficiais.", "— versão em vigor.")
        paginas.append((url, html))
    for s, p, r, corpo, aba, desc, *tit in pergs + cidades + prefeitos:
        url = f"/perguntas/{s}/"
        corpo += "<p>" + painel(aba) + "</p>"
        # regra de SEO (28/11/2026): title com o cargo + o número + o ano, quando a pergunta tem um número
        tit = tit[:1]  # o 8º item, quando há, só marca a cidade "não verificado" (fora do índice)
        paginas.append((url, pagina(url, tit[0] if tit else f"{p} ({ANO}) | Cofre Aberto MS", desc, p, corpo, faq_ld(url, [(p, r)]),
                                    migalha="<a href='/perguntas/'>Perguntas</a>")))
    idx_corpo = "<p>Respostas curtas, com números atualizados todo dia a partir de fontes oficiais.</p>" + "".join(
        f"<div class='dest'><b><a href='/perguntas/{s}/'>{e(p)}</a></b><small>{e(resumo(r))}</small>"
        f"<a class='mais' href='/perguntas/{s}/'>Ver a resposta completa →</a></div>" for s, p, r, *_ in pergs) + "".join(
        f"<div class='dest'><b><a href='/camara-municipal/campo-grande/'>{e(p)}</a></b><small>{e(resumo(r))}</small>"
        f"<a class='mais' href='/camara-municipal/campo-grande/'>Ver a resposta completa →</a></div>" for p, r in VEREADOR_CG) + ((
        "<h2>Quanto ganha um vereador no interior de MS</h2><p>Só as cidades em que o subsídio está confirmado na folha publicada pela câmara.</p>"
        "<div class='lista-cidades'>" + " · ".join(f"<a href='/perguntas/{s}/'>{e(p.replace('Quanto ganha um vereador de ', '').rstrip('?'))}</a>"
                                                  for s, p, *x in cidades if len(x) < 6) + "</div>") if cidades else "") + ((
        "<h2>Quanto ganha o prefeito no interior de MS</h2><p>Pela folha de pagamento publicada por cada prefeitura.</p>"
        "<div class='lista-cidades'>" + " · ".join(f"<a href='/perguntas/{s}/'>{e(p.replace('Quanto ganha o prefeito de ', '').rstrip('?'))}</a>"
                                                  for s, p, *_ in prefeitos) + "</div>") if prefeitos else "")
    teto = carregar("supersalarios.json").get("teto")
    sal_est = float(((carregar("deputados_estaduais_ms.json").get("vereadores") or [{}])[0]).get("salarioBase") or 0)
    tit_idx = (f"Quanto ganham deputados, senadores e governador de MS em {ANO} | Cofre Aberto MS")
    desc_idx = ((f"Deputado federal e senador ganham {brl(teto)}; deputado estadual de MS, {brl(sal_est)}. Governador, vereador de CG e mais, "
                 f"com fonte oficial.") if teto and sal_est else
                "Quanto ganha o governador de MS, um vereador de Campo Grande, um deputado, um senador; o que é a cota parlamentar e as Emendas Pix.")
    paginas.append(("/perguntas/", pagina("/perguntas/", tit_idx,
                                          desc_idx,
                                          "Perguntas frequentes sobre o dinheiro público em MS", idx_corpo,
                                          faq_ld("/perguntas/", [(p, r) for _, p, r, *_ in pergs] + VEREADOR_CG))))
    mudou = 0
    for url, html in paginas:
        html = html.replace("{RELACIONADAS}", links_relacionados(url))
        mudou += escreve_se_mudou(ROOT / url.strip("/") / "index.html", html) or 0
    for velho, (novo, nome) in REDIRECIONA.items():
        escreve_se_mudou(ROOT / velho.strip("/") / "index.html", pagina_redireciona(novo, nome))
        velho_cartao = ROOT / "cartoes" / f"tema-{velho.strip('/').replace('/', '-')}.jpg"  # cartão antigo tem o nome velho escrito
        if velho_cartao.exists():
            velho_cartao.unlink()
    # sitemap.xml: montado só por scripts/gerar_sitemap.py (passo final do robô), a partir de todas as páginas publicadas
    print(f"✅ {len(temas)} páginas de tema + {len(pergs)} perguntas + índice /perguntas/ ({mudou} alteradas)")


if __name__ == "__main__":
    main()
