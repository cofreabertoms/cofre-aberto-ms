#!/usr/bin/env python3
"""Página /emendas-vereadores-interior/ — cobertura das emendas impositivas
municipais dos vereadores do interior, em levas (maiores primeiro, 15/12/2026).
Autor -> entidade -> indicado; pago só onde fecha por termo/empenho
identificado; resto não verificado com motivo. Cobertura declarada."""
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gerar_paginas_parlamentares import ROOT, brl, e, escreve_se_mudou, milhar  # noqa: E402
from gerar_paginas_temas import pagina  # noqa: E402
import bloco_emendas_vereadores as bev  # noqa: E402


def secao_cidade(c):
    itens = c.get("itens") or []
    conhecidos = [r for r in itens if r.get("valor") is not None]
    total = sum(r["valor"] for r in conhecidos)
    saude = sum(r["valor"] for r in conhecidos if r.get("saude"))
    por_ver = collections.Counter()
    n_ver = collections.Counter()
    for r in conhecidos:
        por_ver[r["vereador"]] += r["valor"]
        n_ver[r["vereador"]] += 1
    resumo = "".join(
        f"<tr><td>{e(v)}</td><td>{n_ver[v]}</td><td style='text-align:right'>{brl(t)}</td></tr>"
        for v, t in por_ver.most_common())
    linhas = "".join(
        f"<tr data-busca=\"{e(bev._norm(c['cidade'] + ' ' + (r.get('vereador') or '') + ' ' + (r.get('entidade') or '') + ' ' + (r.get('texto') or '')))}\">"
        f"<td>{e(str(r['numero']))}</td><td>{e(r.get('vereador') or 'não verificado')}</td>"
        f"<td>{e(r.get('entidade') or 'não verificado — entidade não localizada na fonte')}"
        f"<br><small>{e((r.get('texto') or '')[:240])}</small></td>"
        f"<td>{e(r.get('area') or 'não verificado')}</td>"
        f"<td style='text-align:right'>{brl(r['valor']) if r.get('valor') is not None else 'não verificado'}</td>"
        f"<td>{brl(r['pago']) if r.get('pago') is not None else 'não verificado'}</td></tr>"
        for r in itens)
    tabela = ""
    if itens:
        tabela = f"""
<h3>Total localizado por vereador — {e(c['cidade'])}</h3>
<div style="overflow-x:auto"><table><thead><tr><th>Vereador</th><th>Itens com valor</th>
<th style="text-align:right">Localizado</th></tr></thead><tbody>{resumo}</tbody></table></div>
<h3>Itens de {e(c['cidade'])}</h3>
<div style="overflow-x:auto"><table class="tabela-emendas"><thead><tr><th>Nº</th><th>Vereador</th>
<th>Entidade / texto da emenda</th><th>Área</th><th style="text-align:right">Indicado</th>
<th>Pago</th></tr></thead><tbody>{linhas}</tbody></table></div>"""
    return f"""
<h2 id="{e(c['slug'])}">{e(c['cidade'])} — {e(c.get('status') or '')}</h2>
<p>{e(c.get('nota') or '')}</p>
<p><strong>{milhar(len(itens))} itens</strong> registrados, <strong>{brl(total)}</strong> nos
{milhar(len(conhecidos))} com valor localizado, {brl(saude)} para a saúde pela classificação da fonte.
Fonte: {e(c.get('fonte') or '')}.</p>
{tabela}"""


def main():
    d = bev.dados_interior()
    cidades = d.get("cidades") or []
    secoes = "".join(secao_cidade(c) for c in cidades)
    corpo = f"""
<p class="resposta">Emendas impositivas dos vereadores do interior de MS, coletadas em levas,
das maiores cidades primeiro. <strong>Leva 1 (15/12/2026):</strong> Corumbá e Sidrolândia com itens;
Dourados e Ponta Porã não verificadas com o motivo e LAI pronta; Três Lagoas estreia em 2027.
As demais 73 câmaras ainda não entraram — cobertura declarada, sem fingir que está completo.
Campo Grande tem <a href="/emendas-vereadores-campo-grande/">página própria</a>.</p>
<p><input id="busca-emenda" type="search" placeholder="Buscar por cidade, vereador ou entidade"
style="width:100%;padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink)"></p>
{secoes}
<p><small>{e(d.get('nota') or '')} Indicado não é pago: pago só aparece onde termo ou empenho
identificado fecha o vínculo com a emenda; o resto fica não verificado, com o motivo na nota de
cada cidade. Divergência de total na fonte fica visível, sem ajuste.</small></p>
<script>
document.getElementById('busca-emenda').addEventListener('input',function(){{
 var q=this.value.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toUpperCase();
 document.querySelectorAll('.tabela-emendas tbody tr').forEach(function(tr){{
  tr.style.display=tr.dataset.busca.indexOf(q)>-1?'':'none';}});}});
</script>"""
    html = pagina("/emendas-vereadores-interior/",
                  "Emendas dos vereadores do interior de MS em 2026: para onde vai o dinheiro",
                  "Emendas impositivas municipais dos vereadores do interior de Mato Grosso do Sul, "
                  "cidade por cidade: autor, entidade, valor indicado e pago ou o motivo do não verificado.",
                  "Emendas dos vereadores do interior", corpo)
    html = html.replace("{RELACIONADAS}", "")
    destino = ROOT / "emendas-vereadores-interior" / "index.html"
    destino.parent.mkdir(exist_ok=True)
    escreve_se_mudou(destino, html)
    print("emendas interior:", [(c["cidade"], len(c.get("itens") or [])) for c in cidades])


if __name__ == "__main__":
    main()
