#!/usr/bin/env python3
"""Bloco das emendas impositivas municipais na página de cada vereador de CG.

15/12/2026 (aprovado pelo dono): autor -> entidade -> valor indicado, do anexo
da LOA 2026 no Diogrande com as leis de alteração (vale o ato mais recente).
26/12/2026: pago só com empenho que cita o número da emenda (emendas_pagas_cg); entidade e texto relidos célula a célula
(correção aprovada pelo dono em 26/12/2026, com a leitura anterior visível por 90 dias). Sem nome de servidor comum; sem CPF.
"""
import html
import json
import re
import unicodedata
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
_CACHE = None


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9 ]", " ", s).strip()


def dados():
    global _CACHE
    if _CACHE is None:
        try:
            _CACHE = json.loads((ROOT / "dados" / "emendas_vereadores_cg.json").read_text(encoding="utf-8"))
        except Exception:
            _CACHE = {"itens": []}
    return _CACHE


def brl(v):
    return "R$ " + f"{float(v or 0):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def do_vereador(nome):
    n = _norm(nome)
    return [r for r in dados().get("itens") or [] if _norm(r.get("vereador")) == n]


def _correcao_ativa(r, chave="correcao"):
    """Correção fica visível por 90 dias: "correcao" (releitura de 26/12/2026) e "correcaoAto" (Lei 7.710 e entidades, aprovada em 26/12/2026)."""
    from datas_cg import hoje
    c = r.get(chave) or {}
    return bool(c) and hoje().isoformat() <= (c.get("ate") or "")


def _br(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def linha_correcao(r):
    out = ""
    c = r.get("correcao") or {}
    if _correcao_ativa(r):
        antes = c.get("entidadeAntes") or "não verificado"
        como = "aparecia como não verificada" if antes == "não verificado" else f"estava lida como “{html.escape(antes)}”"
        out += (f"<br><small class='nota-correcao'>Corrigido em {_br(c['data'])}: a entidade {como}; "
                f"{html.escape(c.get('motivo') or '')}.</small>")
    a = r.get("correcaoAto") or {}
    if _correcao_ativa(r, "correcaoAto"):
        if a.get("incluida"):
            out += f"<br><small class='nota-correcao'>Incluída em {_br(a['data'])}: {html.escape(a.get('motivo') or '')}.</small>"
        else:
            partes = []
            if "valorAntes" in a:
                partes.append(f"o valor era {brl(a['valorAntes'])}")
            if a.get("entidadeAntes"):
                partes.append(f"a entidade estava como “{html.escape(a['entidadeAntes'])}”")
            if a.get("destinoAntes"):
                partes.append("era contada como órgão da Prefeitura")
            if a.get("textoMudou"):
                partes.append("o texto da emenda mudou (entidade e valor iguais)")
            out += (f"<br><small class='nota-correcao'>Corrigido em {_br(a['data'])}: {'; '.join(partes)}; "
                    f"{html.escape(a.get('motivo') or '')}.</small>")
    return out


def nota_correcao(itens=None):
    """Notas datadas das correções (90 dias cada), para a página geral e a do vereador."""
    return _nota_releitura(itens) + nota_correcao_ato(itens)


def _nota_releitura(itens=None):
    """Nota datada da correção das entidades de 26/12/2026 (releitura do anexo)."""
    from datas_cg import hoje
    d = dados(); c = d.get("correcaoEntidades") or {}
    if not c or hoje().isoformat() > (c.get("ate") or ""):
        return ""
    its = itens if itens is not None else (d.get("itens") or [])
    n = sum(1 for r in its if r.get("correcao"))
    if not n:
        return ""
    dt = c["data"]
    de = f" de {len(its)}" if itens is not None else f" das {len(its)}"
    return (f"<p class='aviso'><strong>Correção em {dt[8:10]}/{dt[5:7]}/{dt[:4]}:</strong> a entidade de {n} "
            f"{'emenda' if n == 1 else 'emendas'}{de} estava trocada ou cortada, porque a leitura anterior do anexo escaneado misturou colunas "
            "vizinhas. O anexo da LOA 2026 e as Leis n. 7.596, 7.616 e 7.649/2026 foram relidos célula a célula; valores, vereadores e números "
            "não mudaram. Cada linha corrigida mostra a leitura anterior.</p>")


def nota_correcao_ato(itens=None):
    """Nota datada da 2ª correção (Lei n. 7.710/2026 não aplicada e entidades mal identificadas; aprovada pelo dono em 26/12/2026), 90 dias."""
    from datas_cg import hoje
    d = dados(); c = d.get("correcaoAtos") or {}
    if not c or hoje().isoformat() > (c.get("ate") or ""):
        return ""
    its = itens if itens is not None else (d.get("itens") or [])
    cor = [r for r in its if r.get("correcaoAto")]
    if not cor:
        return ""
    dt = _br(c["data"])
    apm = set(c.get("itensApm") or [])
    if itens is None:
        e105, cr = c.get("emenda105") or {}, c.get("casaRosa") or {}
        return (f"<p class='aviso'><strong>Correção em {dt}:</strong> a {html.escape(c.get('lei') or '')}, que alterou 11 emendas e criou a "
                f"105-A e a 173-A, não estava aplicada, e {len(c.get('itensEntidade') or [])} emendas estavam com a entidade mal identificada ou "
                f"com o nome cortado. Com a lei, a emenda 105 (Fábio Rocha) passou de {brl(e105.get('antes'))} para {brl(e105.get('depois'))} "
                f"(a outra metade virou a 105-A), e a Associação Beneficente Casa Rosa passou de {brl(cr.get('antes'))} para "
                f"{brl(cr.get('depois'))} na LOA 2026. O total indicado e a soma de cada vereador não mudaram. A Lei n. 7.616/2026 passa a "
                "ser citada pela republicação do Diogrande n. 8.304 (29/04/2026). "
                + (f"As {len(apm)} emendas a APMs/ATPs de escola municipal passam a contar como entidade (associação de pais e mestres "
                   "com CNPJ próprio), com o nome da escola, e não como órgão da Prefeitura. " if apm else "")
                + "Cada linha corrigida mostra o que estava antes.</p>")
    n = len(cor)
    motivos = []
    if any(r["numero"] in (c.get("itensLei") or []) for r in cor):
        motivos.append(f"a {html.escape(c.get('lei') or '')} não estava aplicada")
    if any(r["numero"] in (c.get("itensEntidade") or []) for r in cor):
        motivos.append("a entidade estava mal identificada ou com o nome cortado")
    if any(r["numero"] in apm for r in cor):
        motivos.append("a APM/ATP da escola passou a contar como entidade")
    if not motivos:
        return ""
    return (f"<p class='aviso'><strong>Correção em {dt}:</strong> {n} {'emenda' if n == 1 else 'emendas'} de {len(its)} "
            f"{'foi corrigida' if n == 1 else 'foram corrigidas'}: {', '.join(motivos[:-1]) + ' ou ' if len(motivos) > 1 else ''}{motivos[-1]}. "
            "A soma das emendas não "
            "mudou. Cada linha corrigida mostra o que estava antes.</p>")


NOMES = {"Andre Salineiro": "André Salineiro", "Fabio Rocha": "Fábio Rocha", "Flavio Cabo Almi": "Flávio Cabo Almi", "Otavio Trad": "Otávio Trad",
         "Ronilco Guerreiro": "Ronilço Guerreiro", "Veterinario Francisco": "Veterinário Francisco", "Dr. Livio": "Dr. Lívio"}


def ranking_entidades(n=20):
    """Entidades (OSC/associações) que mais receberam emendas: valor indicado, nº de emendas e vereadores. Neutro, sem sinal."""
    g = {}
    for r in dados().get("itens") or []:
        if not str(r.get("destino") or "").startswith("entidade"):
            continue
        nome = r["entidade"]
        if "Esquadrão da Juventude" in nome:
            nome = "Esquadrão da Juventude (inclui “Clínica Esquadrão da Juventude”)"
        g.setdefault(nome, []).append(r)
    top = sorted(g.items(), key=lambda kv: -sum(x["valor"] for x in kv[1]))
    return top[:n] if n else top


def tabela_entidades(n=20):
    """Tabela neutra "Entidades que mais receberam emendas (LOA 2026)" — decisão do dono de 26/12/2026: tabela, sem alerta."""
    its = dados().get("itens") or []
    if not its or not any(r.get("destino") for r in its):
        return ""
    orgao = [r for r in its if str(r.get("destino") or "").startswith("órgão")]
    lin = "".join(
        f"<tr><td>{k}</td><td>{html.escape(nome)}</td><td style='text-align:right'>{brl(sum(x['valor'] for x in rs))}</td>"
        f"<td style='text-align:right'>{len(rs)}</td><td>{html.escape(', '.join(sorted(set(NOMES.get(x['vereador'], x['vereador']) for x in rs))))}</td></tr>"
        for k, (nome, rs) in enumerate(ranking_entidades(n), 1))
    return ("<h3 id='entidades-mais-emendas'>Entidades que mais receberam emendas (LOA 2026)</h3><p>Valor <strong>indicado</strong> na LOA 2026 "
            f"(Lei nº 7.565/2025), já com as alterações das {html.escape(dados().get('leisAlteracao') or 'leis de alteração')} (vale o ato mais "
            "recente). Indicado não é pago: o pago "
            f"de cada emenda está na página de cada vereador. Outras {len(orgao)} emendas ({brl(sum(r['valor'] for r in orgao))}) vão para órgãos da "
            "própria Prefeitura (escolas, secretarias, fundos e obras).</p><div class='tabela-wrap'><table><thead><tr><th>#</th><th>Entidade</th>"
            "<th style='text-align:right'>Indicado</th><th style='text-align:right'>Emendas</th><th>Vereadores que indicaram</th></tr></thead>"
            f"<tbody>{lin}</tbody></table></div><p style='font-size:.85rem'>Fonte: anexo das emendas impositivas no Diogrande n. 8.175 "
            "(30/12/2025, pp. 249–271), lido célula a célula em 26/12/2026, e "
            f"{html.escape(dados().get('leisAlteracao') or 'leis de alteração')} no Diogrande. Nome da entidade como está no texto da emenda.</p>")


def _pago_celula(r):
    """Pago da emenda: só com empenho que cita o número da emenda (LOA 2026); senão "ainda sem empenho localizado"."""
    import emendas_pagas_cg as epg
    return epg.celula(r, html.escape)


def _pago_texto(nome):
    import emendas_pagas_cg as epg
    return epg.frase(nome)


def bloco(nome):
    itens = do_vereador(nome)
    if not itens:
        return ""
    total = sum(r["valor"] for r in itens)
    saude = sum(r["valor"] for r in itens if "SAUDE" in _norm(r.get("area")))
    linhas = "".join(
        f"<tr><td>{html.escape(str(r['numero']))}</td>"
        f"<td>{html.escape(r.get('entidade') or 'não verificado — entidade não destacada no texto da emenda')}"
        f"<br><small>{html.escape((r.get('texto') or '')[:220])}</small>{linha_correcao(r)}</td>"
        f"<td>{html.escape(r.get('area') or 'não verificado')}</td>"
        f"<td style='text-align:right'>{brl(r['valor'])}</td>"
        f"<td>{_pago_celula(r)}</td></tr>"
        for r in itens)
    return f"""<h2 id="emendas-impositivas">Emendas impositivas municipais de 2026</h2>
<p>{html.escape(nome)} indicou <strong>{brl(total)}</strong> em {len(itens)} emendas impositivas
na LOA 2026, sendo {brl(saude)} para a área da saúde (a regra é metade da cota para saúde).
{_pago_texto(nome)} Veja todas em <a href="/emendas-vereadores-campo-grande/">Emendas dos
vereadores de Campo Grande</a>.</p>
{nota_correcao(itens)}
<div style="overflow-x:auto"><table><thead><tr><th>Nº</th><th>Entidade / texto da emenda</th>
<th>Área</th><th style="text-align:right">Indicado</th><th>Pago</th></tr></thead>
<tbody>{linhas}</tbody></table></div>"""


_CACHE_INT = None


def dados_interior():
    global _CACHE_INT
    if _CACHE_INT is None:
        try:
            _CACHE_INT = json.loads((ROOT / "dados" / "emendas_vereadores_interior.json").read_text(encoding="utf-8"))
        except Exception:
            _CACHE_INT = {"cidades": []}
    return _CACHE_INT


def cidade_interior(slug):
    for c in dados_interior().get("cidades") or []:
        if c.get("slug") == slug:
            return c
    return None


def _tabela_interior(itens):
    linhas = "".join(
        f"<tr><td>{html.escape(str(r['numero']))}</td>"
        f"<td>{html.escape(r.get('entidade') or 'não verificado — entidade não localizada na fonte')}"
        f"<br><small>{html.escape((r.get('texto') or '')[:220])}</small></td>"
        f"<td>{html.escape(r.get('area') or 'não verificado')}</td>"
        f"<td style='text-align:right'>{brl(r['valor']) if r.get('valor') is not None else 'não verificado'}</td>"
        f"<td>{brl(r['pago']) if r.get('pago') is not None else 'não verificado'}</td></tr>"
        for r in itens)
    return ("<div style='overflow-x:auto'><table><thead><tr><th>Nº</th><th>Entidade / texto da emenda</th>"
            "<th>Área</th><th style='text-align:right'>Indicado</th><th>Pago</th></tr></thead>"
            f"<tbody>{linhas}</tbody></table></div>")


def bloco_interior(slug, nome):
    """Bloco na página do vereador do interior (leva 1: Corumbá, Sidrolândia)."""
    c = cidade_interior(slug)
    if not c:
        return ""
    n = _norm(nome)
    itens = [r for r in c.get("itens") or [] if _norm(r.get("vereador")) == n]
    if not itens:
        # suplente/autor sem página individual ou nome divergente: não inventa vínculo
        return ""
    conhecidos = [r for r in itens if r.get("valor") is not None]
    total = sum(r["valor"] for r in conhecidos)
    saude = sum(r["valor"] for r in conhecidos if r.get("saude"))
    return f"""<h2 id="emendas-impositivas">Emendas impositivas municipais de 2026</h2>
<p>{html.escape(nome)} tem {len(itens)} emendas impositivas registradas em {html.escape(c['cidade'])} em 2026,
somando <strong>{brl(total)}</strong> nos itens com valor localizado ({len(conhecidos)} de {len(itens)}),
sendo {brl(saude)} para a saúde pela classificação da fonte. Item sem valor/entidade localizado e o
pago que não fecha por termo ou empenho identificado ficam <strong>não verificados</strong>, com o motivo
na página de cobertura. Veja todas em <a href="/emendas-vereadores-interior/">Emendas dos vereadores
do interior</a>.</p>
{_tabela_interior(itens)}"""


def bloco_camara(slug):
    """Resumo na página da câmara do interior."""
    c = cidade_interior(slug)
    if not c:
        return ""
    itens = c.get("itens") or []
    conhecidos = [r for r in itens if r.get("valor") is not None]
    total = sum(r["valor"] for r in conhecidos)
    return f"""<h2 id="emendas-impositivas">Emendas impositivas dos vereadores em 2026</h2>
<p>{html.escape(c.get('nota') or '')}</p>
<p>{len(itens)} itens registrados, {brl(total)} nos itens com valor localizado. Autor, entidade,
indicado e pago (ou o motivo do não verificado) em
<a href="/emendas-vereadores-interior/">Emendas dos vereadores do interior</a>.</p>"""
