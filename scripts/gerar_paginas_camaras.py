#!/usr/bin/env python3
"""
Cofre Aberto MS — Uma página por Câmara Municipal do interior de MS: /camara-municipal/<slug>/

Para cada um dos 78 municípios fora Campo Grande (a Câmara de CG tem páginas próprias por vereador):
  - o que o site já coletou da câmara (dados/camaras/<slug>.json): vereadores, subsídio, diárias
    e despesas institucionais do ano;
  - sistema de transparência e portal oficial (config/camaras_ms.json, a mesma lista da aba Câmaras MS);
  - sem dado coletado: aviso neutro "dados ainda não coletados" e o portal oficial, quando conhecido.

Gera /camara-municipal/<slug>/index.html e o índice /camara-municipal/ (o sitemap é montado por gerar_sitemap.py).
Roda depois de gerar_paginas_municipios.py (usa a lista dos 79 municípios e o botão Voltar de lá).
CPF: nomes de fornecedor com sequência longa de dígitos (MEI traz o CPF na razão social) saem mascarados.
"""

import json, re
import camaras_verba as cvb
import conferencia_pncp as cpncp  # noqa: E402  indicador PNCP × portal, à parte (13/12/2026, item 2)
import bloco_emendas_vereadores as bev  # emendas impositivas do interior (15/12/2026)
import caminho_dinheiro  # noqa: E402  protótipo Paranaíba + Aral Moreira (13/12/2026, item 9)
import ranking_transparencia as rkt  # noqa: E402  ranking de transparência (aprovado pelo dono em 16/12/2026)

NOTA_NOMES_16_12 = ("<p class='correcao' style='font-size:.82rem;color:var(--ink-soft,#9aa0a6);border-left:3px solid var(--border,#3a3f47);"
                    "padding:4px 10px;margin:8px 0 14px'>Correção em 16/12/2026: {txt}</p>")
NOTA_NOMES_ATE = "2027-03-16"  # nota de correção datada, 90 dias (decisão do dono de 16/12/2026)

from gerar_paginas_municipios import (CSS_EXTRA, CSS_VOLTAR, barras, carregar, chave, slug, tabela,  # noqa: E402
                                      voltar)
import faq_municipal  # noqa: E402  perguntas frequentes (11/12/2026)
from gerar_paginas_parlamentares import (ANO, DADOS, HOJE, ROOT, RODAPE, SITE, brl, cabecalho, compacto, data_br, e,  # noqa: E402
                                         escreve_se_mudou, milhar)

PASTA = ROOT / "camara-municipal"
CSS = """
.status{display:inline-block;font-size:.72rem;font-weight:700;border-radius:999px;padding:3px 10px;border:1px solid var(--border);margin-left:6px;vertical-align:middle}
.status.ok{color:#2dd4a0;border-color:#2dd4a04d;background:#2dd4a01a}.status.nao{color:var(--ink-soft)}
.lst td:first-child a{color:var(--ink);font-weight:600}
.lim{display:inline-block;font-size:.75rem;font-weight:700;border-radius:999px;padding:3px 10px;border:1px solid var(--border);white-space:nowrap}
.lim-ok{color:#2dd4a0;border-color:#2dd4a04d;background:#2dd4a01a}.lim-sinal{color:#f5b942;border-color:#f5b9424d;background:#f5b9421a}
.lim-nv{color:var(--ink-soft)}
h2.camada{border-top:2px solid var(--border);padding-top:18px;margin-top:30px}
"""


def sem_cpf(t):
    """Mascara sequências de 9+ dígitos (CPF na razão social de MEI, por exemplo)."""
    return re.sub(r"\d[\d.\-/ ]{7,}\d", lambda m: "•••" if len(re.sub(r"\D", "", m.group())) >= 9 else m.group(), t or "")


def config():
    try:
        return {chave(c["cidade"]): c for c in json.load(open(ROOT / "config" / "camaras_ms.json", encoding="utf-8"))["camaras"]}
    except Exception:
        return {}


def status_provisorio():
    """Antes da primeira execução do job coletar_camaras_ms (sem dados/camaras_status.json), a mesma regra pela data do
    arquivo de cada câmara: 7+ dias sem coleta = fonte fora do ar; e as câmaras só testadas (FIORILLI_FORA_DO_AR)."""
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import coletar_dados as cd
    except Exception:
        return {}
    out = {}
    for c in cd.FIORILLI_CAMARAS:
        sl = slug(c["cidade"])
        d = carregar(f"camaras/{sl}.json") if (DADOS / "camaras" / f"{sl}.json").exists() else None
        try:
            dias = (HOJE - __import__("datetime").date.fromisoformat(str((d or {}).get("ultimaAtualizacao"))[:10])).days
        except Exception:
            continue
        if dias >= 7:
            out[sl] = {"situacao": "fora_do_ar", "semRespostaDesde": d["ultimaAtualizacao"], "diasSemResposta": dias, "notaFonte": c.get("notaFonte")}
    for c in cd.FIORILLI_FORA_DO_AR:
        dias = (HOJE - __import__("datetime").date.fromisoformat(c.get("primeiraFalha") or HOJE.isoformat())).days
        out[slug(c["cidade"])] = {"situacao": "fora_do_ar" if dias >= 7 else "sem_resposta", "semRespostaDesde": c.get("primeiraFalha"),
                                  "diasSemResposta": dias, "motivo": "o portal de transparência da câmara não respondeu"}
    return out


def siconfi(sl):
    """Conferência dos totais da câmara com a declaração mensal ao Tesouro (MSC, SICONFI) — dados/siconfi_conferencia.json
    (scripts/conferir_siconfi_municipios.py, job coletar_camaras_ms) — e o registro do caso em config/esclarecimentos_fonte.json."""
    try:
        r = (json.load(open(DADOS / "siconfi_conferencia.json", encoding="utf-8")).get("entidades") or {}).get(f"camara:{sl}")
    except Exception:
        r = None
    if not r:
        return None, None
    try:
        todos = [x for x in json.load(open(ROOT / "config" / "esclarecimentos_fonte.json", encoding="utf-8")).get("pedidos") or []
                 if x.get("orgaoId") == f"camara:{sl}"]
    except Exception:
        todos = []
    esc = [x for x in todos if x.get("mes") == r.get("mesReferencia")]
    return r, (esc[-1] if esc else None)


def bloco_siconfi(sl):
    """Texto da conferência com o Tesouro (03/12/2026, aprovado pelo dono). Divergência sempre à vista, sem dizer qual número
    está certo; é conferência de totais por tipo de despesa (indicador à parte), não de cada empenho."""
    r, esc = siconfi(sl)
    if not r:
        return ""
    mes = r.get("mesReferencia") or ""
    url = r.get("fonteUrl")
    link = f" <a href='{e(url)}' rel='noopener' target='_blank'>Ver a declaração no SICONFI</a>." if url else ""
    if r.get("resultado") == "diverge":
        pedido = ("Pedido de esclarecimento à câmara: em preparação." if not esc or not esc.get("protocolo")
                  else f"Pedido de esclarecimento à câmara enviado (protocolo nº {e(esc['protocolo'])})."
                  + (f" Resposta: {e(esc['resposta'])}" if esc and esc.get("resposta") else ""))
        return (f"<h2>Conferência com o Tesouro Nacional</h2><p class='aviso'><b>Divergência entre o portal da câmara e a declaração ao "
                f"Tesouro (SICONFI); o site reproduz o portal.</b><br>Empenhado de janeiro a {e(mes)}: portal da câmara {brl(r.get('totalSite'))}; "
                f"declaração da câmara ao Tesouro {brl(r.get('totalSiconfi'))}; diferença de {brl(abs(r.get('diferencaTotal') or 0))} "
                f"({r.get('naturezasDivergentes')} de {(r.get('naturezasConferidas') or 0) + (r.get('naturezasDivergentes') or 0)} tipos de despesa com diferença)."
                + (f"<br><b>O que encontramos (análise de {data_br(esc['registradoEm'])}):</b> {e(esc['assunto'])}" if esc
                   else f"<br><b>Nova divergência em {e(mes)}; análise em andamento.</b>")
                + f"<br>{pedido}{link}</p>")
    if r.get("resultado") == "confere":
        return (f"<h2>Conferência com o Tesouro Nacional</h2><p>Os totais empenhados por tipo de despesa, de janeiro a {e(mes)}, batem com a "
                f"declaração mensal da câmara ao Tesouro (SICONFI): {brl(r.get('totalSiconfi'))} em {r.get('naturezasConferidas')} tipos de despesa. "
                f"É uma conferência de totais, não de cada empenho.{link}</p>")
    return (f"<h2>Conferência com o Tesouro Nacional</h2><p class='aviso'><b>Não verificado:</b> "
            f"{e((r.get('motivo') or 'a conferência não foi feita').removeprefix('não verificado: '))}.</p>")


def _milhar(n):
    return f"{n:,}".replace(",", ".")


def bloco_limites(sl):
    """10/12/2026 (aprovado pelo dono): limites da Constituição — gasto total (art. 29-A), folha × 70% do repasse
    (art. 29-A, § 1º), subsídio (art. 29, VI) e número de vereadores (art. 29, IV), com a conta, a fonte e o resultado.
    Dados de scripts/limites_camaras.py (dados/camaras_limites.json)."""
    r = ((carregar("camaras_limites.json") or {}).get("camaras") or {}).get(sl)
    if not r:
        return ""
    ROT = {"confere": "<span class='lim lim-ok'>Dentro do limite</span>", "sinal": "<span class='lim lim-sinal'>Sinal de atenção</span>",
           "nao_verificado": "<span class='lim lim-nv'>Não verificado</span>"}
    pop = r["populacao"]
    linhas = []
    a = r.get("art29A") or {}
    if a.get("resultado") in ("confere", "sinal"):
        sic = r.get("siconfi2025") or {}
        conta = (f"Gasto de {a['ano']}: {brl(a['despesa'])} (despesa empenhada, sem inativos). Limite: {a['percentual']:g}% de {brl(sic.get('receitaBase'))} "
                 f"(tributos e transferências dos arts. 153, §5º, 158 e 159 recebidos pelo município em {a['ano'] - 1}) = {brl(a['limite'])}. "
                 f"Uso: {str(a['usoPercentual']).replace('.', ',')}% do limite.")
        h = a.get("comCompensacaoHidrica")
        if h:
            conta += (f" Pela regra estrita, o gasto passa do limite. Incluindo a compensação pelo uso de recursos hídricos "
                      f"({brl(h['compensacaoHidrica'])}) na base, o limite seria {brl(h['limite'])} e o gasto "
                      + ("ficaria dentro." if h["dentro"] else f"ainda passaria, por {brl(a['despesa'] - h['limite'])}.")
                      + (f" O repasse feito pela prefeitura ({brl(sic.get('repasse'))}) corresponde a uma base de {brl(a['baseImplicitaNoRepasse'])}."
                         if a.get("baseImplicitaNoRepasse") else ""))
        linhas.append(("Gasto total da câmara (art. 29-A da Constituição)", conta, ROT[a["resultado"]]))
    else:
        linhas.append(("Gasto total da câmara (art. 29-A da Constituição)", e(a.get("motivo") or ""), ROT["nao_verificado"]))
    f = r.get("art29A1") or {}
    if f.get("resultado") in ("confere", "sinal"):
        linhas.append(("Folha × 70% do repasse (art. 29-A, § 1º)",
                       f"Folha de {f['ano']} (vencimentos, contratos temporários e outras despesas variáveis, sem encargos): {brl(f['folha'])}. "
                       f"Repasse recebido: {brl(f['repasse'])}; 70% = {brl(f['limite'])}. Uso: {str(f['usoPercentual']).replace('.', ',')}% do repasse.",
                       ROT[f["resultado"]]))
    else:
        linhas.append(("Folha × 70% do repasse (art. 29-A, § 1º)", e(f.get("motivo") or ""), ROT["nao_verificado"]))
    v = r.get("art29VI") or {}
    faixa = (f"limite de {v.get('percentualCenso')}% do subsídio do deputado estadual de MS ({brl(v.get('deputadoEstadual'))}) = {brl(v.get('limiteCenso'))} "
             f"pelo Censo 2022 ({_milhar(pop['censo2022'])} hab.)")
    if v.get("limiteEstimativa") != v.get("limiteCenso"):
        faixa += f"; {brl(v.get('limiteEstimativa'))} pela estimativa de 2021 ({_milhar(pop['estimativa2021'])} hab.)"
    if v.get("subsidio"):
        txt = f"Subsídio na folha ({e((v.get('referencia') or '').lower())}): {brl(v['subsidio'])}; {faixa}."
        if v["resultado"] == "nao_verificado":
            txt += " Fica dentro por uma população e fora pela outra; o site ainda não confirmou qual delas a lei municipal usou."
    else:
        txt = f"{e(v.get('motivo') or '')}. Para referência: {faixa}."
    linhas.append(("Subsídio do vereador (art. 29, VI)", txt, ROT[v.get("resultado") or "nao_verificado"]))
    n = r.get("art29IV") or {}
    if n.get("vagas"):
        txt = (f"{n['vagas']} vereadores eleitos em 2024 (TSE). Máximo: {n['maxCenso']} pelo Censo 2022 ({_milhar(pop['censo2022'])} hab.)"
               + (f"; {n['maxEstimativa']} pela estimativa de 2021 ({_milhar(pop['estimativa2021'])} hab.)" if n["maxEstimativa"] != n["maxCenso"] else "") + ".")
        if n["resultado"] == "nao_verificado":
            txt += " Fica dentro por uma população e fora pela outra; o site ainda não confirmou qual delas a lei orgânica usou."
    else:
        txt = e(n.get("motivo") or "")
    linhas.append(("Número de vereadores (art. 29, IV)", txt, ROT[n.get("resultado") or "nao_verificado"]))
    # 11/12/2026 (pedido do dono): pessoal da câmara × 6% da receita corrente líquida (LRF, art. 20, III, a), pelo RGF do Tesouro
    cb = next((m for m in ((carregar("camada_basica.json") or {}).get("municipios") or {}).values() if slug(m.get("cidade") or "") == sl), {})
    rg = (((cb.get("siconfi") or {}).get("rgf") or {}).get("camara")) or {}
    if isinstance(rg.get("percentualRCL"), (int, float)) and rg.get("dtp12m"):
        pc = rg["percentualRCL"]
        txt = (f"Despesa com pessoal da câmara nos 12 meses até o {e(rg.get('periodo'))} de {rg.get('ano')}: {brl(rg['dtp12m'])} = "
               f"{str(pc).replace('.', ',')}% da receita corrente líquida do município. Limite: 6% (prudencial: 5,7%; alerta: 5,4%). "
               f"Fonte: <a href='{e(rg.get('fonteUrl') or '')}' rel='noopener'>Relatório de Gestão Fiscal, Anexo 1 (SICONFI)</a>.")
        linhas.append(("Pessoal × 6% da receita corrente líquida (LRF, art. 20)", txt, ROT["confere" if pc <= 6 else "sinal"]))
    else:
        linhas.append(("Pessoal × 6% da receita corrente líquida (LRF, art. 20)",
                       "A câmara não entregou o Relatório de Gestão Fiscal ao Tesouro (SICONFI) no período, ou ele veio sem o percentual.", ROT["nao_verificado"]))
    corpo = [f"<tr><td><b>{e(t)}</b></td><td class='f'>{c}</td><td>{res}</td></tr>" for t, c, res in linhas]
    return ("<h2>Limites da Constituição e da LRF</h2><p>Conta feita pelo site com dados oficiais: declaração do município ao Tesouro Nacional "
            "(SICONFI, exercício fechado de 2025, e o Relatório de Gestão Fiscal mais recente), população do IBGE, eleitos do TSE e a folha publicada pela câmara. "
            "Passar do limite é um sinal de atenção, não uma conclusão: a câmara e o Tribunal de Contas podem ter explicação.</p>"
            + tabela(["Regra", "Conta", "Resultado"], corpo)
            + (f"<p class='nota'>Fonte: <a href='{e((r.get('siconfi2025') or {}).get('fonteUrl') or '')}' target='_blank' rel='noopener'>SICONFI — MSC de dezembro de 2025 ↗</a>; "
               "IBGE (Censo 2022 e estimativas); TSE (eleitos em 2024).</p>"))


def _camada(sl):
    cb = (carregar("camada_basica.json") or {}).get("municipios") or {}
    pn = (carregar("pncp_entes.json") or {}).get("municipios") or {}
    r = next((v for v in cb.values() if slug(v.get("cidade") or "") == sl), None)
    return r, (pn.get(r["ibge"]) if r else None)


def bloco_pncp_camara(pn):
    if not pn:
        return ("<h3>Contratos e licitações no PNCP</h3><p class='aviso'><b>Não verificado:</b> o Portal Nacional de Contratações Públicas "
                "ainda não foi consultado para esta câmara.</p>")
    cam = pn.get("camara") or {}
    if not cam.get("cnpj"):
        return f"<h3>Contratos e licitações no PNCP</h3><p class='aviso'><b>Não verificado:</b> {e(cam.get('motivo') or '')}.</p>"
    if cam.get("erro"):
        return f"<h3>Contratos e licitações no PNCP</h3><p class='aviso'><b>Não verificado:</b> {e(cam['erro'])} na consulta de {data_br(pn.get('consultadoEm'))}.</p>"
    ct, lic = cam.get("contratos") or [], cam.get("contratacoes") or []
    h = (f"<h3>Contratos e licitações no PNCP</h3><p>Publicados pela câmara (CNPJ {e(cam['cnpj'][:2])}.{e(cam['cnpj'][2:5])}.{e(cam['cnpj'][5:8])}/"
         f"{e(cam['cnpj'][8:12])}-{e(cam['cnpj'][12:])}) no Portal Nacional de Contratações Públicas desde 01/01/2025: "
         f"{milhar(len(ct))} {'contrato' if len(ct) == 1 else 'contratos'} e {milhar(len(lic))} {'licitação ou contratação direta' if len(lic) == 1 else 'licitações e contratações diretas'}.</p>")
    if ct:
        h += tabela(["Assinatura", "Fornecedor", "Objeto", "#Valor", "Documento"], [
            f"<tr><td>{data_br(x.get('assinatura'))}</td><td class='f'>{e(x.get('fornecedor') or '')}</td><td class='f'>{e((x.get('objeto') or '')[:160])}</td>"
            f"<td class='num'>{brl(x.get('valor'))}</td><td>{('<a href=' + chr(39) + e(x['link']) + chr(39) + ' target=_blank rel=noopener>PNCP ↗</a>') if x.get('link') else '—'}</td></tr>"
            for x in sorted(ct, key=lambda x: x.get("assinatura") or "", reverse=True)[:15]])
    # 13/12/2026 (item 2 aprovado pelo dono): indicador à parte, visível por cidade, sem mudar a nota do ICP
    _emp, _atu = cpncp.empenhos_do_portal("camara", pn.get("cidade"))
    _ind = cpncp.indicador_cidade("camara", pn, _emp, _atu, HOJE)
    h += f"<p class='aviso'><b>Conferência com o PNCP (indicador à parte):</b> {e(cpncp.texto_indicador(_ind, milhar))}</p>"
    if _ind.get("divergenciasProvadas"):
        h += ("<p class='aviso'><b>Problema na fonte — divergência provada entre o portal e o PNCP.</b> "
              "É o mesmo empenho nas duas publicações da própria câmara, com valores diferentes; o site mostra os "
              "dois números, sem dizer qual está certo (sinal de atenção). Não conta como registro conferido no ICP "
              "e não dispara o teto de divergência.</p>"
              + tabela(["Empenho", "Fornecedor", "#Valor no PNCP", "#Valor no portal", "Documento"],
                       cpncp.linhas_divergencias(_ind, e, brl)))
    if lic:
        h += tabela(["Publicação", "Modalidade", "Objeto", "#Valor estimado", "Documento"], [
            f"<tr><td>{data_br(x.get('publicacao'))}</td><td>{e(x.get('modalidade') or '')}</td><td class='f'>{e((x.get('objeto') or '')[:160])}</td>"
            f"<td class='num'>{brl(x.get('valorEstimado')) if x.get('valorEstimado') else '—'}</td><td>{('<a href=' + chr(39) + e(x['link']) + chr(39) + ' target=_blank rel=noopener>PNCP ↗</a>') if x.get('link') else '—'}</td></tr>"
            for x in sorted(lic, key=lambda x: x.get("publicacao") or "", reverse=True)[:15]])
    return h


def bloco_basico(sl, nome, tem_detalhe):
    """10/12/2026 (pedido do dono): camada básica, só fontes nacionais que cobrem todas as câmaras — TSE (eleitos de 2024),
    SICONFI (despesa, pessoal, repasse, RGF), limites da Constituição (SICONFI + IBGE) e PNCP."""
    r, pn = _camada(sl)
    if not r:
        return ""
    t, sic = r.get("tse") or {}, r.get("siconfi") or {}
    h = ["<h2 class='camada'>Dados básicos (fontes nacionais)</h2><p>Para todas as câmaras de MS, com fontes que cobrem todas as cidades: "
         "eleitos do TSE, declarações do município ao Tesouro Nacional (SICONFI) e o Portal Nacional de Contratações Públicas (PNCP). "
         "Os valores do SICONFI são os totais que o próprio município declarou; não são conferidos empenho a empenho.</p>"]
    if t.get("eleitos"):
        h.append(f"<h3>Vereadores eleitos em 2024 ({milhar(t['vagas'])} vagas)</h3>" + tabela(["Vereador(a)", "Nome de urna", "Partido"], [
            f"<tr><td class='f'>{e(v['nome'])}</td><td>{e(v.get('urna') or '')}</td><td>{e(v.get('partido') or '')}</td></tr>" for v in t["eleitos"]])
            + "<p class='nota'>Fonte: TSE, candidaturas de 2024. Mostra quem foi eleito; o TSE não informa os suplentes que assumiram depois.</p>")
    a25, a26 = sic.get("ano2025") or {}, sic.get("ano2026") or {}
    c25, c26 = a25.get("camara") or {}, (a26 or {}).get("camara") or {}
    if c25.get("total") or c26.get("total"):
        rgf = ((sic.get("rgf") or {}).get("camara")) or {}
        lin = [f"<tr><td>Despesa total (liquidada)</td><td class='num'>{brl(c25.get('total'))}</td><td class='num'>{brl(c26.get('total')) if a26 else '—'}</td></tr>",
               f"<tr><td>Despesa com pessoal (liquidada)</td><td class='num'>{brl(c25.get('pessoal'))}</td><td class='num'>{brl(c26.get('pessoal')) if a26 else '—'}</td></tr>",
               f"<tr><td>Repasse recebido da prefeitura</td><td class='num'>{brl(a25.get('repasseCamara')) if a25.get('repasseCamara') else 'não informado'}</td>"
               f"<td class='num'>{(brl(a26.get('repasseCamara')) if a26.get('repasseCamara') else 'não informado') if a26 else '—'}</td></tr>"]
        h.append(f"<h3>Despesa e repasse (SICONFI)</h3>" + tabela(["", "#2025", f"#2026 até {e((a26 or {}).get('ate') or '—')}"], lin))
        if rgf.get("dtp12m") is not None:
            h.append(f"<p>Despesa total com pessoal nos últimos 12 meses, pelo Relatório de Gestão Fiscal ({e(rgf['periodo'])} de {rgf['ano']}): "
                     f"<b>{brl(rgf['dtp12m'])}</b>" + (f", {str(rgf['percentualRCL']).replace('.', ',')}% da receita corrente líquida" if rgf.get("percentualRCL") is not None else "")
                     + f" (<a href='{e(rgf['fonteUrl'])}' target='_blank' rel='noopener'>RGF ↗</a>).</p>")
        else:
            h.append("<p class='aviso'><b>Não verificado:</b> o Relatório de Gestão Fiscal do Legislativo não está no SICONFI para 2025 nem 2026.</p>")
        h.append(f"<p class='nota'>Fonte: <a href='{e(sic.get('fonteMsc') or '')}' target='_blank' rel='noopener'>SICONFI — Matriz de Saldos Contábeis ↗</a>"
                 f"{' (2026 até ' + e(a26['ate']) + ')' if a26 else ''}.</p>")
    else:
        h.append("<p class='aviso'><b>Não verificado:</b> a declaração do município ao Tesouro (SICONFI) não traz a despesa da câmara"
                 + (f" ({e(r['erroSiconfi'])})" if r.get("erroSiconfi") else "") + ".</p>")
    lim = bloco_limites(sl)
    if lim:
        h.append(lim.replace("<h2>Limites da Constituição</h2>", "<h3>Limites da Constituição</h3>", 1))
    h.append(bloco_pncp_camara(pn))
    return "".join(h)


def bloco_ceap(d):
    """14/12/2026 (piloto Betha Dourados): CEAP são empenhos de indenização por vereador, não notas
    individuais — rotulado exatamente assim, com a divergência para a execução à vista."""
    ce = d.get("ceap") or {}
    if not ce.get("quantidade"):
        return ""
    por = ce.get("porVereador") or {}
    linhas = [f"<tr><td class='f'>{e(nome)}</td><td class='num'>{milhar(x.get('empenhos') or 0)}</td>"
              f"<td class='num'>{brl(x.get('totalPago'))}</td></tr>"
              for nome, x in sorted(por.items(), key=lambda kv: -(kv[1].get("totalPago") or 0))]
    # divergência visível: consulta CEAP × verba indenizatória na execução detalhada (mesmo portal)
    verba_exec = cvb.verba_por_vereador(d)
    n_exec = sum(len(x["empenhos"]) for x in verba_exec.values())
    tot_exec = round(sum(x["total"] for x in verba_exec.values()), 2)
    txt_div = ""
    if n_exec and (n_exec != ce["quantidade"] or abs(tot_exec - (ce.get("totalPago") or 0)) > 0.005):
        txt_div = (f" <b>Sinal de atenção:</b> na execução detalhada de despesas do mesmo portal, a verba "
                   f"indenizatória atribuída aos vereadores soma {milhar(n_exec)} empenhos e {brl(tot_exec)} "
                   f"(pago, ou empenhado quando ainda não pago), diferente da consulta de CEAP acima; "
                   f"o site mostra os dois números sem dizer qual está certo.")
    outros = ce.get("outrosCredores") or {}
    txt_outros = (f" Fora da lista: {milhar(outros.get('empenhos') or 0)} empenho(s) de CEAP "
                  f"({brl(outros.get('totalPago'))} pagos) para credor não confirmado como vereador pelo "
                  f"TSE de 2024, somados sem nome." if outros.get("empenhos") else "")
    return (f"<h2>CEAP — cota para o exercício da atividade parlamentar em {ANO}</h2>"
            f"<p>O portal da câmara publica a CEAP como <b>empenhos de indenização por vereador</b> "
            f"({milhar(ce['quantidade'])} empenhos em {ANO}, {brl(ce.get('totalPago'))} pagos), "
            f"<b>não como notas fiscais individuais</b>: as notas e a prestação de contas de cada vereador "
            f"ficam <b>não verificadas</b> nesta consulta, e quem quiser as notas pode pedir à câmara pela "
            f"Lei de Acesso à Informação (e-SIC).{txt_outros}{txt_div}</p>"
            + tabela(["Vereador(a)", "#Empenhos de CEAP", "#Pago em CEAP"], linhas))


def bloco_folha_camara(d):
    """Folha da câmara só em totais por cargo (sem nome de servidor); subsídio de vereador na tabela acima."""
    fo = d.get("folhaCamara") or {}
    if not fo.get("servidores"):
        return ""
    comp = fo.get("competencia") or ""
    mes = f"{comp[5:7]}/{comp[:4]}" if len(comp) == 7 else comp
    linhas = [f"<tr><td class='f'>{e(cargo.title())}</td><td class='num'>{milhar(x.get('servidores') or 0)}</td>"
              f"<td class='num'>{brl(x.get('proventos'))}</td></tr>"
              for cargo, x in list((fo.get("porCargo") or {}).items())[:15]]
    return (f"<h2>Folha de pagamento da câmara ({mes})</h2><p>Só totais por cargo: o site não publica nome "
            f"nem salário de servidor. São {milhar(fo['servidores'])} pessoas e {brl(fo.get('proventos'))} "
            f"de folha bruta no mês.</p>" + tabela(["Cargo", "#Pessoas", "#Folha bruta"], linhas))


def _motivo_faltante(sl):
    try:
        m = json.load(open(ROOT / "config/motivos_faltantes.json"))["camaras"].get(sl)
    except Exception:
        m = None
    if m:
        return m.removeprefix("não verificado: ")
    return "o portal de transparência desta câmara ainda não é coletado pelo site"


def bloco_despesas_vereador(nome, sl, c, d, ver, nv, vb, ano):
    """14/12/2026 (dono): TODA câmara tem o bloco, mesmo sem gasto coletado — subsídio de cada
    vereador e diárias/verba/outras separados; sem empenho coletado, "não verificado" com motivo
    por vereador, nunca bloco ausente nem zero disfarçado."""
    desp_v = cvb.despesas_por_vereador(d) if d else {}
    inst = (d or {}).get("despesasInstitucionais") or {}
    tem_emp = bool(inst.get("despesas"))
    pessoas = list(ver)
    if not pessoas:
        camada, _pn = _camada(sl)
        eleitos = ((camada or {}).get("tse") or {}).get("eleitos") or []
        pessoas = [{"nome": x["nome"], "cargo": "Vereador(a) eleito(a) em 2024 (TSE)"} for x in eleitos]
    if not pessoas:
        return (f"<h2>Despesas de cada vereador em {ano}</h2><p class='aviso'><b>Não verificado:</b> "
                "a lista de vereadores desta câmara ainda não foi coletada nem consta da camada "
                "básica do TSE; subsídio, diárias e verba de cada vereador ficam não verificados "
                "até a coleta. Quem quiser os valores pode pedir à câmara pela Lei de Acesso à "
                "Informação (e-SIC).</p>")
    portal_f = (((c or {}).get("portalTransparencia") or "") + "?AcessoIndividual=lnkDespesasVerbasIndenizatorias") if (c or {}).get("portalTransparencia") \
        else (d or {}).get("portalOficial")
    def cel(x, rot):
        if x and x["porCategoria"].get(rot):
            return brl(x["porCategoria"][rot])
        return "—" if tem_emp else "não verificado"
    linhas = []
    ordenadas = sorted(pessoas, key=lambda v: (-((desp_v.get(v["nome"]) or {}).get("total") or 0), v["nome"]))
    for v in ordenadas:
        x = desp_v.get(v["nome"])
        det = ""
        if x:
            emps = "".join(f"<li>{data_br(em.get('data'))} · {e(cvb.rotulo_categoria(em))} · pago {brl(cvb.valor_pago(em))}"
                           + (f" (empenhado {brl(em.get('empenhado'))})" if em.get("empenhado") is not None
                              and abs((em.get("empenhado") or 0) - cvb.valor_pago(em)) > 0.005 else "")
                           + (f" · empenho {e(em['empenho'])}" if em.get("empenho") else "")
                           + f" — {e(sem_cpf((em.get('descricao') or '')[:160]))}</li>" for em in x["empenhos"][:120])
            meses = " · ".join(f"{m[5:]}/{m[:4]} {brl(v_)}" for m, v_ in x["porMes"].items())
            det = (f"<details><summary>{len(x['empenhos'])} empenho(s) em {ano}</summary>"
                   + (f"<p style='font-size:.82rem;margin:6px 0 0'>Por mês: {e(meses)}</p>" if meses else "")
                   + f"<ul style='margin:6px 0 0 18px'>{emps}</ul>"
                   + (f"<p style='font-size:.82rem'>Mostrando os 120 empenhos mais recentes de {len(x['empenhos'])}.</p>" if len(x["empenhos"]) > 120 else "")
                   + "</details>")
        outras = sum(val for rot, val in (x or {}).get("porCategoria", {}).items()
                     if rot not in ("Diárias", "Verba indenizatória"))
        sub_v = v.get("subsidioMensal")
        linhas.append(f"<tr><td class='f'>{e(v['nome'])}{det}</td>"
                      f"<td class='num'>{brl(sub_v) if sub_v else 'não verificado'}</td>"
                      f"<td class='num'>{cel(x, 'Diárias')}</td>"
                      f"<td class='num'>{cel(x, 'Verba indenizatória')}</td>"
                      f"<td class='num'>{brl(outras) if outras else ('—' if tem_emp else 'não verificado')}</td>"
                      f"<td class='num'><b>{brl(x['total']) if x else ('—' if tem_emp else 'não verificado')}</b></td></tr>")
    if tem_emp:
        intro = ("Como na Câmara de Campo Grande: o que o portal de transparência atribui a cada vereador — empenhos em que o "
                 "favorecido é o próprio vereador, separados em diárias, verba indenizatória (elemento 3.3.90.93) e outras "
                 "despesas atribuíveis (passagens, vencimentos e demais elementos, detalhados em cada linha). O valor das colunas é o "
                 "<b>pago</b> informado pelo portal: empenho ainda não pago entra com pago zero, e o empenhado aparece no detalhe de "
                 "cada linha. <b>Não entra aqui</b> o que o portal não "
                 "separa por vereador: a folha agregada, os servidores e os gastos da câmara como instituição. Vereador com "
                 "\"—\" não teve empenho em seu nome no portal neste ano.")
        if vb:
            intro += (" <b>Notas fiscais de cada vereador: não verificado</b> — o portal mostra o valor da verba pago a cada "
                      "vereador, mas não publica as notas fiscais nem a prestação de contas de cada um. Quem quiser as notas "
                      "pode pedir à câmara pela Lei de Acesso à Informação (e-SIC).")
        else:
            intro += (" <b>Verba indenizatória: não verificado</b> — não há empenho de indenização (elemento 3.3.90.93) pago a "
                      "vereador neste portal; se a câmara paga verba indenizatória, ela não aparece separada por vereador. "
                      "<b>Notas fiscais de cada vereador: não verificado</b> — o portal não publica notas separadas por vereador "
                      "nem prestação de contas de cada um; quem quiser pode pedir pela Lei de Acesso à Informação (e-SIC).")
        if vb and portal_f:
            intro += f" <a href='{e(portal_f)}' target='_blank' rel='noopener'>Ver as verbas indenizatórias no portal da câmara ↗</a>"
    else:
        motivo = (nv.get("despesas") or "").removeprefix("não verificado: ") or _motivo_faltante(sl)
        intro = (f"<b>Não verificado:</b> {e(motivo)}. Por isso diárias, verba indenizatória e outras despesas de cada "
                 "vereador aparecem como não verificadas — não é zero, é falta de publicação coletável. O subsídio aparece "
                 "quando a folha publicada traz o valor de cada vereador. Quem quiser os gastos de cada vereador pode pedir "
                 "à câmara pela Lei de Acesso à Informação (e-SIC).")
    return (f"<h2>Despesas de cada vereador em {ano}</h2><p>{intro}</p>"
            + tabela(["Vereador(a)", "#Subsídio mensal", f"#Diárias {ano} (pago)", f"#Verba indenizatória {ano} (pago)",
                      f"#Outras despesas {ano} (pago)", f"#Total {ano} (pago)"], linhas))


def pagina(nome, sl, c, d, st=None):
    url = f"/camara-municipal/{sl}/"
    ver = (d or {}).get("vereadores") or []
    n_at = len([v for v in ver if not v.get("exVereador")])  # ex-vereadores ficam na tabela do ano, fora da contagem
    inst = (d or {}).get("despesasInstitucionais") or {}
    ano = ANO
    sub = [v["subsidioMensal"] for v in ver if v.get("subsidioMensal")]
    dia_tot = sum(v.get(f"totalDiarias{ano}") or 0 for v in ver)
    dia_n = sum(v.get(f"numDiarias{ano}") or 0 for v in ver)
    tem = bool(ver or inst.get("totalGeral") or (d or {}).get("folhaCamara")
               or ((d or {}).get("contratos") or {}).get("lista"))
    blocos, itens = [], []
    if ver:
        itens.append((milhar(n_at), "vereadores"))
    if sub:
        itens.append((brl(max(set(sub), key=sub.count)), "subsídio mensal de vereador" + (" (o mais comum)" if len(set(sub)) > 1 else "")))
    if dia_n:
        itens.append((brl(dia_tot), f"em diárias de vereadores em {ano} ({milhar(dia_n)} diárias)"))
    if inst.get("totalGeral"):
        itens.append((brl(inst["totalGeral"]), f"pagos pela Câmara em {ano} ({milhar(inst.get('totalNotas') or 0)} empenhos)"))
    if itens:
        blocos.append("<div class='resumo-grid'>" + "".join(
            f"<div class='resumo-item'><div class='resumo-val'>{e(v)}</div><div class='resumo-label'>{e(l)}</div></div>" for v, l in itens) + "</div>")
    nota = (d or {}).get("notaFinanceiro") or (c or {}).get("notaSemDados")
    nv = dict((d or {}).get("naoVerificado") or {})
    if d and not ((d.get("contratos") or {}).get("lista")) and "contratos" not in nv:
        nv["contratos"] = (f"não verificado: a coleta do portal ({d.get('sistema') or 'sistema do portal'}) não "
                           "trouxe a lista de contratos assinados no ano nesta rodada; os contratos publicados "
                           "no PNCP estão no bloco de dados básicos")
    if d and "licitacoes" not in nv:
        nv["licitacoes"] = ("não verificado: as licitações do portal da câmara não são coletadas separadamente; "
                            "as contratações publicadas no PNCP estão no bloco de dados básicos")
    vb = cvb.verba_por_vereador(d) if d else {}
    if d and (inst.get("despesas") or vb):  # mesmo critério da coleta (código do elemento 3.3.90.93), para todas as câmaras
        nv.pop("verbaIndenizatoria", None)
        if vb:
            nv["notasFiscais"] = "não verificado: " + cvb.TEXTO_NOTAS
        else:
            nv["verbaIndenizatoria"] = cvb.TEXTO_SEM
            nv["notasFiscais"] = "não verificado: " + cvb.TEXTO_NOTAS_SEM_VERBA
    st = st or {}
    sit, desde = st.get("situacao"), data_br((st.get("semRespostaDesde") or "")[:10])
    nota_fonte = f" {e(st['notaFonte'])}" if st.get("notaFonte") else ""
    if sit == "fora_do_ar":
        blocos.append(f"<p class='aviso'><b>Fonte fora do ar desde {desde}.</b> O portal de transparência da câmara não responde há "
                      f"{st.get('diasSemResposta')} dias seguidos.{nota_fonte} O robô tenta de novo a cada coleta e volta a coletar sozinho "
                      "quando o portal responder." + (" Os números abaixo são da última coleta que funcionou." if tem else "") + "</p>")
        # 23/12/2026 (pedido do dono): com a fonte fora do ar, a página traz o pedido de acesso à informação pronto
        cidade = e((c or {}).get("cidade") or "")
        blocos.append(
            f"<details><summary><b>LAI pronta</b> para pedir os dados enquanto o portal está fora do ar</summary>"
            f"<p>À Câmara Municipal de {cidade}. Com fundamento no art. 5º, XXXIII, da Constituição e nos arts. 7º, 8º, 10 "
            f"e 11 da Lei nº 12.527/2011, solicito: 1) a informação sobre o motivo de o portal de transparência da Câmara "
            f"não responder desde {desde} e a data prevista para o restabelecimento; 2) enquanto isso, em formato aberto "
            f"(planilha ou CSV), as despesas da Câmara em {ANO} desde {desde} — empenhos, liquidações e pagamentos, com "
            f"credor, CNPJ, data, valor e objeto; 3) os subsídios e as diárias pagos aos vereadores no mesmo período, por "
            f"vereador e mês; 4) os contratos assinados em {ANO}, com fornecedor, CNPJ, objeto, valor e vigência; 5) se "
            f"alguma dessas informações não existir, a declaração expressa disso. Prazo legal: 20 dias, prorrogável por "
            f"10.</p>" + (f"<p><a href='{e(c['portal'])}' target='_blank' rel='noopener'>Site oficial da Câmara ↗</a> "
                          "(procure o e-SIC ou o Serviço de Informação ao Cidadão).</p>" if (c or {}).get("portal") else "")
            + "</details>")
    elif sit == "sem_resposta":
        blocos.append(f"<p class='aviso'><b>Sem resposta desde {desde}.</b> {e((lambda m_: m_[:1].upper() + m_[1:])(st.get('motivo') or 'o portal não respondeu na última coleta'))}. "
                      "Se continuar assim por 7 dias seguidos, a câmara passa a constar como fonte fora do ar. "
                      + ("Os números abaixo são da última coleta que funcionou." if tem else "") + "</p>")
    elif sit == "no_ar_sem_codigo":
        blocos.append("<p class='aviso'><b>Portal voltou a responder.</b> A coleta começa depois de confirmado o código da câmara no portal.</p>")
    if not tem and not _camada(sl)[0]:  # com a camada básica, o aviso fica em "Dados detalhados"
        blocos.append("<p class='aviso'><b>Dados ainda não coletados.</b> O site ainda não reúne os gastos desta câmara. "
                      + ("Enquanto isso, os dados podem ser consultados no portal oficial da própria câmara." if (c or {}).get("portal")
                         else "O portal de transparência desta câmara ainda está sendo identificado.") + "</p>")
        if (c or {}).get("notaSemDados"):
            blocos.append(f"<p class='aviso'>{e(c['notaSemDados'])}</p>")
    elif nota and "subsidio" not in nv:
        blocos.append(f"<p class='aviso'>{e(nota)}</p>")
    if nv:
        rot = {"subsidio": "Subsídio dos vereadores", "verbaIndenizatoria": "Verba indenizatória por vereador",
               "notasFiscais": "Notas fiscais de cada vereador", "vereadores": "Lista de vereadores",
               "despesas": "Despesas da câmara (empenhos)", "contratos": "Contratos no portal",
               "licitacoes": "Licitações no portal"}
        blocos.append("<p class='aviso'><b>Não verificado</b><br>" + "<br>".join(
            f"{e(rot.get(k, k))}: {e(str(v).removeprefix('não verificado: '))}." for k, v in nv.items()) + "</p>")
    if tem:
        blocos.append(bloco_siconfi(sl))
    if ver:
        if sub or dia_n:
            def _obs(v):
                if v.get("exVereador"):
                    x = v["exVereador"]
                    return (f" · {e(x['motivo'])} · <a href='{e(x['fonte'])}' rel='noopener' target='_blank'>fonte</a>")
                return f" · {e(v['naoVerificadoSubsidio'])}" if v.get("naoVerificadoSubsidio") else ""
            linhas = [f"<tr><td class='f'>{e(v['nome'])}<small>{e(v.get('cargo') or '')}{' · ' + e(v['referenciaFolha']) if v.get('referenciaFolha') else ''}"
                      f"{_obs(v)}</small></td>"
                      f"<td class='num'>{brl(v['subsidioMensal']) if v.get('subsidioMensal') is not None and (v.get('subsidioMensal') or v.get('referenciaFolha')) else ('não verificado' if 'subsidio' in nv else '—')}</td>"
                      f"<td class='num'>{brl(v.get(f'totalDiarias{ano}')) if v.get(f'totalDiarias{ano}') else '—'}</td>"
                      f"<td class='num'>{milhar(v.get(f'numDiarias{ano}') or 0)}</td></tr>"
                      for v in sorted(ver, key=lambda v: (-(v.get(f'totalDiarias{ano}') or 0), v["nome"]))]
            blocos.append(f"<h2>Vereadores</h2>" + tabela(["Vereador(a)", "#Subsídio mensal", f"#Diárias {ano}", "#Nº de diárias"], linhas))
            nvr = (d or {}).get("diariasNaoVereadores") or {}
            if nvr.get("pessoas"):  # 03/12/2026: quem o TSE 2024 não confirma não entra como vereador (scripts/vereadores_tse.py)
                um = nvr["pessoas"] == 1
                blocos.append(f"<p style='font-size:.85rem;color:var(--ink-soft)'>Fora desta lista: {brl(nvr['total'])} em {milhar(nvr['diarias'])} "
                              f"{'diária paga' if nvr['diarias'] == 1 else 'diárias pagas'} a {milhar(nvr['pessoas'])} "
                              f"{'pessoa que não é vereadora (não consta como eleita nem suplente' if um else 'pessoas que não são vereadoras (não constam como eleitas nem suplentes'} "
                              "no TSE de 2024 — por exemplo, servidores e motoristas). Esse valor está no total pago pela Câmara.</p>")
        else:
            blocos.append("<h2>Vereadores</h2><p>O sistema desta câmara publica a lista de vereadores, mas não os valores pagos a cada um.</p>"
                          + tabela(["Vereador(a)", "Partido"], [f"<tr><td class='f'>{e(v['nome'])}</td><td>{e(v.get('partido') or '—')}</td></tr>"
                                                                 for v in sorted(ver, key=lambda v: v["nome"])]))
        leg = (d or {}).get("legislativo") or {}
        if leg:
            ano_leg = leg.get("ano") or ano
            blocos.append(
                f"<h2>Legislativo (SAPL)</h2><p>Dados legislativos do sistema da própria câmara "
                f"(SAPL/Interlegis), conferidos um a um: os {milhar(len(ver))} vereadores acima têm "
                f"mandato na {e(leg.get('legislatura'))}ª legislatura "
                f"({data_br(leg.get('legislaturaInicio'))} a {data_br(leg.get('legislaturaFim'))}) e "
                f"confirmação no TSE de 2024. São {milhar(leg.get('materiasTotal') or 0)} matérias "
                f"legislativas no total ({milhar(leg.get('materiasAno') or 0)} em {ano_leg} e "
                f"{milhar(leg.get('materiasAnoAnterior') or 0)} em {ano_leg - 1}) e "
                f"{milhar(leg.get('sessoesTotal') or 0)} sessões plenárias "
                f"({milhar(leg.get('sessoesAno') or 0)} com início em {ano_leg}). "
                + (f"O financeiro (subsídio, diárias, empenhos e CEAP) vem do portal Betha da câmara, "
                   f"coletado e mostrado nos blocos de dados detalhados.</p>" if inst.get("despesas") else
                   f"O SAPL não traz financeiro (subsídio, diária, empenho): financeiro "
                   f"<b>não verificado</b> até a coleta do portal Betha da câmara ser confirmada na fonte.</p>")
                + "".join(f"<p class='aviso'><b>Divergência visível:</b> {e(x)}</p>"
                          for x in leg.get("divergencias") or [])
                + "".join(f"<p class='aviso'>{e(x)}</p>" for x in leg.get("problemaNaFonte") or []))
        # 13/12/2026 (dono): despesas de cada vereador, como na Câmara de CG — ranking com o que o portal
        # atribui à pessoa (favorecido = vereador), por categoria, com os empenhos um a um. O que o portal
        # não separa por vereador (folha agregada, servidores, fornecedores) fica institucional, sem atribuição.
        desp_v = cvb.despesas_por_vereador(d) if d else {}
        blocos.append(bloco_despesas_vereador(nome, sl, c, d, ver, nv, vb, ano))
        if desp_v:
            # divergência visível: a listagem de diárias do portal × os empenhos de diárias pagos
            div_dia = []
            for v in ver:
                lst = v.get(f"totalDiarias{ano}") or 0
                emp = (desp_v.get(v["nome"]) or {}).get("porCategoria", {}).get("Diárias") or 0
                if lst and abs(lst - emp) > 0.01:
                    div_dia.append(f"{v['nome']}: listagem de diárias {brl(lst)} × empenhos pagos {brl(emp)} (diferença de {brl(abs(lst - emp))})")
            if div_dia:
                blocos.append("<p class='aviso'><b>Sinal de atenção — divergência na fonte:</b> a listagem de diárias do portal e os empenhos "
                              "de diárias pagos não somam o mesmo valor para " + e("; ".join(div_dia)) + ". Os dois números são do próprio portal "
                              "e ficam visíveis: a tabela de vereadores usa a listagem de diárias; a de despesas de cada vereador usa os empenhos pagos.</p>")
        folha_ag = cvb.folha_agregada(d) if d else {}
        if folha_ag and not sub:
            linhas_fa = []
            for nome_f, x in sorted(folha_ag.items()):
                ult = x.get("ultimoPago") or {}
                linhas_fa.append(f"<tr><td class='f'>{e(nome_f.title())}</td><td class='num'>{brl(x['totalPago'])}</td>"
                                 f"<td class='num'>{brl(ult.get('pago')) if ult.get('pago') else '—'}</td>"
                                 f"<td>{e(ult['competencia'][5:] + '/' + ult['competencia'][:4]) if ult.get('competencia') else '—'}</td></tr>")
            blocos.append(f"<h2>Folha de pagamento dos vereadores (agregada) em {ano}</h2>"
                          f"<p>O portal empenha a folha em nome do conjunto, sem separar por vereador; por isso o subsídio de cada um fica "
                          f"\"<b>não verificado</b>\" e nenhum valor da folha é atribuído a um vereador. Abaixo, o que o portal mostra: o total pago "
                          f"no ano e o último mês pago de cada folha.</p>"
                          + tabela(["Folha (como vem no portal)", f"#Pago em {ano}", "#Último mês pago", "Competência"], linhas_fa))
        dias = sorted(((x, v["nome"]) for v in ver for x in v.get("diarias") or [] if str(x.get("data", "")).startswith(str(ano))),
                      key=lambda t: t[0].get("data") or "", reverse=True)
        if dias:
            blocos.append(f"<h2>Diárias pagas a vereadores em {ano}</h2><p>As mais recentes, com a descrição publicada pela câmara.</p>" + tabela(
                ["Data", "Vereador(a)", "Descrição", "#Valor"],
                [f"<tr><td>{data_br(x.get('data'))}</td><td class='f'>{e(n)}</td><td>{e(sem_cpf((x.get('descricao') or '')[:220]))}</td>"
                 f"<td class='num'>{brl(x.get('valor'))}</td></tr>" for x, n in dias[:30]]))
    if not ver:
        blocos.append(bloco_despesas_vereador(nome, sl, c, d, ver, nv, vb, ano))
    if d:
        blocos.append(bloco_ceap(d))
        blocos.append(bloco_folha_camara(d))
        try:
            from gerar_paginas_prefeituras import bloco_contratos_portal
            blocos.append(bloco_contratos_portal(d))
        except Exception:
            pass
    if inst.get("porCategoria"):
        blocos.append(f"<h2>Gastos da Câmara em {ano}</h2><p>Gasto da câmara como instituição (folha de servidores, contratos, fornecedores), "
                      "que não dá para atribuir a um vereador.</p>" + barras(list(inst["porCategoria"].items())[:8]))
        if inst.get("despesas"):
            blocos.append("<h2>Maiores pagamentos</h2>" + tabela(["Data", "Fornecedor", "Categoria", "#Valor"], [
                f"<tr><td>{data_br(x.get('data'))}</td><td class='f'>{e(sem_cpf(x.get('fornecedor')))}</td><td>{e(x.get('categoria') or '')}</td>"
                f"<td class='num'>{brl(x.get('valor'))}</td></tr>" for x in sorted(inst["despesas"], key=lambda x: -(x.get("valor") or 0))[:20]]))
    fonte = []
    if (c or {}).get("sistema") or (d or {}).get("sistema"):
        fonte.append(f"Sistema de transparência: {e((d or {}).get('sistema') or c.get('sistema'))}.")
    portal = (d or {}).get("portalOficial") or (c or {}).get("portal")
    if portal:
        fonte.append(f"<a href='{e(portal)}' target='_blank' rel='noopener'>Portal oficial da Câmara de {e(nome)} ↗</a>")
    if d and d.get("ultimaAtualizacao"):
        fonte.append(f"Coletado em {data_br(d['ultimaAtualizacao'][:10])}.")
    basico = bloco_basico(sl, nome, tem)
    if basico:  # 10/12/2026: camada básica primeiro; o que vem do portal da câmara fica em "Dados detalhados"
        cab_det = "<h2 class='camada'>Dados detalhados (portal da câmara)</h2>"
        if not tem:
            cab_det += ("<p>O site ainda não coleta o portal de transparência desta câmara, por isso não há folha, diárias nem empenho a "
                        "empenho. Falta: " + ("confirmar o código da câmara no portal antes de coletar." if sit == "no_ar_sem_codigo" else
                                              "o portal responder (fora do ar)." if sit == "fora_do_ar" else
                                              ("a consulta de execução detalhada de despesas no portal (o portal responde, mas não publica empenho a empenho)."
                                               if "consulta de execução detalhada" in (st.get("motivo") or "") else
                                               "confirmar a entidade da câmara nos registros do portal (o portal responde, mas nenhum registro confirma a entidade)."
                                               if "entidade principal não confirmada" in (st.get("motivo") or "") else
                                               "o portal voltar a responder com dados.") if sit == "sem_resposta" else
                                              "o sistema do portal ainda não é lido pelo robô." if (c or {}).get("sistema") else
                                              "identificar o portal de transparência da câmara.") + "</p>"
                        + (f"<p class='aviso'>{e(c['notaSemDados'])}</p>" if (c or {}).get("notaSemDados") else ""))
        blocos = [basico, cab_det] + blocos
    if d:
        blocos.append(caminho_dinheiro.bloco_html("camara", sl, d, e, brl, milhar, tabela, data_br))
    _be = bev.bloco_camara(sl)
    if _be:
        blocos.append(_be)
    blocos.append("<h2>Fonte</h2><p>" + " ".join(fonte or ["Portal de transparência ainda não identificado."]) + "</p>")

    if dia_n or inst.get("totalGeral"):
        resumo = (f"Câmara Municipal de {nome}: {n_at} vereadores"
                  + (f", {compacto(dia_tot)} em diárias" if dia_n else "")
                  + (f" e {compacto(inst['totalGeral'])} pagos pela câmara" if inst.get("totalGeral") else "") + f" em {ano}.")
        titulo = (f"Câmara de {nome} (MS): {compacto(inst['totalGeral'])} pagos em {ano}" if inst.get("totalGeral")
                  else f"Câmara de {nome} (MS): {compacto(dia_tot)} em diárias em {ano}") + " | Cofre Aberto MS"
    elif ver:
        resumo = f"Câmara Municipal de {nome}: os {n_at} vereadores. Os valores pagos ainda não estão disponíveis em dados abertos."
        titulo = f"Câmara de {nome} (MS): os {n_at} vereadores em {ano} | Cofre Aberto MS"
    elif d:
        resumo = (f"Câmara Municipal de {nome} (MS): vereadores eleitos, folha e contratos do portal da câmara, "
                  "despesa declarada ao Tesouro e limites da Constituição.")
        titulo = f"Câmara Municipal de {nome} (MS) em {ano}: vereadores e gastos | Cofre Aberto MS"
    else:
        resumo = (f"Câmara Municipal de {nome} (MS): vereadores eleitos, despesa declarada ao Tesouro, limites da Constituição e contratos no PNCP. "
                  "O portal da câmara ainda não é coletado pelo site." if _camada(sl)[0] else
                  f"Câmara Municipal de {nome} (MS): vereadores e gastos em {ano}. Dados ainda não coletados pelo site.")
        titulo = f"Câmara Municipal de {nome} (MS) em {ano}: vereadores e gastos | Cofre Aberto MS"
    correcao = ""
    try:
        for cc in json.load(open(ROOT / "config" / "correcoes_paginas.json", encoding="utf-8")).get("correcoes", []):
            if cc.get("grupo") == "camara-municipal" and cc.get("nome") == nome and HOJE.isoformat() <= str(cc.get("ate")):
                correcao += (f"<p class='correcao' style='font-size:.82rem;color:var(--ink-soft,#9aa0a6);border-left:3px solid var(--border,#3a3f47);"
                             f"padding:4px 10px;margin:8px 0 14px'>Correção em {data_br(cc['data'])}: {e(cc.get('texto') or '')}</p>")
    except Exception:
        pass
    _cb, _pn = _camada(sl)
    _ref = next((v.get("referenciaFolha") for v in ver if v.get("subsidioMensal")), None)
    faq_html, faq_ld = faq_municipal.camara(nome, _cb, n_at, max(set(sub), key=sub.count) if sub else None, _ref, _pn,
                                            portal_coletado=bool(d))
    corpo = f"""{voltar("/camara-municipal/")}
<p class="breadcrumb"><a href="/">Início</a> / <a href="/camara-municipal/">Câmaras de MS</a> / {e(nome)} · <a href="/vereadores/">Ver todos os vereadores de MS</a></p>
<article><h1>Câmara Municipal de {e(nome)}<span class="status {'ok' if tem else 'nao'}">{'dados detalhados' if tem else ('dados básicos' if _camada(sl)[0] else 'dados ainda não coletados')}</span></h1>
<p class="cargo" style="margin-bottom:16px">{e(resumo)}</p>
{correcao}{rkt.bloco_html("camara", sl, esc=e)}{''.join(blocos)}
{f'<p style="margin-top:18px"><a href="/perguntas/quanto-ganha-um-vereador-de-{sl}/">Quanto ganha um vereador de {e(nome)}? →</a></p>' if (ROOT / "perguntas" / f"quanto-ganha-um-vereador-de-{sl}" / "index.html").exists() else ''}<p style="margin-top:18px"><a href="/municipio/{sl}/">{e(nome)}: emendas parlamentares e transferências da União →</a></p>
<div class="acoes" style="margin-top:12px"><a class="btn prim" href="/cofre-aberto-ms.html#aba=camaras-ms">Câmaras MS no painel</a>
{'<a class="btn" href="/dados/csv/camaras_interior.csv" download>Baixar planilha (CSV)</a>' if tem else ''}</div>
{faq_html}
</article>"""
    org = {"@type": "GovernmentOrganization", "name": f"Câmara Municipal de {nome}", "url": SITE + url, "areaServed": {"@type": "City", "name": f"{nome} (MS)"}}
    jsonld = {"@context": "https://schema.org", "@graph": [org] + ([faq_ld] if faq_ld else [])}
    if ("[servidor]" in corpo or "[pessoa]" in corpo) and str(HOJE) <= NOTA_NOMES_ATE:
        corpo = corpo.replace("</article>", NOTA_NOMES_16_12.format(txt="nomes de servidores que apareciam na descrição de empenhos ou como "
                              "favorecido de diárias foram trocados por [servidor] e, nas descrições, nomes de outras pessoas físicas (pacientes, "
                              "beneficiários, alunos, requerentes) por [pessoa]; valores e datas não mudaram.") + "</article>", 1)
    html = cabecalho(titulo, resumo[:300], url, None, jsonld, tipo="website").replace("</style>", CSS_EXTRA + CSS_VOLTAR + CSS + faq_municipal.CSS + "</style>", 1) + corpo + RODAPE
    sistema = (d or {}).get("sistema") or (c or {}).get("sistema") or ""
    partes = {"folha": bool(sub), "diárias": bool(dia_n), "despesas": bool(inst.get("totalGeral"))}
    # grupos do índice (02/12/2026): com dados; sem dados (portal conhecido de sistema já atendido, sem coleta: fora do ar,
    # sem resposta ou código não confirmado); em breve (portal não identificado ou sistema ainda não atendido)
    grupo = "com" if tem else ("sem" if (sistema.startswith("Fiorilli") and (c or {}).get("portal")) else "breve")
    motivo = ""
    if grupo == "breve":  # 10/12/2026: o motivo de não ter o detalhado também nas câmaras sem portal coletado
        motivo = (("" if sistema.lower().startswith("sistema") else "sistema ") + f"{sistema} ainda não coletado pelo site" if sistema and not sistema.lower().startswith("a identificar")
                  else "portal da câmara não identificado")
    if grupo == "sem":
        motivo = ({"fora_do_ar": f"fonte fora do ar desde {data_br((st.get('semRespostaDesde') or '')[:10])}",
                   "sem_resposta": f"sem resposta desde {data_br((st.get('semRespostaDesde') or '')[:10])}"}.get(sit)
                  or ({True: "sistema Fiorilli: código da câmara no portal ainda não confirmado"}.get("código" in ((c or {}).get("notaSemDados") or ""))
                      or ({True: "portal Fiorilli com erro no servidor"}.get("500" in ((c or {}).get("notaSemDados") or "")))
                      or (c or {}).get("notaSemDados"))
                  or ("coleta configurada: os dados entram na próxima coleta diária do robô" if (c or {}).get("dadosUrl") else "ainda sem coleta"))
    return {"slug": sl, "nome": nome, "tem": tem, "vereadores": n_at, "diarias": dia_tot, "pago": inst.get("totalGeral") or 0,
            "sistema": sistema, "partes": partes, "completude": sum(partes.values()), "grupo": grupo, "situacao": sit, "motivo": motivo, "html": html}


def main():
    muns = carregar("municipios_index.json") or {}
    if not muns:
        print("⚠️ municipios_index.json vazio — páginas de câmara não geradas")
        return
    cfg = config()
    status = (carregar("camaras_status.json") or {}).get("camaras") or {}
    status = {**status_provisorio(), **status}
    paginas = []
    for nome in sorted(muns, key=lambda n: chave(n)):
        if nome == "Campo Grande":  # a Câmara de CG tem o hub /camara-municipal/campo-grande/ e as páginas /vereador/
            continue
        sl = slug(nome)
        d = carregar(f"camaras/{sl}.json") if (DADOS / "camaras" / f"{sl}.json").exists() else None
        paginas.append(pagina(nome, sl, cfg.get(chave(nome)), d, status.get(sl)))
    PASTA.mkdir(exist_ok=True)
    validos, mudou = set(), 0
    for p in paginas:
        arq = PASTA / p["slug"] / "index.html"
        validos.add(arq.parent)
        mudou += escreve_se_mudou(arq, p["html"]) or 0
    for d in PASTA.iterdir():
        # 26/12/2026: camara-municipal/campo-grande/ é o hub da Câmara de CG (scripts/gerar_hub_camara_cg.py), não câmara do interior
        if d.is_dir() and d not in validos and d.name != "campo-grande":
            for f in d.iterdir():
                f.unlink()
            d.rmdir()
    com = [p for p in paginas if p["tem"]]
    G = {"com": sorted(com, key=lambda p: (-p["completude"], chave(p["nome"]))),
         "sem": sorted((p for p in paginas if p["grupo"] == "sem"), key=lambda p: chave(p["nome"])),
         "breve": sorted((p for p in paginas if p["grupo"] == "breve"), key=lambda p: chave(p["nome"]))}
    selo = {"fora_do_ar": "<span class='status nao'>fora do ar</span>", "sem_resposta": "<span class='status nao'>sem resposta</span>"}
    nome_link = lambda p: (f"<a href='/camara-municipal/{p['slug']}/'>{e(p['nome'])}</a>" + selo.get(p["situacao"], ""))
    linha = lambda p, *tds: f"<tr data-n='{e(chave(p['nome']).lower())}'><td>{nome_link(p)}</td>" + "".join(tds) + "</tr>"
    tab = lambda cab, linhas_: (f"<div class='tabela-wrap'><table class='lst'><thead><tr>{cab}</tr></thead><tbody>{''.join(linhas_)}</tbody></table></div>")
    sec_com = tab(f"<th>Câmara</th><th>Dados publicados</th><th class='num'>Vereadores</th><th class='num'>Pago em {ANO}</th>", [
        linha(p, f"<td>{e(', '.join(k for k, v in p['partes'].items() if v) or 'lista de vereadores')}</td>",
              f"<td class='num'>{milhar(p['vereadores']) if p['vereadores'] else '—'}</td>", f"<td class='num'>{brl(p['pago']) if p['pago'] else '—'}</td>")
        for p in G["com"]])
    # 10/12/2026: "Sem dados" e "Em breve" viram um grupo só — todas têm a página com os dados básicos (TSE, SICONFI e PNCP)
    so_basicos = sorted(G["sem"] + G["breve"], key=lambda p: chave(p["nome"]))
    sec_bas = tab("<th>Câmara</th><th>Dados básicos</th><th>Por que ainda não há o detalhado</th>", [
        linha(p, "<td>TSE, SICONFI e PNCP</td>", f"<td>{e(p['motivo'] or 'portal ainda não coletado')}</td>") for p in so_basicos])
    n_bas = len([1 for v in ((carregar("camada_basica.json") or {}).get("municipios") or {}).values() if slug(v.get("cidade") or "") in {p["slug"] for p in paginas}]) if any("slug" in p for p in paginas) else len(paginas)
    idx = cabecalho(f"Câmaras municipais de MS: {n_bas} com dados básicos, {len(com)} com dados detalhados | Cofre Aberto MS",
                    f"As câmaras dos {len(paginas)} municípios do interior de MS: vereadores, subsídio, diárias e gastos de cada câmara, quando publicados em dados abertos.",
                    "/camara-municipal/", None, {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Câmaras municipais de MS", "url": SITE + "/camara-municipal/"},
                    tipo="website").replace("</style>", CSS_EXTRA + CSS + "</style>", 1) + f"""<p class="breadcrumb"><a href="/">Início</a> / Câmaras de MS · <a href="/vereadores/">Ver todos os vereadores de MS</a></p>
<article><h1>Câmaras municipais de MS</h1><p class="cargo" style="margin-bottom:12px">{n_bas} câmaras com dados básicos (TSE, SICONFI e PNCP); {len(com)} com dados detalhados (portal da câmara).
A Câmara de Campo Grande tem <a href="/camara-municipal/campo-grande/">página própria</a>. Clique no nome para ver vereadores, diárias e gastos.</p>
<input class="busca" id="busca-cam" type="search" placeholder="buscar cidade…" oninput="var q=this.value.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase().replace(/[^a-z]/g,'');document.querySelectorAll('.grupo-cam tbody tr').forEach(function(t){{t.style.display=t.dataset.n.indexOf(q)>-1?'':'none'}})">
<section class="grupo-cam" id="com-dados"><h2>Dados detalhados ({len(G['com'])})</h2>
<p>Portal da câmara coletado (vereadores, folha, diárias e despesas, quando publicados), mais os dados básicos das fontes nacionais.
As mais completas primeiro.</p>{sec_com}</section>
<section class="grupo-cam" id="so-basicos"><h2>Só dados básicos ({len(so_basicos)})</h2>
<p>Vereadores eleitos (TSE), despesa e repasse da câmara (Tesouro Nacional, SICONFI), limites da Constituição e contratos no PNCP.
Clique no nome para ver. Ao lado, o motivo de ainda não haver os dados detalhados do portal da câmara.</p>{sec_bas}</section>
</article>""" + RODAPE
    escreve_se_mudou(PASTA / "index.html", idx)
    # sitemap.xml: montado só por scripts/gerar_sitemap.py (passo final do robô), a partir de todas as páginas publicadas
    escreve_se_mudou(DADOS / "camaras_index.json", json.dumps({p["nome"]: f"/camara-municipal/{p['slug']}/" for p in paginas},
                                                              ensure_ascii=False, separators=(",", ":")))
    print(f"✅ {len(paginas)} páginas de câmara ({len(com)} com dados; {mudou} alteradas) + índice /camara-municipal/")


if __name__ == "__main__":
    main()
