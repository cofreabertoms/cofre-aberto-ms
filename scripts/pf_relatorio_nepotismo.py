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
            f"<td class=peq>{_e(x.get('freqNoOrgao') or '—')}</td><td>{_e(x.get('cargoLigado') or '—')}</td></tr>")


CAB_LIG = ("<tr><th>Sentido</th><th>Sobrenome</th><th>Frequência na amostra</th><th>Comissionado</th><th>Cargo / lotação</th>"
           "<th>Data da nomeação</th><th>Agente</th><th>Cargo do agente</th><th>Nomeação/admissão do agente</th>"
           "<th>Mesmo sobrenome no órgão do comissionado</th><th>Cargo de gabinete/assessoria?</th></tr>")


def _tab(cab, linhas, attr=""):
    return f'<div class=rola><table{attr}><thead>{cab}</thead><tbody>{"".join(linhas)}</tbody></table></div>'


def montar(dados, freq=None, total=0):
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
           "__REGRA__": _e(r.get("regra") or "—"), "__AMOSTRA__": _mil(total)}
    out = PAGINA
    for k, v in rep.items():
        out = out.replace(k, v)
    return out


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
<h2>Método e limites</h2>
<ul>
<li><b>Quem entra:</b> comissionados (cargo em comissão/função de confiança) e agentes (eleitos, membros, dirigentes) de cada órgão, pelas folhas e listas oficiais da competência indicada no resumo.</li>
<li><b>Regra de sobrenome:</b> __REGRA__. A frequência do sobrenome é local ao órgão (correção de 30/12/2026): órgão municipal usa a folha completa da própria prefeitura; órgão estadual usa a folha completa do Governo de MS (ativos). No par, o sobrenome só é raro se for raro nas duas amostras. Sem amostra local, vale a folha da Prefeitura de Campo Grande (__AMOSTRA__ servidores).</li>
<li><b>Sinal:</b> só existe com reciprocidade: comissionado de A com sobrenome de agente de B <i>e</i> comissionado de B com sobrenome de agente de A.</li>
<li><b>Linha de base do acaso:</b> os sobrenomes são embaralhados entre as pessoas (permutação) muitas vezes; "esperado" é a média dessas rodadas e o p-valor é a fração de rodadas com resultado igual ou maior que o observado. Só fica "alto" o par com observado ≥ 3× o esperado e p abaixo do limite corrigido para múltiplos testes (Bonferroni: 0,05 ÷ número de pares testados, nunca acima de 0,01); sem isso, no máximo médio.</li>
<li><b>Base instável:</b> a folha lida pelo Betha (Dourados) é lida 3 vezes; se as leituras não trazem a mesma lista, os pares com aquele órgão ficam "base instável — não verificado".</li>
<li><b>Frequência local:</b> "mesmo sobrenome no órgão" conta quantos comissionados do próprio órgão têm o sobrenome; em cidade de fronteira, sobrenome raro em Campo Grande pode ser comum ali.</li>
<li><b>Datas:</b> quando há data de nomeação dos dois lados com menos de 12 meses entre si, a força sobe; sem data, no máximo médio.</li>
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
