#!/usr/bin/env python3
"""Relatório PRIVADO de nomeações cruzadas (pedido do dono em 30/12/2026).

Lê a saída do cruzamento (`pente_fino_tmp/nepotismo/nepotismo_cruzado.json`) e gera um HTML único e autossuficiente
(sem nenhum recurso externo) para o repositório privado `pente-fino-fila`, em `relatorios/nomeacoes-cruzadas/AAAA-MM-DD.html`.
Este script é público, mas só contém código: os nomes vêm da saída do cruzamento, que nunca vai ao repositório público
nem ao site. Sem CPF e sem matrícula: a gravação é recusada se aparecer número com formato de CPF ou a palavra matrícula
seguida de número.

Uso: python3 scripts/pf_relatorio_nepotismo.py [entrada.json] [saida.html]
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

ENTRADA = ROOT / "pente_fino_tmp" / "nepotismo" / "nepotismo_cruzado.json"
CPF = re.compile(r"(?<![\d./-])\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?![\d./-])")
MATRICULA = re.compile(r"matr[ií]cula\W{0,3}\d", re.I)


def frequencias():
    try:
        import gerar_paginas_notas_camara_cg as g
        freq, total = g._frequencias()
        return freq, total
    except Exception:  # noqa: BLE001
        return {}, 0


def freq_texto(sobrenome, freq, total):
    if not total:
        return "amostra indisponível"
    partes = []
    for s in (sobrenome or "").split():
        n = freq.get(s, 0)
        pct = f"{100 * n / total:.3f}".replace(".", ",")
        partes.append(f"{s}: {n} de {total:,} ({pct}%)".replace(",", ".", 1) if total >= 1000 else f"{s}: {n} de {total} ({pct}%)")
    return "; ".join(partes) or "—"


def _e(v):
    return html.escape("" if v is None else str(v))


def _n(v):
    return "—" if v is None else str(v).replace(".", ",")


def _mil(v):
    return f"{v:,}".replace(",", ".") if isinstance(v, int) else _n(v)


NV = '<span class="nv">não verificado</span>'


def _ligacao(x, lado=None):
    data = (f"{_e(x.get('dataNomeacao'))}<br><span class=peq>{_e(x.get('fonteData'))}</span>" if x.get("dataNomeacao")
            else f"{NV} sem data")
    sentido = lado or f"{x.get('orgaoComissionado')} ← {x.get('orgaoAgente')}"
    return (f"<tr><td>{_e(sentido)}</td><td><b>{_e(x.get('sobrenome'))}</b><br><span class=peq>{_e(x.get('regra'))}</span></td>"
            f"<td class=peq>{_e(x.get('freq'))}</td><td>{_e(x.get('comissionado'))}<br><span class=peq>{_e(x.get('orgaoComissionado'))}</span></td>"
            f"<td>{_e(x.get('cargo'))}</td><td>{data}</td><td>{_e(x.get('agente'))}<br><span class=peq>{_e(x.get('orgaoAgente'))}</span></td>"
            f"<td>{_e(x.get('cargoAgente'))}</td><td>{_e(x.get('dataAgente')) if x.get('dataAgente') else NV + ' sem data'}</td>"
            f"<td class=peq>{_e(x.get('freqNoOrgao') or '—')}</td><td>{_e(x.get('cargoLigado') or '—')}</td>"
            f"<td class=peq>{_ato(x.get('ato'))}</td><td>{_n(x.get('raridade'))}</td></tr>")


def _ato(a):
    """Ato do Diário do nomeado (30/12/2026): data, título, link e autoria (verificada no PDF ou só inferida)."""
    if not a:
        return NV + " sem ato nos Diários coletados"
    link = f' <a href="{_e(a.get("link"))}">link</a>' if a.get("link") else ""
    aut = a.get("autoria") or "autoria não identificada"
    sit = a.get("autoriaSituacao") or ""
    marca = "" if sit == "verificada no PDF" else f" {NV}"
    return f"{_e(a.get('data'))} · {_e(a.get('fonte'))} · {_e(a.get('titulo'))}{link}<br>assinou: {_e(aut)} ({_e(sit)}){marca}"


CAB_LIG = ("<tr><th>Sentido</th><th>Sobrenome</th><th>Frequência na amostra</th><th>Comissionado</th><th>Cargo / lotação</th>"
           "<th>Data da nomeação</th><th>Agente</th><th>Cargo do agente</th><th>Nomeação/admissão do agente</th>"
           "<th>Mesmo sobrenome no órgão do comissionado</th><th>Cargo de gabinete/assessoria?</th>"
           "<th>Ato no Diário (autoria)</th><th>Raridade (−log10)</th></tr>")


def _tab(cab, linhas, attr=""):
    return f'<div class=rola><table{attr}><thead>{cab}</thead><tbody>{"".join(linhas)}</tbody></table></div>'


def secao_v2(v2, hist=None, pares=()):
    """Pontuação v2 (30/12/2026): parentesco × troca, triângulos, cargos políticos, cobertura e histórico mensal."""
    if not v2:
        return ""
    out = ["<h2>Pontuação v2 — indício de parentesco × indício de troca</h2>",
           "<p class=peq>Nível alto exige: nomeação nos dois sentidos, autoria dos atos verificada no PDF dos dois lados, datas até "
           "365 dias (testadas 90, 180 e 365), parentesco confirmado em fonte oficial e acima do acaso (Bonferroni). Sem data ou sem "
           "autoria, no máximo médio. Sobrenome igual, sozinho, é sempre baixo. Cargo político fica à parte (Tema 1000 do STF sem "
           "conclusão confirmada).</p>"]
    a, d = v2.get("porNivelAntes") or {}, v2.get("porNivelDepois") or {}
    niveis = [n for n in ("alto", "médio", "baixo", "cargo político (Tema 1000)", "não verificado") if n in a or n in d]
    out.append(_tab("<tr><th>Nível</th><th>Antes (regra de 28/12)</th><th>Depois (v2)</th></tr>",
                    [f"<tr><td class='n-{_e(n)}'>{_e(n)}</td><td>{a.get(n, 0)}</td><td>{d.get(n, 0)}</td></tr>" for n in niveis]))
    out.append(f"<p class=peq>Parentescos confirmados em fonte oficial no arquivo privado: {v2.get('confirmadosFonteOficial', 0)} · "
               f"páginas de PDF lidas para autoria: {v2.get('paginasPdfLidasParaAutoria', 0)}.</p>")
    return "".join(out) + secao_v2_pares(pares) + secao_tri(v2.get("triangulos") or []) + secao_pol(v2.get("cargosPoliticos") or []) \
        + secao_cob(v2.get("coberturaDataAutoria") or {}) + secao_hist(hist)


def secao_v2_pares(pares):
    lin = []
    ordem = {"alto": 0, "médio": 1, "baixo": 2}
    for p in sorted(pares, key=lambda p: (ordem.get(p.get("nivel"), 3), p["orgaoA"])):
        v = p.get("v2") or {}
        par_, tr = v.get("indicioParentesco") or {}, v.get("indicioTroca") or {}
        lin.append(f"<tr><td>{_e(p['orgaoA'])} × {_e(p['orgaoB'])}</td><td>{_e(p.get('nivelAnterior'))}</td>"
                   f"<td class='n-{_e(p.get('nivel'))}'>{_e(p.get('nivel'))}</td>"
                   f"<td>{_n(par_.get('pesoRaridadeAparaB'))} / {_n(par_.get('pesoRaridadeBparaA'))}</td>"
                   f"<td>{_e(tr.get('janela') or v.get('motivo') or '—')}</td>"
                   f"<td class=peq>{_e(tr.get('autoriaAparaB') or '—')} / {_e(tr.get('autoriaBparaA') or '—')}</td>"
                   f"<td class=peq>{_e(', '.join(v.get('fatoresAlemDoSobrenome') or []) or 'nenhum')}</td>"
                   f"<td class=peq>{_e('; '.join(v.get('faltaParaAlto') or []) or '—')}</td></tr>")
    return _tab("<tr><th>Par</th><th>Nível antes</th><th>Nível v2</th><th>Raridade A←B / B←A</th><th>Janela entre nomeações</th>"
                "<th>Autoria A←B / B←A</th><th>Fatores além do sobrenome</th><th>Falta para alto</th></tr>", lin)


def secao_tri(tri):
    out = f"<h2>Triângulos (ciclos de 3 órgãos) — {len(tri)}</h2>"
    if not tri:
        return out + "<p class=peq>Nenhum ciclo de 3 órgãos nesta rodada.</p>"
    lin = []
    for t in sorted(tri, key=lambda t: ({"médio": 0, "baixo": 1}.get(t["nivel"], 2), t["ciclo"])):
        nomes = "<br>".join(f"{_e(x.get('comissionado'))} ← {_e(x.get('agente'))} ({_e(x.get('sobrenome'))})"
                            for lado in t.get("ligacoes") or [] for x in lado[:2])
        lin.append(f"<tr><td>{_e(t['ciclo'])}</td><td class='n-{_e(t['nivel'])}'>{_e(t['nivel'])}</td>"
                   f"<td>{'sim' if t.get('contemParReciproco') else 'não'}</td><td>{_e(', '.join(map(str, t.get('pesoRaridade') or [])))}</td>"
                   f"<td>{_e(', '.join('—' if x is None else str(x) for x in t.get('diasEntreNomeacoes') or []))}</td>"
                   f"<td class=peq>{_e('; '.join(t.get('autoria') or []))}</td><td class=peq>{nomes}</td></tr>")
    return out + "<p class=peq>Sem linha de base do acaso para ciclos: nenhum triângulo passa de médio.</p>" + _tab(
        "<tr><th>Ciclo (agente de X → comissionado em Y)</th><th>Nível</th><th>Contém par recíproco?</th><th>Raridade</th>"
        "<th>Dias entre nomeações</th><th>Autoria</th><th>Ligações (até 2 por lado)</th></tr>", lin, " class=filtravel")


def secao_pol(pol):
    lig = [(g["orgaoA"], g["orgaoB"], x) for g in pol for x in g.get("ligacoes") or []]
    out = f"<h2>Cargos políticos — categoria separada — {len(lig)}</h2>"
    if not lig:
        return out + "<p class=peq>Nenhuma ligação com cargo político nos pares.</p>"
    return out + "<p class=peq>Tema 1000 do STF (nepotismo em cargo político) sem conclusão confirmada: não entra na contagem de sinais.</p>" + _tab(
        "<tr><th>Par</th><th>Nomeado</th><th>Cargo</th><th>Agente</th><th>Sobrenome</th></tr>",
        [f"<tr><td>{_e(a)} × {_e(b)}</td><td>{_e(x.get('comissionado'))}</td><td>{_e(x.get('cargo'))}</td><td>{_e(x.get('agente'))}</td>"
         f"<td>{_e(x.get('sobrenome'))}</td></tr>" for a, b, x in lig])


def secao_cob(cob):
    if not cob:
        return ""
    lin = [f"<tr><td>{_e(o)}</td><td>{_mil(c['comissionados'])}</td><td>{_n(c['pctData'])}%</td><td>{_n(c['pctAto'])}%</td>"
           f"<td>{_mil(c['autoriaInferida'])}</td><td>{_mil(c['autoriaVerificada'])}</td></tr>"
           for o, c in sorted(cob.items(), key=lambda kv: -kv[1]["pctData"])]
    return ("<h2>Cobertura de data e autoria por órgão</h2><p class=peq>Data = data de nomeação pela folha ou por ato dos Diários "
            "coletados (DIOGRANDE, DOEMS, Diário da ALEMS, Assomasul). Autoria verificada = bloco de assinatura lido no PDF; só é "
            "buscada para os atos ligados aos pares.</p>" + _tab(
                "<tr><th>Órgão</th><th>Comissionados</th><th>Com data</th><th>Com ato no Diário</th><th>Autoria inferida</th>"
                "<th>Autoria verificada</th></tr>", lin))


def secao_hist(hist):
    if not hist:
        return "<h2>Histórico mensal</h2><p class=peq>" + NV + " sem retrato mensal nesta pasta.</p>"
    dif = hist.get("diferenca")
    out = f"<h2>Histórico mensal — retrato {_e(hist.get('mes'))}</h2>"
    if not dif:
        return out + "<p class=peq>Primeiro retrato guardado (sem CPF): entradas, saídas e mudanças de órgão aparecem a partir do próximo mês.</p>"
    c = dif.get("contagens") or {}
    out += (f"<p>Comparado com {_e(hist.get('comparadoCom'))}: {c.get('entradas', 0)} entradas, {c.get('saidas', 0)} saídas, "
            f"{c.get('mudancasDeOrgao', 0)} mudanças de órgão.</p>")
    return out + _tab("<tr><th>Nome</th><th>De</th><th>Para</th><th>Homônimo possível?</th></tr>",
                      [f"<tr><td>{_e(m['nome'])}</td><td>{_e('; '.join(m['de']))}</td><td>{_e('; '.join(m['para']))}</td>"
                       f"<td>{'sim' if m.get('homonimoPossivel') else 'não'}</td></tr>" for m in (dif.get("mudancasDeOrgao") or [])[:300]],
                      " class=filtravel")


def montar(dados, freq=None, total=0, m2=False, m1=None, m3=None, hist=None):
    """Tudo já escrito no HTML (o visualizador do celular não roda JavaScript); o script só acrescenta filtro e ordenação."""
    freq = freq or {}
    r = dados.get("resumo") or {}
    pares = dados.get("pares") or []
    com, ag = r.get("comissionados") or {}, r.get("agentes") or {}
    orgs = sorted(set(com) | set(ag))
    niv = " · ".join(f"{k} {v}" for k, v in (r.get("porNivel") or {}).items()) or "—"
    caixas = [("Data", r.get("geradoEm")), ("Órgãos", len(orgs)), ("Comissionados", _mil(sum(com.values()))),
              ("Agentes", _mil(sum(ag.values()))), ("Pares recíprocos", len(pares)), ("Por nível", niv)]
    resumo = ('<div class=grade>' + "".join(f"<div class=cx>{_e(k)}<b>{_e(v)}</b></div>" for k, v in caixas) + "</div>"
              + _tab("<tr><th>Órgão</th><th>Comissionados</th><th>Agentes</th></tr>",
                     [f"<tr><td>{_e(o)}</td><td>{_mil(com.get(o))}</td><td>{_mil(ag.get(o))}</td></tr>" for o in orgs]))
    if r.get("cobertura"):
        cob = r["cobertura"] if isinstance(r["cobertura"], str) else json.dumps(r["cobertura"], ensure_ascii=False)
        resumo += f"<p class=peq>Cobertura: {_e(cob)}</p>"
    ordem = sorted(range(len(pares)), key=lambda i: -(((pares[i].get("acaso") or {}).get("razao")) or 0))
    linhas, blocos = [], []
    for i in ordem:
        p = pares[i]
        b = p.get("acaso") or {}
        casos = [(lado, x) for lado, ch in (("A ← B", "ligacoesAparaB"), ("B ← A", "ligacoesBparaA")) for x in p.get(ch) or []]
        nome = f"{p['orgaoA']} × {p['orgaoB']}"
        busca = (nome + " " + " ".join(x.get("sobrenome") or "" for _, x in casos)).lower()
        nv = p.get("nivel") or ""
        linhas.append(f'<tr data-busca="{_e(busca)}" data-nivel="{_e(nv)}" data-acima="{1 if p.get("acimaDoAcaso") else 0}">'
                      f'<td data-v="{_e(nome)}"><a href="#c{i}">{_e(nome)}</a></td><td data-v="{b.get("observado") or 0}">{_n(b.get("observado"))}</td>'
                      f'<td data-v="{b.get("esperado") or 0}">{_n(b.get("esperado"))}</td><td data-v="{b.get("razao") or 0}">{_n(b.get("razao"))}</td>'
                      f'<td data-v="{b.get("p") if b.get("p") is not None else 9}">{_n(b.get("p"))}</td>'
                      f'<td data-v="{1 if b.get("passaBonferroni") else 0}">{"sim" if b.get("passaBonferroni") else "não"}'
                      f'<br><span class=peq>p &lt; {_n(b.get("limiarBonferroni"))}</span></td>'
                      f'<td data-v="{ {"alto": 3, "médio": 2, "baixo": 1}.get(nv, 0)}" class="n-{_e(nv)}">{_e(nv)}{" ↑" if p.get("acimaDoAcaso") else ""}{" (base instável)" if p.get("baseInstavel") else ""}</td>'
                      f'<td data-v="{p.get("sinais") or 0}">{_n(p.get("sinais"))}</td><td data-v="{len(casos)}">{len(casos)}</td></tr>')
        for _, x in casos:
            x["freq"] = x.get("freqAmostras") or freq_texto(x.get("sobrenome"), freq, total)
        blocos.append(f'<details open id="c{i}"><summary>{_e(nome)} — nível <span class="n-{_e(nv)}">{_e(nv)}</span> · {len(casos)} ligações · '
                      f'observado {_n(b.get("observado"))} / esperado {_n(b.get("esperado"))} · p {_n(b.get("p"))}</summary>'
                      + _tab(CAB_LIG, [_ligacao(x, lado) for lado, x in casos]) + "</details>")
    tpares = _tab('<tr><th data-s=0>Par</th><th data-s=1>Observado</th><th data-s=2>Esperado ao acaso</th><th data-s=3>Razão</th>'
                  '<th data-s=4>p-valor</th><th data-s=5>Passa Bonferroni?</th><th data-s=6>Nível</th><th data-s=7>Sobrenomes distintos</th><th data-s=8>Ligações</th></tr>',
                  linhas, ' id=tpares')
    simples = dados.get("simplesCasos") or []
    for x in simples:
        x["freq"] = x.get("freqAmostras") or freq_texto(x.get("sobrenome"), freq, total)
    homon = dados.get("homonimosCasos") or []
    lh = []
    for x in homon:
        lh.append(f"<tr><td>{_e(x.get('orgaoComissionado'))} ← {_e(x.get('orgaoAgente'))}</td><td><b>{_e(x.get('sobrenome'))}</b> {NV}</td>"
                  f"<td class=peq>{_e(freq_texto(x.get('sobrenome'), freq, total))}</td><td>{_e(x.get('comissionado'))}</td><td>{_e(x.get('cargo'))}</td>"
                  f"<td>{_e('; '.join(x.get('agentes') or []))}</td></tr>")
    cab_h = ("<tr><th>Sentido</th><th>Sobrenome</th><th>Frequência na amostra</th><th>Comissionado</th><th>Cargo / lotação</th>"
             "<th>Agentes com o sobrenome</th></tr>")
    rep = {"__DATA__": _e(r.get("geradoEm")), "__RESUMO__": resumo, "__TPARES__": tpares, "__CASOS__": "".join(blocos),
           "__NSIMPLES__": str(len(simples)), "__SIMPLES__": _tab(CAB_LIG, [_ligacao(x) for x in simples], " class=filtravel"),
           "__NHOMON__": str(len(homon)), "__HOMON__": _tab(cab_h, lh, " class=filtravel"),
           "__REGRA__": _e(r.get("regra") or "—"), "__AMOSTRA__": _mil(total),
           "__METODO2__": secao_v2(dados.get("v2"), hist, pares) + (secao_metodo2(m2) if m2 is not False else "") + secao_metodo1(m1) + secao_metodo3(m3)}
    out = PAGINA
    for k, v in rep.items():
        out = out.replace(k, v)
    return out


def secao_metodo2(m2):
    """Método 2 (30/12/2026): empresa de comissionado/agente paga por órgão — tudo já escrito no HTML."""
    if not m2:
        return "<h2>Método 2 — empresa de comissionado paga por órgão</h2><p class=peq>" + NV + " o cofre dos sócios não foi aberto nesta rodada.</p>"
    n = m2.get("contagens") or {}
    caixas = [("Casos", n.get("casos", 0)), ("Pago pelo próprio órgão (a)", n.get("destaqueProprioOrgao", 0)),
              ("Pago pelo outro lado de um par (b)", n.get("destaqueOutroLado", 0)), ("Casamento forte (CPF parcial)", n.get("casamentoForte", 0)),
              ("Só nome único", n.get("casamentoSoNome", 0)), ("Homônimo — não verificado", n.get("naoVerificadoHomonimo", 0))]
    out = ("<h2>Método 2 — empresa de comissionado ou agente paga por órgão</h2>"
           "<p class=peq>Sócio de fornecedor (quadro da Receita) casado com comissionado ou agente do cruzamento. Casamento forte = "
           "nome completo + 6 dígitos do CPF (só em memória); sem CPF na fonte, só nome único (resto = não verificado). "
           "Sinal de atenção, não acusação: ser sócio de empresa que vende ao poder público pode ser legal.</p>"
           '<div class=grade>' + "".join(f"<div class=cx>{_e(k)}<b>{_e(v)}</b></div>" for k, v in caixas) + "</div>"
           f"<p class=peq>Cobertura dos pagamentos: {_e(n.get('coberturaPagamentos'))} Pessoas no cruzamento: {_mil(n.get('pessoas'))}, "
           f"com CPF parcial: {_mil(n.get('pessoasComCpfParcial'))}; sócios no cache: {_mil(n.get('sociosNoCache'))}.</p>")
    linhas = []
    for c in m2.get("casos") or []:
        emp, so = c["empresa"], c["socio"]
        pg = "<br>".join(f"<b>{_e(x['orgaoPagador'])}</b>: R$ {_n(x['valor'])} em {x['pagamentos']} ({_e(', '.join(x['tipos']))}), "
                         f"{_e(x.get('primeiraData') or 's/d')} a {_e(x.get('ultimaData') or 's/d')}"
                         + (f" — {_e('; '.join(x['gabinetes']))}" if x.get("gabinetes") else "")
                         + (" <b>[próprio órgão]</b>" if x["proprioOrgao"] else "") + (" <b>[outro lado do par]</b>" if x["outroLadoDePar"] else "")
                         for x in c["pagamentos"])
        dest = " ".join(t for t, f in (("(a) próprio órgão", c["destaqueProprioOrgao"]), ("(b) outro lado", c["destaqueOutroLado"])) if f) or "—"
        linhas.append(f"<tr><td>{_e(dest)}</td><td>{_e(emp.get('razao'))}<br><span class=peq>{_e(emp.get('cnpj'))} · {_e(emp.get('situacao'))}</span></td>"
                      f"<td>{_e(so.get('nome'))}<br><span class=peq>{_e(so.get('papel'))} · {_e(so.get('orgao'))}</span></td>"
                      f"<td>{_e(so.get('cargo'))}<br><span class=peq>desde {_e(so.get('desde') or 's/d')}</span></td>"
                      f"<td>{_e(so.get('qualificacaoNaEmpresa'))}<br><span class=peq>entrada {_e(so.get('entradaNaEmpresa') or 's/d')}</span></td>"
                      f"<td class=peq>{_e(c.get('casamento'))}</td><td>{pg}</td></tr>")
    cab = ("<tr><th>Destaque</th><th>Empresa</th><th>Sócio</th><th>Cargo / data</th><th>Na empresa</th><th>Casamento</th>"
           "<th>Pagamentos por órgão</th></tr>")
    return out + '<p class="filtros"><input class="fl" placeholder="filtrar"></p>' + _tab(cab, linhas, " class=filtravel")


def secao_metodo1(m1):
    """Método 1 (30/12/2026): comissionado de A e agente de B sócios da mesma empresa."""
    if not m1:
        return ""
    n = m1.get("contagens") or {}
    out = ("<h2>Método 1 — sócios em comum (comissionado × agente de outro órgão)</h2>"
           "<p class=peq>Receita completa lida em fluxo; 6 dígitos do CPF comparados só em memória. Sinal de atenção: ser sócio da "
           "mesma empresa não prova favorecimento.</p>"
           f"<p class=peq>Sócios pessoa física lidos: {_mil(n.get('sociosPessoaFisicaLidos'))} · empresas com pessoa do cruzamento: "
           f"{_mil(n.get('empresasComPessoaDoCruzamento'))} · casos: {_mil(n.get('casos'))} · homônimo não verificado: {_mil(n.get('naoVerificadoHomonimo'))}</p>")
    cab = "<tr><th>Comissionado de</th><th>Agente de</th><th>Observado</th><th>Esperado</th><th>Razão</th><th>p</th><th>Acima do acaso?</th></tr>"
    out += _tab(cab, [f"<tr><td>{_e(x['comissionadoDe'])}</td><td>{_e(x['agenteDe'])}</td><td>{x['observado']}</td><td>{_n(x['esperado'])}</td>"
                      f"<td>{_n(x['razao'])}</td><td>{_n(x['p'])}</td><td>{'sim' if x['acimaDoAcaso'] else 'não'} <span class=peq>(p &lt; {_n(x['limiarBonferroni'])})</span></td></tr>"
                      for x in m1.get("pares") or []])
    linhas = [f"<tr><td>{_e(c['empresaRaizCnpj'])}</td><td>{_e('; '.join(c['pares']))}</td><td>"
              + "<br>".join(f"{_e(s_['nome'])} <span class=peq>({_e(s_['papel'])} · {_e(s_['orgao'])} · {_e(s_.get('cargo'))}; "
                            f"{_e(s_.get('qualificacaoNaEmpresa'))}, entrada {_e(s_.get('entradaNaEmpresa') or 's/d')}; {_e(s_['casamento'])})</span>"
                            for s_ in c["socios"]) + "</td></tr>" for c in m1.get("casos") or []]
    return out + '<p class="filtros"><input class="fl" placeholder="filtrar"></p>' + _tab(
        "<tr><th>Empresa (raiz do CNPJ)</th><th>Pares</th><th>Sócios</th></tr>", linhas, " class=filtravel")


def secao_metodo3(m3):
    """Método 3 (30/12/2026): comissionado doador de campanha — só fila privada; nome de doador nunca vai a público."""
    if not m3:
        return ""
    n = m3.get("contagens") or {}
    caixas = [("Comissionados doadores", n.get("comissionadosDoadores", 0)), ("(a) doou ao próprio chefe", n.get("a_doouAoChefe", 0)),
              ("(b) a agente do mesmo órgão", n.get("b_doouAAgenteDoMesmoOrgao", 0)), ("(c) a agente do outro lado de um par", n.get("c_doouAAgenteDoOutroLado", 0)),
              ("Casamento forte", n.get("forte", 0)), ("Fraco (só nome)", n.get("fraco", 0)), ("Homônimo — não verificado", n.get("naoVerificadoHomonimo", 0))]
    out = ("<h2>Método 3 — comissionado doador de campanha (TSE 2022 e 2024)</h2>"
           "<p class=peq>Doação de pessoa física é legal; o sinal é a coincidência entre doar e ocupar cargo de confiança, que merece "
           "verificação. Uso interno: nome de doador pessoa física nunca é publicado.</p>"
           '<div class=grade>' + "".join(f"<div class=cx>{_e(k)}<b>{_e(v)}</b></div>" for k, v in caixas) + "</div>"
           f"<p class=peq>{_mil(n.get('doacoesPessoaFisica'))} doações de pessoa física a {_mil(n.get('candidatos'))} eleitos acompanhados; "
           f"{_mil(n.get('comissionadosComChefeEleito'))} comissionados em {_mil(n.get('unidadesComChefeEleito'))} gabinetes/órgãos com chefe eleito.</p>")
    cab = ("<tr><th>Gabinete / órgão</th><th>Comissionados</th><th>Doaram ao chefe</th><th>%</th><th>Esperado ao acaso</th><th>p</th>"
           "<th>Acima do acaso?</th></tr>")
    out += "<h3>Agregado: doação ao próprio chefe</h3>" + _tab(cab, [
        f"<tr><td>{_e(x['unidade'])}</td><td>{x['comissionados']}</td><td>{x['doadoresAoChefe']}</td><td>{_n(x['percentual'])}</td>"
        f"<td>{_n(x['esperado'])}</td><td>{_n(x['p'])}</td><td>{'sim' if x['acimaDoAcaso'] else 'não'} <span class=peq>(p &lt; {_n(x['limiarBonferroni'])})</span></td></tr>"
        for x in m3.get("agregado") or [] if x["doadoresAoChefe"]])
    linhas = []
    for c in m3.get("casos") or []:
        marca = " ".join(t for t, f in (("(a)", c["a"]), ("(b)", c["b"]), ("(c)", c["c"])) if f) or "—"
        doa = "<br>".join(f"{_e(x['candidato'])} <span class=peq>({_e(x.get('urna'))}, {_e(x.get('cargo'))}, {_e(x.get('eleicao'))})</span>: R$ {_n(x['valor'])}"
                          + (" <b>[chefe]</b>" if x["a_chefe"] else "") + (" <b>[mesmo órgão]</b>" if x["b_mesmoOrgao"] else "")
                          + (f" <b>[outro lado: {_e(', '.join(x['c_outroLadoDePar']))}]</b>" if x["c_outroLadoDePar"] else "") for x in c["doacoes"])
        linhas.append(f"<tr><td>{_e(marca)}</td><td>{_e(c['comissionado'])}<br><span class=peq>{_e(c['orgao'])}</span></td>"
                      f"<td>{_e(c.get('cargo'))}</td><td class=peq>{_e(c['casamento'])}</td><td>{doa}</td></tr>")
    return out + "<h3>Casos</h3>" + '<p class="filtros"><input class="fl" placeholder="filtrar"></p>' + _tab(
        "<tr><th>Marca</th><th>Comissionado</th><th>Cargo</th><th>Casamento</th><th>Doações</th></tr>", linhas, " class=filtravel")


def gravar(texto, saida):
    if CPF.search(texto) or MATRICULA.search(texto):
        raise SystemExit("❌ número com formato de CPF ou matrícula no relatório — nada é gravado")
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(texto, encoding="utf-8")


def _j_m2(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def main(argv):
    ent = Path(argv[1]) if len(argv) > 1 else ENTRADA
    dados = json.loads(ent.read_text(encoding="utf-8"))
    dia = (dados.get("resumo") or {}).get("geradoEm") or "sem-data"
    saida = Path(argv[2]) if len(argv) > 2 else ROOT / "pente_fino_tmp" / "relatorio" / f"{dia}.html"
    freq, total = frequencias()
    m2 = _j_m2(ent.parent / "metodo2_empresas.json")
    m1 = _j_m2(ent.parent / "metodo1_socios_comuns.json")
    m3 = _j_m2(ent.parent / "metodo3_doacoes.json")
    hs = sorted((ent.parent / "historico").glob("????-??.json")) if (ent.parent / "historico").is_dir() else []
    hist = _j_m2(hs[-1]) if hs else None
    gravar(montar(dados, freq, total, m2, m1, m3, hist), saida)
    print(f"relatório privado gravado: {saida.name} ({len(dados.get('pares') or [])} pares; só contagens no log)")


PAGINA = r"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Nomeações cruzadas — relatório privado — __DATA__</title>
<style>
:root{color-scheme:light dark;--f:#fff;--t:#1b1f24;--l:#d0d7de;--s:#f6f8fa;--a:#b42318;--m:#9a6700;--b:#57606a}
@media(prefers-color-scheme:dark){:root{--f:#0d1117;--t:#e6edf3;--l:#30363d;--s:#161b22;--a:#ff7b72;--m:#d29922;--b:#8b949e}}
body{font:15px/1.45 system-ui,sans-serif;background:var(--f);color:var(--t);margin:0 auto;max-width:1200px;padding:12px}
h1{font-size:1.4em;margin:.2em 0}h2{font-size:1.15em;margin-top:1.6em;border-bottom:1px solid var(--l)}
.aviso{background:var(--s);border-left:4px solid var(--m);padding:8px 12px;margin:10px 0}
.rola{overflow-x:auto;-webkit-overflow-scrolling:touch;margin:4px 0}
table{border-collapse:collapse;min-width:100%;font-size:.9em}th,td{border:1px solid var(--l);padding:4px 6px;text-align:left;vertical-align:top}
th{background:var(--s)}.js th[data-s]{cursor:pointer}.js th[data-s]:after{content:" ⇅";color:var(--b)}
.n-alto{color:var(--a);font-weight:700}.n-médio{color:var(--m);font-weight:700}.n-baixo{color:var(--b)}
.nv{display:inline-block;border:1px solid var(--b);border-radius:9px;padding:0 6px;font-size:.85em;color:var(--b);white-space:nowrap}
.filtros{display:none}.js .filtros{display:block}
input,select{font:inherit;padding:4px 6px;margin:2px 6px 2px 0;background:var(--f);color:var(--t);border:1px solid var(--l)}
.grade{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:8px;margin-bottom:8px}.cx{background:var(--s);padding:8px;border-radius:6px}
.cx b{font-size:1.25em;display:block}details{margin:8px 0}summary{cursor:pointer;font-weight:600}.peq{font-size:.85em;color:var(--b)}
@media(max-width:600px){table{font-size:.82em}td,th{padding:3px 4px}}
</style></head><body>
<h1>Nomeações cruzadas — relatório privado</h1>
<p class="peq">Gerado em __DATA__ pelo cruzamento do pente-fino. Só para o dono: não publicar, não encaminhar. Sem CPF e sem matrícula.
No celular, arraste as tabelas para o lado para ver todas as colunas.</p>
<div class="aviso">Sobrenome igual <b>não prova parentesco</b>. Cada linha é um <b>sinal de atenção</b> a verificar, nunca uma acusação.
Homônimo (sobrenome que bate com mais de um agente) fica <span class="nv">não verificado</span>.</div>
<h2>Resumo</h2>__RESUMO__
<h2>Pares de órgãos</h2>
<p class="filtros"><input id="fpar" placeholder="filtrar órgão ou sobrenome"> <select id="fniv"><option value="">todos os níveis</option>
<option>alto</option><option>médio</option><option>baixo</option><option>não verificado</option></select> <label><input type="checkbox" id="facima"> só acima do acaso</label></p>
__TPARES__
<p class="peq">Ordenado pela razão observado ÷ esperado (maior primeiro). Toque no nome do par para ir aos casos.</p>
<h2>Casos por par</h2>__CASOS__
<h2>Casos simples (sem reciprocidade) — __NSIMPLES__</h2><p class="peq">Ligação num só sentido entre dois órgãos: não vira sinal; listada só para conferência.</p>
<p class="filtros"><input class="fl" placeholder="filtrar"></p>__SIMPLES__
<h2>Homônimos — não verificado — __NHOMON__</h2><p class="peq">O sobrenome bate com dois ou mais agentes do outro órgão: não dá para atribuir a ligação.</p>
<p class="filtros"><input class="fl" placeholder="filtrar"></p>__HOMON__
__METODO2__
<h2>Método e limites</h2>
<ul>
<li><b>Quem entra:</b> comissionados (cargo em comissão/função de confiança) e agentes (eleitos, membros, dirigentes) de cada órgão, pelas folhas e listas oficiais da competência indicada no resumo.</li>
<li><b>Regra de sobrenome:</b> __REGRA__. A frequência do sobrenome é local ao órgão (correção de 30/12/2026): órgão municipal usa a folha completa da própria prefeitura; órgão estadual usa a folha completa do Governo de MS (ativos). No par, o sobrenome só é raro se for raro nas duas amostras. Sem amostra local, vale a folha da Prefeitura de Campo Grande (__AMOSTRA__ servidores).</li>
<li><b>Sinal:</b> só existe com reciprocidade: comissionado de A com sobrenome de agente de B <i>e</i> comissionado de B com sobrenome de agente de A.</li>
<li><b>Linha de base do acaso:</b> os sobrenomes são embaralhados entre as pessoas (permutação) muitas vezes; "esperado" é a média dessas rodadas e o p-valor é a fração de rodadas com resultado igual ou maior que o observado. Só fica "alto" o par com observado ≥ 3× o esperado e p abaixo do limite corrigido para múltiplos testes (Bonferroni: 0,05 ÷ número de pares testados, nunca acima de 0,01); sem isso, no máximo médio.</li>
<li><b>Base instável:</b> a folha lida pelo Betha (Dourados) é lida 3 vezes; se as leituras não trazem a mesma lista, os pares com aquele órgão ficam "base instável — não verificado".</li>
<li><b>Frequência local:</b> "mesmo sobrenome no órgão" conta quantos comissionados do próprio órgão têm o sobrenome; em cidade de fronteira, sobrenome raro em Campo Grande pode ser comum ali.</li>
<li><b>Datas e autoria (v2, 30/12/2026):</b> a data vem da folha ou do ato do Diário; as janelas de 90, 180 e 365 dias entre as nomeações dos dois lados são testadas; autoria só conta quando o bloco de assinatura foi lido no PDF. Sem data ou sem autoria, no máximo médio.</li>
<li><b>Limites:</b> sobrenome não prova parentesco (há parentes com sobrenomes diferentes e estranhos com o mesmo); folhas de órgãos diferentes têm competências diferentes; órgão sem resposta fica fora (ver cobertura); nomes podem ter grafia divergente entre fontes; nenhum caso foi verificado em cartório ou documento pessoal.</li>
</ul>
<script>
(function(){
document.documentElement.className='js';
var tb=document.querySelector('#tpares tbody'),q=function(s){return document.querySelector(s)};
function filtra(){var f=q('#fpar').value.toLowerCase(),n=q('#fniv').value,a=q('#facima').checked;
 [].forEach.call(tb.rows,function(r){r.style.display=((!f||r.dataset.busca.indexOf(f)>=0)&&(!n||r.dataset.nivel===n)&&(!a||r.dataset.acima==='1'))?'':'none'})}
['#fpar','#fniv','#facima'].forEach(function(s){q(s).addEventListener('input',filtra);q(s).addEventListener('change',filtra)});
var ord={};
[].forEach.call(document.querySelectorAll('#tpares th[data-s]'),function(th){th.addEventListener('click',function(){
 var c=+th.dataset.s,d=ord[c]=-(ord[c]||1),rs=[].slice.call(tb.rows);
 rs.sort(function(x,y){var a=x.cells[c].dataset.v,b=y.cells[c].dataset.v,na=parseFloat(a),nb=parseFloat(b);
  return (isNaN(na)||isNaN(nb)?a.localeCompare(b):na-nb)*d});rs.forEach(function(r){tb.appendChild(r)})})});
[].forEach.call(document.querySelectorAll('input.fl'),function(inp){var t=inp.parentNode.nextElementSibling.querySelector('tbody');
 inp.addEventListener('input',function(){var f=inp.value.toLowerCase();[].forEach.call(t.rows,function(r){r.style.display=!f||r.textContent.toLowerCase().indexOf(f)>=0?'':'none'})})});
})();
</script></body></html>
"""

if __name__ == "__main__":
    main(sys.argv)
