#!/usr/bin/env python3
"""Hub da Câmara Municipal de Campo Grande (/camara-municipal/campo-grande/) — aprovado pelo dono em 26/12/2026 (prévia
por print, itens 5, 1 e 4 do pacote de 25/12/2026).

Abas: Visão geral · Vereadores (cartões dos 29 por padrão desde 26/12/2026, do maior custo para o menor, com A–Z e tabela) · Equipes dos gabinetes ·
Verba indenizatória (o conteúdo da antiga /vereadores-campo-grande.html) · Diárias · Emendas · Despesas e contratos ·
Duodécimo · Atividade e produtividade (resumo; método e tabelas completas em /camara-municipal/campo-grande/atividade/).
Campo que a base ainda não tem (emendas pagas, condenações ligadas ao cargo, honrarias, presença) fica "não verificado".
Honraria é só exibição e não conta ponto (decisão do dono de 25/12/2026). Só dados já publicados; sem CPF nem matrícula.
Os endereços antigos redirecionam para cá (scripts/redirecionamentos.py)."""
import json, re, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from gerar_paginas_temas import pagina, kpis, tabela, brl, e, milhar, compacto, escreve_se_mudou  # noqa: E402
import gerar_atividade_vereadores_cg as ga  # noqa: E402
import redirecionamentos  # noqa: E402
import honrarias_cg  # noqa: E402
import emendas_pagas_cg  # noqa: E402
import bloco_emendas_vereadores as bev  # noqa: E402
import layout_padrao as lp  # noqa: E402  layout padrão (aprovado pelo dono em 27/12/2026)
import bloco_sinais  # noqa: E402
import ranking_atividade_custo_cg as rkc  # noqa: E402

URL = "/camara-municipal/campo-grande/"
J = lambda n: json.load(open(ROOT / "dados" / n, encoding="utf-8"))
NV = "<span class='nv'>não verificado</span>"
slug = lambda s: re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()).strip("-")
alfa = lambda s: unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
curto = lambda v: compacto(v).replace(",0 mil", " mil").replace(",0 mi", " mi")
dec1 = lambda x: str(round(x, 1)).replace(".", ",")

CSS = """<style>
.abas{display:flex;flex-wrap:wrap;gap:6px;padding:6px 0 12px;margin:8px 0 18px;border-bottom:1px solid var(--border)}
.abas a{flex:0 0 auto;padding:8px 13px;border:1px solid var(--border);border-radius:999px;color:var(--ink)!important;text-decoration:none!important;font-size:.86rem;font-weight:600;white-space:nowrap}
.abas a.on{background:#F4C841;color:#111!important;border-color:#F4C841}
.aba{display:none}.aba.on{display:block}
.nv{color:#9aa0a6;font-style:italic;font-size:.92em}
.grade{display:grid;grid-template-columns:repeat(auto-fill,minmax(270px,1fr));gap:14px;margin:14px 0}
@media(max-width:640px){.grade{grid-template-columns:1fr}}
.cv{border:1px solid var(--border);border-radius:14px;background:var(--surface);padding:14px 14px 10px}
.cv .top{display:flex;gap:10px;align-items:center;margin-bottom:8px}
.cv img{width:46px;height:46px;border-radius:50%;object-fit:cover;flex:0 0 46px}
.cv h3{margin:0;font-size:1rem}.cv h3 small{display:block;color:#9aa0a6;font-weight:500;font-size:.78rem}
.cv dl{display:grid;grid-template-columns:1fr auto;gap:4px 10px;margin:0;font-size:.84rem}
.cv dt{color:#9aa0a6}.cv dd{margin:0;text-align:right;font-weight:600}
.cv .rod{margin-top:8px;font-size:.8rem}
.alterna{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}.alterna button{padding:7px 12px;border-radius:9px;border:1px solid var(--border);background:var(--surface);color:var(--ink);font-weight:600;cursor:pointer}
.alterna button.on{border-color:#F4C841;color:#F4C841}.alterna .sep{width:12px}
table.ord{font-size:.84rem}table.ord th{cursor:pointer;white-space:normal;line-height:1.25;vertical-align:bottom}table.ord th:after{content:" ⇅";opacity:.4;font-size:.8em}
table.ord td small{color:#9aa0a6}
.mini{display:flex;align-items:center;gap:8px}.mini img{width:28px;height:28px;border-radius:50%;object-fit:cover}
</style>"""
JS = """<script>
(function(){
 function abre(id,h){h=h||(id==='atividade'?'#ranking':'#'+id);document.querySelectorAll('.aba').forEach(function(s){s.classList.toggle('on',s.id===id)});
  document.querySelectorAll('.abas a').forEach(function(a){a.classList.toggle('on',a.getAttribute('href')===h)});}
 function alvo(h){if(!h)return'atividade';var el=document.getElementById(h);if(!el)return'atividade';var s=el.closest('.aba');return s?s.id:'atividade';}
 var hh=location.hash.slice(1);abre(alvo(hh),hh&&document.querySelector(".abas a[href='#"+hh+"']")?'#'+hh:null);
 window.addEventListener('hashchange',function(){var x=location.hash.slice(1);abre(alvo(x),x&&document.querySelector(".abas a[href='#"+x+"']")?'#'+x:null);});
 document.querySelectorAll('.abas a[href^="#"]').forEach(function(a){a.addEventListener('click',function(ev){ev.preventDefault();var id=a.getAttribute('href').slice(1);history.replaceState(null,'','#'+id);abre(alvo(id),'#'+id);var el=document.getElementById(id);if(el&&!el.classList.contains('aba'))el.scrollIntoView({block:'start'});});});
 function ordena(t,i,asc){var tb=t.tBodies[0],rs=[].slice.call(tb.rows);
  rs.sort(function(a,b){var x=a.cells[i].dataset.v,y=b.cells[i].dataset.v;var nx=parseFloat(x),ny=parseFloat(y);
   if(!isNaN(nx)&&!isNaN(ny))return asc?nx-ny:ny-nx;return asc?(x||'').localeCompare(y||''):(y||'').localeCompare(x||'');});
  rs.forEach(function(r){tb.appendChild(r)});}
 document.querySelectorAll('table.ord').forEach(function(t){t.querySelectorAll('th').forEach(function(th,i){th.addEventListener('click',function(){
  var asc=th.dataset.asc!=='1';th.dataset.asc=asc?'1':'0';ordena(t,i,asc);});});});
 var t29=document.getElementById('t29'),g29=document.getElementById('g29');
 document.querySelectorAll('.alterna button[data-o]').forEach(function(b){b.addEventListener('click',function(){
  document.querySelectorAll('.alterna button[data-o]').forEach(function(x){x.classList.toggle('on',x===b)});
  var porNome=b.dataset.o==='nome';ordena(t29,porNome?0:1,porNome);
  var cs=[].slice.call(g29.children);cs.sort(function(a,c){return porNome?a.dataset.nome.localeCompare(c.dataset.nome):parseFloat(c.dataset.custo)-parseFloat(a.dataset.custo);});
  cs.forEach(function(c){g29.appendChild(c)});});});
 document.querySelectorAll('.alterna button[data-v]').forEach(function(b){b.addEventListener('click',function(){
  document.querySelectorAll('.alterna button[data-v]').forEach(function(x){x.classList.toggle('on',x===b)});
  document.getElementById('v-tabela').style.display=b.dataset.v==='tabela'?'':'none';
  document.getElementById('v-cartoes').style.display=b.dataset.v==='cartoes'?'':'none';});});
 if(/^#(t29|v-tabela)$/.test(location.hash)){var bt=document.querySelector(".alterna button[data-v='tabela']");if(bt)bt.click();}
})();
</script>"""

VERBA_TXT = ("<p>A <strong>verba indenizatória</strong> é um valor mensal pago a cada vereador de Campo Grande, além do subsídio, para custear "
             "despesas ligadas ao exercício do mandato — como combustível, divulgação da atividade parlamentar, locação de veículo, software e "
             "assessoria técnica. Na Câmara Municipal de Campo Grande, ela é regulamentada por dois atos da Mesa Diretora: o <strong>Ato nº 027/2017</strong> "
             "(atividade parlamentar em geral) e o <strong>Ato nº 028/2017</strong> (assessoria técnica e jurídica). Cada vereador tem uma cota anual de "
             "até {cota}, e o uso é comprovado por notas fiscais que este site coleta e publica uma a uma.</p>"
             "<p>Diferente da maioria das câmaras municipais de Mato Grosso do Sul, que expõem esses dados por meio de uma API pública, a Câmara de "
             "Campo Grande só publica a verba indenizatória em PDFs individuais por vereador — por isso os dados aqui são extraídos diretamente desses "
             "relatórios oficiais, vereador por vereador, mês por mês.</p>")


def dados():
    cm, at, pt = J("camara_municipal.json"), J("atividade_vereadores_cg.json"), J("camara_cg_portal.json")
    cfg = json.load(open(ga.CONFIG, encoding="utf-8"))
    _, rk = ga.montar(at, cfg)
    rk = {("Papy" if x["nome"].startswith("Papy") else x["nome"]): x for x in rk}  # Papy = Papy (Epaminondas Neto) na atividade
    dpv = {("Papy" if k.startswith("Papy") else k): v for k, v in at["diarias_portal"]["por_vereador"].items()}
    faltam = [v["nome"] for v in cm["vereadores"] if v["nome"] not in rk]
    if faltam:
        raise SystemExit(f"vereadores sem linha na atividade: {faltam}")
    return cm, at, pt, rk, dpv


def main():
    cm, at, pt, rk, dpv = dados()
    ref = cm.get("referenciaPessoal") or "novembro/2026"
    mes_ref = f"{ref[:3]}/{ref[-4:]}"
    pos_pts = {n: i + 1 for i, n in enumerate(sorted(rk, key=lambda n: -rk[n]["pontos"]))}
    vers = sorted(cm["vereadores"], key=lambda v: -rk[v["nome"]]["custo"])  # ordem padrão: maior custo primeiro (dono, 26/12/2026)
    sub = at["subsidio_mensal_2026"]
    cota = ((vers[0].get("verbaIndenizatoria") or {}).get("cotaAnual2026") or 300000)
    verba_tot = sum((v.get("verbaIndenizatoria") or {}).get("gastoPago2026") or 0 for v in cm["vereadores"])
    status = J("status.json").get("ultimaAtualizacao") or ""
    resposta = (f"Em 2026, cada vereador de Campo Grande recebe subsídio bruto de {brl(sub)} por mês, mais até {brl(cota)} por ano de verba "
                f"indenizatória (fonte: Câmara Municipal de Campo Grande; dados de {status[8:10]}/{status[5:7]}/{status[:4]}); os "
                f"{len(cm['vereadores'])} vereadores já usaram {brl(verba_tot)} da verba no ano.")

    def dia_tot(n):
        d = dpv.get(n) or {}
        return sum((d.get(a) or {}).get("pago", 0) for a in ("2025", "2026"))

    def equipe(v):
        eq = v["gabinete"]["equipe"]
        nd = sum(1 for x in eq if x.get("desligadoEm"))
        return len(eq), len(eq) - nd, nd

    def td(v, txt=None):
        return f"<td class='num' data-v='{v}'>{txt if txt is not None else v}</td>"

    def link_v(n):
        return f"/vereador/{slug(n)}/"

    def foto(v):  # a mesma foto pequena das páginas de vereador (a base64 dos dados deixaria a página com 350 KB)
        f = f"/fotos/p/vereador-{slug(v['nome'])}.jpg"
        return f if (ROOT / f.lstrip("/")).exists() else "/logo.svg?v=2"

    # ---------------------------------------------------------------- abas
    p26 = pt["anos"]["2026"]
    desp, dia = p26["despesas"]["totalGeralNaFonte"], p26["diarias"]["totalGeralNaFonte"]
    duo = sum(float(x.get("valor") or 0) for x in p26["transferencias"]["itens"])
    folha_gab = sum(v["gabinete"]["gastoPessoalMensal"] for v in cm["vereadores"])
    spc = cm.get("servidoresPorCargo") or {}
    tot_srv = sum(equipe(v)[0] for v in cm["vereadores"])
    ativos = sum(equipe(v)[1] for v in cm["vereadores"])
    verba_js = sum(rk[n]["b"]["verba_jan_set_2026"] for n in rk)
    emd = sum(rk[n]["b"]["emendas_2026_indicadas"]["valor"] for n in rk)
    lac = cm.get("lotacaoAConfirmar") or {}
    # modelo único de órgão (lp.MODELO_ORGAO; layout aprovado pelo dono em 27/12/2026): ids antigos (#verba, #despesas, #duodecimo,
    # #equipes) continuam valendo como âncoras dentro das abas novas
    ID_ABA = {"resumo": "visao-geral", "membros": "vereadores", "equipe": "equipes"}
    abas = [(ID_ABA.get(i, i), t) for i, t in lp.MODELO_ORGAO]
    G = {n: {"custo": rk[n]["custo"]} for n in rk}
    col_custo = [x["custo"] for x in G.values()]
    c = ""

    sem_comp = lp.nv("Comparação com as outras câmaras de MS entra na etapa das câmaras do interior (mesmo cálculo para todas).",
                     "comparação com outras câmaras não verificada")
    gabs = [v["gabinete"]["gastoPessoalMensal"] for v in cm["vereadores"]]
    frase = lp.frase(f"A Câmara Municipal de Campo Grande recebeu <strong>{brl(duo)}</strong> de duodécimo e pagou <strong>{brl(desp['pago'])}</strong> "
                     f"em despesas em 2026; a folha dos 29 gabinetes somou <strong>{brl(folha_gab)}</strong> em {e(ref)}.")
    c += ("<section class='aba' id='visao-geral'>"
          f"<div class='resposta'>{e(resposta)}</div>"
          + lp.kpis([(brl(duo), "duodécimo recebido em 2026 (repasses da Prefeitura)", sem_comp),
                     (brl(desp["pago"]), "despesas pagas em 2026 (portal da Câmara)", sem_comp),
                     (brl(folha_gab), f"folha bruta dos 29 gabinetes em {ref}", f"média por gabinete: {brl(folha_gab / len(gabs))}; "
                      f"do menor ({brl(min(gabs))}) ao maior ({brl(max(gabs))})"),
                     ("29", f"vereadores; subsídio de {brl(sub)}", "subsídio igual para os 29 (lei municipal)")])
          + "<h2>Para onde vai o dinheiro da Câmara</h2>"
          + tabela(["Item", "#Valor", "Referência"], [
              f"<tr><td>Folha bruta de toda a Câmara</td><td class='num'>{brl(spc.get('totalBruto') or 0)}</td><td>folha de {e(spc.get('referencia') or '')}, "
              f"{milhar(spc.get('servidores') or 0)} servidores (a folha de 12/2026 não separa o gabinete; por isso os gabinetes abaixo são de 11/2026)</td></tr>",
              f"<tr><td>— dos 29 gabinetes</td><td class='num'>{brl(folha_gab)}</td><td>{tot_srv} pagos em {ref} ({ativos} ativos), mais "
              f"{lac.get('servidores', 0)} em “{e(lac.get('rotulo') or 'lotação a confirmar')}”</td></tr>",
              f"<tr><td>— estrutura da Câmara (Mesa, diretorias, comissões)</td><td class='num'>{lp.nv('A folha da Câmara não separa o custo por setor; LAI de lotação com prazo em 12/01/2027.')}</td><td>a folha não separa por setor (LAI de lotação, "
              f"prazo 12/01/2027); servidores por cargo na <a href='/orgao/camara-campo-grande/'>página do órgão</a></td></tr>",
              f"<tr><td>Subsídio dos 29 vereadores</td><td class='num'>{brl(sub * 29)}</td><td>por mês</td></tr>",
              f"<tr><td>Verba indenizatória</td><td class='num'>{brl(verba_js)}</td><td>jan–set/2026 (out–dez não verificado)</td></tr>",
              f"<tr><td>Diárias</td><td class='num'>{brl(dia['pago'])}</td><td>pagas em 2026 (portal da Câmara)</td></tr>"])
          + f"<p>Duodécimo × folha: o duodécimo de 2026 soma {brl(duo)}; as despesas pagas no ano, {brl(desp['pago'])}. A comparação mês a mês com a "
            f"folha e a devolução de saldo ao fim do ano ficam {lp.nv('Falta conferir os repasses e a devolução de saldo com o SICONFI.')} até a conferência com o SICONFI.</p>"
          + "<h2>Subsídio dos vereadores de Campo Grande</h2>"
          + f"<p>Todos os 29 vereadores de Campo Grande recebem o mesmo subsídio mensal de <strong>{brl(sub)}</strong>, fixado por lei desde janeiro de "
            "2025 em 75% da remuneração dos deputados estaduais de Mato Grosso do Sul — o teto constitucional permitido para o porte do município. "
            f"Isso equivale a um subsídio anual de aproximadamente {curto(sub * 13)} (13 parcelas), sem contar a verba indenizatória e o gasto com "
            "pessoal do gabinete.</p></section>")

    lin29, cards = [], []
    for v in vers:
        n, r, b = v["nome"], rk[v["nome"]], rk[v["nome"]]["b"]
        pagos, atv, _ = equipe(v)
        emv = b["emendas_2026_indicadas"]
        lin29.append(f"<tr><td data-v='{e(alfa(n))}'><span class='mini'><img src='{foto(v)}' alt='' loading='lazy'><a href='{link_v(n)}'>{e(n)}</a></span>"
                     f"<small>{e(v.get('partido') or '')}</small></td>"
                     + td(round(r['custo'], 2), brl(r['custo'])) + td(pagos, f"{pagos} <small>({atv})</small>")
                     + td(b['verba_jan_set_2026'], curto(b['verba_jan_set_2026'])) + td(dia_tot(n), curto(dia_tot(n)) if dia_tot(n) else "—")
                     + td(emv['valor'], curto(emv['valor'])) + td(b['leis_particip']) + td(b['projetos_particip'])
                     + td(r['pontos'], dec1(r['pontos'])) + td(r['rpp'], brl(r['rpp'])) + "</tr>")
        cards.append(f"<div class='cv' data-nome='{e(alfa(n))}' data-custo='{round(r['custo'], 2)}'><div class='top'><img src='{foto(v)}' alt='' loading='lazy'>"
                     f"<h3><a href='{link_v(n)}'>{e(n)}</a><small>{e(v.get('partido') or '')} · {pos_pts[n]}º em pontos</small></h3></div><dl>"
                     f"<dt>Custo médio mensal</dt><dd>{brl(r['custo'])}<small style='display:block'>{lp.comparacao(r['custo'], col_custo, 'vereadores')}</small></dd>"
                     f"<dt>Equipe ({mes_ref})</dt><dd>{pagos} pagos · {atv} ativos</dd>"
                     f"<dt>Verba jan–set/2026</dt><dd>{curto(b['verba_jan_set_2026'])}</dd>"
                     f"<dt>Diárias 2025–2026</dt><dd>{curto(dia_tot(n)) if dia_tot(n) else 'nenhuma no portal'}</dd>"
                     f"<dt>Emendas 2026 indicadas</dt><dd>{curto(emv['valor'])} ({emv['itens']})</dd>"
                     f"<dt>Pago das emendas 2026</dt><dd>{emendas_pagas_cg.resumo_cartao(n)}</dd>"
                     f"<dt>Leis · projetos</dt><dd>{b['leis_particip']} · {b['projetos_particip']}</dd>"
                     f"<dt>R$ por ponto</dt><dd>{brl(r['rpp'])}</dd>"
                     f"<dt>Presença e votos</dt><dd>{lp.nv('A Câmara não publica presença nem voto nominal por sessão; pedido de acesso à informação pronto.')}</dd>"
                     f"<dt>Condenações ligadas ao cargo</dt><dd>{lp.nv('A base de condenações ligadas ao cargo (CNJ, TCE-MS e TSE) ainda não foi coletada.')}</dd>"
                     f"<dt>Honrarias (só exibição)</dt><dd><a href='{link_v(n)}#honrarias'>{e(honrarias_cg.resumo(n))}</a></dd></dl>"
                     f"<div class='rod'><a href='{link_v(n)}'>Página completa →</a> "
                     + (lp.botao_compartilhar(f"/cartoes/v/vereador-{slug(n)}.jpg", f"https://cofreabertoms.com.br{link_v(n)}",
                                              f"{n} (vereador de Campo Grande): custo e gastos, com a média dos 29.", chave=f"h-{slug(n)}")
                        if (ROOT / "cartoes" / "v" / f"vereador-{slug(n)}.jpg").exists() else "") + "</div></div>")
    c += ("<section class='aba' id='vereadores'><h2>Os 29 vereadores</h2><p>Em cartões, do maior custo médio mensal para o menor; use A–Z para a ordem alfabética e Tabela para ver a "
          "lista completa (na tabela, clique no título da coluna para ordenar por outro critério). Custo médio mensal = subsídio + verba indenizatória média + folha do gabinete + diárias médias, como no ranking.</p>"
          "<div class='alterna'><button data-o='custo' class='on'>Maior custo primeiro</button><button data-o='nome'>A–Z</button><span class='sep'></span>"
          "<button data-v='cartoes' class='on'>Cartões</button><button data-v='tabela'>Tabela</button></div>"
          "<div id='v-tabela' style='display:none'><div class='tabela-wrap'><table class='ord' id='t29'><thead><tr><th>Vereador</th><th class='num'>Custo médio mensal</th>"
          "<th class='num'>Equipe paga (ativos)</th><th class='num'>Verba jan–set/2026</th><th class='num'>Diárias 2025–26</th><th class='num'>Emendas 2026 indicadas</th>"
          "<th class='num'>Leis</th><th class='num'>Projetos</th><th class='num'>Pontos</th><th class='num'>R$ por ponto</th></tr></thead><tbody>"
          + "".join(lin29) + "</tbody></table></div></div>"
          f"<div id='v-cartoes'><div class='grade' id='g29'>{''.join(cards)}</div></div>"
          "<p class='aviso'>Pago das emendas: conta só o empenho cujo histórico cita o número da emenda (LOA 2026); as demais ainda sem empenho localizado — emendas costumam ser pagas no fim do ano ou no seguinte. Honrarias: projetos de lei de homenagem de 2025–2026 lidos nas atas — só exibição, não contam ponto no ranking. Presença e votos e condenações ligadas ao cargo (só improbidade no CNJ, contas irregulares no TCE-MS e inelegibilidade no TSE) ficam não verificados até a base existir.</p></section>")

    ling = []
    for v in sorted(cm["vereadores"], key=lambda v: -v["gabinete"]["gastoPessoalMensal"]):
        eq = v["gabinete"]["equipe"]
        pagos, atv, nd = equipe(v)
        mx, md = max(x["bruto"] for x in eq), v["gabinete"]["gastoPessoalMensal"] / len(eq)
        ling.append(f"<tr><td data-v='{e(alfa(v['nome']))}'><a href='/vereador/{slug(v['nome'])}/gabinete/'>{e(v['nome'])}</a></td>"
                    + td(pagos) + td(atv) + td(nd, nd or "—") + td(v['gabinete']['gastoPessoalMensal'], brl(v['gabinete']['gastoPessoalMensal']))
                    + td(round(md, 2), brl(md)) + td(mx, brl(mx)) + "</tr>")
    c += ("<section class='aba' id='equipes'><h2>Equipe e folha</h2><h3>Equipes dos gabinetes</h3><div class='tabela-wrap'><table class='ord'><thead><tr><th>Gabinete</th>"
          f"<th class='num'>Pagos em {mes_ref}</th><th class='num'>Ativos</th><th class='num'>Desligados</th><th class='num'>Folha bruta do mês</th>"
          "<th class='num'>Média por servidor</th><th class='num'>Maior salário</th></tr></thead><tbody>" + "".join(ling) + "</tbody></table></div>"
          f"<p class='aviso'>{tot_srv} servidores nos 29 gabinetes, mais {lac.get('servidores', 0)} em “{e(lac.get('rotulo') or '')}” ({brl(lac.get('bruto') or 0)}). "
          "Nome, cargo, gabinete e salário bruto: folha de 11/2026 com o campo “local de trabalho”, como a Câmara publicava até 15/12/2026. Custo e ranking "
          "usam a folha paga; a equipe ativa desconta os desligados no mês. Composição atual não verificada: a folha republicada não informa o gabinete.</p></section>")

    linv = []
    for v in sorted(cm["vereadores"], key=lambda v: -((v.get("verbaIndenizatoria") or {}).get("gastoPago2026") or 0)):
        vi = v.get("verbaIndenizatoria") or {}
        pago, ct = vi.get("gastoPago2026") or 0, vi.get("cotaAnual2026") or cota
        linv.append(f"<tr><td><a href='{link_v(v['nome'])}'>{e(v['nome'])}</a></td><td>{e(v.get('partido') or '—')}</td><td class='num'>{brl(pago)}</td>"
                    f"<td class='num'>{str(round(pago / ct * 100, 1)).replace('.', ',')}%</td><td class='num'>{v.get('totalNotasFiscais') or 0}</td></tr>")
    c += ("<section class='aba' id='gastos'><h2>Gastos</h2><div id='verba'><h3>O que é a verba indenizatória dos vereadores de Campo Grande?</h3>" + VERBA_TXT.format(cota=brl(cota))
          + "<h3>Ranking de gastos com verba indenizatória (2026)</h3>"
          + tabela(["Vereador(a)", "Partido", "#Verba paga (2026)", "#% da cota", "#Notas fiscais"], linv)
          + f"<p class='aviso'>Valores pagos em 2026 até a última coleta. Percentual em relação à cota anual de {brl(cota)}. Cada nota fiscal, com "
            "fornecedor, CNPJ, valor e número, está na página de cada vereador e no <a href='/cofre-aberto-ms.html#aba=camara'>painel</a>.</p></div><!--despesas--></section>")
    c += ("<section class='aba' id='diarias'><h2>Diárias</h2>" + tabela(["Vereador", "#2025", "#2026"], [
          f"<tr><td><a href='{link_v(n)}'>{e(n)}</a></td><td class='num'>{brl(((dpv.get(n) or {}).get('2025') or {}).get('pago', 0))}</td>"
          f"<td class='num'>{brl(((dpv.get(n) or {}).get('2026') or {}).get('pago', 0))}</td></tr>" for n in sorted(rk, key=lambda n: -dia_tot(n))])
          + "<p class='aviso'>Portal novo da Câmara. Destino e motivo de cada viagem ainda não estão publicados aqui.</p></section>")
    c += ("<section class='aba' id='emendas'><h2>Emendas</h2>" + kpis([(curto(emd), "indicadas pelos 29 em 2026"), (curto(emendas_pagas_cg.totais_gerais()[2]), f"pagos até {emendas_pagas_cg.data_curta()} em {emendas_pagas_cg.totais_gerais()[1]} das {emendas_pagas_cg.totais_gerais()[0]} emendas com empenho localizado")])
          + f"<p>Valor indicado e pago emenda por emenda na <a href='/emendas-vereadores-campo-grande/'>página das emendas</a> e na página de "
            "cada vereador.</p>" + emendas_pagas_cg.metodo(e) + bev.tabela_entidades(20) + "</section>")
    c = c.replace("<!--despesas-->", "<div id='despesas'><h3>Despesas e contratos</h3>" + kpis([(curto(desp["empenhado"]), "empenhado em 2026"),
          (curto(desp["liquidado"]), "liquidado"), (curto(desp["pago"]), "pago")])
          + "<p>Empenhos do portal novo da Câmara, um a um, com credor e natureza de despesa, na <a href='/orgao/camara-campo-grande/'>página do órgão</a>.</p></div>", 1)
    c += ("<section class='aba' id='receitas'><h2>Receitas e repasses</h2><div id='duodecimo'><h3>Duodécimo</h3>" + tabela(["Mês", "#Valor"], [
          f"<tr><td>{e(x.get('mes_extenso') or '')}</td><td class='num'>{brl(float(x.get('valor') or 0))}</td></tr>" for x in p26["transferencias"]["itens"]])
          + "<p class='aviso'>Repasses da Prefeitura à Câmara, portal novo da Câmara.</p></div></section>")
    # 31/12/2026 (pedido do dono): ranking de atividade e custo em formato neutro, posição em cada critério, imagem por vereador
    partidos = {v["nome"]: v.get("partido") for v in cm["vereadores"]}
    fotos = {v["nome"]: foto(v) for v in cm["vereadores"]}
    c += ("<section class='aba on' id='atividade'><h2>Atividade</h2>"
          + rkc.secao(rk, partidos, link_v, lambda n: fotos.get(n) if not str(fotos.get(n, "")).startswith("/logo") else None,
                      "/".join(reversed(at["gerado_em"].split("-"))))
          + "</section>")
    sin = sorted(((n, len(bloco_sinais.do_parlamentar(n))) for n in rk), key=lambda x: -x[1])
    sin = [(n, k) for n, k in sin if k]
    c += ("<section class='aba' id='sinais'><h2>Sinais de atenção</h2><p class='st-sinal' style='font-weight:600'>Sinal de atenção não é acusação: "
          "são cruzamentos automáticos da auditoria do Cofre sobre dados públicos; pode haver explicação legítima.</p>"
          + (tabela(["Vereador", "#Sinais de atenção"], [f"<tr><td><a href='{link_v(n)}#sinais'>{e(n)}</a></td><td class='num'>"
                     f"<span class='st-sinal'>{k}</span></td></tr>" for n, k in sin]) if sin else "<p>Nenhum sinal de atenção nas regras automáticas.</p>")
          + f"<p>Sinais sobre a Câmara como órgão (contratos e fornecedores): {lp.nv('As regras automáticas da auditoria ainda rodam só por parlamentar; a Câmara como órgão entra na etapa dos órgãos.')}.</p></section>")
    # avisos longos vão para o fim, recolhidos; no topo só 1 linha quando o aviso muda a leitura do número
    partes = re.split(r"(?=<section class='aba)", c)
    secs = []
    for pt_ in partes:
        m = re.match(r"<section class='aba[^']*' id='([^']+)'>", pt_)
        if m:
            secs.append((m.group(1), dict(abas).get(m.group(1), m.group(1)), pt_))
    secs, avisos, curtas = lp.recolher(secs)
    fontes = ("<section class='aba' id='fontes'><h2>Fontes, avisos e metodologia</h2>" + lp.bloco_detalhes(avisos)
              + "<p>Folha e portal de transparência da Câmara Municipal de Campo Grande (verba, folha, despesas, diárias, duodécimo), atas e DIOGRANDE "
              "(atividade), Diogrande (emendas, LOA 2026 e leis de alteração), SIG-Transparência da Prefeitura (pago das emendas). Média = média "
              "simples dos 29 vereadores; posição de cima para baixo (1º = maior valor). Sem CPF nem matrícula — <a href='/metodologia.html'>veja a "
              "metodologia</a>.</p></section>")
    c = (CSS + lp.CSS + frase + "".join(curtas) + lp.legenda() + "<nav class='abas'><a href='#ranking' class='atalho on'>Ranking</a>" + "".join(f"<a href='#{i}'>{t}</a>" for i, t in abas) + "</nav>"
         + "".join(h for _, _, h in secs) + fontes)
    c += JS + lp.JS_COMPARTILHAR

    titulo = f"Vereadores de Campo Grande: salário de {brl(sub)} e gastos"
    desc = (f"Câmara de Campo Grande: os 29 vereadores, subsídio de {brl(sub)}, custo, equipe do gabinete, verba, diárias, emendas e "
            "atividade. Fonte: Câmara.")
    ld = {"@context": "https://schema.org", "@type": "FAQPage", "url": "https://cofreabertoms.com.br" + URL, "dateModified": status[:10],
          "mainEntity": [{"@type": "Question", "name": "Quanto ganha um vereador de Campo Grande?", "acceptedAnswer": {"@type": "Answer", "text": resposta}}]}
    html = pagina(URL, titulo, desc, "Câmara Municipal de Campo Grande", c, ld, migalha="<a href='/camara-municipal/'>Câmaras municipais</a>",
                  com_cartao=False, voltar_para="/camara-municipal/").replace("{RELACIONADAS}", "")  # ← Voltar (pedido do dono, 28/12/2026)
    mudou = escreve_se_mudou(ROOT / URL.strip("/") / "index.html", html)
    redirecionamentos.main()
    print(f"✅ hub da Câmara de CG: {URL} ({'alterado' if mudou else 'sem mudança'}) · 29 vereadores · {tot_srv} servidores nos gabinetes")


if __name__ == "__main__":
    main()
