#!/usr/bin/env python3
"""
Cofre Aberto MS — página leve dos funcionários da Prefeitura de Campo Grande.

Gera /prefeitura-campo-grande/funcionarios/ a partir de
dados/prefeitura_cg_funcionarios.json (folha mensal mais recente publicada
no SIG-Transparência, coletada por scripts/coletar_prefeitura_cg_funcionarios.py;
nome a nome, sem CPF nem matrícula; aprovado pelo dono em 19/12/2026, depois
da prévia). A lista nome a nome NÃO vai embutida no HTML:
a página busca o JSON separado e faz busca, filtro por secretaria,
ordenação (padrão: maior salário primeiro) e paginação de 50 por página no
navegador. Divergências e o que a fonte não informa ficam visíveis no HTML,
sem depender do JavaScript.

Uso: python3 scripts/gerar_prefeitura_cg_funcionarios.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gerar_paginas_parlamentares import DADOS, ROOT, brl, data_br, e, escreve_se_mudou, milhar  # noqa: E402
from gerar_paginas_municipios import tabela  # noqa: E402
from gerar_paginas_temas import kpis, pagina  # noqa: E402

URL = "/prefeitura-campo-grande/funcionarios/"
DADO = "prefeitura_cg_funcionarios.json"

_JS = r"""<script>
(function(){
var POR=50,pagina=0,D=null;
function esc(s){return String(s==null?'':s).replace(/[&<>\"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function fmt(v){return (v||0).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});}
function norm(s){return String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();}
function filtrar(){
 var q=norm(document.getElementById('pf-q').value),lot=document.getElementById('pf-lot').value,
     ord=document.getElementById('pf-ord').value;
 var r=D.filter(function(x){return(!lot||x[3]===lot)&&(!q||norm(x[0]+' '+x[1]).indexOf(q)>=0);});
 if(ord==='bruto')r=r.slice().sort(function(a,b){return b[4]-a[4]||a[0].localeCompare(b[0]);});
 else if(ord==='nome')r=r.slice().sort(function(a,b){return a[0].localeCompare(b[0]);});
 else if(ord==='cargo')r=r.slice().sort(function(a,b){return a[1].localeCompare(b[1])||a[0].localeCompare(b[0]);});
 return r;
}
function render(){
 if(!D)return;
 var r=filtrar(),total=Math.max(1,Math.ceil(r.length/POR));
 pagina=Math.min(Math.max(pagina,0),total-1);
 document.getElementById('pf-conta').textContent=r.length.toLocaleString('pt-BR')+' registros';
 document.getElementById('pf-pag').textContent='Página '+(pagina+1).toLocaleString('pt-BR')+' de '+total.toLocaleString('pt-BR');
 document.getElementById('pf-corpo').innerHTML=r.slice(pagina*POR,pagina*POR+POR).map(function(x){
  return '<tr><td class="primeira f" data-label="Nome">'+esc(x[0])+'</td>'+
   '<td data-label="Cargo e função">'+esc(x[1]||'não verificado — sem cargo na fonte')+
   (x[2]?'<small>Função: '+esc(x[2])+'</small>':'')+'</td>'+
   '<td data-label="Lotação">'+esc(x[3])+'</td>'+
   '<td class="num" data-label="Bruto no mês">'+fmt(x[4])+'</td></tr>';
 }).join('')||'<tr><td colspan="4">Nenhum registro neste filtro.</td></tr>';
}
['pf-q','pf-lot','pf-ord'].forEach(function(id){
 document.getElementById(id).addEventListener('input',function(){pagina=0;render();});
});
document.getElementById('pf-ant').onclick=function(){if(pagina>0)pagina--;render();};
document.getElementById('pf-prox').onclick=function(){pagina++;render();};
fetch('/dados/prefeitura_cg_funcionarios.json').then(function(r){return r.json();}).then(function(d){
 D=d.itens||[];render();
}).catch(function(){
 document.getElementById('pf-conta').textContent='Não foi possível carregar a lista agora — não verificado neste momento. Os totais e as divergências acima continuam valendo.';
});
})();
</script>"""


def corpo(d):
    comp = d["competencia"]
    comp_txt = f"{comp[5:]}/{comp[:4]}"
    div = d.get("divergencias") or {}
    secs = d.get("porSecretaria") or []
    opcoes = "".join(f"<option>{e(s[0])}</option>" for s in secs)
    sem_reg = div.get("competenciasSemRegistros") or []
    sem_reg_txt = (f" ({', '.join(f'{c[5:]}/{c[:4]}' for c in sem_reg)} retornam 0 registros, "
                   f"conferido em {data_br(d['coletadoEm'])})" if sem_reg else
                   f" (conferido em {data_br(d['coletadoEm'])})")
    nao_verif = "".join(f"<b>Não verificado:</b> {e(x)}<br>" for x in (d.get("naoVerificado") or [])
                        if "Lotação é só" not in x)
    acima_secs = div.get("acimaTetoPorSecretaria") or []
    acima_txt = ("; maiores concentrações: " + ", ".join(f"{e(s)} ({milhar(n)})" for s, n in acima_secs)
                 if acima_secs else "")
    conf = d.get("conferencia") or {}
    conf_txt = (f"<b>Conferência um a um:</b> {milhar(conf.get('registros'))} registros relidos na "
                f"fonte oficial na mesma execução da coleta, {milhar(conf.get('divergencias'))} "
                f"divergências (nome, cargo, função, lotação e bruto).<br>" if conf else
                "<b>Conferência um a um:</b> não verificada nesta folha.<br>")
    h = [kpis([(milhar(d["total"]), f"registros ativos em {comp_txt}"),
               (brl(d["somaBruto"]), "soma da remuneração básica bruta no mês"),
               (brl(d["medianaBruto"]), f"mediana do bruto (média {brl(d['mediaBruto'])})"),
               (str(len(secs)), "secretarias e órgãos (lotação da fonte)")]),
         f"<p>Folha de <strong>{comp_txt}</strong>, a competência mais recente publicada na "
         f"<a href='{e(d['fonte'])}' target='_blank' rel='noopener'>consulta oficial de remuneração dos "
         f"servidores do SIG-Transparência ↗</a>{sem_reg_txt}. São <strong>{milhar(d['total'])} registros de "
         f"servidores ativos</strong>, nome a nome, <strong>sem CPF nem matrícula</strong>. Salário é a "
         f"<strong>remuneração básica bruta</strong> do mês, como a fonte publica — sem descontos e sem "
         f"líquido por pessoa nesta lista. A lista abre <strong>do maior salário para o menor</strong>.</p>",
         "<p class='aviso'><b>Lotação é só a secretaria/órgão.</b> A fonte não informa gabinete, setor nem "
         "unidade de trabalho (escola, posto de saúde, repartição): essa ligação fica <b>não verificada</b>, "
         f"com LAI pronta abaixo. Registro não é pessoa: o mesmo nome aparece em "
         f"{milhar(div.get('nomesRepetidosGrupos'))} casos repetidos (dois vínculos ou homônimo) e, sem "
         f"matrícula, não dá para separar — por isso a contagem é de registros da folha. Inativos "
         f"({milhar(div.get('inativosForaDoBloco'))}) e pensionistas "
         f"({milhar(div.get('pensionistasForaDoBloco'))}) ficam fora deste bloco.</p>",
         "<h2>Funcionários por secretaria</h2>",
         tabela(["Secretaria / órgão (lotação)", "#Registros", "#Bruto no mês", "#Média"],
                [f"<tr><td class='f'>{e(s[0])}</td><td class='num'>{milhar(s[1])}</td>"
                 f"<td class='num'>{brl(s[2])}</td><td class='num'>{brl(s[2] / s[1] if s[1] else 0)}</td></tr>"
                 for s in secs]),
         "<h2 id='nome-a-nome'>Nome a nome</h2>",
         f"<p>Busque pelo nome ou filtre pela secretaria. Função aparece só onde a fonte informa "
         f"({milhar(div.get('comFuncao'))} de {milhar(d['total'])} registros); nos demais, "
         f"<strong>não verificada</strong> nesta folha. Nomes e lotações vêm sem acento e alguns truncados "
         f"na fonte; a lista mantém como a fonte publica.</p>",
         "<div class='busca-notas'><input id='pf-q' type='search' placeholder='Buscar nome ou cargo…' "
         "aria-label='Buscar nome ou cargo'>"
         f"<select id='pf-lot' aria-label='Secretaria'><option value=''>Todas as secretarias</option>{opcoes}</select>"
         "<select id='pf-ord' aria-label='Ordenação'><option value='bruto' selected>Ordenar: maior salário</option>"
         "<option value='nome'>Ordenar: nome</option><option value='cargo'>Ordenar: cargo</option></select></div>",
         "<p id='pf-conta'>Carregando a lista nome a nome…</p>",
         "<div class='tabela-wrap cartoes-m'><table><thead><tr><th>Nome</th><th>Cargo e função</th>"
         f"<th>Lotação</th><th class='num'>Bruto {comp_txt}</th></tr></thead>"
         "<tbody id='pf-corpo'></tbody></table></div>",
         "<div class='paginacao'><button id='pf-ant' type='button'>← Anterior</button>"
         "<span id='pf-pag'></span><button id='pf-prox' type='button'>Próxima →</button></div>",
         "<style>.busca-notas{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}"
         ".busca-notas input,.busca-notas select{flex:1 1 180px;padding:10px 12px;border:1px solid var(--border);"
         "border-radius:9px;background:var(--surface-2);color:var(--ink);font:inherit;font-size:.9rem}"
         ".paginacao{display:flex;gap:8px;align-items:center;margin:12px 0;font-size:.85rem;color:var(--ink-soft)}"
         ".paginacao button{padding:8px 14px;border:1px solid var(--border);border-radius:9px;"
         "background:var(--surface);color:var(--ink);font-weight:600;cursor:pointer;font:inherit}</style>",
         "<h2>Divergências e lacunas visíveis</h2>",
         "<div class='aviso'>"
         f"<b>Problema na fonte:</b> {milhar(div.get('brutoZero'))} registros com bruto R$ 0,00 e "
         f"{milhar(div.get('brutoNegativo'))} com bruto negativo; {milhar(div.get('semCargo'))} sem cargo "
         f"(só função). Entram como a fonte publica, sem correção nossa.<br>"
         + nao_verif +
         f"<b>Sinal de atenção:</b> {milhar(div.get('acimaTeto46366_19'))} registros com bruto acima do "
         f"teto constitucional de referência (R$ 46.366,19){acima_txt}. Bruto não é líquido nem prova "
         f"de pagamento acima do teto — "
         f"pode incluir verbas de meses anteriores; a ficha de cada um é que separa.<br>"
         + conf_txt +
         "<b>Formato da fonte:</b> o download em CSV do portal não traz lotação nem função; o JSON traz. "
         "Esta lista usa o JSON oficial da mesma consulta."
         "</div>",
         f"<details><summary>LAI pronta — lotação detalhada e competências seguintes</summary>"
         f"<p>{e(d.get('laiPronta') or '')}</p></details>",
         f"<p>Fonte: SIG-Transparência da Prefeitura de Campo Grande, consulta de remuneração dos "
         f"servidores, competência {comp_txt}, download JSON oficial coletado em "
         f"{data_br(d['coletadoEm'])}. CPF, matrícula e vínculo foram descartados na leitura e não "
         f"aparecem aqui. Lista completa em <a href='/dados/{DADO}'>{DADO}</a> · "
         f"<a href='/prefeitura-campo-grande/'>Gastos e contratos da Prefeitura de Campo Grande →</a></p>",
         _JS]
    return "".join(h)


def main():
    d = json.loads((DADOS / DADO).read_text(encoding="utf-8"))
    h1 = "Funcionários da Prefeitura de Campo Grande: nome, cargo, salário e secretaria"
    ld = {"@context": "https://schema.org", "@type": "WebPage", "name": h1,
          "url": "https://cofreabertoms.com.br" + URL, "dateModified": d["coletadoEm"],
          "inLanguage": "pt-BR"}
    html = pagina(URL, f"{h1} | Cofre Aberto MS",
                  f"Os {milhar(d['total'])} registros de servidores ativos da Prefeitura de Campo Grande "
                  f"em {d['competencia'][5:]}/{d['competencia'][:4]}, nome a nome, do maior salário para o menor: cargo, secretaria e remuneração "
                  f"básica bruta, sem CPF nem matrícula. Fonte: SIG-Transparência.",
                  h1, corpo(d), jsonld=ld,
                  migalha="<a href='/prefeitura-campo-grande/'>Prefeitura de Campo Grande</a>",
                  com_cartao=False)
    html = html.replace("{RELACIONADAS}", "<h2>Veja também</h2><div class='relacionadas'>"
                        "<div><a href='/prefeitura-campo-grande/'>Gastos e contratos da Prefeitura de Campo Grande</a></div>"
                        "<div><a href='/orgao/camara-campo-grande/#funcionarios-estrutura'>Funcionários da estrutura da Câmara</a></div>"
                        "<div><a href='/supersalarios-ms/'>Supersalários em MS</a></div></div>")
    # folha mensal: não fingir atualização diária
    import re
    comp_txt = f"{d['competencia'][5:]}/{d['competencia'][:4]}"
    html = re.sub(r"Atualizado em [\d/]+ com dados de fontes oficiais\.",
                  f"Folha de {comp_txt} coletada em {data_br(d['coletadoEm'])} da fonte oficial.", html, count=1)
    mudou = escreve_se_mudou(ROOT / URL.strip("/") / "index.html", html)
    print(f"{'✅ página gerada' if mudou else 'ℹ️ página sem mudança'}: {URL} "
          f"({len(html.encode('utf-8'))} bytes, lista no JSON separado)")


if __name__ == "__main__":
    main()
