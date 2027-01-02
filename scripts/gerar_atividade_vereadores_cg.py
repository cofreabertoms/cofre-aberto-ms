#!/usr/bin/env python3
"""Gera /atividade-vereadores-campo-grande/ a partir de dados/atividade_vereadores_cg.json
e config/ranking_atividade_cg.json.

Regras: número é "identificado nas fontes", nunca zero real; não verificado fica visível;
requerimentos e moções fora do ranking; custo só do período coberto, sem estimar.
Mantém o <head>, o topo e o rodapé (mapa do site) da página existente; troca só o <main>.
"""
import html
import json
import os
import re
import unicodedata
from pathlib import Path

RAIZ = Path(os.environ.get("RAIZ") or Path(__file__).resolve().parent.parent)
DADOS = RAIZ / "dados" / "atividade_vereadores_cg.json"
CONFIG = RAIZ / "config" / "ranking_atividade_cg.json"
# 26/12/2026: a página mudou para dentro do hub da Câmara de CG (aprovado pelo dono em 26/12/2026); o endereço antigo
# (/atividade-vereadores-campo-grande/) redireciona para cá (scripts/redirecionamentos.py)
PAGINA = RAIZ / "camara-municipal" / "campo-grande" / "atividade" / "index.html"

AVISO_FIXO = ("Presença, voto nominal e o total de requerimentos não entram porque a Câmara "
              "não publica esses dados por vereador. O ranking mede o que está nas fontes oficiais, "
              "não a qualidade do mandato.")
# 23/12/2026 (pedido do dono): barra de rolagem também em cima das tabelas largas, sincronizada com a de baixo
ROLAGEM_TOPO = """<style>.rolagem-topo{position:relative;height:10px;margin:8px 0 2px;background:#2a2a2a;border-radius:5px;
cursor:pointer;touch-action:none}.rolagem-topo>i{position:absolute;top:0;bottom:0;left:0;background:#F4C841;border-radius:5px}
.tabela-wrap{scrollbar-width:thin;scrollbar-color:#F4C841 #2a2a2a}</style><script>(function(){
function liga(w){var t=w.querySelector('table');if(!t)return;var b=w.previousElementSibling;
if(!(b&&b.classList.contains('rolagem-topo'))){b=document.createElement('div');b.className='rolagem-topo';
b.setAttribute('aria-hidden','true');b.innerHTML='<i></i>';w.parentNode.insertBefore(b,w);
var arr=null;function ir(x){var r=b.getBoundingClientRect(),f=(x-r.left-(arr||0))/r.width;w.scrollLeft=f*w.scrollWidth}
b.addEventListener('pointerdown',function(e){var th=b.firstChild.getBoundingClientRect();
arr=(e.clientX>=th.left&&e.clientX<=th.right)?e.clientX-th.left:th.width/2;b.setPointerCapture(e.pointerId);ir(e.clientX)});
b.addEventListener('pointermove',function(e){if(arr!==null)ir(e.clientX)});
b.addEventListener('pointerup',function(){arr=null});w.addEventListener('scroll',function(){pinta(w,b)})}
pinta(w,b)}
function pinta(w,b){var sw=w.scrollWidth,cw=w.clientWidth;if(!w.offsetParent||sw<=cw+2){b.style.display='none';return}
b.style.display='';b.firstChild.style.width=(100*cw/sw)+'%';b.firstChild.style.left=(100*w.scrollLeft/sw)+'%'}
function tudo(){document.querySelectorAll('main .tabela-wrap').forEach(liga)}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',tudo);else tudo();
window.addEventListener('resize',tudo);document.addEventListener('toggle',function(){setTimeout(tudo,50)},true);})();</script>"""
SLUG_EXTRA = {"Papy (Epaminondas Neto)": "papy"}



def _meses_cg(nome):
    """Meses exercidos em 2025–2026 (24 para quem não trocou; suplência pela regra única de config/suplencias.json)."""
    import suplencia
    from datetime import date as _dt
    return suplencia.meses_exercidos(nome, _dt(2025, 1, 1), _dt(2026, 12, 31), "vereador-cg")

def e(s):
    return html.escape(str(s), quote=True)


def inteiro(n):
    return f"{int(n):,}".replace(",", ".")


def dec(x, casas=2):
    s = f"{x:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def brl(x):
    return "R$ " + dec(x)


def slug(nome):
    if nome in SLUG_EXTRA:
        return SLUG_EXTRA[nome]
    s = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def link_vereador(nome):
    s = slug(nome)
    if (RAIZ / "vereador" / s / "index.html").exists():
        return f"<a href='/vereador/{s}/'>{e(nome)}</a>"
    return e(nome)


def resultado_req(it):
    r = (it.get("resultado") or "").lower()
    if "rejeitad" in r:
        return "rejeitado"
    if "aprovad" in r:
        return "aprovado"
    if "retirad" in r:
        return "retirado"
    if r:
        return "não verificado (trecho truncado)"
    return "não verificado"


def tabela(cab, linhas, esquerda=1):
    th = "".join(f"<th class=\"l\">{e(c)}</th>" if i < esquerda else f"<th>{e(c)}</th>"
                 for i, c in enumerate(cab))
    corpo = []
    for lin in linhas:
        tds = []
        for i, c in enumerate(lin):
            cls = "l" if i < esquerda else ""
            if isinstance(c, str) and c.startswith("não verificado"):
                cls = (cls + " nv").strip()
            tds.append(f"<td class='{cls}'>{c}</td>" if cls else f"<td>{c}</td>")
        corpo.append("<tr>" + "".join(tds) + "</tr>")
    return f"<div class=\"tabela-wrap\"><table><tr>{th}</tr>{''.join(corpo)}</table></div>"


def card(t, v, d):
    return (f"<div class='card'><div class='card-t'>{e(t)}</div><div class='card-v'>{e(v)}</div>"
            f"<div class='card-d'>{e(d)}</div></div>")


def _data_br(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso else "não verificado"


def bloco_leis(d, nomes):
    """Leis sancionadas e promulgadas 2025–2026 item a item (pedido do dono, 23/12/2026), lidas no DIOGRANDE."""
    lu, itens = d["leis_universo"], d["lei_itens"]
    q = []
    q.append("<h2 id=\"leis\">Leis sancionadas e promulgadas 2025–2026 — item a item</h2>")
    q.append(f"<p>{inteiro(lu['total'])} leis ordinárias e complementares com data de 2025 ou 2026 publicadas no DIOGRANDE, lidas edição por "
             f"edição em 24/12/2026: {e(lu['fonte'].replace('DIOGRANDE, ', ''))}. O texto da lei não traz o autor nem o número do projeto: o projeto de origem "
             "foi identificado pela ementa, comparada com os projetos das atas, um projeto para uma lei só. Quando a ementa não "
             "bate com segurança, ou as atas divergem sobre o autor, a lei fica não verificada e não dá crédito a ninguém. "
             "Executivo e Mesa Diretora não contam para nenhum vereador. Coautoria: cada coautor aparece em Leis particip. e os "
             "10 pontos da lei são divididos entre os autores no ranking. Ementas de denominação são omitidas porque citam a "
             f"pessoa homenageada. {len(d.get('leis_releitura_2412', {}).get('localizadas', []))} leis foram localizadas na releitura "
             f"de 24/12/2026 (marcadas na coluna Fonte). {e(', '.join(lu['nao_localizadas']))}: não verificado — número não localizado "
             f"nas edições lidas e relidas ({lu['edicoes_ilegiveis']} edições vieram vazias na fonte), fora da contagem. A Lei 7.714 aparece no "
             "DIOGRANDE com a data 02/12/2027, erro na fonte: a data fica não verificada e a edição é de 03/12/2026.</p>")
    opc = "".join(f"<option value=\"{e(n)}\">{e(n)}</option>" for n in nomes)
    q.append("<p><label for=\"filtro-leis\"><b>Filtrar por vereador:</b></label> <select id=\"filtro-leis\">"
             "<option value=\"\">Todas as leis</option><option value=\"__nv\">Só não verificadas</option>"
             f"<option value=\"__exec\">Só Executivo ou Mesa</option>{opc}</select> <span id=\"filtro-leis-n\"></span></p>")
    linhas = []
    for i in sorted(itens, key=lambda x: (x["data"] or "9999", x["tipo"], x["numero"])):
        if i["origem"] == "vereador":
            aut = ", ".join(e(a) for a in i["autores"])
            chave = "|".join(i["autores"])
        elif i["origem"] in ("Executivo", "Mesa Diretora"):
            aut, chave = e(i["origem"]) + " (não conta)", "__exec"
        else:
            aut, chave = "não verificado — " + e(i["motivo"] or ""), "__nv"
        ementa = e(i["ementa"]) if i["ementa"] else "omitida (denominação ou nome de pessoa homenageada)"
        data = _data_br(i["data"]) + (f" — {e(i['obs_data'])}" if i.get("obs_data") else "")
        relida = " · localizada na releitura de 24/12/2026" if i.get("localizada_em") else ""
        linhas.append(f"<tr data-autores=\"{e(chave)}\"><td class='l'>{e(i['lei'])}</td><td class='l'>{data}</td>"
                      f"<td class='l'>{e(i['modo'])}</td><td class='l'>{aut}</td><td class='l'>{e(i['projeto'] or 'não verificado')}{(' — ' + e(i['obs_projeto'])) if i.get('obs_projeto') else ''}</td>"
                      f"<td class='l' style='min-width:300px'>{ementa}</td><td class='l'><a href=\"{e(i['diogrande'])}\">DIOGRANDE {_data_br(i['publicada_em'])}</a>{relida}</td></tr>")
    q.append("<details id=\"leis-lista\"><summary><b>Ver as leis item a item</b> (número, data, sancionada ou promulgada, autor, projeto de origem, ementa e edição)</summary>")
    q.append("<div class=\"tabela-wrap\"><table id=\"tabela-leis\"><tr><th class='l'>Lei</th><th class='l'>Data</th><th class='l'>Sancionada ou promulgada</th><th class='l'>Autor(es)</th>"
             "<th class='l'>Projeto de origem</th><th class='l'>Ementa</th><th class='l'>Fonte</th></tr>" + "".join(linhas) + "</table></div></details>")
    q.append("""<script>(function(){var s=document.getElementById('filtro-leis'),t=document.getElementById('tabela-leis'),n=document.getElementById('filtro-leis-n');
function f(){var v=s.value,c=0;[].forEach.call(t.querySelectorAll('tr[data-autores]'),function(r){var a=r.getAttribute('data-autores').split('|');
var ok=!v||a.indexOf(v)>=0;r.style.display=ok?'':'none';if(ok)c++;});n.textContent=c+' lei(s)';if(v)document.getElementById('leis-lista').open=true;}
s.addEventListener('change',f);f();})();</script>""")
    return "\n".join(q)


def nota_leis(d, nomes):
    """Nota de correção datada (24/12/2026, 90 dias) da contagem de leis."""
    ant, base = d["leis_antes_correcao_2412"], d["base"]
    mud = [n for n in nomes if ant[n]["leis_particip"] != base[n]["leis_particip"]]
    ex = ("Maicon Nogueira", "André Salineiro", "Junior Coringa", "Neto Santos", "Luiza Ribeiro")
    return ("<p class=\"correcao\"><b>Correção de 24/12/2026, válida até 24/03/2027 — leis conferidas item a item no DIOGRANDE.</b> "
            f"A contagem passou de 162 leis (base antiga, incompleta) para {inteiro(d['leis_universo']['total'])} "
            "(lista completa conferida no DIOGRANDE). "
            f"Das {inteiro(d['leis_universo']['total'])} leis de 2025–2026, {inteiro(d['leis_universo']['vereador'])} têm autor entre os 29 "
            "(na base antiga eram 78). "
            f"Leis particip. mudou para {len(mud)} dos 29 vereadores, por exemplo "
            + "; ".join(f"{n} de {ant[n]['leis_particip']} para {base[n]['leis_particip']}" for n in ex)
            + ". Os três rankings foram recalculados." + _nota_releitura(d, nomes) + "</p>")


def _nota_releitura(d, nomes):
    """Trecho datado da releitura de 24/12/2026 (13 números que faltavam na lista publicada com 400 leis)."""
    r = d.get("leis_releitura_2412")
    if not r:
        return ""
    ant, base = r["antes"], d["base"]
    mud = [n for n in nomes if ant[n]["leis_particip"] != base[n]["leis_particip"]]
    return (f" Na mesma data, a releitura de 106 edições do DIOGRANDE localizou {len(r['localizadas'])} dos 14 números que faltavam: "
            f"a lista passou de {inteiro(d['leis_universo']['total'] - len(r['localizadas']))} para {inteiro(d['leis_universo']['total'])} leis "
            f"e Leis particip. mudou para {len(mud)} vereadores ("
            + "; ".join(f"{n} de {ant[n]['leis_particip']} para {base[n]['leis_particip']}" for n in mud)
            + f"). Posições: {e(r.get('mudancas_ranking') or 'nenhuma')}.")


def pontos(b, vetos, pesos):
    ind = (b["indicacoes_2025"] + b["indicacoes_2026"]) * pesos["indicacao"]
    ind = min(ind, pesos["teto_pontos_indicacoes"])
    comp = {
        "leis": b["leis_credito"] * pesos["lei_sancionada_promulgada"],
        "projetos": b["projetos_ranking"] * pesos["projeto_apresentado"],
        "vetos": vetos.get("derrubado", 0) * pesos["veto_derrubado"],
        "indicacoes": ind,
    }
    return round(sum(comp.values()), 2), comp


def custo(b, subsidio_mensal, diarias_total=0.0, diarias_meses=1):
    """Custo médio mensal: cada parte na média do seu próprio período, sem somar períodos diferentes.
    24/12/2026 (aprovado pelo dono): diárias = total pago no período coberto pelo portal novo ÷ meses cobertos."""
    sub = round(subsidio_mensal * 9 / 9, 2)          # subsídio jan–set/2026 ÷ 9
    ver = round(b["verba_jan_set_2026"] / 9, 2)       # verba jan–set/2026 ÷ 9
    gab = b["gabinete_nov_2026"]["bruto"]            # folha bruta do gabinete, nov/2026 (1 mês)
    dia = round(diarias_total / diarias_meses, 2)    # diárias: total do período coberto ÷ meses cobertos
    return round(sub + ver + gab + dia, 2), sub, ver, gab, dia


def qtd_diarias(x):
    return f"{x:.0f}" if float(x).is_integer() else f"{x:.1f}".replace(".", ",")


def cel_diarias(y):
    """Célula de diárias de um ano: valor pago (quantidade) ou 'nenhuma diária no portal' — nunca zero sem fonte."""
    if not y:
        return "nenhuma diária no portal"
    return f"{brl(y['pago'])} ({qtd_diarias(y['quantidade'])})"


def posicoes(itens, chave):
    """Posição com empate: valores iguais (arredondados) dividem a posição."""
    out, ant, pos = [], None, 0
    for i, it in enumerate(itens, 1):
        v = round(chave(it), 2)
        if v != ant:
            pos, ant = i, v
        out.append((pos, it))
    return out


ABAS_HUB = [("#visao-geral", "Visão geral"), ("#vereadores", "Vereadores"), ("#equipes", "Equipes dos gabinetes"),
            ("#verba", "Verba indenizatória"), ("#diarias", "Diárias"), ("#emendas", "Emendas"), ("#despesas", "Despesas e contratos"),
            ("#duodecimo", "Duodécimo"), ("atividade/", "Atividade e produtividade")]


def montar(d, cfg):
    nomes = sorted(d["base"], key=lambda n: unicodedata.normalize("NFKD", n).encode("ascii", "ignore").decode().lower())
    base, vetos, req = d["base"], d["vetos"], d["requerimentos"]
    pesos = cfg["pesos"]
    uni = d["requerimentos_universo"]
    vi = d["veto_itens"]
    n_vet_res = sum(1 for v in vi if v["resultado"] in ("mantido", "derrubado"))
    n_vet_nv = len(vi) - n_vet_res
    n_vet_sem_autor = sum(1 for v in vi if not v["autores"])
    req_itens = d["req_itens"]
    req_sem = [i["numero"] for i in req_itens if not i["autores"]]
    ap_min = uni["maior_numero"]["2025"] + uni["maior_numero"]["2026"]
    tot_verba = sum(base[n]["verba_jan_set_2026"] for n in nomes)
    tot_gab = sum(base[n]["gabinete_nov_2026"]["bruto"] for n in nomes)
    tot_srv = sum(base[n]["gabinete_nov_2026"]["servidores"] for n in nomes)
    tot_em = sum(base[n]["emendas_2026_indicadas"]["valor"] for n in nomes)
    tot_em_it = sum(base[n]["emendas_2026_indicadas"]["itens"] for n in nomes)
    tot_moc = sum(sum(base[n]["mocoes"].values()) for n in nomes)
    sub_m = d["subsidio_mensal_2026"]
    # 24/12/2026: diárias por vereador do portal novo da Câmara (aprovado pelo dono em 24/12/2026)
    dp = d["diarias_portal"]
    dpv = dp["por_vereador"]
    dia_25 = round(sum((dpv[n]["2025"] or {}).get("pago", 0) for n in nomes), 2)
    dia_26 = round(sum((dpv[n]["2026"] or {}).get("pago", 0) for n in nomes), 2)
    sem_dia = sum(1 for n in nomes if not dpv[n]["2025"] and not dpv[n]["2026"])

    p = []
    p.append("<main><p><a style='color:#F4C841' href='/camara-municipal/campo-grande/'>← Câmara de Campo Grande</a></p>")
    # abas do hub da Câmara de CG (26/12/2026): a atividade é a aba "Atividade e produtividade", em página própria
    p.append("<nav style='display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 18px'>" + "".join(
        f"<a href='/camara-municipal/campo-grande/{a}' style='padding:7px 12px;border:1px solid {'#F4C841' if a == 'atividade/' else '#3a3520'};"
        f"border-radius:999px;color:{'#111' if a == 'atividade/' else '#f5f1e6'};background:{'#F4C841' if a == 'atividade/' else 'transparent'};"
        f"text-decoration:none;font-size:14px;font-weight:600'>{t}</a>" for a, t in ABAS_HUB) + "</nav>")
    p.append("<div class=\"tag\">CÂMARA DE CAMPO GRANDE — 12ª LEGISLATURA — RANKING COM MÉTODO PÚBLICO</div>")
    p.append("<h1>Atividade dos vereadores de Campo Grande</h1>")
    p.append("<p>12ª legislatura, 2025–2026. Conferido em 23/12/2026 nas fontes oficiais da Câmara. Número significa "
             "identificado nestas fontes, deduplicado por tipo, número e ano. Zero significa nenhum identificado nestas "
             "fontes, nunca zero real. O ranking no fim da página usa pesos públicos e só dados conferidos.</p>")
    p.append("<div class=\"warn\"><strong>Cobertura e não verificado ficam visíveis nesta página.</strong> "
             f"Requerimentos: {uni['identificados']} identificados ({uni['2025']} de 2025 e {uni['2026']} de 2026) "
             f"de pelo menos ~{ap_min - ap_min % 10} apresentados — a numeração chega a {uni['maior_numero']['2025']}/2025 "
             f"e {uni['maior_numero']['2026']}/2026; o censo completo foi pedido por LAI. "
             f"Vetos: {len(vi)} únicos, {n_vet_res} com resultado conferido na ata e {n_vet_nv} não verificados. "
             "Presença e voto nominal seguem 29/29 não verificado. Diárias vêm do portal novo da Câmara, lido em "
             f"{_data_br(dp['lidoEm'])}.</div>")

    p.append("<h2>Cobertura por dimensão</h2><div class=\"cards\">")
    pu = d["projetos_universo"]
    p.append(card("Projetos de lei 2025–2026", f"{inteiro(pu['unicos'])} únicos",
                  f"{inteiro(pu['vereador'])} com autor entre os 29 ({inteiro(pu['contam'])} contam, {inteiro(pu['fora_homenagem'])} honraria/denominação/data) · "
                  f"{pu['Executivo']} do Executivo · {pu['Mesa Diretora']} da Mesa · {pu['não verificado']} não verificados"))
    lu = d["leis_universo"]
    p.append(card("Leis sancionadas e promulgadas 2025–2026", f"{inteiro(lu['total'])} no DIOGRANDE",
                  f"{inteiro(lu['vereador'])} com autor entre os 29 · {lu['executivo']} do Executivo · {lu['mesa']} da Mesa · "
                  f"{lu['nao_verificado']} não verificadas · {e(', '.join(lu['nao_localizadas']))} não verificado (não localizada)"))
    p.append(card("Requerimentos escritos", f"{uni['identificados']} identificados",
                  f"de pelo menos ~{ap_min - ap_min % 10} apresentados (até o nº {uni['maior_numero']['2025']}/2025 e "
                  f"{uni['maior_numero']['2026']}/2026) · {len(req_sem)} da Mesa Diretora, sem crédito individual"))
    p.append(card("Moções nas atas", f"{inteiro(tot_moc)} creditadas", "149 sem autor identificado · 45 autor ambíguo/truncado · 11 da Casa"))
    p.append(card("Vetos nas atas", f"{len(vi)} únicos", f"{n_vet_res} com resultado conferido · {n_vet_nv} resultado não verificado · {n_vet_sem_autor} com autor do projeto não verificado"))
    p.append(card("Presença e voto nominal", "29/29 não verificado", "153 sessões ordinárias listadas (76 em 2025 e 77 em 2026) mais 5 extraordinárias, 158 atas"))
    p.append(card("Verba jan–set/2026", brl(tot_verba), "out–dez/2026 não verificado"))
    p.append(card("Diárias de vereadores 2025–2026", brl(dia_25 + dia_26),
                  f"portal novo da Câmara · 2025: {brl(dia_25)} · 2026: {brl(dia_26)} (empenhos até {_data_br(dp['periodo']['2026']['ate'])}) · "
                  f"{sem_dia} dos 29 sem nenhuma diária no portal"))
    p.append(card("Emendas 2026 indicadas", brl(tot_em), f"{tot_em_it} itens · pago fechado em 0/{tot_em_it}"))
    p.append(card("Folha de gabinete nov/2026", brl(tot_gab), "bruto sem encargos · mês a mês com encargos não verificado"))
    p.append("</div>")

    # Indicações
    p.append("<h2>Indicações nas atas</h2>")
    p.append("<p>Indicações 2025: 53.374 em 74 de 75 atas. Indicações 2026: 41.771 nas sessões 1ª a 76ª. Indicação é "
             "pedido ou sugestão ao Executivo, sem força de lei. Requerimento é pedido formal que exige resposta.</p>")
    p.append(tabela(["Vereador", "2025", "2026", "Total"],
                    [[e(n), inteiro(base[n]["indicacoes_2025"]), inteiro(base[n]["indicacoes_2026"]),
                      inteiro(base[n]["indicacoes_2025"] + base[n]["indicacoes_2026"])] for n in nomes]))
    p.append("<p class=\"nota\">Papy é Epaminondas Vicente Silva Neto, conforme a página oficial de membros da Câmara; "
             "os dois nomes das atas foram somados em uma linha só. Tabela em ordem alfabética.</p>")

    # Tabela principal (sem moções)
    p.append("<h2>Projetos, leis, requerimentos e vetos</h2>")
    p.append("<p>Participações identificadas por vereador, em ordem alfabética. “Projetos (contam)” é o mesmo número usado no ranking: "
             "projetos de lei e de lei complementar apresentados em 2025 ou 2026, cada coautor recebe o projeto; honraria, "
             "denominação e datas aparecem na coluna ao lado e não contam. Moções ficam só na tabela própria, mais abaixo.</p>")
    lin = []
    for n in nomes:
        v = vetos.get(n, {})
        lin.append([e(n), inteiro(base[n]["projetos_ranking"]), inteiro(base[n]["projetos_fora"]), inteiro(base[n]["leis_particip"]), inteiro(req.get(n, 0)),
                    inteiro(v.get("total", 0)), inteiro(v.get("mantido", 0)), inteiro(v.get("derrubado", 0)),
                    inteiro(v.get("não verificado", 0))])
    p.append(tabela(["Vereador", "Projetos (contam)", "Projetos de honraria/denominação/data", "Leis particip.", "Requerimentos ident.", "Vetos a projetos seus",
                     "Veto mantido", "Veto derrubado", "Veto resultado não verificado"], lin))

    # Projetos item a item
    pit = d["projeto_itens"]
    p.append("<h2>Projetos de lei 2025–2026 — item a item</h2>")
    p.append(f"<p>{inteiro(pu['unicos'])} projetos de lei e de lei complementar com número de 2025 ou 2026 encontrados nas atas, "
             f"conferidos item a item: {inteiro(pu['relidos_pdf'])} com o trecho relido no PDF da ata em 23/12/2026; "
             + (f"{inteiro(pu['relidos_site_3012'])} relidos na ata do site em 30/12/2026 (texto HTML das atas de 2026 e PDF anexo das de 2025). "
                if pu.get('relidos_site_3012') else "")
             + (f"{inteiro(pu['so_csv'])} pelo trecho da ata HTML (texto limpo, sem OCR), com releitura no site pendente. " if pu.get('so_csv') else "")
             + "Quando os trechos divergem, o projeto fica não verificado e não é creditado. Executivo e Mesa Diretora não contam "
             "para nenhum vereador.</p>")
    def chave_proj(i):
        tp, na = i["projeto"].split(" ")
        nn, ano = na.split("/")
        return (ano, tp, int(nn.replace(".", "")))
    lin = []
    for i in sorted(pit, key=chave_proj):
        aut = ", ".join(e(a) for a in i["autores"]) or (e(i["autoria"]) if i["autoria"] != "não verificado" else "não verificado")
        if i["autoria"] != "vereador":
            conta = "não (Executivo/Mesa)" if i["autoria"] in ("Executivo", "Mesa Diretora") else "não verificado"
        else:
            conta = "sim" if i["classe"] == "conta" else f"não ({e(i['classe'])})"
        atas = "<br>".join(f"<a href=\"{e(f['url'])}\">{e(f['ata'])}</a>" for f in i["fontes"][:2] if f.get("url"))
        ementa = i["ementa"][:140] if i["classe"] == "conta" else "omitida (honraria, denominação ou data; pode citar pessoa homenageada)"
        lin.append([e(i["projeto"]), e(ementa), aut, conta, e(i["conferencia"]), atas])
    p.append("<details><summary><b>Ver os projetos item a item</b> (número, ementa, autor, se conta, conferência e ata)</summary>")
    p.append(tabela(["Projeto", "Ementa", "Autor(es)", "Conta?", "Conferência", "Ata"], lin, esquerda=6))
    p.append("</details>")

    # Leis item a item (24/12/2026)
    p.append(bloco_leis(d, nomes))

    # Requerimentos item a item
    p.append("<h2>Requerimentos escritos — item a item</h2>")
    p.append(f"<p>{uni['identificados']} requerimentos identificados nas atas e no Diário do Legislativo "
             f"({uni['2025']} de 2025 e {uni['2026']} de 2026), de pelo menos ~{ap_min - ap_min % 10} apresentados: a "
             f"numeração chega a {uni['maior_numero']['2025']}/2025 e {uni['maior_numero']['2026']}/2026. A lista completa, "
             "com autor, destinatário, resultado e resposta, foi pedida à Câmara por LAI. Coautoria: cada coautor recebe "
             "o requerimento. Quando ata e Diário divergem, vale o Diário conferido no PDF (34/2026: Jean Ferreira e "
             "Marquinhos Trad; 41/2025: Luiza Ribeiro). Requerimentos da Mesa Diretora não são creditados a um vereador.</p>")

    def chave_req(i):
        nnum, ano = i["numero"].split("/")
        return (int(ano), int(nnum))
    lin = []
    for i in sorted(req_itens, key=chave_req):
        fontes = []
        if i.get("url_ata"):
            fontes.append(f"<a href=\"{e(i['url_ata'])}\">{e(i.get('ata') or 'ata')}</a>")
        if i.get("url_diario"):
            ed = re.sub(r"\s+\d{2}/\d{2}/\d{4}\s+\d{2}:\d{2}$", "", i.get("edicao") or "Diário do Legislativo")
            fontes.append(f"<a href=\"{e(i['url_diario'])}\">Diário do Legislativo — {e(ed)}</a>")
        autores = ", ".join(e(a) for a in i["autores"]) or "Mesa Diretora (sem crédito individual)"
        lin.append([e(i["numero"]), autores, resultado_req(i), "<br>".join(fontes)])
    p.append(tabela(["Número", "Autor(es)", "Resultado", "Fonte"], lin, esquerda=4))

    # Moções
    p.append("<h2>Moções nas atas</h2>")
    p.append("<p>Fonte: ata de cada sessão, CSV v2 conferido em 23/12/2026, deduplicado por tipo, número e autor. 149 moções "
             "ficaram sem autor identificado e não foram creditadas; 45 com autor ambíguo ou truncado também não foram "
             "creditadas e 11 são da Casa. Moções não contam no ranking.</p>")
    p.append(tabela(["Vereador", "Congratulações", "Pesar", "Demais", "Total"],
                    [[e(n), inteiro(base[n]["mocoes"]["congratulacao"]), inteiro(base[n]["mocoes"]["pesar"]),
                      inteiro(base[n]["mocoes"]["demais"]), inteiro(sum(base[n]["mocoes"].values()))] for n in nomes]))

    # Vetos item a item
    p.append("<h2>Vetos nas atas — item a item</h2>")
    p.append(f"<p>{len(vi)} vetos únicos por número do projeto (o veto ao PL 11.115, citado nas atas com ano 2023 e 2025, "
             f"é um projeto só e entra uma vez). {n_vet_res} com resultado na ata e {n_vet_nv} não verificados. Resultado "
             "truncado não vira mantido nem derrubado. Em seis atas o “aprovada” era de outra solicitação votada durante "
             "a discussão do veto e voltou a não verificado em 23/12/2026. Mantido sem placar: a ata registra o resultado "
             "sem o número de votos.</p>")

    def chave_veto(v):
        return (0 if v["alvo"].startswith("PL ") else 1, int(re.sub(r"\D", "", v["alvo"])))
    lin = []
    for v in sorted(vi, key=chave_veto):
        anos = "/".join("20" + a for a in v["anos"]) or "não verificado"
        res = v["resultado"]
        obs = v.get("placar") or ""
        det = v.get("detalhe") or ""
        if res == "mantido" and not obs:
            obs = "sem placar na ata"
        elif det and res == "não verificado":
            obs = det
        atas = " · ".join(f"<a href=\"{e(u)}\">ata {k}</a>" for k, u in enumerate(v["urls"], 1))
        autores = ", ".join(e(a) for a in v["autores"]) or "não verificado"
        lin.append([e(v["alvo"]), e(anos), autores, e(res), e(obs), atas])
    p.append(tabela(["Projeto vetado", "Ano", "Autor(es) do projeto", "Resultado", "Observação", "Ata"], lin, esquerda=6))

    # Presença, verba, folha
    p.append("<h2>Presença, verba, diárias, emendas e folha</h2>")
    p.append("<p>Presença física e remota e voto nominal por vereador seguem não verificado para os 29. A verba registrada "
             "cobre jan–set/2026 e out–dez/2026 segue não verificado. Diárias por vereador vêm do portal novo da Câmara, "
             f"lido em {_data_br(dp['lidoEm'])}: 2025 com empenhos de {_data_br(dp['periodo']['2025']['de'])} a "
             f"{_data_br(dp['periodo']['2025']['ate'])} (ano inteiro) e 2026 com empenhos de {_data_br(dp['periodo']['2026']['de'])} a "
             f"{_data_br(dp['periodo']['2026']['ate'])}; valor pago e, entre parênteses, a quantidade (meia diária conta 0,5). "
             "Folha de gabinete "
             "traz nov/2026 bruto sem encargos; mês a mês com encargos segue não verificado.</p>")
    lin = []
    for n in nomes:
        b = base[n]
        lin.append([link_vereador(n), "não verificado", brl(b["verba_jan_set_2026"]), "não verificado",
                    cel_diarias(dpv[n]["2025"]), cel_diarias(dpv[n]["2026"]),
                    f"{brl(b['gabinete_nov_2026']['bruto'])} ({b['gabinete_nov_2026']['servidores']})",
                    f"{brl(b['emendas_2026_indicadas']['valor'])} ({b['emendas_2026_indicadas']['itens']})", "0 itens fechados"])
    p.append(tabela(["Vereador", "Presença e voto", "Verba jan–set/2026 registrada", "Verba out–dez/2026", "Diárias 2025", "Diárias 2026",
                     "Gabinete nov/2026 bruto (servidores)", "Emendas 2026 indicadas (itens)", "Emendas pago fechado"], lin))
    p.append(f"<p class=\"nota\">Totais da Casa: verba jan–set/2026 de {brl(tot_verba)}, folha de gabinete de nov/2026 de "
             f"{brl(tot_gab)} com {inteiro(tot_srv)} servidores e emendas indicadas de {brl(tot_em)} em {tot_em_it} itens, "
             f"com pago fechado em 0/{tot_em_it}.</p>")

    # Faltantes
    p.append("<h2>Faltantes e divergências</h2>")
    p.append(f"<p>Projetos com autor não verificado: {pu['não verificado']} de {inteiro(pu['unicos'])}, por divergência ou truncamento no trecho da ata. Leis com autor não verificado: "
             f"{lu['nao_verificado']} de {inteiro(lu['total'])} (lista acima, com o motivo de cada uma). "
             f"Requerimentos: {uni['identificados']} identificados de pelo menos ~{ap_min - ap_min % 10} apresentados; "
             f"{', '.join(req_sem)} são da Mesa Diretora e não têm crédito individual. "
             f"Vetos com autor do projeto não verificado: {n_vet_sem_autor} de {len(vi)}. Vetos com resultado não verificado: "
             f"{n_vet_nv} de {len(vi)}.</p>")
    p.append(nota_leis(d, nomes))
    p.append(f"<p class=\"correcao\"><b>Atualização de 24/12/2026, válida até 24/03/2027 — diárias.</b> As diárias, antes "
             "não verificado para os 29, passaram a vir do portal novo da Câmara e entram no custo médio mensal como total pago "
             f"no período coberto ({dp['media']['texto']}) ÷ {dp['media']['meses']} meses, até "
             f"{brl(max(dpv[n]['total_media'] for n in nomes) / dp['media']['meses'])} por mês. O custo médio e o R$ por ponto de quem "
             f"teve diária subiram; posições que mudaram: {e(dp.get('mudancas_ranking') or 'nenhuma')}.</p>")
    p.append("<p>Divergências visíveis incluem a Lei 7650/2026 entre Landmark e Wilson Lands, o ano do projeto da LC 549/2025, "
             "a data de 02/12/2027 da Lei 7714/2026 no DIOGRANDE e o valor aprovado lançado das emendas de Jean Ferreira.</p>")
    p.append("<p class=\"nota\"><b>Correção de 23/12/2026:</b> os requerimentos (por exemplo Luiza Ribeiro, Maicon Nogueira e "
             "Ronilço Guerreiro) apareciam nas colunas de vetos e de diárias; foram para a coluna de requerimentos, os vetos "
             "foram recontados item a item e as diárias voltaram a não verificado para os 29. Requerimentos passaram de 63 "
             f"para {uni['identificados']} com o Diário do Legislativo (por exemplo, Luiza Ribeiro de 17 para {req['Luiza Ribeiro']}, "
             f"Maicon Nogueira de 11 para {req['Maicon Nogueira']}). Seis vetos marcados como “aprovada na ata” voltaram a não "
             "verificado. Moções saíram da tabela principal e ficam só na tabela própria.</p>")
    ant = d["projetos_antes_correcao_2312"]
    p.append("<p class=\"nota\"><b>Correção de 23/12/2026 — contagem de projetos conferida item a item com as atas em 23/12/2026.</b> "
             "A contagem anterior vinha de outra base e não batia com as atas nos dois sentidos; foi refeita projeto a projeto "
             "(lista acima). Exemplos: "
             + "; ".join(f"{n} de {ant[n]['ranking']} para {base[n]['projetos_ranking']}" for n in
                         ("Jean Ferreira", "Neto Santos", "André Salineiro", "Junior Coringa", "Delei Pinheiro", "Papy (Epaminondas Neto)"))
             + ". Delei Pinheiro passou a ter o PL 11.832/2025 e o PL 12.561/2026. A queda do Papy é legítima: como presidente, "
             "muitos projetos dele são de decreto legislativo (honrarias, que não são projeto de lei) ou saem em nome da Mesa "
             "Diretora, que não conta para ninguém. Os três rankings foram recalculados.</p>")
    for n in nomes:
        cont = (base[n].get("gabinete_nov_2026") or {}).get("nota")
        if cont:
            p.append(f"<p class=\"correcao\"><b>{e(n)}:</b> {e(cont)} O custo médio mensal e o R$ por ponto foram recalculados.</p>")
    p.append("<p class=\"nota\">A folha de gabinete do Papy (Epaminondas Neto) é a maior porque ele preside a Câmara: o gabinete "
             "da presidência concentra também a estrutura da Mesa Diretora, com 64 servidores em nov/2026, e não é "
             "comparável diretamente ao gabinete de um vereador sem cargo na Mesa.</p>")

    # Ranking
    rk = []
    for n in nomes:
        pt, comp = pontos(base[n], vetos.get(n, {}), pesos)
        c, sub, ver, gab, dia = custo(base[n], sub_m, dpv[n]["total_media"], dp["media"]["meses"])
        rk.append({"nome": n, "pontos": pt, "comp": comp, "custo": c, "sub": sub, "ver": ver, "gab": gab, "dia": dia,
                   "dia_total": dpv[n]["total_media"],
                   "rpp": round(c * _meses_cg(n) / pt, 2) if pt else None, "meses": _meses_cg(n), "b": base[n], "derr": vetos.get(n, {}).get("derrubado", 0)})
    p.append("<section id=\"ranking\">")
    p.append("<h2>Ranking de produtividade e custo-benefício</h2>")
    p.append(f"<p class=\"warn\">{e(AVISO_FIXO)}</p>")
    p.append("<p>Método público. Produtividade usa só dados conferidos de 2025–2026; os pesos ficam em "
             "<code>config/ranking_atividade_cg.json</code> (pesos aprovados pelo dono em 23/12/2026). Requerimentos ficam à parte até o censo completo (LAI à Câmara) "
             "e moções não contam.</p>")
    p.append(tabela(["Componente", "Peso", "Regra"], [
        ["Lei de autoria sancionada ou promulgada", dec(pesos["lei_sancionada_promulgada"], 0), "coautoria divide os pontos entre os autores"],
        ["Projeto de lei apresentado", dec(pesos["projeto_apresentado"], 0), "fora honraria, medalha, denominação e datas comemorativas"],
        ["Veto derrubado a projeto do vereador", dec(pesos["veto_derrubado"], 0), "só veto com resultado conferido na ata"],
        ["Indicação", dec(pesos["indicacao"]), f"teto de {dec(pesos['teto_pontos_indicacoes'], 0)} pontos"],
        ["Requerimento escrito", "fora", "à parte até o censo completo"],
        ["Moção (congratulação, pesar e demais)", "fora", "não conta"],
    ], esquerda=3))
    p.append(f"<p><b>Custo médio mensal</b> (cada parte na média do seu próprio período, sem somar períodos diferentes "
             f"e sem estimar mês faltante) = subsídio jan–set/2026 ÷ 9 ({brl(sub_m)}) + verba indenizatória registrada "
             "jan–set/2026 ÷ 9 + folha bruta do gabinete de nov/2026 (1 mês, sem encargos) + diárias pagas no período coberto "
             f"por inteiro pelo portal novo da Câmara ({dp['media']['texto']}) ÷ {dp['media']['meses']} meses, com a conta na tabela; "
             "dezembro/2026 fica fora por não estar fechado. <b>R$ por ponto</b> = custo médio "
             "mensal × 24 meses ÷ pontos de 2025–2026 (menor é melhor). Papy com nota: o gabinete da presidência inclui a "
             "Mesa Diretora (64 servidores).</p>")

    def nome_rk(r):
        s = link_vereador(r["nome"])
        if r["nome"].startswith("Papy"):
            s += "<br><span class='nota'>(presidência inclui a Mesa)</span>"
        return s

    prod = sorted(rk, key=lambda r: (-r["pontos"], r["nome"]))
    p.append("<h3>1. Produtividade (mais pontos primeiro)</h3>")
    p.append(tabela(["#", "Vereador", "Leis (crédito)", "Projetos", "Vetos derrubados", "Indicações", "Pontos de indicação", "Pontos"],
                    [[str(pos), nome_rk(r), dec(r["b"]["leis_credito"]), inteiro(r["b"]["projetos_ranking"]), inteiro(r["derr"]),
                      inteiro(r["b"]["indicacoes_2025"] + r["b"]["indicacoes_2026"]), dec(r["comp"]["indicacoes"]), dec(r["pontos"], 1)]
                     for pos, r in posicoes(prod, lambda r: -r["pontos"])], esquerda=2))
    cus = sorted(rk, key=lambda r: (r["custo"], r["nome"]))
    p.append("<h3>2. Custo médio mensal (menor primeiro)</h3>")
    p.append(tabela(["#", "Vereador", "Subsídio (média jan–set/2026)", "Verba (média jan–set/2026)", "Gabinete bruto (nov/2026)",
                     f"Diárias ({dp['media']['texto']} ÷ {dp['media']['meses']} meses)", "Custo médio mensal"],
                    [[str(pos), nome_rk(r), brl(r["sub"]), brl(r["ver"]), brl(r["gab"]),
                      f"{brl(r['dia_total'])} ÷ {dp['media']['meses']} = {brl(r['dia'])}" if r["dia_total"] else "nenhuma no portal",
                      brl(r["custo"])]
                     for pos, r in posicoes(cus, lambda r: r["custo"])], esquerda=2))
    cb = sorted(rk, key=lambda r: (r["rpp"] if r["rpp"] is not None else 1e18, r["nome"]))
    p.append("<h3>3. Custo-benefício, R$ por ponto (menor primeiro)</h3>")
    p.append(tabela(["#", "Vereador", "Custo médio mensal", "× 24 meses", "Pontos 2025–2026", "R$ por ponto"],
                    [[str(pos), nome_rk(r), brl(r["custo"]), brl(round(r["custo"] * r.get("meses", 24), 2)), dec(r["pontos"], 1),
                      brl(r["rpp"]) if r["rpp"] else "sem pontos"]
                     for pos, r in posicoes(cb, lambda r: r["rpp"] or 1e18)], esquerda=2))
    p.append("</section>")
    p.append("<p class='nota'>Fontes oficiais: Câmara Municipal de Campo Grande (atas, Diário do Legislativo, Legis, verba "
             "indenizatória e folha), DIOGRANDE. Dados estruturados em <code>dados/atividade_vereadores_cg.json</code>. "
             "Equipe Cofre Aberto MS.</p>" + ROLAGEM_TOPO + "</main>")
    return "\n".join(p), rk


def main():
    d = json.loads(DADOS.read_text(encoding="utf-8"))
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    atual = PAGINA.read_text(encoding="utf-8")
    i, j = atual.index("<main>"), atual.index("</main>") + len("</main>")
    corpo, _ = montar(d, cfg)
    novo = atual[:i] + corpo + atual[j:]
    novo = novo.replace("<style>\n*{box-sizing", "<style>\nh3{color:#F4C841;font-size:19px;margin:24px 0 6px}main td a,main p a{color:#F4C841}#ranking td{white-space:nowrap}#ranking td.l{white-space:normal}#ranking th{white-space:normal}\n*{box-sizing", 1) \
        if "h3{color:#F4C841" not in novo else novo
    if "gtag/js?id=" not in novo:  # 24/12/2026: a página nunca teve a tag do GA4 da capa
        import sys
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from gerar_paginas_parlamentares import GA_TAG
        novo = novo.replace("<head>", "<head>\n" + GA_TAG, 1)
    import links_externos  # 23/12/2026: links externos em nova aba já na geração da página
    novo = links_externos.ajustar(novo)
    PAGINA.write_text(novo, encoding="utf-8")
    import redirecionamentos  # endereço antigo continua funcionando (26/12/2026)
    redirecionamentos.main()
    print("página gerada:", PAGINA)


if __name__ == "__main__":
    main()
