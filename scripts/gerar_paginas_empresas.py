#!/usr/bin/env python3
"""
Cofre Aberto MS — Página própria de cada empresa: /empresa/<raiz do CNPJ>/

Junta, pela raiz do CNPJ (8 primeiros dígitos, agrupa as filiais), tudo o que a
empresa recebeu de dinheiro público de MS no ano:
  - notas fiscais pagas por vereadores, deputados e senadores de MS (cota/verba)
  - pagamentos da Prefeitura de Campo Grande, contratos e licitações vencidas
  - pagamentos do Governo do Estado
  - emendas parlamentares recebidas

Gera uma página por empresa relevante (paga por parlamentar, com contrato ou
licitação na Prefeitura, ou que recebeu valores altos do Estado ou de emendas),
o índice /empresa/, dados/empresas_index.json (raiz → endereço, usado pelo
painel). O sitemap é montado por gerar_sitemap.py.

Roda depois de gerar_paginas_parlamentares.py.
"""

import json, re, sys
from collections import Counter
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).parent))
from gerar_analises import cnpj_valido, fmt_cnpj, limpa_nome, parlamentares  # noqa: E402
from coletar_cnpj import matriz  # noqa: E402
import bloco_doacao  # noqa: E402
import bloco_diogrande  # noqa: E402  atos do DIOGRANDE pela raiz do CNPJ (17/12/2026)
from gerar_paginas_parlamentares import (ANO, CSS, DADOS, HOJE, ROOT, RODAPE, SITE, brl, cabecalho, compacto,  # noqa: E402
                                         data_br, e, escreve_se_mudou, milhar)

PASTA = ROOT / "empresa"
CSS_EXTRA = """
.busca{width:100%;padding:10px 14px;margin:6px 0 16px;border:1px solid var(--border);border-radius:9px;background:var(--surface-2);color:var(--ink);font-size:.9rem}
.lst{width:100%}.lst td:first-child a{color:var(--ink);font-weight:600}
.citar{overflow-wrap:anywhere}
.vals-m{display:none;color:var(--amber);font-weight:700;font-size:.8rem;margin-top:3px}
@media(max-width:560px){.lst td.num,.lst th.num{display:none}.vals-m{display:block}}
.tags span{display:inline-block;font-size:.68rem;border:1px solid var(--border);border-radius:999px;padding:1px 7px;margin:2px 3px 0 0;color:var(--ink-soft)}
"""


def carregar(nome):
    try:
        return json.load(open(DADOS / nome, encoding="utf-8"))
    except Exception:
        return {}


def digitos(t):
    return re.sub(r"\D", "", str(t or ""))


def empresa(mapa, d, nome):
    e_ = mapa.setdefault(d[:8], {"raiz": d[:8], "cnpjs": set(), "nomes": Counter(), "parl": {}, "pref": {"total": 0.0, "notas": 0, "orgaos": Counter()},
                                 "contratos": [], "licitacoes": [], "gov": {"pago": 0.0, "empenhado": 0.0}, "emendas": {"valor": 0.0, "autores": Counter()}})
    e_["cnpjs"].add(d)
    n = limpa_nome(nome)
    if n:
        e_["nomes"][n] += 1
    return e_


def coletar():
    mapa = {}
    paginas = carregar("paginas_index.json")
    for grupo, aba, rotulo, v, notas in parlamentares():
        for n in notas:
            d = digitos(n.get("cnpj"))
            if not cnpj_valido(d) or not n.get("valor"):
                continue
            x = empresa(mapa, d, n.get("fornecedor"))
            p = x["parl"].setdefault(f"{grupo}|{v['nome']}", {"nome": v["nome"], "rotulo": rotulo, "partido": v.get("partido"),
                                                            "aba": aba, "url": paginas.get(f"{grupo}|{v['nome']}"),
                                                            "total": 0.0, "notas": 0, "ultima": ""})
            p["total"] += float(n["valor"])
            p["notas"] += 1
            p["ultima"] = max(p["ultima"], str(n.get("data") or ""))
    pref = carregar("prefeitura.json")
    if pref.get("ano") == ANO:
        for d0 in pref.get("despesas", []):
            d = digitos(d0.get("cnpj"))
            if cnpj_valido(d) and d0.get("valor"):
                x = empresa(mapa, d, d0.get("fornecedor"))
                x["pref"]["total"] += d0["valor"]
                x["pref"]["notas"] += 1
                x["pref"]["orgaos"][d0.get("orgao") or "—"] += d0["valor"]
    ct = carregar("prefeitura_contratos.json")
    if ct.get("ano") == ANO:
        for c in ct.get("contratos", []):
            d = digitos(c.get("cnpj"))
            if cnpj_valido(d):
                empresa(mapa, d, c["fornecedor"])["contratos"].append(c)
        for l in ct.get("licitacoes", []):
            for v in l.get("vencedores", []):
                d = digitos(v.get("cnpj"))
                if cnpj_valido(d):
                    empresa(mapa, d, v["nome"])["licitacoes"].append(l)
    gov = carregar("governo_ms_credores.json")
    if gov.get("ano") == ANO:
        for c in gov.get("credores", []):
            d = digitos(c[0])
            if cnpj_valido(d) and (len(c) < 5 or c[4] == "fornecedor"):
                x = empresa(mapa, d, c[1])
                x["gov"]["pago"] += c[2] or 0
                x["gov"]["empenhado"] += c[3] or 0
    em = carregar("emendas_municipios.json")
    if em.get("ano") == ANO:
        for f in em.get("favorecidos", []):
            d = digitos(f.get("doc"))
            if cnpj_valido(d) and not re.search(r"MUNIC|FUNDO|ESTADO|SECRETARIA|PREFEITURA", f.get("nome", "").upper()):
                x = empresa(mapa, d, f["nome"])
                x["emendas"]["valor"] += f["valor"]
                for a in f.get("autores", []):
                    x["emendas"]["autores"][a["autor"]] += a["valor"]
    return mapa


# órgãos públicos não são "empresas": prefeituras, fundos, autarquias, tribunais...
PUBLICO_RE = re.compile(r"^(MUNIC[IÍ]PIO|PREFEITURA|GOVERNO|ESTADO D|SECRETARIA|SEC\.? ?(DE )?ESTADO|FUNDO|FUNDA[CÇ][AÃ]O (MUNICIPAL|ESTADUAL)|"
                        r"INSTITUTO (MUNICIPAL|ESTADUAL|NACIONAL)|C[AÂ]MARA (MUNICIPAL|DOS DEPUTADOS)|ASSEMBL[EÉ]IA|TRIBUNAL|MINIST[EÉ]RIO|"
                        r"AG[EÊ]NCIA (ESTADUAL|MUNICIPAL|NACIONAL)|DEPARTAMENTO (ESTADUAL|NACIONAL)|SENADO|UNIVERSIDADE (FEDERAL|ESTADUAL)|"
                        r"INSS|RECEITA FEDERAL|DEFENSORIA|PROCURADORIA|DETRAN)", re.I)


def eh_publico(x):
    nomes = [n for n, _ in x["nomes"].most_common(3)]
    return any(PUBLICO_RE.search(n.strip()) for n in nomes)


def relevante(x):
    if eh_publico(x):
        return False
    parl = sum(p["total"] for p in x["parl"].values())
    fontes = sum(bool(v) for v in (parl, x["pref"]["total"], x["contratos"], x["licitacoes"], x["gov"]["pago"], x["emendas"]["valor"]))
    return (parl >= 1000 and (fontes >= 2 or parl >= 5000 or len(x["parl"]) >= 2)) or x["contratos"] or x["licitacoes"] \
        or x["gov"]["pago"] >= 1_000_000 or x["emendas"]["valor"] >= 100_000 or (fontes >= 2 and x["pref"]["total"] >= 50_000)


def resumo(x):
    parl = sum(p["total"] for p in x["parl"].values())
    return {"parl": parl, "pref": x["pref"]["total"], "contratos": sum(c["valor"] for c in x["contratos"] if c.get("compra")),
            "gov": x["gov"]["pago"], "emendas": x["emendas"]["valor"]}


# 26/12/2026 (SEO, aprovado pelo dono em 26/12/2026): CNPJ completo e valor na frente do título (até 60 caracteres),
# descrição até 155 e FAQ ("qual é o CNPJ", "quanto recebeu"). Nome curto: o trecho antes de " - " da razão social, ou a
# razão social sem a natureza jurídica; nome comum só onde a razão social não serve (Caixa).
NOME_CURTO = {"00360305": "Caixa"}
_SUFIXOS = re.compile(r"[\s,.-]+(LTDA\.?|S\.?/?A\.?|S/A|EIRELI|ME|EPP|MEI|LIMITADA)\.?$", re.I)
_MINUS = {"de", "da", "do", "das", "dos", "e", "em", "para", "a", "o"}


def titulo_caso(s):
    def palavra(w, i):
        if i and w.lower() in _MINUS:
            return w.lower()
        return "-".join(x[:1].upper() + x[1:].lower() if len(x) > 3 or not x.isalpha() or x.lower() in _MINUS else x.upper()
                        for x in w.split("-"))
    return " ".join(palavra(w, i) for i, w in enumerate(s.split()))


def nome_curto(raiz, nome):
    if raiz in NOME_CURTO:
        return NOME_CURTO[raiz]
    base = nome.split(" - ")[0] if " - " in nome else nome
    for _ in range(2):
        base = _SUFIXOS.sub("", base).strip()
    return titulo_caso(base) if base.isupper() else base


def snippet_empresa(raiz, nome, cnpj, total, fontes):
    curto = nome_curto(raiz, nome)
    v = compacto(total).replace(",0 mil", " mil").replace(",0 mi", " mi") if total >= 0.01 else None
    opc = ([f"CNPJ {cnpj}: {curto} recebeu {v} em MS", f"CNPJ {cnpj}: {curto}, {v} em MS"] if v else
           [f"CNPJ {cnpj}: {curto}, contratos em MS"]) + [f"CNPJ {cnpj}: {curto}"]
    titulo = next((o for o in opc if len(o) <= 60), None)
    if not titulo:  # nome longo: corta no fim de uma palavra
        resto = 60 - len(f"CNPJ {cnpj}: ")
        titulo = f"CNPJ {cnpj}: " + curto[:resto].rsplit(" ", 1)[0].rstrip(",;-–")
    def por(f, curta=False):
        m = re.match(r"(\d+) parlamentar\(es\) de MS", f)
        if m:
            n = int(m.group(1))
            return ("de " if curta else "por ") + (f"{n} parlamentares de MS" if n > 1 else "1 parlamentar de MS")
        mapa = {"Prefeitura de Campo Grande": ("pela Prefeitura de CG", "da Prefeitura de CG"),
                "Governo do Estado": ("pelo Governo de MS", "do Governo de MS"),
                "emendas parlamentares": ("por emendas parlamentares", "de emendas parlamentares")}
        return mapa.get(f, ("por " + f, "de " + f))[1 if curta else 0]
    junta = lambda q: (", ".join(q[:-1]) + " e " + q[-1]) if len(q) > 1 else (q[0] if q else "por órgãos públicos de MS")
    quem_txt, quem_curto = junta([por(f) for f in fontes]), junta([por(f, True) for f in fontes]) if fontes else "de órgãos públicos de MS"
    limpo = lambda s: _SUFIXOS.sub("", _SUFIXOS.sub("", s).strip()).strip()
    caso = lambda s: titulo_caso(s) if s.isupper() else s
    if " - " in nome:
        quem_e = f"{curto} ({caso(limpo(nome.split(' - ', 1)[1]))})"
    else:
        quem_e = caso(limpo(nome))
    if v:
        opc = [f"{quem_e}, CNPJ {cnpj}: {v} pagos {quem_txt} em {ANO}. Notas e fontes oficiais.",
               f"{quem_e}, CNPJ {cnpj}: {v} {quem_curto} em {ANO}. Notas e fontes.",
               f"{curto}, CNPJ {cnpj}: {v} pagos {quem_txt} em {ANO}. Notas e fontes oficiais.",
               f"{curto}, CNPJ {cnpj}: {v} pagos por órgãos públicos de MS em {ANO}. Notas e fontes oficiais."]
    else:
        opc = [f"{quem_e}, CNPJ {cnpj}: contratos e licitações com órgãos públicos de MS em {ANO}, com as fontes oficiais.",
               f"{curto}, CNPJ {cnpj}: contratos e licitações com órgãos públicos de MS em {ANO}."]
    desc = next((o for o in opc if len(o) <= 155), opc[-1][:152].rsplit(" ", 1)[0] + "…")
    return titulo, desc, curto


def pagina(x, nome):
    r = resumo(x)
    raiz = x["raiz"]
    cnpjs = sorted(x["cnpjs"])
    url = f"/empresa/{raiz}/"
    fontes = []
    if x["parl"]:
        fontes.append(f"{len(x['parl'])} parlamentar(es) de MS")
    if r["pref"] or x["contratos"]:
        fontes.append("Prefeitura de Campo Grande")
    if r["gov"]:
        fontes.append("Governo do Estado")
    if r["emendas"]:
        fontes.append("emendas parlamentares")
    total = r["parl"] + r["pref"] + r["gov"] + r["emendas"]
    titulo, desc, curto = snippet_empresa(raiz, nome, fmt_cnpj(cnpjs[0]), total, fontes)
    org = {"@type": "Organization", "name": nome, "taxID": fmt_cnpj(cnpjs[0]),
           "url": SITE + url, "subjectOf": {"@type": "Dataset", "name": f"Pagamentos públicos a {nome} em {ANO}",
                                            "url": SITE + url, "creator": {"@type": "Organization", "name": "Cofre Aberto MS"}}}
    outros = [fmt_cnpj(c) for c in cnpjs[1:4]]
    faq = [(f"Qual é o CNPJ de {curto}?",
            f"{nome}: CNPJ {fmt_cnpj(cnpjs[0])}" + (f"; outros números da mesma empresa nos pagamentos de MS: {', '.join(outros)}" if outros else "")
            + ". O link da página abre o comprovante na Receita Federal.")]
    if total >= 0.01:
        faq.append((f"Quanto {curto} recebeu do poder público em MS em {ANO}?",
                    f"{brl(total)} em {ANO}, pagos por " + ", ".join(fontes) + ", segundo as fontes oficiais reunidas nesta página "
                    "(notas de parlamentares, pagamentos da Prefeitura de Campo Grande, do Governo de MS e emendas)."))
    jsonld = {"@context": "https://schema.org", "@graph": [org, {"@type": "FAQPage", "url": SITE + url, "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}]}
    itens = []
    if r["parl"]:
        itens.append((brl(r["parl"]), f"de parlamentares de MS ({milhar(sum(p['notas'] for p in x['parl'].values()))} nota{'s' if sum(p['notas'] for p in x['parl'].values()) > 1 else ''})"))
    if r["pref"]:
        itens.append((brl(r["pref"]), f"pagos pela Prefeitura de CG ({x['pref']['notas']} empenho{'s' if x['pref']['notas'] > 1 else ''})"))
    if x["contratos"]:
        itens.append((brl(r["contratos"]), f"em {len(x['contratos'])} contrato(s) com a Prefeitura"))
    if x["licitacoes"]:
        itens.append((milhar(len(x["licitacoes"])), "licitações vencidas na Prefeitura"))
    if r["gov"]:
        itens.append((brl(r["gov"]), "pagos pelo Governo do Estado"))
    if r["emendas"]:
        itens.append((brl(r["emendas"]), "recebidos de emendas parlamentares"))
    grid = "<div class='resumo-grid'>" + "".join(f"<div class='resumo-item'><div class='resumo-val'>{e(v)}</div><div class='resumo-label'>{e(l)}</div></div>" for v, l in itens) + "</div>"
    receita = " · ".join(f"<a href='https://solucoes.receita.fazenda.gov.br/Servicos/cnpjreva/Cnpjreva_Solicitacao.asp?cnpj={c}' target='_blank' rel='noopener'>{fmt_cnpj(c)}</a>" for c in cnpjs[:8])
    if len(cnpjs) > 8:
        receita += f" e mais {len(cnpjs) - 8} filiais"
    corpo = [f"""<p class="breadcrumb"><a href="/">Início</a> / <a href="/empresa/">Empresas</a> / {e(nome)}</p>
<article><h1>{e(nome)}</h1>
<p class="cargo">CNPJ {receita}</p>
<p class="cargo" style="margin-bottom:16px;font-size:.8rem">Os links abrem o comprovante na Receita Federal com o número já preenchido.</p>
{grid}
<p class="aviso">Receber de órgãos públicos ou de vários parlamentares <b>não indica irregularidade</b>: esta página só junta o que já está publicado nas fontes oficiais, para facilitar a consulta. Valores de {ANO}, atualizados todos os dias.</p>
<div class="acoes"><a class="btn prim" href="/cofre-aberto-ms.html#aba=conexoes&p={cnpjs[0]}">Ver nas Conexões do painel</a>
<a class="btn" href="/dados/csv/conexoes_fornecedores.csv" download>Baixar planilha (CSV)</a></div>"""]

    cad = next((CNPJ_CAD[c] for c in cnpjs if c in CNPJ_CAD and not CNPJ_CAD[c].get("naoEncontrado")), None)
    if cad:
        socios = ", ".join(f"{e(q['nome'])} <small style='display:inline'>({e(q.get('qualificacao') or 'sócio')})</small>" for q in cad.get("socios", [])[:8]) or "não informado"
        c_cad = next((c for c in cnpjs if c in CNPJ_CAD and not CNPJ_CAD[c].get("naoEncontrado")), "")
        ab_mat = (CNPJ_CAD.get(matriz(c_cad)) or {}).get("abertura") if c_cad and c_cad[8:12] != "0001" else None
        lin = [("Abertura", data_br(cad.get("abertura")) + (f" (esta filial; a matriz existe desde {data_br(ab_mat)})" if ab_mat else "")), ("Situação", f"{cad.get('situacao') or '—'}" + (f" desde {data_br(cad['dataSituacao'])}" if cad.get("dataSituacao") else "")),
               ("Atividade principal", f"{cad.get('cnae') or ''} — {cad.get('cnaeDesc') or '—'}"),
               ("Atividades secundárias", str(len(cad.get("cnaesSec") or []))),
               ("Natureza jurídica", cad.get("natureza") or "—"), ("Porte", (cad.get("porte") or "—") + (" · optante pelo MEI" if cad.get("mei") else "")),
               ("Capital social", brl(cad["capital"]) if cad.get("capital") is not None else "—"),
               ("Sede", f"{cad.get('municipio') or '—'}/{cad.get('uf') or ''}")]
        tab = "".join(f"<tr><td class='f'>{e(k)}</td><td>{e(v)}</td></tr>" for k, v in lin) + f"<tr><td class='f'>Sócios</td><td>{socios}</td></tr>"
        corpo.append(f"""<h2>Cadastro na Receita Federal</h2>
<p>Dados do CNPJ {fmt_cnpj(cnpjs[0])}, consultados em {data_br(cad.get('consultadoEm'))} na BrasilAPI (espelho público do cadastro da Receita).</p>
<div class="tabela-wrap"><table><tbody>{tab}</tbody></table></div>""")
    if (bd := bloco_doacao.bloco(bloco_doacao.da_empresa(raiz), "empresa")):
        corpo.append(bd)
    # os sinais de doação já aparecem no bloco acima (sem repetir)
    sinais = [s_ for s_ in SINAIS if (s_.get("cnpj") or "")[:8] == raiz and s_.get("teste") not in bloco_doacao.TESTES]
    if sinais:
        # 16/12/2026 (decisão do dono de 16/12/2026): nota de correção datada (90 dias) onde o sinal mostrava o nome do servidor
        corr = ("<br><small>Correção em 16/12/2026: este sinal mostrava o nome, o cargo e o órgão do servidor; essa informação foi "
                "retirada. Ficam a empresa, o CNPJ, o valor e o sinal.</small>")
        corr_ok = str(HOJE) <= "2027-03-16"
        cards = "".join(f"<li style='margin-bottom:8px'><b>{e(s_['rotulo'])}</b> (nível {e(s_['nivel'])}): {e(s_['descricao'])} "
                        f"<a href='/cofre-aberto-ms.html#aba=auditoria&sinal={s_['id']}'>ver na Auditoria →</a>"
                        f"{corr if corr_ok and s_.get('teste') in ('servidor_socio', 'servidor_socio_pagador', 'acumulo_cargos') else ''}</li>"
                        for s_ in sinais)
        corpo.append(f"""<h2>Sinais de atenção</h2>
<p class="aviso">Os testes automáticos da <a href="/cofre-aberto-ms.html#aba=auditoria">Auditoria</a> apontaram os padrões abaixo. <b>Sinal de atenção não é acusação</b>: muitos têm explicação legal. Se você representa a empresa, pode enviar sua explicação pelos <a href="/metodologia.html#correcoes">canais de correção</a> — ela é publicada aqui.</p>
<ul>{cards}</ul>""")

    if x["parl"]:
        def nome_link(p):
            return f"<a href='{p['url']}'>{e(p['nome'])}</a>" if p["url"] else e(p["nome"])
        linhas = "".join(
            f"<tr><td class='f'>{nome_link(p)}"
            f"<small>{e(p['rotulo'])}{' · ' + e(p['partido']) if p['partido'] else ''}</small></td>"
            f"<td class='num'>{p['notas']}</td><td>{data_br(p['ultima'])}</td><td class='num'>{brl(p['total'])}</td></tr>"
            for p in sorted(x["parl"].values(), key=lambda p: -p["total"]))
        corpo.append(f"""<h2>Parlamentares que pagaram esta empresa</h2>
<p>Notas fiscais da cota parlamentar ou da verba indenizatória lançadas em {ANO}. Clique no nome para ver cada nota.</p>
<div class="tabela-wrap"><table><thead><tr><th>Parlamentar</th><th class="num">Notas</th><th>Última nota</th><th class="num">Valor</th></tr></thead><tbody>{linhas}</tbody></table></div>""")

    if r["pref"]:
        org = "".join(f"<tr><td class='f'>{e(o)}</td><td class='num'>{brl(v)}</td></tr>" for o, v in x["pref"]["orgaos"].most_common(8))
        corpo.append(f"""<h2>Prefeitura de Campo Grande — pagamentos</h2>
<p>{brl(r['pref'])} pagos em {x['pref']['notas']} empenho{'s' if x['pref']['notas'] > 1 else ''} em {ANO}, por órgão:</p>
<div class="tabela-wrap"><table><thead><tr><th>Órgão</th><th class="num">Pago</th></tr></thead><tbody>{org}</tbody></table></div>
<p style="margin-top:10px"><a href="/cofre-aberto-ms.html#aba=prefeitura&p={quote(nome)}">Ver os empenhos no painel →</a></p>""")

    if x["contratos"]:
        lin = "".join(f"<tr><td>{data_br(c['inicio'])}</td><td class='f'>{e(c['tipo'].capitalize())}<small>{e(c['objeto'][:220])}</small></td>"
                      f"<td>{data_br(c['fim'])}</td><td class='num'>{brl(c['valor'])}</td></tr>"
                      for c in sorted(x["contratos"], key=lambda c: -c["valor"]))
        corpo.append(f"""<h2>Contratos com a Prefeitura de Campo Grande</h2>
<div class="tabela-wrap"><table><thead><tr><th>Início</th><th>Objeto</th><th>Vigência até</th><th class="num">Valor</th></tr></thead><tbody>{lin}</tbody></table></div>""")

    if x["licitacoes"]:
        lin = "".join(f"<tr><td>{data_br(l['data'])}</td><td class='f'>{e(l['modalidade'])} nº {e(l['numero'])}<small>{e(l['objeto'][:220])}</small></td>"
                      f"<td>{e(l['status'])}</td><td class='num'>{brl(l['valorEstimado']) if l.get('valorEstimado') else '—'}</td></tr>"
                      for l in sorted(x["licitacoes"], key=lambda l: l["data"] or "", reverse=True)[:60])
        corpo.append(f"""<h2>Licitações vencidas na Prefeitura</h2>
<p>O valor estimado é o da licitação inteira; o portal não divide entre as empresas vencedoras.</p>
<div class="tabela-wrap"><table><thead><tr><th>Data</th><th>Licitação</th><th>Situação</th><th class="num">Valor estimado</th></tr></thead><tbody>{lin}</tbody></table></div>""")

    if r["gov"]:
        corpo.append(f"""<h2>Governo do Estado de MS</h2>
<p>{brl(r['gov'])} pagos em {ANO} (inclui restos a pagar de anos anteriores) e {brl(x['gov']['empenhado'])} empenhados no ano,
segundo o Portal da Transparência do Estado. <a href="/cofre-aberto-ms.html#aba=governo-ms">Ver no painel →</a></p>""")

    if r["emendas"]:
        aut = ", ".join(f"{e(a)} ({brl(v)})" for a, v in x["emendas"]["autores"].most_common(8))
        corpo.append(f"""<h2>Emendas parlamentares</h2>
<p>{brl(r['emendas'])} recebidos em {ANO} por emendas de: {aut}.</p>""")

    if (bdg := bloco_diogrande.da_empresa(raiz)):
        corpo.append(bdg)
    corpo.append(f"""<h2>Como citar</h2>
<div class="citar">COFRE ABERTO MS. <i>{e(nome)} — pagamentos públicos em {ANO}</i>. Dados das fontes oficiais compilados em {data_br(HOJE.isoformat())}. Disponível em: {SITE}{url}.</div>
</article>""")
    return cabecalho(titulo, desc, url, None, jsonld, tipo="website").replace("</style>", CSS_EXTRA + "</style>", 1) + "\n".join(corpo) + RODAPE


def indice(lista):
    url = "/empresa/"
    titulo = f"Empresas que recebem de políticos e governos de MS — {ANO} | Cofre Aberto MS"
    desc = f"{milhar(len(lista))} empresas pagas por parlamentares, pela Prefeitura de Campo Grande e pelo Governo de MS em {ANO}, com contratos e licitações."
    def valor(v):
        return compacto(v) if v >= 0.01 else "<span style='color:var(--ink-caption);font-weight:400'>—</span>"
    def vals_m(x):
        partes = [f"pago {compacto(x['total'])}" if x["total"] >= 0.01 else "sem pagamento no ano"]
        if x["contratos"] >= 0.01:
            partes.append(f"contratos {compacto(x['contratos'])}")
        return " · ".join(partes)
    linhas = "".join(
        f"<tr><td><a href='/empresa/{x['raiz']}/'>{e(x['nome'])}</a><div class='vals-m'>{vals_m(x)}</div>"
        f"<div class='tags'>{''.join(f'<span>{t}</span>' for t in x['tags'])}</div></td>"
        f"<td class='num'>{valor(x['total'])}</td><td class='num'>{valor(x['contratos'])}</td></tr>" for x in lista)
    so_contrato = sum(1 for x in lista if x["total"] < 0.01)
    corpo = f"""<p class="breadcrumb"><a href="/">Início</a> / Empresas</p>
<article><h1>Empresas</h1>
<p class="cargo" style="margin-bottom:6px">{milhar(len(lista))} empresas que receberam dinheiro público em MS em {ANO}: de vereadores, deputados e senadores, da Prefeitura de Campo Grande (pagamentos, contratos e licitações), do Governo do Estado e de emendas.</p>
<p class="cargo" style="font-size:.8rem;margin-bottom:6px"><b>Pago no ano</b> soma o que a empresa já recebeu (notas de parlamentares, Prefeitura, Governo e emendas).
<b>Contratos</b> é o valor dos contratos assinados com a Prefeitura de Campo Grande, que vai sendo pago ao longo da vigência.
{milhar(so_contrato)} empresas têm contrato ou licitação vencida mas ainda nenhum pagamento no ano, e aparecem com "—" no pago.</p>
<input class="busca" id="busca" type="search" placeholder="buscar empresa ou CNPJ…" aria-label="Buscar empresa"/>
<div class="tabela-wrap"><table class="lst" id="lst"><thead><tr><th>Empresa</th><th class="num">Pago no ano</th><th class="num">Contratos</th></tr></thead><tbody>{linhas}</tbody></table></div>
</article>
<script>
(function(){{var b=document.getElementById("busca"),rs=[].slice.call(document.querySelectorAll("#lst tbody tr"));
b.addEventListener("input",function(){{var f=b.value.trim().toLowerCase(),d=f.replace(/\\D/g,"");
rs.forEach(function(r){{var a=r.querySelector("a");r.style.display=(!f||r.textContent.toLowerCase().indexOf(f)>=0||(d.length>=4&&a.getAttribute("href").indexOf(d.slice(0,8))>=0))?"":"none";}});}});}})();
</script>"""
    jsonld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": titulo, "url": SITE + url}
    return cabecalho(titulo, desc, url, None, jsonld, tipo="website").replace("</style>", CSS_EXTRA + "</style>", 1) + corpo + RODAPE


CNPJ_CAD = carregar("cnpj_cache.json") or {}
SINAIS = (carregar("auditoria.json") or {}).get("sinais", [])


def main():
    mapa = coletar()
    escolhidas = []
    for x in mapa.values():
        if not relevante(x):
            continue
        nome = x["nomes"].most_common(1)[0][0] if x["nomes"] else fmt_cnpj(min(x["cnpjs"]))
        r = resumo(x)
        tags = []
        if x["parl"]:
            tags.append(f"{len(x['parl'])} parlamentar(es)")
        if r["pref"]:
            tags.append("Prefeitura")
        if x["contratos"]:
            tags.append(f"{len(x['contratos'])} contrato(s)")
        if x["licitacoes"]:
            tags.append(f"{len(x['licitacoes'])} licitação(ões)")
        if r["gov"]:
            tags.append("Governo MS")
        if r["emendas"]:
            tags.append("emendas")
        escolhidas.append({"raiz": x["raiz"], "nome": nome, "x": x, "tags": tags,
                           "total": r["parl"] + r["pref"] + r["gov"] + r["emendas"], "contratos": r["contratos"]})
    # quem só tem contrato/licitação (ainda sem pagamento) entra pelo valor contratado
    escolhidas.sort(key=lambda x: -max(x["total"], x["contratos"]))
    PASTA.mkdir(exist_ok=True)
    validos, mudou = set(), 0
    for x in escolhidas:
        caminho = PASTA / x["raiz"] / "index.html"
        validos.add(caminho.parent)
        mudou += escreve_se_mudou(caminho, pagina(x["x"], x["nome"]))
    for d in PASTA.iterdir():
        if d.is_dir() and d not in validos:
            for f in d.iterdir():
                f.unlink()
            d.rmdir()
    escreve_se_mudou(PASTA / "index.html", indice(escolhidas))
    escreve_se_mudou(DADOS / "empresas_index.json", json.dumps({x["raiz"]: x["nome"] for x in escolhidas},
                                                               ensure_ascii=False, separators=(",", ":")))
    # sitemap.xml: montado só por scripts/gerar_sitemap.py (passo final do robô), a partir de todas as páginas publicadas
    print(f"✅ {len(escolhidas)} páginas de empresas ({mudou} alteradas) + índice /empresa/")


if __name__ == "__main__":
    main()
