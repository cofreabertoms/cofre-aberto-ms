#!/usr/bin/env python3
"""Páginas dos diários ASSOMASUL e DOEMS (aprovados pelo dono em 17/12/2026).
Mesmo padrão do DIOGRANDE: busca, atos da edição mais recente, link para a
página exata do PDF oficial, sinal de atenção, sem CPF."""
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gerar_paginas_parlamentares import ROOT, brl, e, escreve_se_mudou, milhar  # noqa: E402
from gerar_paginas_temas import pagina  # noqa: E402
import bloco_diogrande as bd  # noqa: E402

FONTES = {
    "assomasul": ("dados/assomasul.json", "diario-oficial-assomasul",
                  "Diário Oficial dos Municípios (ASSOMASUL)",
                  "Atos de fiscalização das prefeituras e câmaras de Mato Grosso do Sul "
                  "publicados no Diário Oficial da ASSOMASUL"),
    "doems": ("dados/doems.json", "diario-oficial-estado-ms",
              "Diário Oficial do Estado (DOEMS)",
              "Atos de fiscalização do Governo de Mato Grosso do Sul, ALEMS, TCE-MS e MP "
              "publicados no Diário Oficial do Estado"),
}


def gerar(chave):
    arquivo, slug, titulo, descricao = FONTES[chave]
    try:
        d = json.loads((ROOT / arquivo).read_text(encoding="utf-8"))
    except Exception:
        d = {"atos": [], "edicoes": []}
    atos = sorted(d.get("atos") or [], key=lambda a: (a["data"], a["edicao"], a["pagina"]), reverse=True)
    edicoes = d.get("edicoes") or []
    ultima = edicoes[0] if edicoes else {}
    do_dia = [a for a in atos if a["edicao"] == ultima.get("numero") and a["data"] == ultima.get("data")]
    por_tipo = collections.Counter(a["rotulo"] for a in atos)
    soma = sum(a["valor"] or 0 for a in atos)
    com_valor = sum(1 for a in atos if a.get("valor"))
    tipos = "".join(f"<option value='{e(t)}'>{e(t)} ({n})</option>" for t, n in por_tipo.most_common())
    linhas = ""
    for a in atos:
        busca = bd._norm(" ".join([a["titulo"], a.get("resumo") or "", a.get("empresa") or "",
                                   " ".join(a.get("cnpjs") or []), a.get("secao") or "",
                                   a.get("nome") or "", a["rotulo"]]))
        cruz = "".join(f"<br><small>CNPJ {e(c['cnpj'])}"
                       + (f" · <a href='{e(c['empresaUrl'])}'>página da empresa</a>" if c.get("empresaUrl") else "")
                       + "</small>" for c in a.get("cruzamento") or [])
        linhas += (f"<tr data-busca=\"{e(busca)}\" data-tipo=\"{e(a['rotulo'])}\" data-valor=\"{a.get('valor') or 0}\">"
                   f"<td>{bd.data_br(a['data'])}<br><small>n. {a['edicao']}, p. {a['pagina']}</small></td>"
                   f"<td>{e(a['rotulo'])}</td><td>{e(a['titulo'])}"
                   + (f"<br><small>{e(a['resumo'][:240])}</small>" if a.get("resumo") else "")
                   + (f"<br><small>Nome: {e(a['nome'])}</small>" if a.get("nome") else "")
                   + (f"<br><small>Empresa: {e(a['empresa'])}</small>" if a.get("empresa") else "")
                   + cruz
                   + (f"<br><small>Processo: {e(a['processo'])}</small>" if a.get("processo") else "")
                   + (f"<br><small>Prazo: {e(a['prazo'])}</small>" if a.get("prazo") else "")
                   + "".join(f"<br><small>{e(s)}</small>" for s in a.get("sinais") or [])
                   + "".join(f"<br><small>não verificado: {e(s)}</small>" for s in a.get("naoVerificado") or [])
                   + f"</td><td>{e(a.get('secao') or 'não verificado')}</td>"
                   f"<td style='text-align:right'>{brl(a['valor']) if a.get('valor') else 'não verificado'}</td>"
                   f"<td><a href='{e(a['link'])}' target='_blank' rel='noopener'>PDF oficial, p. {a['pagina']}</a></td></tr>")
    ed_linhas = "".join(
        f"<tr><td>n. {x['numero']}{' suplemento' if x.get('suplemento') else ''}</td><td>{bd.data_br(x['data'])}</td>"
        f"<td>{x['paginas']}</td><td>{milhar(x['bytes'])} bytes</td><td>{x['atos']}</td>"
        f"<td><small>{e(x['sha256'][:16])}…</small></td>"
        f"<td><a href='{e(x['url'])}' target='_blank' rel='noopener'>PDF oficial</a></td></tr>"
        for x in edicoes)
    corpo = f"""
<p class="resposta">{e(descricao)} — contrato, aditivo, dispensa/inexigibilidade,
convênio, decreto de crédito e nomeação/exoneração. Edição mais recente coletada:
<strong>n. {ultima.get('numero', 'não verificado')}</strong>, de {bd.data_br(ultima.get('data'))},
com <strong>{len(do_dia)} atos</strong> extraídos. Janela móvel: {len(edicoes)} edições,
{milhar(len(atos))} atos, {com_valor} com valor rotulado somando {brl(soma)}
(soma só dos valores rotulados; o resto fica não verificado, com o motivo).</p>
<div class="kpis">
<div class="kpi"><b>{milhar(len(atos))}</b><span>atos extraídos ({len(edicoes)} edições)</span></div>
<div class="kpi"><b>{len(do_dia)}</b><span>atos na edição n. {ultima.get('numero', '—')}</span></div>
<div class="kpi"><b>{brl(soma)}</b><span>soma dos valores rotulados ({com_valor} atos)</span></div>
<div class="kpi"><b>{sum(len(a.get('sinais') or []) for a in atos)}</b><span>sinais de atenção</span></div>
</div>
<h2>Como ler</h2>
<p>Cada ato liga para a <strong>página exata do PDF oficial</strong>. O PDF original não fica
gravado no site: guardamos número, data, páginas, tamanho e o SHA-256 de cada edição.
<strong>CPF é descartado na coleta, antes da extração</strong> — edital de processo seletivo e
lista de candidatos ficam fora do recorte. Nome de nomeação/exoneração é publicado porque o ato
já é oficial; sem CPF. Valor que o extrato não rotula fica <strong>não verificado</strong>.</p>
<h2>Buscar atos</h2>
<p><input id="busca-diario" type="search" placeholder="Buscar por empresa, CNPJ, município, órgão, nome ou palavra do ato"
style="width:100%;padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink)"></p>
<p><select id="tipo-diario" style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink)">
<option value="">Todos os tipos</option>{tipos}</select>
<input id="valor-diario" type="number" min="0" placeholder="Valor mínimo (R$)"
style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink)"></p>
<div style="overflow-x:auto"><table id="tabela-diario"><thead><tr><th>Data / edição</th><th>Tipo</th>
<th>Ato</th><th>Órgão / município</th><th style="text-align:right">Valor</th><th>Fonte</th></tr></thead>
<tbody>{linhas}</tbody></table></div>
<h2>Edições coletadas</h2>
<div style="overflow-x:auto"><table><thead><tr><th>Edição</th><th>Data</th><th>Páginas</th>
<th>Tamanho do PDF</th><th>Atos</th><th>SHA-256</th><th>Fonte</th></tr></thead>
<tbody>{ed_linhas}</tbody></table></div>
<p><small>Fonte: {e(d.get('fonte') or '')}. {e(d.get('nota') or '')}</small></p>
<script>
function filtrarDiario(){{
 var q=document.getElementById('busca-diario').value.normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toUpperCase();
 var t=document.getElementById('tipo-diario').value;
 var v=parseFloat(document.getElementById('valor-diario').value||'0');
 document.querySelectorAll('#tabela-diario tbody tr').forEach(function(tr){{
  var ok=tr.dataset.busca.indexOf(q)>-1&&(!t||tr.dataset.tipo===t)&&(parseFloat(tr.dataset.valor)>=v);
  tr.style.display=ok?'':'none';}});}}
['busca-diario','tipo-diario','valor-diario'].forEach(function(id){{
 document.getElementById(id).addEventListener('input',filtrarDiario);}});
</script>"""
    html = pagina(f"/{slug}/", f"{titulo}: contratos, dispensas e atos",
                  f"{milhar(len(atos))} atos extraídos com busca por empresa, CNPJ e órgão, "
                  f"link para a página exata do PDF oficial.", titulo, corpo)
    html = html.replace("{RELACIONADAS}", "")
    destino = ROOT / slug / "index.html"
    destino.parent.mkdir(exist_ok=True)
    escreve_se_mudou(destino, html)
    print(chave, len(atos), "atos,", len(edicoes), "edições")


if __name__ == "__main__":
    for chave in (sys.argv[1:] or list(FONTES)):
        gerar(chave)
