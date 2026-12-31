#!/usr/bin/env python3
"""Página /diario-oficial-campo-grande/ — atos do DIOGRANDE.

Piloto aprovado pelo dono em 17/12/2026: busca por empresa/CNPJ/órgão/
valor/tipo, atos da edição mais recente, link para a página exata do PDF
oficial, sinal de atenção no padrão do Cofre, sem CPF;
nomeação/exoneração com nome, cargo e órgão do ato oficial (aprovado pelo
dono em 17/12/2026).
"""
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gerar_paginas_parlamentares import ROOT, brl, e, escreve_se_mudou, milhar  # noqa: E402
from gerar_paginas_temas import pagina  # noqa: E402
import bloco_diogrande as bd  # noqa: E402
import diario_ui as ui  # noqa: E402


def main():
    d = bd.dados()
    atos = sorted(d.get("atos") or [], key=lambda a: (a["data"], a["edicao"], a["pagina"]), reverse=True)
    edicoes = d.get("edicoes") or []
    ultima = edicoes[0] if edicoes else {}
    do_dia = [a for a in atos if a["edicao"] == ultima.get("numero")]
    por_tipo = collections.Counter(a["rotulo"] for a in atos)
    soma = sum(a["valor"] or 0 for a in atos)
    com_valor = sum(1 for a in atos if a.get("valor"))
    tipos = "".join(f"<option value='{e(t)}'>{e(t)} ({n})</option>" for t, n in por_tipo.most_common())
    linhas = ""
    for a in atos:
        pessoas_txt = " ".join(f"{x.get('nome') or ''} {x.get('cargo') or ''}" for x in a.get("pessoas") or [] if isinstance(x, dict))
        busca = bd._norm(" ".join([a["titulo"], a.get("resumo") or "", a.get("empresa") or "", pessoas_txt,
                                   " ".join(a.get("cnpjs") or []), a.get("orgao") or "",
                                   a.get("orgaoNome") or "", a["rotulo"], str(a.get("valor") or "")]))
        cruz = ""
        for c in a.get("cruzamento") or []:
            cruz += (f"<br><small>Cruzamento {e(c['cnpj'])}: {c['contratosPrefeitura']} contrato(s) e "
                     f"{c['empenhosPrefeitura']} empenho(s) da Prefeitura CG nas bases do Cofre"
                     + (f" · <a href='{e(c['empresaUrl'])}'>página da empresa</a>" if c.get("empresaUrl") else "")
                     + "</small>")
        linhas += (f"<tr{ui.classe_linha(a)} data-busca=\"{e(busca)}\" data-tipo=\"{e(a['rotulo'])}\" "
                   f"data-valor=\"{a.get('valor') or 0}\" data-grupos=\"{ui.grupos(a)}\">"
                   f"<td data-rotulo='Data / edição'>{bd.data_br(a['data'])}<br><small>n. {a['edicao']}, p. {a['pagina']}</small></td>"
                   f"<td data-rotulo='Tipo'>{e(a['rotulo'])}</td><td data-rotulo='Ato'>{e(a['titulo'])}"
                   + (f"<br><small>{e(a['resumo'][:240])}</small>" if a.get("resumo") else "")
                   + "".join(f"<br><small>{e(x['nome'])} — {e(x.get('cargo') or 'cargo não verificado')}"
                             + (f" · {e(x['orgao'])}" if x.get("orgao") else "")
                             + (f" · {e(x['vigencia'])}" if x.get("vigencia") else "") + "</small>"
                             for x in a.get("pessoas") or [] if isinstance(x, dict))
                   + (f"<br><small>Empresa: {e(a['empresa'])}</small>" if a.get("empresa") else "")
                   + (f"<br><small>CNPJ: {e(', '.join(a['cnpjs']))}</small>" if a.get("cnpjs") else "")
                   + (f"<br><small>Processo: {e(a['processo'])}</small>" if a.get("processo") else "")
                   + (f"<br><small>Prazo: {e(a['prazo'])}</small>" if a.get("prazo") else "")
                   + cruz
                   + ui.sinais_html(a)
                   + "".join(f"<br><small>não verificado: {e(s)}</small>" for s in a.get("naoVerificado") or [])
                   + f"</td><td data-rotulo='Órgão'>{e(a.get('orgao') or 'não verificado')}</td>"
                   f"<td class='valor' data-rotulo='Valor'>{ui.valor_html(a, brl)}</td>"
                   f"<td data-rotulo='Fonte'><a href='{e(a['link'])}' target='_blank' rel='noopener'>PDF oficial, p. {a['pagina']}</a></td></tr>")
    ed_linhas = "".join(
        f"<tr><td>n. {x['numero']}</td><td>{bd.data_br(x['data'])}</td><td>{x['paginas']}</td>"
        f"<td>{milhar(x['bytes'])} bytes</td><td>{x['atos']}</td>"
        f"<td><small>{e(x['sha256'][:16])}…</small></td>"
        f"<td><a href='{e(x['url'])}' target='_blank' rel='noopener'>PDF oficial</a></td></tr>"
        for x in edicoes)
    aviso_fonte = ""
    try:   # 31/12/2026 (dono): fonte fora do ar registrada em docs/OPERACAO.md (regra dos 7 dias) → 1 linha neutra no topo
        import quedas_operacao as qo
        from datas_cg import hoje
        q = qo.monitor_em_aviso(hoje()).get("diogrande")
        if q:
            aviso_fonte = (f"<p class='aviso'>Fonte fora do ar desde {q[0].strftime('%d/%m/%Y')}: o site do DIOGRANDE não está "
                           f"entregando o PDF das edições. Os dados abaixo vão até a edição de {bd.data_br(ultima.get('data'))}; "
                           "a coleta tenta de novo todo dia.</p>")
    except Exception:  # noqa: BLE001
        aviso_fonte = ""
    corpo = f"""{aviso_fonte}
<p class="resposta">Atos de fiscalização do <strong>Diário Oficial de Campo Grande
(DIOGRANDE)</strong> — contrato, aditivo, dispensa/inexigibilidade, convênio, decreto de
crédito e nomeação/exoneração com nome e cargo. Edição mais recente coletada:
<strong>n. {ultima.get('numero', 'não verificado')}</strong>, de {bd.data_br(ultima.get('data'))},
com <strong>{len(do_dia)} atos</strong> extraídos. Piloto: {len(edicoes)} edições,
{milhar(len(atos))} atos, {com_valor} com valor rotulado no extrato somando {brl(soma)}
(soma só dos valores rotulados; nomeação/exoneração fica sem valor no ato e o resto sem valor lido fica não verificado, com o motivo).</p>
<div class="kpis">
<div class="kpi"><b>{milhar(len(atos))}</b><span>atos extraídos ({len(edicoes)} edições)</span></div>
<div class="kpi"><b>{len(do_dia)}</b><span>atos na edição n. {ultima.get('numero', '—')}</span></div>
<div class="kpi"><b>{brl(soma)}</b><span>soma dos valores rotulados ({com_valor} atos)</span></div>
<div class="kpi"><b>{sum(len(a.get('sinais') or []) for a in atos)}</b><span>sinais de atenção</span></div>
</div>
<h2>Como ler</h2>
<p>Cada ato liga para a <strong>página exata do PDF oficial</strong>. O PDF original não fica
gravado no site (0,3–5 MB por edição): guardamos número, data, páginas, tamanho e o
SHA-256 de cada edição. Nomeação e exoneração mostram <strong>nome, cargo, órgão e
data do ato oficial</strong>, sem CPF e sem matrícula; nomeação por si só não é sinal de
atenção. CNPJ do ato é cruzado com contratos e
empenhos da Prefeitura de Campo Grande já coletados; quando não casa, vira sinal de
atenção — pode ser contrato novo, de outro órgão ou lacuna nossa, sem dizer qual.</p>
<h2>Buscar atos</h2>
{ui.ESTILO}<div class='diario-wrap'>{ui.abas_html(atos)}
<p><input id="busca-diogrande" class="diario-busca" type="search" placeholder="Buscar por nome, cargo, empresa, CNPJ, órgão ou palavra do ato"
style="width:100%;padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink)"></p>
<p><select id="tipo-diogrande" class="diario-tipo" style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink)">
<option value="">Todos os tipos</option>{tipos}</select>
<input id="valor-diogrande" class="diario-valor-min" type="number" min="0" placeholder="Valor mínimo (R$)"
style="padding:10px;border:1px solid var(--border);border-radius:10px;background:var(--surface);color:var(--ink)"></p>
{ui.tabela_html(['Data / edição','Tipo','Ato','Órgão','Valor','Fonte'], linhas)}</div>
<h2>Edições coletadas</h2>
<div style="overflow-x:auto"><table><thead><tr><th>Edição</th><th>Data</th><th>Páginas</th>
<th>Tamanho do PDF</th><th>Atos</th><th>SHA-256</th><th>Fonte</th></tr></thead>
<tbody>{ed_linhas}</tbody></table></div>
<p><small>Fonte: {e(d.get('fonte') or '')}. {e(d.get('nota') or '')}</small></p>
{ui.SCRIPT}"""
    html = pagina("/diario-oficial-campo-grande/",
                  "Diário Oficial de Campo Grande: contratos, dispensas e atos do DIOGRANDE",
                  f"{milhar(len(atos))} atos do DIOGRANDE extraídos com busca por empresa, CNPJ e órgão, "
                  f"link para a página exata do PDF oficial e cruzamento com contratos e empenhos.",
                  "Diário Oficial de Campo Grande (DIOGRANDE)", corpo)
    html = html.replace("{RELACIONADAS}", "")
    destino = ROOT / "diario-oficial-campo-grande" / "index.html"
    destino.parent.mkdir(exist_ok=True)
    escreve_se_mudou(destino, html)
    print("diogrande:", len(atos), "atos,", len(edicoes), "edições")


if __name__ == "__main__":
    main()
