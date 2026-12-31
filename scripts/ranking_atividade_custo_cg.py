#!/usr/bin/env python3
"""Ranking de atividade e custo — vereadores de Campo Grande, 2025–2026 (pedido do dono de 31/12/2026).

Formato neutro: sem "melhor vereador", sem coroa, sem selo de vencedor. Tabela ordenável por qualquer critério, com a
posição de cada vereador em cada critério (1º = maior valor do critério, regra do layout padrão) e uma imagem 1080×1350
por vereador com TODAS as posições dele. Usa só os dados que o site já publica (gerar_atividade_vereadores_cg.montar):
leis sancionadas (crédito, coautoria divide), projetos de lei, pontos (método de 23/12/2026), custo médio mensal e
R$ por ponto. Requerimentos ficam "não verificado" até a base completa (LAI à Câmara, prazo 12/01/2027). Emendas: o valor
indicado não é ranqueado (cota igual para todos); "Emendas pagas" só entra quando o pago casado cobrir pelo menos 80%
das emendas — até lá, "não verificado"."""
import html
import re
import unicodedata

import emendas_pagas_cg
import requerimentos_cg
import layout_padrao as lp

TITULO = "Ranking de atividade e custo — vereadores de Campo Grande, 2025–2026"
PERIODO = "2025–2026"
COBERTURA_MIN_EMENDAS = 0.80
NOTA_PAPY = " · presidente: o gabinete inclui a Mesa Diretora"
LAI_REQUERIMENTOS = "12/01/2027"
e = lambda t: html.escape(str(t), quote=True)
slug = lambda s: re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()).strip("-")


def _dec(x, casas=1):
    s = f"{x:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s[:-2] if casas == 1 and s.endswith(",0") else s


def cobertura_emendas():
    total, casadas = emendas_pagas_cg.totais_gerais()[:2]
    return casadas, total, (casadas / total if total else 0.0)


MENOR_PRIMEIRO = {"rpp"}   # custo-benefício: 1º = menor R$ por ponto (ordem pedida pelo dono em 31/12/2026; prévia ainda não aprovada); nos demais, 1º = maior valor


def criterios():
    """(chave, rótulo da coluna, rótulo na imagem, formatador, o que mede)."""
    return [
        ("rpp", "Custo-benefício (R$ por ponto)", "Custo-benefício (R$ por ponto)", lp.brl,
         "custo médio mensal × 24 meses ÷ pontos de 2025–2026; 1º = menor R$ por ponto (menos dinheiro público por ponto)"),
        ("leis", "Leis sancionadas", "Leis sancionadas (autoria e coautoria)", lambda v: _dec(v, 1),
         "leis de autoria do vereador sancionadas ou promulgadas em 2025–2026 (atas e DIOGRANDE); lei de coautoria divide 1 entre os autores"),
        ("projetos", "Projetos de lei", "Projetos de lei apresentados", lambda v: _dec(v, 0),
         "projetos apresentados em 2025–2026, fora honraria, medalha, denominação e datas comemorativas"),
        ("pontos", "Pontos", "Pontos (método público)", lambda v: _dec(v, 1),
         "soma com pesos públicos: lei 10, projeto 2, veto derrubado 2, indicação 0,01 (teto 30)"),
        ("custo", "Custo médio mensal", "Custo médio mensal", lp.brl,
         "subsídio, verba indenizatória, folha do gabinete e diárias, cada parte na média do seu período"),
        ("req", "Requerimentos 2025–2026", "Requerimentos 2025–2026", lambda v: _dec(v, 0),
         "requerimentos escritos com o nome do vereador no Legis da Câmara, todos os números oficiais; coautoria conta para todos; "
         "fica fora dos pontos e do R$ por ponto; mede volume, não qualidade"),
    ] + ([("emendas", "Emendas pagas", "Emendas pagas (pago casado ao empenho)", lp.brl,
           "valor pago das emendas do vereador casado ao empenho da Prefeitura; o valor indicado não é ranqueado")]
         if emendas_ok() else [])


def emendas_ok():
    return cobertura_emendas()[2] >= COBERTURA_MIN_EMENDAS


def valores(r):
    return {"leis": float(r["b"]["leis_credito"]), "projetos": float(r["b"]["projetos_ranking"]), "pontos": float(r["pontos"]),
            "custo": float(r["custo"]), "rpp": float(r["rpp"]) if r.get("rpp") else None,
            "emendas": float(emendas_pagas_cg.contas(r["nome"])[2]["pago"]) if emendas_ok() else None,
            "req": float(_req(r["nome"])["total"])}


def _req(nome):
    """Requerimentos do vereador pelas regras do dono de 31/12/2026 (Papy: os da Mesa não entram no total individual)."""
    c = requerimentos_cg.contagem()
    return c.get("Papy" if nome.startswith("Papy") else nome) or {"total": 0, "repetidos": 0}


def nota_req(nome):
    q = _req(nome)
    if not q["total"]:
        return "os da Mesa não entram no total individual" if nome.startswith("Papy") else ""
    if q["repetidos"] is None:
        return "repetidos: não verificado"
    return f"{q['repetidos']} com assunto repetido" if q["repetidos"] else ""


def nota_req_curta(nome):
    """Versão curta para a célula da tabela (o texto completo fica no title)."""
    q = _req(nome)
    if not q["total"]:
        return "Mesa fora" if nome.startswith("Papy") else ""
    if q["repetidos"] is None:
        return "repet.: ?"
    return f"{q['repetidos']} repet." if q["repetidos"] else ""


def posicoes(rk):
    """{nome: {chave: posição}} — 1º = maior valor (no custo-benefício, 1º = menor R$ por ponto); empate divide a posição; sem valor (R$ por ponto sem pontos) = None."""
    vals = {n: valores(r) for n, r in rk.items()}
    out = {n: {} for n in rk}
    for k, *_ in criterios():
        todos = [v[k] for v in vals.values() if v[k] is not None]
        for n, v in vals.items():
            if v[k] is None:
                out[n][k] = None
            elif k in MENOR_PRIMEIRO:
                out[n][k] = 1 + sum(1 for x in todos if x < v[k] - 1e-9)
            else:
                out[n][k] = lp.posicao(v[k], todos)
    return out, {k: len([v for v in vals.values() if v[k] is not None]) for k, *_ in criterios()}


def motivo_requerimentos():
    return (f"Base de requerimentos incompleta: a Câmara não publica todos; LAI pedida, prazo {LAI_REQUERIMENTOS}. "
            "Requerimento mede volume, não qualidade.")


def motivo_emendas():
    cas, tot, frac = cobertura_emendas()
    return (f"Pago casado com o empenho em {cas} de {tot} emendas ({_dec(frac * 100, 1)}%); a coluna entra com 80% ou mais. "
            "O valor indicado não é ranqueado: a cota é igual para todos.")


def linhas_imagem(nome, rk, pos, n_por):
    v = valores(rk[nome])
    out = []
    for k, _col, rot, fmt, _mede in criterios():
        if v[k] is None:
            out.append((False, rot, "sem pontos no período", "sem posição"))
        else:
            val = fmt(v[k]) + (f" ({nota_req(nome)})" if k == "req" and nota_req(nome) else "")
            out.append((True, rot, val, f"{pos[nome][k]}º de {n_por[k]}"))
    if not emendas_ok():
        out.append((False, "Emendas pagas", "não verificado", "pago casado abaixo de 80%"))
    return out


def imagem(nome, partido, rk, pos, n_por, foto, data_coleta):
    import cartoes
    rod = (f"Período {PERIODO}. Custo-benefício: 1º = menor R$ por ponto; nos demais, 1º = maior valor. "
           f"Fontes: Câmara Municipal de Campo Grande e DIOGRANDE. Atividade conferida até {data_coleta}.")
    return cartoes.cartao_ranking(f"ranking-cg-{slug(nome)}", f"{nome} no ranking de atividade e custo {PERIODO}",
                                  f"Vereador(a) de Campo Grande · {partido or 'sem partido'}" + (NOTA_PAPY if nome.startswith("Papy") else ""), linhas_imagem(nome, rk, pos, n_por),
                                  rod, "cofreabertoms.com.br/camara-municipal/campo-grande/#ranking", foto)


def secao(rk, partidos, link_v, foto_de, data_coleta, url_base="https://cofreabertoms.com.br"):
    """HTML do bloco (id='ranking') para a aba Atividade do hub. rk: {nome: linha de gerar_atividade_vereadores_cg}."""
    pos, n_por = posicoes(rk)
    crit = criterios()
    nv_em = lp.nv(motivo_emendas())
    curto = {"Custo-benefício (R$ por ponto)": "Custo-benefício<br>(R$ por ponto)", "Leis sancionadas": "Leis<br>sancionadas",
             "Projetos de lei": "Projetos<br>de lei", "Custo médio mensal": "Custo médio<br>mensal", "Requerimentos 2025–2026": "Requeri-<br>mentos", "Emendas pagas": "Emendas<br>pagas"}
    cab = "".join(f"<th>{curto.get(c, e(c))}</th>" for c in ["#", "Vereador"] + [x[1] for x in crit] + ([] if emendas_ok() else ["Emendas pagas"]))
    corpo = []
    def foto_html(n):   # foto pequena ao lado do nome (pedido do dono de 31/12/2026)
        f = foto_de(n)
        return f"<img src='{e(f)}' alt='' width='36' height='36' loading='lazy'>" if f else "<span class='vr-sem'></span>"

    ordem = sorted(rk, key=lambda x: (pos[x]["rpp"] if pos[x]["rpp"] is not None else 10 ** 6,
                                      unicodedata.normalize("NFKD", x).encode("ascii", "ignore").decode().lower()))
    for n in ordem:
        v = valores(rk[n])
        pcb = pos[n]["rpp"]
        tds = [f"<td class='num' data-v='{pcb if pcb is not None else 999}'>{f'{pcb}º' if pcb is not None else '—'}</td>",f"<td data-v='{e(slug(n))}'><div class='vr'>{foto_html(n)}<div><a href='{link_v(n)}'>{e(n)}</a><br><small>{e(partidos.get(n) or '')}{e(NOTA_PAPY) if n.startswith('Papy') else ''}</small></div></div></td>"]
        for k, _col, _rot, fmt, _m in crit:
            if v[k] is None:
                tds.append("<td class='num' data-v='-1'><small>sem pontos</small></td>")
            else:
                extra = f"<small class='rep' title='{e(nota_req(n))}'>{e(nota_req_curta(n))}</small>" if k == "req" and nota_req_curta(n) else ""
                tds.append(f"<td class='num' data-v='{v[k]}'>{e(fmt(v[k]))}<br><small title='{pos[n][k]}º de {n_por[k]}'>{pos[n][k]}º</small>{extra}</td>")
        tds.append("" if emendas_ok() else f"<td class='nvc' data-v=''>{nv_em}</td>")
        imagem(n, partidos.get(n), rk, pos, n_por, foto_de(n), data_coleta)   # imagem 1080×1350 continua gerada (coluna retirada a pedido do dono, 31/12/2026)
        corpo.append("<tr>" + "".join(tds) + "</tr>")
    met = "".join(f"<li><b>{e(c[1])}:</b> {e(c[4])}.</li>" for c in crit)
    css = ("<style>#t-ranking td.num small{white-space:nowrap}#t-ranking .vr small{white-space:normal}@media(min-width:700px){#t-ranking td.nvc{font-size:.78rem;max-width:7.5em;white-space:normal}}"
           "#t-ranking th{min-width:0}"
           # cabe na largura da página sem barra de rolagem (pedido do dono de 31/12/2026)
           "@media(min-width:700px){#t-ranking{width:100%;font-size:.8rem;table-layout:auto}#t-ranking th,#t-ranking td{padding:6px 4px!important}"
           "#t-ranking th{font-size:.68rem;white-space:normal!important;line-height:1.2}#t-ranking td.num{white-space:nowrap}"
           "#t-ranking .vr{gap:7px}#t-ranking .vr img,#t-ranking .vr-sem{width:30px;height:30px;flex-basis:30px}#t-ranking td small.rep{white-space:normal;display:block;max-width:7em;margin-left:auto}"
           "#t-ranking td.nvc{max-width:5.5em;font-size:.7rem}#t-ranking .st-nv{white-space:normal!important}#t-ranking td.num{font-size:.78rem}}"
           "#t-ranking .vr{display:flex;align-items:center;gap:10px}#t-ranking .vr img,#t-ranking .vr-sem{width:36px;height:36px;border-radius:50%;object-fit:cover;flex:0 0 36px;background:#1a2030}"
           ".rolagem-topo{overflow-x:auto;overflow-y:hidden;height:16px;margin:0 0 4px}.rolagem-topo>div{height:1px}</style>")
    # barra de rolagem também em cima da tabela larga (pedido do dono de 31/12/2026); some quando a tabela cabe na tela
    js = ("<script>(function(){var t=document.getElementById('tw-ranking'),r=document.getElementById('rt-ranking');if(!t||!r)return;"
          "var i=r.firstChild;function aj(){i.style.width=t.scrollWidth+'px';r.style.display=t.scrollWidth>t.clientWidth+2?'':'none';}"
          "var a=0;r.addEventListener('scroll',function(){if(a)return;a=1;t.scrollLeft=r.scrollLeft;a=0;});"
          "t.addEventListener('scroll',function(){if(a)return;a=1;r.scrollLeft=t.scrollLeft;a=0;});"
          "window.addEventListener('resize',aj);document.addEventListener('click',function(){setTimeout(aj,50)});aj();})();</script>")
    return (css + f"<div id='ranking'><h2>{e(TITULO)}</h2>"
            "<p>Do 1º ao último (de 29) em <b>custo-benefício</b>: R$ por ponto, do menor para o maior (quanto o mandato custou para "
            "cada ponto do método público). Toque no título de uma coluna para ordenar por outro critério. Nos demais critérios, "
            "<b>1º = maior valor</b> (maior custo também é 1º). A posição mede só o que está nas fontes oficiais; não é "
            "julgamento do mandato.</p>"
            "<div class='rolagem-topo' id='rt-ranking' aria-hidden='true'><div></div></div>"
            f"<div class='tabela-wrap' id='tw-ranking'><table class='ord' id='t-ranking'><thead><tr>{cab}</tr></thead><tbody>{''.join(corpo)}</tbody></table></div>"
            "<h3>Como ler</h3><ul>" + met +
            "<li><b>Requerimentos — como ler:</b> fonte: Legis da Câmara (202 requerimentos escritos de 2025–2026). Os nº 35/2025 e "
            "41/2025 não contam para ninguém (autoria trocada entre o Legis e as atas); os 11 da Mesa Diretora não têm crédito "
            "individual; a situação (respondido ou não) não é informada pela fonte — não verificado. Requerimento mede volume, "
            "não qualidade.</li>"
            + ("" if emendas_ok() else f"<li><b>Emendas pagas:</b> não verificado. {e(motivo_emendas())}</li>") +
            "<li><b>O que o ranking não mede:</b> presença e votos (a Câmara não publica por vereador), qualidade ou efeito das "
            "leis e projetos, trabalho de comissão e atendimento à população.</li></ul>"
            f"<p class='fonte-rk'>Período {PERIODO}. Fontes oficiais: Câmara Municipal de Campo Grande (atas, Diário do Legislativo, "
            "Legis, verba indenizatória, folha e portal de diárias) e DIOGRANDE. Dados da atividade de "
            f"{e(data_coleta)}. Método completo, leis item a item e as contas do custo em "
            "<a href='/camara-municipal/campo-grande/atividade/'>Atividade dos vereadores</a>.</p></div>" + js)
