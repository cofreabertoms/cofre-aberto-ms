#!/usr/bin/env python3
"""Página /emendas-vereadores-campo-grande/ — emendas impositivas municipais.

15/12/2026 (aprovado pelo dono): autor -> entidade -> valor indicado, busca por
vereador/entidade, total indicado x pago (pago não verificado com motivo),
metade saúde declarada e 2027 não verificado até o anexo oficial sair.
Texto e visual nossos; dado do Diogrande (LOA 2026 + leis de alteração).
"""
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gerar_paginas_parlamentares import ROOT, brl, e, escreve_se_mudou, milhar  # noqa: E402
from gerar_paginas_temas import pagina  # noqa: E402
import bloco_emendas_vereadores as bev  # noqa: E402


def main():
    d = bev.dados()
    itens = d.get("itens") or []
    total = d.get("totalIndicado") or sum(r["valor"] for r in itens)
    saude = sum(r["valor"] for r in itens if "SAUDE" in bev._norm(r.get("area")))
    por_ver = collections.Counter()
    n_ver = collections.Counter()
    for r in itens:
        por_ver[r["vereador"]] += r["valor"]
        n_ver[r["vereador"]] += 1
    resumo = "".join(
        f"<tr><td>{e(v)}</td><td>{n_ver[v]}</td><td style='text-align:right'>{brl(t)}</td></tr>"
        for v, t in por_ver.most_common())
    linhas = "".join(
        f"<tr data-busca=\"{e(bev._norm(r['vereador'] + ' ' + (r.get('entidade') or '') + ' ' + (r.get('texto') or '')))}\">"
        f"<td>{e(str(r['numero']))}</td><td>{e(r['vereador'])}</td>"
        f"<td>{e(r.get('entidade') or 'não verificado — entidade não destacada no texto')}"
        f"<br><small>{e((r.get('texto') or '')[:240])}</small>"
        + (f"<br><small>Alterada: {e(r['fonte'])}</small>" if r.get("historico") else "")
        + f"</td><td>{e(r.get('area') or 'não verificado')}</td>"
        f"<td style='text-align:right'>{brl(r['valor'])}</td><td>não verificado</td></tr>"
        for r in itens)
    corpo = f"""
<p class="resposta">Os 29 vereadores de Campo Grande indicaram <strong>{brl(total)}</strong> em
<strong>{milhar(len(itens))} emendas impositivas</strong> na LOA 2026 — cerca de R$ 830 mil por
vereador, com <strong>{brl(saude)} ({saude / total * 100:.1f}%) para a saúde</strong>, a metade
que a regra manda. Indicado não é pago: o pagamento de cada emenda está
<strong>não verificado</strong> (motivo abaixo).</p>
<div class="kpis">
<div class="kpi"><b>{brl(total)}</b><span>indicado em 2026</span></div>
<div class="kpi"><b>{milhar(len(itens))}</b><span>emendas (itens do anexo, com alterações)</span></div>
<div class="kpi"><b>{brl(saude)}</b><span>para a saúde</span></div>
<div class="kpi"><b>não verificado</b><span>pago por emenda</span></div>
</div>
<h2>Por que o pago está não verificado</h2>
<p>A exportação do <strong>Monitoramento de Emendas Parlamentares da Prefeitura</strong> (baixada em
15/12/2026) foi cruzada item a item com os 320 itens: <strong>nenhum fechou sem ambiguidade</strong>.
Na execução de 2026 são 198 linhas em 51 códigos; a emenda municipal impositiva soma 118 linhas em
26 códigos, aprovado de R$ 15.620.267,86 sem repetir código e pago de R$ 1.710.000,00 somando as
linhas. A maioria desses códigos é <strong>emenda de 2025</strong> de vereadores da legislatura
anterior (R$ 130 mil a R$ 280 mil por autor); só Luiza Ribeiro (R$ 830 mil) e Jean Ferreira batem
com a cota da LOA 2026, e o pago deles vem <strong>agregado por autor</strong> (R$ 120 mil e
R$ 400 mil), sem rateio por item — ratear inventaria vínculo. Para Jean Ferreira a fonte lança
aprovado de R$ 8.360.267,86, que diverge da cota de R$ 830.267,86 da LOA: divergência visível,
sem corrigir a fonte. A exportação do MROSC também não traz modalidade nem número da emenda.
Caminho restante: ler os detalhes dos termos do MROSC por ID (a modalidade traz o número da
emenda); quando fechar por emenda, a coluna passa a mostrar o valor conferido.</p>
<h2>2027</h2>
<p><strong>Não verificado:</strong> {e((d.get('ano2027') or {}).get('motivo') or '')}</p>
<h2>Total indicado por vereador (2026)</h2>
<div style="overflow-x:auto"><table><thead><tr><th>Vereador</th><th>Emendas</th>
<th style="text-align:right">Indicado</th></tr></thead><tbody>{resumo}</tbody></table></div>
<h2>Todas as emendas de 2026</h2>
<p><input id="busca-emenda" type="search" placeholder="Buscar por vereador ou entidade"
style="width:100%;padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink)"></p>
<div style="overflow-x:auto"><table id="tabela-emendas"><thead><tr><th>Nº</th><th>Vereador</th>
<th>Entidade / texto da emenda</th><th>Área</th><th style="text-align:right">Indicado</th>
<th>Pago</th></tr></thead><tbody>{linhas}</tbody></table></div>
<p><small>Fonte: {e(d.get('fonte') or '')}. {e(d.get('nota') or '')} Vale o ato mais recente
por item; item alterado mostra a lei que alterou. Entidade é a destacada no texto da emenda;
onde o texto não destaca, fica não verificado.</small></p>
<script>
document.getElementById('busca-emenda').addEventListener('input',function(){{
 var q=this.value.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toUpperCase();
 document.querySelectorAll('#tabela-emendas tbody tr').forEach(function(tr){{
  tr.style.display=tr.dataset.busca.indexOf(q)>-1?'':'none';}});}});
</script>"""
    html = pagina("/emendas-vereadores-campo-grande/",
                  "Emendas dos vereadores de Campo Grande em 2026: para onde vai o dinheiro",
                  f"{milhar(len(itens))} emendas impositivas dos vereadores de Campo Grande somam "
                  f"{brl(total)} indicados na LOA 2026, entidade por entidade. Pago não verificado, com o motivo.",
                  "Emendas dos vereadores de Campo Grande", corpo)
    html = html.replace("{RELACIONADAS}", "")
    destino = ROOT / "emendas-vereadores-campo-grande" / "index.html"
    destino.parent.mkdir(exist_ok=True)
    escreve_se_mudou(destino, html)
    print("emendas vereadores CG:", len(itens), brl(total))


if __name__ == "__main__":
    main()
