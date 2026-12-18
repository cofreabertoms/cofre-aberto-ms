#!/usr/bin/env python3
"""
Cofre Aberto MS — Uma página por prefeitura do interior coletada nos sistemas Fiorilli e Betha Cloud: /prefeitura-municipal/<slug>/

Base "prefeituras-ms" (aprovada pelo dono em 03/12/2026). Para cada prefeitura de dados/prefeituras/<slug>.json
(scripts/coletar_prefeituras_ms.py):
  - empenhado, liquidado e pago no ano e os maiores fornecedores (como o portal publica; CPF mascarado);
  - folha: só totais por mês e por órgão; prefeito e vice-prefeito (agentes políticos) com nome e valores do mês;
  - diárias do ano;
  - conferência com o Tesouro Nacional (SICONFI, MSC poder 10131 = Executivo com os fundos; previdência própria 10132 à
    parte), de dados/siconfi_conferencia.json (scripts/conferir_siconfi_municipios.py --prefeituras). Indicador à parte
    (total que bate não é "conferido" no ICP). Mesmo padrão das câmaras: texto neutro, divergência sempre à vista, sem dizer
    qual número está certo. "Total igual, só a classificação muda" é divergência pela regra, com a explicação e os tipos
    de despesa que trocaram;
  - análises já feitas (config/prefeituras_analises.json), em linguagem simples.

Gera /prefeitura-municipal/<slug>/index.html e o índice /prefeitura-municipal/ (o sitemap é montado por gerar_sitemap.py).
Variáveis (só para a prévia): PREF_DADOS (pasta com prefeituras/, siconfi_conferencia.json e prefeituras_status.json) e
PREF_SAIDA (pasta de saída).
"""

import json, os, re
from pathlib import Path

from gerar_paginas_municipios import CSS_EXTRA, CSS_VOLTAR, barras, chave, tabela, voltar  # noqa: E402
import faq_municipal  # noqa: E402  perguntas frequentes (11/12/2026)
import conferencia_pncp as cpncp  # noqa: E402  indicador PNCP × portal, à parte (13/12/2026, item 2)
import caminho_dinheiro  # noqa: E402  protótipo Paranaíba + Aral Moreira (13/12/2026, item 9)
import ranking_transparencia as rkt  # noqa: E402  ranking de transparência (aprovado pelo dono em 16/12/2026)

NOTA_NOMES_16_12 = ("<p class='correcao' style='font-size:.82rem;color:var(--ink-soft,#9aa0a6);border-left:3px solid var(--border,#3a3f47);"
                    "padding:4px 10px;margin:8px 0 14px'>Correção em 16/12/2026: {txt}</p>")
NOTA_NOMES_ATE = "2027-03-16"  # nota de correção datada, 90 dias (decisão do dono de 16/12/2026)
from gerar_paginas_municipios import slug as _slug_fq  # noqa: E402
from gerar_paginas_parlamentares import (ANO, DADOS, HOJE, ROOT, RODAPE, SITE, brl, cabecalho, compacto, data_br, e,  # noqa: E402
                                         escreve_se_mudou, milhar)

DADOS_P = Path(os.environ.get("PREF_DADOS") or DADOS)
PASTA = Path(os.environ.get("PREF_SAIDA") or ROOT / "prefeitura-municipal")
CSS = """
.status{display:inline-block;font-size:.72rem;font-weight:700;border-radius:999px;padding:3px 10px;border:1px solid var(--border);margin-left:6px;vertical-align:middle}
.status.ok{color:#2dd4a0;border-color:#2dd4a04d;background:#2dd4a01a}.status.nao{color:var(--ink-soft)}.status.div{color:#f5a742;border-color:#f5a7424d;background:#f5a7421a}
.lst td:first-child a{color:var(--ink);font-weight:600}
h2.camada{border-top:2px solid var(--border);padding-top:18px;margin-top:30px}
.conf td.pos{color:#f5a742}.conf td.neg{color:#6aabf1}
.nota-p{font-size:.85rem;color:var(--ink-soft)}
"""
ELEMENTO = {"00": "sem elemento (declarado só até a modalidade)", "06": "Benefício mensal ao deficiente e ao idoso",
            "21": "Juros sobre a dívida por contrato", "22": "Outros encargos sobre a dívida por contrato",
            "70": "Rateio pela participação em consórcio público", "01":"Aposentadorias e reformas", "03": "Pensões", "04": "Contratação por tempo determinado", "05": "Outros benefícios previdenciários",
            "07": "Contribuição a entidades fechadas de previdência", "08": "Outros benefícios assistenciais do servidor",
            "11": "Vencimentos e vantagens fixas", "13": "Obrigações patronais", "14": "Diárias", "16": "Outras despesas variáveis de pessoal",
            "18": "Auxílio financeiro a estudantes", "30": "Material de consumo", "31": "Premiações", "32": "Material de distribuição gratuita",
            "33": "Passagens e locomoção", "34": "Outras despesas de pessoal (terceirização)", "35": "Consultoria",
            "36": "Serviços de terceiros — pessoa física", "37": "Locação de mão de obra", "39": "Serviços de terceiros — pessoa jurídica",
            "40": "Serviços de tecnologia da informação", "41": "Contribuições", "43": "Subvenções sociais", "46": "Auxílio-alimentação",
            "47": "Obrigações tributárias e contributivas", "48": "Outros auxílios financeiros a pessoas físicas", "49": "Auxílio-transporte",
            "51": "Obras e instalações", "52": "Equipamentos e material permanente", "61": "Aquisição de imóveis", "71": "Principal da dívida contratual",
            "91": "Sentenças judiciais", "92": "Despesas de exercícios anteriores", "93": "Indenizações e restituições",
            "96": "Ressarcimento de despesas de pessoal requisitado", "97": "Aporte para déficit atuarial do RPPS"}
MODALIDADE = {"20": "transferência à União", "22": "execução de contrato de parceria público-privada", "30": "transferência ao Estado", "31": "transferência ao Estado (fundo a fundo)",
              "50": "transferência a entidade privada sem fins lucrativos", "60": "transferência a entidade privada com fins lucrativos",
              "71": "transferência a consórcio público", "72": "execução por consórcio público", "73": "transferência a consórcio público (fundo a fundo)",
              "90": "aplicação direta", "91": "aplicação direta entre órgãos do mesmo ente (intra)", "94": "aplicação direta (transferência a entidade sem fins lucrativos)"}


def nome_natureza(n):
    n = str(n or "")
    if len(n) < 6:
        return n
    el, mod = ELEMENTO.get(n[4:6], f"elemento {n[4:6]}"), MODALIDADE.get(n[2:4], f"modalidade {n[2:4]}")
    return f"{el} · {mod} ({n[0]}.{n[1]}.{n[2:4]}.{n[4:6]})"


def sem_cpf(t):
    return re.sub(r"\d[\d.\-/ ]{7,}\d", lambda m: "•••" if len(re.sub(r"\D", "", m.group())) >= 9 else m.group(), t or "")


def jload(p, padrao=None):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return padrao if padrao is not None else {}


def mes_nome(mm):
    return ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"][int(mm) - 1]


def bloco_conf(r, rotulo, quem, analise):
    """Conferência com o Tesouro. r = resultado de conferir_siconfi_municipios.py; quem = 'da prefeitura' / 'da previdência'."""
    if not r:
        return ""
    mes = r.get("mesReferencia") or ""
    url = r.get("fonteUrl")
    link = f" <a href='{e(url)}' rel='noopener' target='_blank'>Ver a declaração no SICONFI</a>." if url else ""
    ent = r.get("entidadesSomadas") or []
    comp = ((f"<br><span class='nota-p'>No Tesouro, o Executivo inclui os fundos municipais (saúde, assistência, FUNDEB…); por isso este total é "
             f"maior que o empenhado só pela Prefeitura no resumo acima. " if quem == "da prefeitura" else "<br><span class='nota-p'>")
            + f"Do lado do site entram {len(ent)} entidade(s) do portal: {e('; '.join(x for x in ent if x))}.</span>") if ent else ""
    ana = f"<br><b>O que encontramos (análise de {data_br(analise['data'])}):</b> {e(analise['texto'])}" if analise else ""
    h = f"<h2>{e(rotulo)}</h2>"
    if r.get("resultado") == "confere":
        return (h + f"<p>Os totais empenhados por tipo de despesa, de janeiro a {e(mes)}, batem com a declaração mensal {quem} ao Tesouro "
                f"(SICONFI): {brl(r.get('totalSiconfi'))} em {r.get('naturezasConferidas')} tipos de despesa. É uma conferência de totais, "
                f"não de cada empenho.{link}{comp}</p>")
    if r.get("resultado") == "diverge":
        divs = [n for n in r.get("naturezas") or [] if abs(n.get("diferenca") or 0) >= 0.005]
        n_tot = (r.get("naturezasConferidas") or 0) + (r.get("naturezasDivergentes") or 0)
        so_classe = abs(r.get("diferencaTotal") or 0) < 0.005
        if so_classe:
            topo = (f"<b>Divergência na classificação das despesas; o total bate.</b><br>Empenhado de janeiro a {e(mes)}: "
                    f"{brl(r.get('totalSite'))} no portal e na declaração ao Tesouro (SICONFI). <b>O total bate com o Tesouro; a diferença está "
                    f"só na classificação das despesas:</b> {r.get('naturezasDivergentes')} de {n_tot} tipos de despesa aparecem com valores "
                    f"diferentes, que se compensam. O site reproduz o portal.")
        else:
            dif = r.get("diferencaTotal") or 0
            pct = abs(dif) / r["totalSiconfi"] * 100 if r.get("totalSiconfi") else None
            topo = (f"<b>Divergência entre o portal da prefeitura e a declaração ao Tesouro (SICONFI); o site reproduz o portal.</b><br>"
                    f"Empenhado de janeiro a {e(mes)}: portal {brl(r.get('totalSite'))}; declaração ao Tesouro {brl(r.get('totalSiconfi'))}; "
                    f"diferença de {brl(abs(dif))}" + ((" (menos de 0,01%)" if pct < 0.01 else f" ({pct:.2f}%)".replace(".", ",")) if pct is not None else "")
                    + f", com {r.get('naturezasDivergentes')} de {n_tot} tipos de despesa diferentes.")
        linhas = [f"<tr><td>{e(nome_natureza(n['natureza']))}</td><td class='num'>{brl(n['site'])}</td><td class='num'>{brl(n['siconfi'])}</td>"
                  f"<td class='num {'pos' if n['diferenca'] > 0 else 'neg'}'>{'+' if n['diferenca'] > 0 else '−'}{brl(abs(n['diferenca']))}</td></tr>"
                  for n in sorted(divs, key=lambda n: -abs(n["diferenca"]))[:12]]
        tab = ("<details><summary>Tipos de despesa com diferença" + (f" (os 12 maiores de {len(divs)})" if len(divs) > 12 else "") + "</summary>"
               + tabela(["Tipo de despesa", "#Portal", "#Tesouro", "#Diferença"], linhas).replace("<table>", "<table class='conf'>", 1)
               + "</details>") if linhas else ""
        return h + f"<p class='aviso'>{topo}{ana}{link}{comp}</p>{tab}"
    return h + (f"<p class='aviso'><b>Não verificado:</b> {e((r.get('motivo') or 'a conferência não foi feita').removeprefix('não verificado: '))}.</p>")


def _camada(sl):
    from gerar_paginas_municipios import slug as _slug
    cb = (jload(DADOS_P / "camada_basica.json").get("municipios") or {})
    _pn_arq = jload(DADOS_P / "pncp_entes.json")
    pn = (_pn_arq.get("municipios") or {})
    r = next((v for v in cb.values() if _slug(v.get("cidade") or "") == sl), None)
    # cobertura das licitações de prefeitura já lidas no rodízio (16/12/2026), declarada na página
    cob = _pn_arq.get("contratacoesPrefeitura") or {
        "lidas": sum(1 for k, v in pn.items() if str(k).startswith("50")
                     and ((v.get("prefeitura") or {}).get("contratacoesLidasEm"))),
        "total": sum(1 for k in pn if str(k).startswith("50"))}
    return r, (pn.get(r["ibge"]) if r else None), cob


def bloco_licitacoes_pref(pf, cob):
    """16/12/2026 (decisão do dono de 16/12/2026): licitações e contratações diretas da prefeitura
    publicadas no PNCP, espelhando o bloco da câmara. Campo próprio, ligação só pela chave exata
    do PNCP; quem o rodízio ainda não leu fica não verificado com o motivo e a cobertura."""
    lic = pf.get("contratacoes")
    lidas_em = pf.get("contratacoesLidasEm")
    cobertura = (f" Cobertura do rodízio: licitações já lidas em {cob.get('lidas')} das {cob.get('total')} "
                 "prefeituras de MS; o resto é não verificado até a leitura passar.") if cob.get("total") else ""
    if lic is None or not lidas_em:
        motivo = pf.get("erroContratacoes") or "o rodízio de leitura do PNCP ainda não passou por esta prefeitura"
        return (f"<h3>Licitações no PNCP</h3><p class='aviso'><b>Não verificado:</b> {e(motivo)}.{cobertura}</p>")
    h = (f"<h3>Licitações no PNCP</h3><p>{milhar(len(lic))} {'licitação ou contratação direta publicada' if len(lic) == 1 else 'licitações e contratações diretas publicadas'} "
         f"pela prefeitura no Portal Nacional de Contratações Públicas desde 01/01/2025 (concorrência, pregão, "
         f"dispensa, inexigibilidade e credenciamento), lidas em {data_br(lidas_em)} e relidas em rodízio a cada "
         f"14 dias.{cobertura}</p>")
    if pf.get("erroContratacoes"):
        h += (f"<p class='aviso'><b>Sinal de atenção:</b> a última tentativa de leitura falhou "
              f"({e(pf['erroContratacoes'])}); vale a lista lida em {data_br(lidas_em)}.</p>")
    if lic:
        h += tabela(["Publicação", "Modalidade", "Objeto", "#Valor estimado", "#Valor homologado", "Documento"], [
            f"<tr><td>{data_br(x.get('publicacao'))}</td><td>{e(x.get('modalidade') or '')}</td><td class='f'>{e((x.get('objeto') or '')[:160])}</td>"
            f"<td class='num'>{brl(x.get('valorEstimado')) if x.get('valorEstimado') else '—'}</td>"
            f"<td class='num'>{brl(x.get('valorHomologado')) if x.get('valorHomologado') else '—'}</td>"
            f"<td>{('<a href=' + chr(39) + e(x['link']) + chr(39) + ' target=_blank rel=noopener>PNCP ↗</a>') if x.get('link') else '—'}</td></tr>"
            for x in sorted(lic, key=lambda x: x.get("publicacao") or "", reverse=True)[:15]])
        h += (f"<p class='nota'>Mostrando as {min(15, len(lic))} mais recentes das {milhar(len(lic))} guardadas. "
              "Licitação e contrato são publicações separadas no PNCP; o site não liga uma à outra nem ao empenho "
              "sem a chave exata da fonte.</p>")
    return h


def bloco_basico_pref(sl):
    """10/12/2026 (pedido do dono): camada básica das prefeituras — prefeito e vice eleitos (TSE), despesa total e com
    pessoal (SICONFI), RGF do Executivo e contratos publicados no PNCP."""
    r, pn, cob_lic = _camada(sl)
    if not r:
        return ""
    t, sic = r.get("tse") or {}, r.get("siconfi") or {}
    h = ["<h2 class='camada'>Dados básicos (fontes nacionais)</h2><p>Para todas as prefeituras de MS, com fontes que cobrem todas as cidades: "
         "eleitos do TSE, declarações do município ao Tesouro Nacional (SICONFI) e o Portal Nacional de Contratações Públicas (PNCP). "
         "Os valores do SICONFI são os totais que o próprio município declarou; não são conferidos empenho a empenho.</p>"]
    if t.get("prefeito"):
        el = (" (" + e(t.get("eleicao") or "") + ", " + e(t.get("dataEleicao") or "") + ")") if t.get("eleicao") and "Suplementar" in (t.get("eleicao") or "") else ""
        h.append("<h3>Prefeito e vice eleitos em 2024</h3>" + tabela(["Cargo", "Nome", "Nome de urna", "Partido"], [
            f"<tr><td>{c}</td><td class='f'>{e(x['nome'])}</td><td>{e(x.get('urna') or '')}</td><td>{e(x.get('partido') or '')}</td></tr>"
            for c, x in (("Prefeito(a)", t["prefeito"]), ("Vice-prefeito(a)", t.get("vice"))) if x])
            + f"<p class='nota'>Fonte: TSE, candidaturas de 2024{el}. É o resultado da eleição; quem está no cargo hoje pode ser outra pessoa.</p>")
    a25, a26 = sic.get("ano2025") or {}, sic.get("ano2026") or {}
    p25, p26 = a25.get("prefeitura") or {}, (a26 or {}).get("prefeitura") or {}
    if p25.get("total") or p26.get("total"):
        lin = [f"<tr><td>Despesa total do Executivo (liquidada)</td><td class='num'>{brl(p25.get('total'))}</td><td class='num'>{brl(p26.get('total')) if a26 else '—'}</td></tr>",
               f"<tr><td>Despesa com pessoal (liquidada)</td><td class='num'>{brl(p25.get('pessoal'))}</td><td class='num'>{brl(p26.get('pessoal')) if a26 else '—'}</td></tr>"]
        h.append("<h3>Despesa (SICONFI)</h3>" + tabela(["", "#2025", f"#2026 até {e((a26 or {}).get('ate') or '—')}"], lin))
        rgf = ((sic.get("rgf") or {}).get("prefeitura")) or {}
        if rgf.get("dtp12m") is not None:
            h.append(f"<p>Despesa total com pessoal do Executivo nos últimos 12 meses, pelo Relatório de Gestão Fiscal ({e(rgf['periodo'])} de {rgf['ano']}): "
                     f"<b>{brl(rgf['dtp12m'])}</b>" + (f", {str(rgf['percentualRCL']).replace('.', ',')}% da receita corrente líquida (o limite da Lei de "
                     "Responsabilidade Fiscal para o Executivo municipal é 54%)" if rgf.get("percentualRCL") is not None else "")
                     + f" (<a href='{e(rgf['fonteUrl'])}' target='_blank' rel='noopener'>RGF ↗</a>).</p>")
        else:
            h.append("<p class='aviso'><b>Não verificado:</b> o Relatório de Gestão Fiscal do Executivo não está no SICONFI para 2025 nem 2026.</p>")
        h.append(f"<p class='nota'>Fonte: <a href='{e(sic.get('fonteMsc') or '')}' target='_blank' rel='noopener'>SICONFI — Matriz de Saldos Contábeis ↗</a>. "
                 "Inclui os fundos municipais (saúde, educação, assistência) declarados no Executivo.</p>")
    else:
        h.append("<p class='aviso'><b>Não verificado:</b> a declaração do município ao Tesouro (SICONFI) não traz a despesa do Executivo.</p>")
    pf = (pn or {}).get("prefeitura") or {}
    if not pn:
        h.append("<h3>Contratos no PNCP</h3><p class='aviso'><b>Não verificado:</b> o PNCP ainda não foi consultado para esta prefeitura.</p>")
    elif pf.get("erro") and not pf.get("contratos"):
        h.append(f"<h3>Contratos no PNCP</h3><p class='aviso'><b>Não verificado:</b> {e(pf['erro'])}.</p>")
    else:
        ct = pf.get("contratos") or []
        # 13/12/2026 (decisão do dono, item 1): a coleta passou a guardar TODOS os contratos da prefeitura no PNCP
        # desde 01/01/2025, sem o corte de 30 (scripts/coletar_pncp_entes.py). Enquanto o rodízio não relê esta
        # prefeitura, a lista guardada pode estar incompleta — a página declara isso, sem prometer "mais recentes".
        # Com erro na última consulta, a lista anterior preservada continua à vista, com o aviso.
        total_pncp = pf.get("totalContratos") or 0
        if ct and total_pncp > len(ct):
            corte = (f"A coleta completa de todos os contratos ainda não passou por esta prefeitura no rodízio: estão "
                     f"guardados {milhar(len(ct))} dos {milhar(total_pncp)} contratos, e a lista abaixo mostra "
                     f"{min(15, len(ct))} dos guardados, dos mais novos para os mais antigos — não é a lista completa "
                     f"nem a dos mais recentes. Todos estão no PNCP, no link abaixo:")
        elif ct:
            corte = f"Todos estão guardados pelo site; os {min(15, len(ct))} mais recentes:"
        else:
            corte = ""
        if pf.get("erro"):
            corte = f"<b>Sinal de atenção:</b> a última consulta ao PNCP falhou ({e(pf['erro'])}); vale a lista guardada antes. " + corte
        h.append(f"<h3>Contratos no PNCP</h3><p>{milhar(total_pncp)} contratos publicados pela prefeitura no Portal Nacional de "
                 f"Contratações Públicas desde 01/01/2025.{' ' + corte if corte else ''}</p>" + (tabela(["Assinatura", "Fornecedor", "Objeto", "#Valor", "Documento"], [
                     f"<tr><td>{data_br(x.get('assinatura'))}</td><td class='f'>{e(x.get('fornecedor') or '')}</td><td class='f'>{e((x.get('objeto') or '')[:160])}</td>"
                     f"<td class='num'>{brl(x.get('valor'))}</td><td>{('<a href=' + chr(39) + e(x['link']) + chr(39) + ' target=_blank rel=noopener>PNCP ↗</a>') if x.get('link') else '—'}</td></tr>"
                     for x in ct[:15]]) if ct else "")
                 + f"<p><a href='https://pncp.gov.br/app/contratos?q=&cnpjOrgao={e(pf.get('cnpj') or '')}' target='_blank' rel='noopener'>Todos os contratos no PNCP ↗</a></p>")
        # 13/12/2026 (item 2 aprovado pelo dono): indicador à parte, visível por cidade, sem mudar a nota do ICP
        _emp, _atu = cpncp.empenhos_do_portal("prefeitura", r.get("cidade"))
        _ind = cpncp.indicador_cidade("prefeitura", pn, _emp, _atu, HOJE)
        h.append(f"<p class='aviso'><b>Conferência com o PNCP (indicador à parte):</b> {e(cpncp.texto_indicador(_ind, milhar))}</p>")
        if _ind.get("divergenciasProvadas"):
            # 13/12/2026 (item 3 aprovado pelo dono): divergência provada = problema na fonte, visível, sem teto
            h.append("<p class='aviso'><b>Problema na fonte — divergência provada entre o portal e o PNCP.</b> "
                     "É o mesmo empenho nas duas publicações da própria prefeitura, com valores diferentes; o site "
                     "mostra os dois números, sem dizer qual está certo (sinal de atenção). Não conta como registro "
                     "conferido no ICP e não dispara o teto de divergência.</p>"
                     + tabela(["Empenho", "Fornecedor", "#Valor no PNCP", "#Valor no portal", "Documento"],
                              cpncp.linhas_divergencias(_ind, e, brl)))
    h.append(bloco_licitacoes_pref(pf, cob_lic))
    return "".join(h)


def bloco_notas(d):
    """13/12/2026 (pedido do dono, a partir de Aral Moreira): notas fiscais das liquidações por fornecedor, itemizadas,
    com a conferência notas × liquidações e as divergências à vista (scripts/prefeituras_notas.py)."""
    nf = d.get("notasFiscais") or {}
    lista = nf.get("lista") or []
    if not lista:
        return ""
    import prefeituras_notas as pnotas
    cob, divs = nf.get("cobertura") or {}, nf.get("divergencias") or []
    pct = lambda v: (f"{v * 100:.1f}%".replace(".", ",") if isinstance(v, (int, float)) else "—")  # noqa: E731
    h = [f"<h2>Notas fiscais por fornecedor em {ANO}</h2><p>O portal da prefeitura vincula notas fiscais às liquidações dos empenhos. "
         f"Foram coletadas <b>{milhar(nf.get('quantidade') or 0)} notas</b>, somando <b>{brl(nf.get('total'))}</b>, de todas as entidades do "
         f"Executivo no portal (prefeitura e fundos). É {pct(cob.get('notasSobreLiquidado'))} do liquidado ({brl(cob.get('liquidadoEntidades'))}) "
         f"e {pct(cob.get('notasSobrePago'))} do pago ({brl(cob.get('pagoEntidades'))}) dessas entidades: folha, encargos, diárias, sentenças e "
         "transferências normalmente não têm nota fiscal vinculada, então a soma das notas não é o gasto inteiro. "
         f"Dos {milhar(cob.get('empenhosLiquidadosConsultados') or 0)} empenhos liquidados consultados, "
         f"{milhar(cob.get('empenhosComNota') or 0)} têm nota vinculada.</p>"]
    ents = nf.get("entidades") or []
    if len(ents) > 1:
        h.append(tabela(["Entidade", "#Empenhos liquidados", "#Com nota", "#Notas", "#Total das notas", "#Liquidado"], [
            f"<tr><td>{e(x.get('nome') or '')}</td><td class='num'>{milhar(x.get('empenhosLiquidados') or 0)}</td>"
            f"<td class='num'>{milhar(x.get('empenhosComNota') or 0)}</td><td class='num'>{milhar(x.get('notas') or 0)}</td>"
            f"<td class='num'>{brl(x.get('totalNotas'))}</td><td class='num'>{brl(x.get('liquidado'))}</td></tr>" for x in ents]))
    forn = pnotas.por_fornecedor(lista)
    h.append("<h3>Maiores fornecedores em notas fiscais</h3>" + barras([(f, tot) for f, _doc, _q, tot, _ns in forn[:10]]))
    if divs:
        h.append(f"<p class='aviso'><b>Sinal de atenção — divergência entre notas e liquidações.</b> Em {milhar(len(divs))} empenho(s), a soma das "
                 "notas vinculadas difere da soma das liquidações (ou a consulta não respondeu). O site mostra os dois números, sem dizer qual "
                 "está certo; pode ser nota lançada a mais ou a menos no portal, liquidação sem a nota vinculada ou erro nosso de leitura.</p>"
                 + tabela(["Entidade", "Empenho", "Fornecedor", "#Soma das notas", "#Soma das liquidações", "#Liquidado (listagem)", "Motivo"], [
                     f"<tr><td>{e(x.get('entidade') or '')}</td><td>{e(x.get('empenho') or '')}/{e(x.get('tipo') or '')}</td>"
                     f"<td class='f'>{e(sem_cpf(x.get('fornecedor')))}</td><td class='num'>{brl(x.get('somaNotas'))}</td>"
                     f"<td class='num'>{brl(x.get('somaLiquidacoes'))}</td><td class='num'>{brl(x.get('liquidadoListagem'))}</td>"
                     f"<td>{e(x.get('motivo') or '')}</td></tr>" for x in divs[:20]])
                 + (f"<p class='nota-p'>Mostrando as 20 maiores de {milhar(len(divs))} divergências; todas estão no arquivo de dados da prefeitura.</p>"
                    if len(divs) > 20 else ""))
    base = nf.get("portalBase") or ""
    def link_fonte(n):
        if not base:
            return "—"
        u = pnotas.url_notas(base, nf.get("ano") or ANO, n.get("entidadeCodigo"), n.get("empenho"),
                             n.get("tipoEmpenho") or "OR", n.get("liquidacao"))
        return f"<a href='{e(u)}' target='_blank' rel='noopener'>portal ↗</a>"
    neg = [n for n in lista if (n.get("valor") or 0) < 0]
    h.append("<h3>Notas uma a uma, por fornecedor</h3><p>Clique no fornecedor para abrir as notas dele. A coluna \"Fonte\" abre a consulta "
             "oficial do portal da prefeitura com as notas daquela liquidação."
             + (f" {milhar(len(neg))} nota(s) têm valor negativo no portal (estorno/cancelamento da nota, como a fonte publica) e entram na soma assim."
                if neg else "") + "</p>")
    for f, doc, q, tot, ns in forn:
        linhas = [f"<tr><td>{data_br(n.get('data'))}</td><td>{e(n.get('nota') or '—')}</td><td class='num'>{brl(n.get('valor'))}</td>"
                  f"<td>{e(n.get('entidade') or '')}</td><td>{e(n.get('empenho') or '')}/{e(n.get('tipoEmpenho') or '')} · liq. {e(n.get('liquidacao') or '')}</td>"
                  f"<td>{link_fonte(n)}</td></tr>" for n in ns]
        h.append(f"<details><summary>{e(sem_cpf(f))}" + (f" ({e(doc)})" if doc else "")
                 + f" — {milhar(q)} nota(s), {brl(tot)}</summary>"
                 + tabela(["Data", "Nota", "#Valor", "Entidade", "Empenho", "Fonte"], linhas) + "</details>")
    return "".join(h)


def bloco_contratos_portal(d):
    """14/12/2026 (piloto Betha Dourados): contratos assinados no ano no portal da prefeitura/câmara,
    sem o fiscal do contrato (servidor comum). O PNCP continua no bloco de dados básicos."""
    ct = d.get("contratos") or {}
    lista = ct.get("lista") or []
    if not lista:
        return ""
    return (f"<h2>Contratos no portal em {ANO}</h2><p>{milhar(ct.get('quantidade') or len(lista))} contratos "
            f"assinados em {ANO} publicados no portal de transparência. Os 15 mais recentes:</p>"
            + tabela(["Assinatura", "Contratado", "Objeto", "#Valor final", "Situação"], [
                f"<tr><td>{data_br(x.get('assinatura'))}</td><td class='f'>{e(sem_cpf(x.get('contratado')))}"
                + (f"<small>{e(x['documento'])}</small>" if x.get("documento") else "")
                + f"</td><td class='f'>{e(sem_cpf((x.get('objeto') or '')[:160]))}</td>"
                f"<td class='num'>{brl(x.get('valorFinal'))}</td><td>{e(x.get('situacao') or '—')}</td></tr>"
                for x in lista[:15]]))


def bloco_notas_recebidas(d):
    """14/12/2026 (piloto Betha Dourados): notas fiscais recebidas que o portal publica, com link do
    documento. Sem vínculo com empenho/liquidação nesta consulta — nenhum vínculo é inventado."""
    nf = d.get("notasFiscaisRecebidas") or {}
    lista = nf.get("lista") or []
    if not lista:
        return ""
    por_forn = {}
    for n in lista:
        k = sem_cpf(n.get("emitente")) or "—"
        f = por_forn.setdefault(k, {"q": 0, "total": 0.0, "notas": []})
        f["q"] += 1
        f["total"] = round(f["total"] + (n.get("valor") or 0), 2)
        f["notas"].append(n)
    h = [f"<h2>Notas fiscais recebidas em {ANO}</h2><p>O portal da prefeitura publica as notas fiscais "
         f"recebidas: <b>{milhar(nf.get('quantidade') or len(lista))} notas</b> de {ANO}, somando "
         f"<b>{brl(nf.get('total'))}</b>. A consulta não vincula cada nota ao empenho ou à liquidação, e a "
         f"cobertura não é conferida (<b>não verificado</b>); a nota mais recente publicada é de "
         f"{data_br(lista[0].get('data'))}. Clique no fornecedor para abrir as notas dele, com o documento.</p>"]
    for forn, f in sorted(por_forn.items(), key=lambda kv: -kv[1]["total"]):
        linhas = [f"<tr><td>{data_br(n.get('data'))}</td><td>{e(n.get('numero') or '—')}</td>"
                  f"<td class='num'>{brl(n.get('valor'))}</td><td>{e(n.get('status') or '—')}</td>"
                  f"<td>{('<a href=' + chr(39) + e(n['link']) + chr(39) + ' target=_blank rel=noopener>documento ↗</a>') if n.get('link') else '—'}</td></tr>"
                  for n in f["notas"]]
        h.append(f"<details><summary>{e(forn)} — {milhar(f['q'])} nota(s), {brl(f['total'])}</summary>"
                 + tabela(["Data", "Nota", "#Valor", "Situação", "Documento"], linhas) + "</details>")
    return "".join(h)


def _faq(sl, nome):
    cb = next((v for v in (jload(DADOS_P / "camada_basica.json").get("municipios") or {}).values() if _slug_fq(v.get("cidade") or "") == sl), None)
    pn = (jload(DADOS_P / "pncp_entes.json").get("municipios") or {}).get((cb or {}).get("ibge")) if cb else None
    from gerar_paginas_agentes import salario_prefeito
    sal = salario_prefeito(sl)
    return faq_municipal.prefeitura(nome, cb, sal[0] if sal else None, f"{sal[1]} de {ANO}" if sal else None, pn)


def _motivo_faltante(sl):
    try:
        m = json.load(open(ROOT / "config/motivos_faltantes.json"))["prefeituras"].get(sl)
    except Exception:
        m = None
    return (m[:1].upper() + m[1:] + ".") if m else ("Não verificado: o site ainda não coleta o portal de "
            "transparência desta prefeitura; falta confirmar a entidade pelo nome e IBGE antes de coletar.")


def pagina_basica(sl, r):
    """Página de prefeitura sem coleta detalhada: só a camada básica, com o aviso do que falta e por quê."""
    nome = r["cidade"]
    faq_html, faq_ld = _faq(sl, nome)
    url = f"/prefeitura-municipal/{sl}/"
    sic = (r.get("siconfi") or {}).get("ano2025") or {}
    tot = (sic.get("prefeitura") or {}).get("total")
    resumo = (f"Prefeitura de {nome} (MS): " + (f"{compacto(tot)} de despesa em 2025 (SICONFI), " if tot else "") +
              "prefeito e vice eleitos (TSE) e contratos no PNCP.")
    corpo = f"""{voltar("/prefeitura-municipal/")}
<p class="breadcrumb"><a href="/">Início</a> / <a href="/prefeitura-municipal/">Prefeituras de MS</a> / {e(nome)} · <a href="/primeiro-escalao-prefeituras/">Primeiro escalão</a></p>
<article><h1>Prefeitura de {e(nome)}</h1>
<p class="cargo" style="margin-bottom:16px">{e(resumo)}</p>
{bloco_basico_pref(sl)}
<h2 class='camada'>Dados detalhados (portal da prefeitura)</h2><p>{e(_motivo_faltante(sl))} Por isso
não há empenho a empenho, folha nem diárias nesta página — não é zero, é falta de publicação coletável. Quem quiser pode pedir à prefeitura pela Lei de Acesso à Informação (e-SIC).</p>
<p style="margin-top:18px"><a href="/camara-municipal/{sl}/">Câmara Municipal de {e(nome)} →</a> · <a href="/municipio/{sl}/">emendas e transferências da União →</a></p>
{faq_html}
</article>"""
    org = {"@type": "GovernmentOrganization", "name": f"Prefeitura Municipal de {nome}", "url": SITE + url, "areaServed": {"@type": "City", "name": f"{nome} (MS)"}}
    jsonld = {"@context": "https://schema.org", "@graph": [org] + ([faq_ld] if faq_ld else [])}
    titulo = f"Prefeitura de {nome} (MS): " + (f"{compacto(tot)} de despesa em 2025" if tot else "dados básicos") + " | Cofre Aberto MS"
    if ("[servidor]" in corpo or "[pessoa]" in corpo) and str(HOJE) <= NOTA_NOMES_ATE:
        corpo = corpo.replace("</article>", NOTA_NOMES_16_12.format(txt="nomes de servidores que apareciam na descrição de empenhos ou como "
                              "favorecido de diárias foram trocados por [servidor] e, nas descrições, nomes de outras pessoas físicas (pacientes, "
                              "beneficiários, alunos, requerentes) por [pessoa]; valores e datas não mudaram.") + "</article>", 1)
    html = cabecalho(titulo, resumo[:300], url, None, jsonld, tipo="website").replace("</style>", CSS_EXTRA + CSS_VOLTAR + CSS + faq_municipal.CSS + "</style>", 1) + corpo + RODAPE
    return {"slug": sl, "nome": nome, "html": html, "basica": True}


def pagina(sl, d, conf, rpps, st, analises):
    nome = d["cidade"]
    faq_html, faq_ld = _faq(sl, nome)
    url = f"/prefeitura-municipal/{sl}/"
    de = d.get("despesas") or {}
    di = d.get("diarias") or {}
    fo = d.get("folha") or {}
    pm = fo.get("porMes") or {}
    ult = max(pm) if pm else None
    itens = []
    if de.get("totalEmpenhado"):
        itens.append((brl(de["totalEmpenhado"]), f"empenhados pela Prefeitura em {ANO}, sem os fundos ({milhar(de.get('empenhos') or 0)} empenhos)"))
    if de.get("totalPago"):
        itens.append((brl(de["totalPago"]), f"pagos em {ANO}"))
    if ult:
        itens.append((milhar(pm[ult]["servidores"]), f"pessoas na folha de {mes_nome(ult)}"))
        itens.append((brl(pm[ult]["proventos"]), f"folha bruta de {mes_nome(ult)}"))
    if di.get("quantidade"):
        itens.append((brl(di["total"]), f"em diárias em {ANO} ({milhar(di['quantidade'])} diárias)"))
    blocos = ["<div class='resumo-grid'>" + "".join(
        f"<div class='resumo-item'><div class='resumo-val'>{e(v)}</div><div class='resumo-label'>{e(l)}</div></div>" for v, l in itens) + "</div>"]
    sit, desde = (st or {}).get("situacao"), data_br(((st or {}).get("semRespostaDesde") or "")[:10])
    if sit == "fora_do_ar":
        blocos.append(f"<p class='aviso'><b>Fonte fora do ar desde {desde}.</b> O portal da prefeitura não responde há {st.get('diasSemResposta')} "
                      "dias seguidos. O robô tenta de novo a cada coleta. Os números abaixo são da última coleta que funcionou.</p>")
    elif sit == "sem_resposta":
        blocos.append(f"<p class='aviso'><b>Sem resposta desde {desde}.</b> O portal da prefeitura não respondeu na última coleta. Se continuar "
                      "assim por 7 dias seguidos, passa a constar como fonte fora do ar. Os números abaixo são da última coleta que funcionou.</p>")
    nv = dict(d.get("naoVerificado") or {})
    # 14/12/2026 (Bloco 1): silêncio não é dado — contrato/licitação do portal que o coletor
    # não traz entra como "não verificado" com o motivo (o PNCP segue no bloco de dados básicos)
    if not ((d.get("contratos") or {}).get("lista")) and "contratos" not in nv:
        nv["contratos"] = (f"não verificado: a coleta do portal ({d.get('sistema') or 'sistema do portal'}) não "
                           "trouxe a lista de contratos assinados no ano nesta rodada; os contratos publicados "
                           "no PNCP estão no bloco de dados básicos")
    if "licitacoes" not in nv:
        # 16/12/2026: as contratações da prefeitura no PNCP passaram a ser coletadas em rodízio
        nv["licitacoes"] = ("não verificado: as licitações do portal da prefeitura não são coletadas separadamente; "
                            "as licitações e contratações diretas publicadas no PNCP estão no bloco de dados "
                            "básicos, com a cobertura do rodízio declarada")
    if nv:
        rot = {"folha": "Folha de pagamento", "diarias": "Diárias", "despesas": "Despesas", "notasFiscais": "Notas fiscais",
               "contratos": "Contratos no portal", "licitacoes": "Licitações no portal",
               "primeiroEscalao": "Primeiro escalão", "prefeitoVice": "Primeiro escalão"}
        blocos.append("<p class='aviso'><b>Não verificado</b><br>" + "<br>".join(
            f"{e(rot.get(k, k))}: {e(str(v).removeprefix('não verificado: '))}." for k, v in nv.items()) + "</p>")
    basico = bloco_basico_pref(sl)
    if basico:  # 10/12/2026: camada básica primeiro; o resto vem do portal da prefeitura
        blocos = [basico, "<h2 class='camada'>Dados detalhados (portal da prefeitura)</h2>"] + blocos
    blocos.append(bloco_conf(conf, "Conferência com o Tesouro Nacional", "da prefeitura", analises.get(f"prefeitura:{sl}")))
    if rpps:
        blocos.append(bloco_conf(rpps, "Previdência própria × Tesouro Nacional", "da previdência municipal", analises.get(f"rpps:{sl}")))
    esc_meses = fo.get("primeiroEscalao") or fo.get("prefeitoVice") or {}
    ult_esc = max(esc_meses) if esc_meses else ult
    pv = esc_meses.get(ult_esc) if ult_esc else None
    if pv:
        def _fonte_esc(a):
            if a.get("linkFonte"):
                return f"<a href='{e(a['linkFonte'])}' target='_blank' rel='noopener'>ficha/contracheque oficial ↗</a>"
            portal = f" <a href='{e(d['portalOficial'])}' target='_blank' rel='noopener'>portal oficial ↗</a>" if d.get("portalOficial") else ""
            return f"não verificado: sem link individual de ficha/contracheque nesta coleta; valor da folha do portal.{portal}"
        def _div_esc(a):
            if None in (a.get("proventos"), a.get("descontos"), a.get("liquido")):
                return ""
            dif = round(a["proventos"] - a["descontos"] - a["liquido"], 2)
            return f"<br><small>divergência visível: bruto − descontos difere do líquido publicado em {brl(abs(dif))}</small>" if dif else ""
        tem_sec = any(not (a.get("cargo") or "").upper().startswith(("PREFEIT", "VICE")) for a in pv)
        nota_sec = "" if tem_sec else ("<p class='nota-p'>Secretários: <b>não verificado</b> nesta coleta — a folha gravada ainda só "
                                        "separava prefeito e vice; a coleta do primeiro escalão entra na próxima rodada.</p>")
        blocos.append(f"<h2 id='primeiro-escalao'>Primeiro escalão — prefeito, vice e secretários</h2><p>Valores da folha de {mes_nome(ult_esc)} de {ANO}, "
                      "como o portal oficial publica, no mesmo padrão do Governo de MS. Nome só de agente político, sem CPF.</p>" + tabela(
            ["Nome", "Cargo", "#Bruto", "#Descontos", "#Líquido", "Fonte"],
            [f"<tr><td class='f'>{e(a['nome'])}</td><td>{e(a.get('cargo') or '')}"
             f"{('<br><small>' + e(a['orgao']) + '</small>') if a.get('orgao') else ''}</td>"
             f"<td class='num'>{brl(a.get('proventos')) if a.get('proventos') is not None else 'não verificado'}</td>"
             f"<td class='num'>{brl(a.get('descontos')) if a.get('descontos') is not None else 'não verificado'}</td>"
             f"<td class='num'>{brl(a.get('liquido') if a.get('liquido') is not None else ((a['proventos'] - a['descontos']) if a.get('descontos') is not None else None))}{_div_esc(a)}</td>"
             f"<td>{_fonte_esc(a)}</td></tr>" for a in pv]) + nota_sec)
    elif pm:
        blocos.append("<h2 id='primeiro-escalao'>Primeiro escalão — prefeito, vice e secretários</h2><p><b>Não verificado:</b> a folha publicada não "
                      "separou prefeito, vice ou secretário titular identificável pelo cargo nesta coleta.</p>")
    if pm:
        blocos.append(f"<h2>Folha de pagamento em {ANO}</h2><p>Só totais por mês: o site não publica nome nem salário de servidor.</p>" + tabela(
            ["Mês", "#Pessoas", "#Bruto", "#Descontos"],
            [f"<tr><td>{mes_nome(m).capitalize()}</td><td class='num'>{milhar(f['servidores'])}</td><td class='num'>{brl(f['proventos'])}</td>"
             f"<td class='num'>{brl(f.get('descontos'))}</td></tr>" for m, f in sorted(pm.items())]))
        orgs = (pm[ult].get("porOrgao") or {}) if ult else {}
        if orgs:
            # Betha publica o líquido por órgão; Fiorilli, o bruto (proventos) — o rótulo diz qual é
            campo_org = "proventos" if any(v.get("proventos") is not None for v in orgs.values()) else "liquido"
            blocos.append(f"<h3>Folha por órgão em {mes_nome(ult)} ({'bruto' if campo_org == 'proventos' else 'líquido'})</h3>"
                          + barras(sorted(((k, v.get(campo_org) or 0) for k, v in orgs.items()), key=lambda t: -t[1])[:10]))
    if fo.get("mesesSemPublicacao"):
        def _mes(m):  # "07" ou "01 (erro HTTPError)" (o portal não respondeu àquele mês)
            mm = re.match(r"\d{1,2}", str(m))
            return (mes_nome(mm.group()) if mm else str(m)) + (" (o portal deu erro na consulta)" if "erro" in str(m) else "")
        blocos.append(f"<p class='nota-p'>Meses sem folha no portal nesta coleta: {e(', '.join(_mes(m) for m in fo['mesesSemPublicacao']))}.</p>")
    qa = fo.get("quadroAtivo") or {}
    if qa.get("servidores"):
        # 16/12/2026 (item 3): quadro ativo rotulado exatamente assim — remuneração contratual
        # não é a folha do mês (sem descontos nem pago no mês); só totais, sem nome de servidor
        blocos.append(
            f"<h2>Quadro ativo — remuneração contratual</h2><p>O portal publica o quadro ativo da "
            f"prefeitura: <b>{milhar(qa['servidores'])} pessoas</b>, com soma da remuneração "
            f"contratual de <b>{brl(qa.get('remuneracaoContratual'))}</b>. Remuneração contratual "
            f"não é a folha de pagamento do mês: não inclui descontos nem o valor pago no mês. "
            f"Só totais por vínculo e situação: o site não publica nome nem salário de servidor.</p>"
            + tabela(["Vínculo", "#Pessoas", "#Remuneração contratual"],
                     [f"<tr><td>{e(k)}</td><td class='num'>{milhar(v['servidores'])}</td>"
                      f"<td class='num'>{brl(v.get('remuneracaoContratual'))}</td></tr>"
                      for k, v in (qa.get("porVinculo") or {}).items()])
            + tabela(["Situação", "#Pessoas", "#Remuneração contratual"],
                     [f"<tr><td>{e(k)}</td><td class='num'>{milhar(v['servidores'])}</td>"
                      f"<td class='num'>{brl(v.get('remuneracaoContratual'))}</td></tr>"
                      for k, v in (qa.get("porSituacao") or {}).items()]))
    lst = de.get("lista") or []
    if lst:
        forn = {}
        for x in lst:
            k = sem_cpf(x.get("fornecedor")) or "—"
            forn[k] = forn.get(k, 0) + (x.get("empenhado") or 0)
        blocos.append(f"<h2>Maiores fornecedores em {ANO}</h2><p>Soma do empenhado por fornecedor, como o portal publica.</p>"
                      + barras(sorted(forn.items(), key=lambda t: -t[1])[:10]))
        if any(x.get("data") for x in lst):
            blocos.append("<h2>Maiores empenhos</h2>" + tabela(["Data", "Fornecedor", "Tipo de despesa", "#Empenhado", "#Pago"], [
                f"<tr><td>{data_br(x.get('data'))}</td><td class='f'>{e(sem_cpf(x.get('fornecedor')))}<small>{e(sem_cpf(x.get('descricao') or ''))[:140]}</small></td>"
                f"<td>{e(ELEMENTO.get(str(x.get('natureza') or '')[4:6], ''))}</td><td class='num'>{brl(x.get('empenhado'))}</td><td class='num'>{brl(x.get('pago'))}</td></tr>"
                for x in sorted(lst, key=lambda x: -(x.get("empenhado") or 0))[:20]]))
    blocos.append(bloco_notas(d))
    blocos.append(bloco_notas_recebidas(d))
    blocos.append(bloco_contratos_portal(d))
    blocos.append(caminho_dinheiro.bloco_html("prefeitura", sl, d, e, brl, milhar, tabela, data_br))
    dl = di.get("lista") or []
    if dl:  # 03/12/2026: somadas por cargo; nome só de prefeito e vice (o coletor não grava nome de servidor)
        por_cargo = {}
        for x in dl:
            k = (x.get("cargo") or "cargo não informado").strip().capitalize()
            c = por_cargo.setdefault(k, [0, 0.0])
            c[0] += 1
            c[1] += x.get("valor") or 0
        blocos.append(f"<h2>Diárias pagas em {ANO}</h2><p>Somadas pelo cargo de quem viajou, como o portal publica. O site não publica o nome "
                      "de servidor; prefeito e vice aparecem abaixo.</p>" + tabela(
            ["Cargo", "#Diárias", "#Valor"],
            [f"<tr><td>{e(k)}</td><td class='num'>{milhar(n)}</td><td class='num'>{brl(v)}</td></tr>"
             for k, (n, v) in sorted(por_cargo.items(), key=lambda kv: -kv[1][1])[:15]]))
        ag = [x for x in dl if x.get("favorecido")]
        if ag:
            blocos.append("<h3>Diárias do prefeito e do vice-prefeito</h3>" + tabela(["Data", "Nome", "Cargo", "#Valor"], [
                f"<tr><td>{data_br(x.get('data'))}</td><td class='f'>{e(x['favorecido'])}</td><td>{e(x.get('cargo') or '')}</td>"
                f"<td class='num'>{brl(x.get('valor'))}</td></tr>" for x in sorted(ag, key=lambda x: x.get("data") or "", reverse=True)[:30]]))
    fonte = [f"Sistema de transparência: {e(d.get('sistema') or 'Fiorilli SCPI')}."]
    if d.get("entidadeNosRegistros"):
        fonte.append(f"Entidade nos registros: {e(d['entidadeNosRegistros'][0])}.")
    if d.get("portalOficial"):
        fonte.append(f"<a href='{e(d['portalOficial'])}' target='_blank' rel='noopener'>Portal de transparência da Prefeitura de {e(nome)} ↗</a>")
    if d.get("ultimaAtualizacao"):
        fonte.append(f"Coletado em {data_br(d['ultimaAtualizacao'][:10])}.")
    blocos.append("<h2>Fonte</h2><p>" + " ".join(fonte) + "</p>")
    resumo = (f"Prefeitura de {nome} (MS) em {ANO}: {compacto(de.get('totalEmpenhado') or 0)} empenhados"
              + (f", folha de {compacto(pm[ult]['proventos'])} em {mes_nome(ult)}" if ult else "") + " e a conferência com o Tesouro Nacional.")
    titulo = f"Prefeitura de {nome} (MS): {compacto(de.get('totalEmpenhado') or 0)} empenhados em {ANO} | Cofre Aberto MS"
    selo = {"confere": ("ok", "confere com o Tesouro"), "diverge": ("div", "diverge do Tesouro"), "nao_verificado": ("nao", "não verificado")}
    cls, txt = selo.get((conf or {}).get("resultado"), ("nao", "sem conferência"))
    corpo = f"""{voltar("/prefeitura-municipal/")}
<p class="breadcrumb"><a href="/">Início</a> / <a href="/prefeitura-municipal/">Prefeituras de MS</a> / {e(nome)} · <a href="/primeiro-escalao-prefeituras/">Primeiro escalão</a></p>
<article><h1>Prefeitura de {e(nome)}<span class="status {cls}">{txt}</span></h1>
<p class="cargo" style="margin-bottom:16px">{e(resumo)}</p>
{rkt.bloco_html("prefeitura", sl, esc=e)}{''.join(blocos)}
<p style="margin-top:18px"><a href="/camara-municipal/{sl}/">Câmara Municipal de {e(nome)} →</a> · <a href="/municipio/{sl}/">emendas e transferências da União →</a></p>
{faq_html}
</article>"""
    org = {"@type": "GovernmentOrganization", "name": f"Prefeitura Municipal de {nome}", "url": SITE + url, "areaServed": {"@type": "City", "name": f"{nome} (MS)"}}
    jsonld = {"@context": "https://schema.org", "@graph": [org] + ([faq_ld] if faq_ld else [])}
    if ("[servidor]" in corpo or "[pessoa]" in corpo) and str(HOJE) <= NOTA_NOMES_ATE:
        corpo = corpo.replace("</article>", NOTA_NOMES_16_12.format(txt="nomes de servidores que apareciam na descrição de empenhos ou como "
                              "favorecido de diárias foram trocados por [servidor] e, nas descrições, nomes de outras pessoas físicas (pacientes, "
                              "beneficiários, alunos, requerentes) por [pessoa]; valores e datas não mudaram.") + "</article>", 1)
    html = cabecalho(titulo, resumo[:300], url, None, jsonld, tipo="website").replace("</style>", CSS_EXTRA + CSS_VOLTAR + CSS + faq_municipal.CSS + "</style>", 1) + corpo + RODAPE
    _fo = d.get("folha") or {}
    _meses = sorted([m for m in (_fo.get("porMes") or {}) if str(m)[:2].isdigit()], key=lambda m: int(str(m)[:2]))
    _dados = [f"{milhar(de.get('empenhos') or 0)} empenhos"] if de.get("empenhos") else []
    if _meses:
        _dados.append(f"folha até {mes_nome(str(_meses[-1])[:2])}")
    if (d.get("diarias") or {}).get("quantidade"):
        _dados.append(f"{milhar(d['diarias']['quantidade'])} diárias")
    if (d.get("contratos") or {}).get("quantidade"):
        _dados.append(f"{milhar(d['contratos']['quantidade'])} contratos do portal")
    _dados.append("receita, limites e conferência com o Tesouro")
    return {"slug": sl, "nome": nome, "empenhado": de.get("totalEmpenhado") or 0, "pago": de.get("totalPago") or 0,
            "dados": ", ".join(_dados), "conf": (conf or {}).get("resultado"),
            "soClasse": (conf or {}).get("resultado") == "diverge" and abs((conf or {}).get("diferencaTotal") or 0) < 0.005,
            "rpps": (rpps or {}).get("resultado"), "html": html}


def main():
    conf = {**(jload(DADOS_P / "siconfi_conferencia.json").get("entidades") or {}),
            **(jload(DADOS_P / "siconfi_conferencia_prefeituras.json").get("entidades") or {})}
    cfg = (jload(ROOT / "config" / "prefeituras_ms.json").get("prefeituras") or [])
    status = (jload(DADOS_P / "prefeituras_status.json").get("prefeituras") or {})
    analises = jload(ROOT / "config" / "prefeituras_analises.json").get("analises") or {}
    paginas = []
    for p in sorted((DADOS_P / "prefeituras").glob("*.json"), key=lambda p: chave(p.stem)):
        d = jload(p)
        if d.get("cidade"):
            paginas.append(pagina(p.stem, d, conf.get(f"prefeitura:{p.stem}"), conf.get(f"rpps:{p.stem}"), status.get(p.stem), analises))
    if not paginas:
        print("ℹ️ prefeituras: nenhuma coletada ainda — páginas não geradas")
        return
    PASTA.mkdir(parents=True, exist_ok=True)
    for p in paginas:
        escreve_se_mudou(PASTA / p["slug"] / "index.html", p["html"])
    # 10/12/2026: prefeituras sem coleta detalhada ganham página com a camada básica (Campo Grande tem página própria)
    from gerar_paginas_municipios import slug as _slug2
    feitas0 = {p["slug"] for p in paginas}
    basicas = []
    for r in sorted((jload(DADOS_P / "camada_basica.json").get("municipios") or {}).values(), key=lambda r: chave(r.get("cidade") or "")):
        sl_ = _slug2(r.get("cidade") or "")
        if sl_ and sl_ not in feitas0 and sl_ != "campo-grande":
            b = pagina_basica(sl_, r)
            basicas.append(b)
            escreve_se_mudou(PASTA / sl_ / "index.html", b["html"])
    rot = {"confere": "confere", "nao_verificado": "não verificado", None: "—"}
    def r_conf(p):
        return ("diverge (só classificação; total bate)" if p["soClasse"] else "diverge") if p["conf"] == "diverge" else rot.get(p["conf"], p["conf"])
    cont = {k: sum(1 for p in paginas if r_conf(p).startswith(k)) for k in ("confere", "diverge", "não verificado")}
    # 18/12/2026 (prévia aprovada pelo dono): "Prefeituras MS" reúne as 79 numa lista só, Campo Grande
    # incluída; prefeito e vice são a identificação da gestão e o centro são os dados da prefeitura.
    tse = {chave(k).lower(): v for k, v in
           (jload(ROOT / "config" / "prefeitos_tse_2024_ms.json").get("municipios") or {}).items()}
    def gestao(nome):
        t = tse.get(chave(nome).lower()) or {}
        pf, vc = t.get("prefeito") or {}, t.get("vice") or {}
        if not pf:
            return ""
        def _tit(n):
            return " ".join(w if w.lower() in ("da", "de", "do", "das", "dos", "e") else w.capitalize()
                            for w in (n or "").lower().split())
        txt = f"{_tit(pf.get('urna') or pf.get('nome'))} ({pf.get('partido') or '—'})"
        if vc:
            txt += f" · vice {_tit(vc.get('urna') or vc.get('nome'))}"
        return f"<small>{e(txt)}</small>"
    def linha(nome, slug_, url, valores, dados, conf_txt):
        t = tse.get(chave(nome).lower()) or {}
        busca = chave(nome + " " + " ".join(str((t.get(k) or {}).get(c) or "") for k in ("prefeito", "vice") for c in ("nome", "urna"))).lower()
        return (f"<tr data-n='{e(busca)}'><td><a href='{url}'>{e(nome)}</a>{gestao(nome)}</td>"
                f"<td class='num'>{valores}</td><td>{dados}</td><td>{conf_txt}</td></tr>")
    cg = jload(DADOS_P / "prefeitura.json")
    cg_contr = jload(DADOS_P / "prefeitura_contratos.json")
    n_contr = len(cg_contr.get("contratos") or [])
    linhas_cg = linha("Campo Grande", "campo-grande", "/prefeitura-campo-grande/",
                      f"{brl(cg.get('totalEmpenhado') or 0)} empenhados<small>{brl(cg.get('totalDespesas') or 0)} pagos · "
                      f"{milhar(cg.get('totalNotasFiscais') or 0)} notas/empenhos</small>",
                      "Secretarias, fornecedores, contratos, licitações, PNCP e folha do primeiro escalão"
                      + (f" ({milhar(n_contr)} contratos)" if n_contr else ""),
                      "página própria")
    linhas = "".join(linha(p["nome"], p["slug"], f"/prefeitura-municipal/{p['slug']}/",
                           f"{brl(p['empenhado'])} empenhados<small>{brl(p['pago'])} pagos</small>",
                           e(p["dados"]),
                           e(r_conf(p)) + (f"<small>previdência própria: {e(rot.get(p['rpps'], p['rpps']))}</small>" if p["rpps"] else ""))
                     for p in paginas)
    feitas = {p["slug"] for p in paginas} | {"campo-grande"}
    from gerar_paginas_municipios import slug as _slug
    cfg_sl = {_slug(c["cidade"]): c for c in cfg}
    try:
        from pathlib import Path as _P
        betha = {_slug(x.get("cidade") or "") for x in (jload(_P(__file__).resolve().parent.parent / "config" / "betha_portais.json").get("portais") or [])
                 if x.get("tipo") == "prefeitura"}
    except Exception:
        betha = set()

    def motivo_pref(sl_):
        st_ = status.get(sl_) or {}
        if st_.get("situacao") in ("fora_do_ar", "sem_resposta"):
            return {"fora_do_ar": "fonte fora do ar desde ", "sem_resposta": "sem resposta desde "}[st_["situacao"]] + data_br((st_.get("semRespostaDesde") or "")[:10])
        if sl_ in cfg_sl:
            return "portal Fiorilli identificado; aguardando a primeira coleta"
        if sl_ in betha:
            return "sistema Betha ainda não coletado pelo site"
        return "portal da prefeitura ainda não coletado"
    linhas_b = ""
    for b in basicas:
        feitas.add(b["slug"])
        linhas_b += linha(b["nome"], b["slug"], f"/prefeitura-municipal/{b['slug']}/",
                          "dados básicos<small>TSE, SICONFI e PNCP</small>",
                          f"<b>não verificado:</b> {e(motivo_pref(b['slug']))}", "básico")
    for c in sorted(cfg, key=lambda c: chave(c["cidade"])):
        sl = _slug(c["cidade"])
        if sl in feitas:
            continue
        s_ = status.get(sl) or {}
        mot = ({"fora_do_ar": "fonte fora do ar desde ", "sem_resposta": "sem resposta desde "}.get(s_.get("situacao"), "")
               + data_br((s_.get("semRespostaDesde") or "")[:10])) if s_.get("situacao") in ("fora_do_ar", "sem_resposta") else "aguardando a primeira coleta"
        linhas_b += linha(c["cidade"], sl, f"/prefeitura-municipal/{sl}/", "dados básicos<small>TSE, SICONFI e PNCP</small>",
                          f"<b>não verificado:</b> {e(mot)}; os dados entram quando o portal responder", "básico")
    total79 = 1 + len(paginas) + linhas_b.count("<tr ")
    idx = cabecalho(f"Prefeituras de MS: as {total79} prefeituras e todos os dados de cada cidade em {ANO} | Cofre Aberto MS",
                    f"Empenhos, pagos, folha, diárias, contratos e a conferência com o Tesouro Nacional das {total79} "
                    f"prefeituras de Mato Grosso do Sul, incluindo Campo Grande.",
                    "/prefeitura-municipal/", None, {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Prefeituras de MS",
                                                     "url": SITE + "/prefeitura-municipal/"}, tipo="website").replace("</style>", CSS_EXTRA + CSS + "</style>", 1) + f"""<p class="breadcrumb"><a href="/">Início</a> / Prefeituras de MS</p>
<article><h1>Prefeituras de MS: todos os dados de cada cidade</h1>
<p>As {total79} prefeituras numa página só, incluindo Campo Grande. Prefeito e vice eleitos em 2024 (TSE) aparecem como
identificação da gestão; o centro são os dados da prefeitura — empenhos e pagos, folha, diárias, contratos e PNCP,
receita e limites e a conferência com o Tesouro. Clicar na cidade abre todos os blocos disponíveis dela. Os secretários
ficam separados em <a href="/primeiro-escalao-prefeituras/">Primeiro escalão prefeituras</a>.</p>
<p><b>{total79} prefeituras</b> · <b>{len(paginas) + 1}</b> com dados detalhados do portal · <b>{linhas_b.count("<tr ")}</b> só com dados
básicos (TSE, SICONFI e PNCP), com o motivo visível na tabela.</p>
<p><b>Conferência com o Tesouro Nacional:</b> os totais empenhados por tipo de despesa são comparados com a declaração mensal de cada
prefeitura ao Tesouro (SICONFI). É uma conferência de totais, não de cada empenho. Confere: {cont['confere']} · diverge: {cont['diverge']} ·
não verificado: {cont['não verificado']}. Quando diverge, o site mostra os dois números e reproduz o portal.</p>
<input class="busca" type="search" placeholder="buscar cidade, prefeito ou vice…" oninput="var q=this.value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z]/g,'');document.querySelectorAll('.lst tbody tr').forEach(function(t){{t.style.display=t.dataset.n.indexOf(q)>-1?'':'none'}})">
<div class='tabela-wrap'><table class='lst'><thead><tr><th>Prefeitura</th><th class='num'>Empenhado / pago em {ANO}</th><th>Dados disponíveis</th><th>Conferência</th></tr></thead>
<tbody>{linhas_cg}{linhas}{linhas_b}</tbody></table></div></article>""" + RODAPE
    escreve_se_mudou(PASTA / "index.html", idx)
    print(f"✅ {len(paginas)} páginas de prefeitura com dados detalhados + {len(basicas)} só com dados básicos + índice /prefeitura-municipal/ — confere {cont['confere']}, diverge {cont['diverge']}, "
          f"não verificado {cont['não verificado']}")


if __name__ == "__main__":
    main()
