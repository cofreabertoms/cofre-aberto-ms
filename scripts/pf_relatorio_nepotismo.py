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
CPF = re.compile(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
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


def montar(dados, freq=None, total=0):
    r = dados.get("resumo") or {}
    pares = dados.get("pares") or []
    linhas = []
    for i, p in enumerate(pares):
        b = p.get("acaso") or {}
        casos = []
        for lado, chave in (("A ← B", "ligacoesAparaB"), ("B ← A", "ligacoesBparaA")):
            for x in p.get(chave) or []:
                casos.append({"lado": lado, **x, "freq": freq_texto(x.get("sobrenome"), freq or {}, total)})
        linhas.append({"id": i, "par": f"{p['orgaoA']} × {p['orgaoB']}", "nivel": p.get("nivel"), "obs": b.get("observado"),
                       "esp": b.get("esperado"), "razao": b.get("razao"), "p": b.get("p"), "rodadas": b.get("rodadas"),
                       "acima": p.get("acimaDoAcaso"), "sobrenomes": p.get("sinais"), "datas": p.get("datasProximas"),
                       "casos": casos})
    simples = [{**x, "freq": freq_texto(x.get("sobrenome"), freq or {}, total)} for x in dados.get("simplesCasos") or []]
    homon = [{**x, "freq": freq_texto(x.get("sobrenome"), freq or {}, total)} for x in dados.get("homonimosCasos") or []]
    carga = {"resumo": {"geradoEm": r.get("geradoEm"), "regra": r.get("regra"), "comissionados": r.get("comissionados") or {},
                        "agentes": r.get("agentes") or {}, "porNivel": r.get("porNivel") or {}, "cobertura": r.get("cobertura"),
                        "amostra": total},
             "pares": linhas, "simples": simples, "homonimos": homon}
    js = json.dumps(carga, ensure_ascii=False).replace("</", "<\\/")
    data = html.escape(str(r.get("geradoEm") or ""))
    return PAGINA.replace("__DATA__", data).replace("__CARGA__", js)


def gravar(texto, saida):
    if CPF.search(texto) or MATRICULA.search(texto):
        raise SystemExit("❌ número com formato de CPF ou matrícula no relatório — nada é gravado")
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(texto, encoding="utf-8")


def main(argv):
    ent = Path(argv[1]) if len(argv) > 1 else ENTRADA
    dados = json.loads(ent.read_text(encoding="utf-8"))
    dia = (dados.get("resumo") or {}).get("geradoEm") or "sem-data"
    saida = Path(argv[2]) if len(argv) > 2 else ROOT / "pente_fino_tmp" / "relatorio" / f"{dia}.html"
    freq, total = frequencias()
    gravar(montar(dados, freq, total), saida)
    print(f"relatório privado gravado: {saida.name} ({len(dados.get('pares') or [])} pares; só contagens no log)")


PAGINA = r"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow"><title>Nomeações cruzadas — relatório privado — __DATA__</title>
<style>
:root{color-scheme:light dark;--f:#fff;--t:#1b1f24;--l:#d0d7de;--s:#f6f8fa;--a:#b42318;--m:#9a6700;--b:#57606a}
@media(prefers-color-scheme:dark){:root{--f:#0d1117;--t:#e6edf3;--l:#30363d;--s:#161b22;--a:#ff7b72;--m:#d29922;--b:#8b949e}}
body{font:15px/1.45 system-ui,sans-serif;background:var(--f);color:var(--t);margin:0 auto;max-width:1200px;padding:16px}
h1{font-size:1.4em;margin:.2em 0}h2{font-size:1.15em;margin-top:1.6em;border-bottom:1px solid var(--l)}
.aviso{background:var(--s);border-left:4px solid var(--m);padding:8px 12px;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:.92em}th,td{border:1px solid var(--l);padding:4px 6px;text-align:left;vertical-align:top}
th{background:var(--s);cursor:pointer;user-select:none;position:sticky;top:0}th[data-s]:after{content:" ⇅";color:var(--b)}
tr.sel{outline:2px solid var(--m)}.n-alto{color:var(--a);font-weight:700}.n-médio{color:var(--m);font-weight:700}.n-baixo{color:var(--b)}
.nv{display:inline-block;border:1px solid var(--b);border-radius:9px;padding:0 6px;font-size:.85em;color:var(--b)}
input,select{font:inherit;padding:4px 6px;margin:2px 6px 2px 0;background:var(--f);color:var(--t);border:1px solid var(--l)}
.grade{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:8px}.cx{background:var(--s);padding:8px;border-radius:6px}
.cx b{font-size:1.3em;display:block}details{margin:6px 0}summary{cursor:pointer;font-weight:600}.peq{font-size:.85em;color:var(--b)}
</style></head><body>
<h1>Nomeações cruzadas — relatório privado</h1>
<p class="peq">Gerado em __DATA__ pelo cruzamento do pente-fino. Só para o dono: não publicar, não encaminhar. Sem CPF e sem matrícula.</p>
<div class="aviso">Sobrenome igual <b>não prova parentesco</b>. Cada linha é um <b>sinal de atenção</b> a verificar, nunca uma acusação.
Homônimo (sobrenome que bate com mais de um agente) fica <span class="nv">não verificado</span>.</div>
<h2>Resumo</h2><div id="resumo"></div>
<h2>Pares de órgãos</h2>
<p><input id="fpar" placeholder="filtrar órgão ou sobrenome"> <select id="fniv"><option value="">todos os níveis</option>
<option>alto</option><option>médio</option><option>baixo</option></select> <label><input type="checkbox" id="facima"> só acima do acaso</label></p>
<table id="tpares"><thead><tr><th data-s="par">Par</th><th data-s="obs">Observado</th><th data-s="esp">Esperado ao acaso</th>
<th data-s="razao">Razão</th><th data-s="p">p-valor</th><th data-s="nivel">Nível</th><th data-s="sobrenomes">Sobrenomes distintos</th>
<th data-s="n">Ligações</th></tr></thead><tbody></tbody></table>
<p class="peq">Clique num par para ver os casos abaixo; clique no título da coluna para ordenar.</p>
<div id="casos"></div>
<h2>Casos simples (sem reciprocidade)</h2><p class="peq">Ligação num só sentido entre dois órgãos: não vira sinal; listada só para conferência.</p>
<p><input id="fsim" placeholder="filtrar"></p><div id="simples"></div>
<h2>Homônimos — não verificado</h2><p class="peq">O sobrenome bate com dois ou mais agentes do outro órgão: não dá para atribuir a ligação.</p>
<p><input id="fhom" placeholder="filtrar"></p><div id="homon"></div>
<h2>Método e limites</h2>
<ul>
<li><b>Quem entra:</b> comissionados (cargo em comissão/função de confiança) e agentes (eleitos, membros, dirigentes) de cada órgão, pelas folhas e listas oficiais da competência indicada no resumo.</li>
<li><b>Regra de sobrenome:</b> <span id="regra"></span>. A frequência de cada sobrenome vem da folha da Prefeitura de Campo Grande (<span id="amostra"></span> servidores), usada como amostra da população.</li>
<li><b>Sinal:</b> só existe com reciprocidade: comissionado de A com sobrenome de agente de B <i>e</i> comissionado de B com sobrenome de agente de A.</li>
<li><b>Linha de base do acaso:</b> os sobrenomes são embaralhados entre as pessoas (permutação) muitas vezes; "esperado" é a média dessas rodadas e o p-valor é a fração de rodadas com resultado igual ou maior que o observado. Só fica "alto" o par com observado ≥ 3× o esperado e p &lt; 0,01; sem isso, no máximo médio.</li>
<li><b>Datas:</b> quando há data de nomeação dos dois lados com menos de 12 meses entre si, a força sobe; sem data, no máximo médio.</li>
<li><b>Limites:</b> sobrenome não prova parentesco (há parentes com sobrenomes diferentes e estranhos com o mesmo); folhas de órgãos diferentes têm competências diferentes; órgão sem resposta fica fora (ver cobertura); nomes podem ter grafia divergente entre fontes; nenhum caso foi verificado em cartório ou documento pessoal.</li>
</ul>
<script id="carga" type="application/json">__CARGA__</script>
<script>
(function(){
const D=JSON.parse(document.getElementById('carga').textContent);
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const num=v=>v==null?'—':String(v).replace('.',',');
const R=D.resumo, soma=o=>Object.values(o||{}).reduce((a,b)=>a+b,0);
const orgs=[...new Set([...Object.keys(R.comissionados),...Object.keys(R.agentes)])].sort();
$('#resumo').innerHTML='<div class="grade">'+[['Data',R.geradoEm],['Órgãos',orgs.length],['Comissionados',soma(R.comissionados).toLocaleString('pt-BR')],
 ['Agentes',soma(R.agentes).toLocaleString('pt-BR')],['Pares recíprocos',D.pares.length],
 ['Por nível',Object.entries(R.porNivel).map(([k,v])=>k+' '+v).join(' · ')||'—']].map(([k,v])=>'<div class="cx">'+esc(k)+'<b>'+esc(v)+'</b></div>').join('')+'</div>'
 +'<details><summary>Por órgão</summary><table><tr><th>Órgão</th><th>Comissionados</th><th>Agentes</th></tr>'
 +orgs.map(o=>'<tr><td>'+esc(o)+'</td><td>'+num(R.comissionados[o])+'</td><td>'+num(R.agentes[o])+'</td></tr>').join('')+'</table>'
 +(R.cobertura?'<p class="peq">Cobertura: '+esc(typeof R.cobertura==='string'?R.cobertura:JSON.stringify(R.cobertura))+'</p>':'')+'</details>';
$('#regra').textContent=R.regra||'—'; $('#amostra').textContent=(R.amostra||0).toLocaleString('pt-BR');
D.pares.forEach(p=>{p.n=p.casos.length});
let ord={k:'razao',d:-1}, sel=null;
function desenhar(){
 const f=$('#fpar').value.toLowerCase(), n=$('#fniv').value, ac=$('#facima').checked;
 const L=D.pares.filter(p=>(!n||p.nivel===n)&&(!ac||p.acima)&&(!f||(p.par+' '+p.casos.map(c=>c.sobrenome).join(' ')).toLowerCase().includes(f)));
 L.sort((a,b)=>{const x=a[ord.k],y=b[ord.k];return (x==null)-(y==null)||(x>y?1:x<y?-1:0)*ord.d});
 $('#tpares tbody').innerHTML=L.map(p=>'<tr data-id="'+p.id+'"'+(p.id===sel?' class="sel"':'')+'><td><a href="#c'+p.id+'">'+esc(p.par)+'</a></td><td>'+num(p.obs)+'</td><td>'+num(p.esp)+'</td><td>'+num(p.razao)+'</td><td>'+num(p.p)+'</td><td class="n-'+esc(p.nivel)+'">'+esc(p.nivel)+(p.acima?' ↑':'')+'</td><td>'+num(p.sobrenomes)+'</td><td>'+p.n+'</td></tr>').join('');
}
document.querySelectorAll('#tpares th[data-s]').forEach(th=>th.onclick=()=>{const k=th.dataset.s;ord={k,d:ord.k===k?-ord.d:-1};desenhar()});
['#fpar','#fniv','#facima'].forEach(s=>$(s).oninput=desenhar);
$('#tpares tbody').onclick=e=>{const tr=e.target.closest('tr');if(tr){sel=+tr.dataset.id;desenhar()}};
function tabela(lst,cols){return '<table><tr>'+cols.map(c=>'<th>'+c[0]+'</th>').join('')+'</tr>'+lst.map(x=>'<tr>'+cols.map(c=>'<td>'+c[1](x)+'</td>').join('')+'</tr>').join('')+'</table>'}
const lig=[['Sentido',x=>esc(x.lado||(x.orgaoComissionado+' ← '+x.orgaoAgente))],['Sobrenome',x=>'<b>'+esc(x.sobrenome)+'</b><br><span class="peq">'+esc(x.regra)+'</span>'],
 ['Frequência na amostra',x=>'<span class="peq">'+esc(x.freq)+'</span>'],['Comissionado',x=>esc(x.comissionado)+'<br><span class="peq">'+esc(x.orgaoComissionado)+'</span>'],
 ['Cargo / lotação',x=>esc(x.cargo)],['Data da nomeação',x=>x.dataNomeacao?esc(x.dataNomeacao)+'<br><span class="peq">'+esc(x.fonteData)+'</span>':'<span class="nv">não verificado</span> sem data'],
 ['Agente',x=>esc(x.agente)+'<br><span class="peq">'+esc(x.orgaoAgente)+'</span>'],['Cargo do agente',x=>esc(x.cargoAgente)]];
$('#casos').innerHTML=D.pares.map(p=>'<details id="c'+p.id+'"><summary>'+esc(p.par)+' — nível <span class="n-'+esc(p.nivel)+'">'+esc(p.nivel)+'</span> · '+p.n+' ligações · observado '+num(p.obs)+' / esperado '+num(p.esp)+' · p '+num(p.p)+'</summary>'+tabela(p.casos,lig)+'</details>').join('');
window.addEventListener('hashchange',()=>{const d=document.querySelector(location.hash);if(d&&d.tagName==='DETAILS')d.open=true});
function lista(id,inp,lst,cols){const f=$(inp).value.toLowerCase();const L=lst.filter(x=>!f||JSON.stringify(x).toLowerCase().includes(f));
 $(id).innerHTML='<p class="peq">'+L.length+' de '+lst.length+'</p>'+tabela(L.slice(0,500),cols)+(L.length>500?'<p class="peq">mostrando 500; filtre para ver o resto</p>':'')}
const hom=[['Sentido',x=>esc(x.orgaoComissionado+' ← '+x.orgaoAgente)],['Sobrenome',x=>'<b>'+esc(x.sobrenome)+'</b> <span class="nv">não verificado</span>'],
 ['Frequência na amostra',x=>'<span class="peq">'+esc(x.freq)+'</span>'],['Comissionado',x=>esc(x.comissionado)],['Cargo / lotação',x=>esc(x.cargo)],
 ['Agentes com o sobrenome',x=>esc((x.agentes||[]).join('; '))]];
const ds=()=>lista('#simples','#fsim',D.simples,lig), dh=()=>lista('#homon','#fhom',D.homonimos,hom);
$('#fsim').oninput=ds;$('#fhom').oninput=dh;desenhar();ds();dh();
})();
</script></body></html>
"""

if __name__ == "__main__":
    main(sys.argv)
