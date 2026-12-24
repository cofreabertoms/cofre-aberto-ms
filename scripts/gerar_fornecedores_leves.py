"""Cofre Aberto MS — página leve para cada empresa que recebeu dinheiro público de MS (/empresa/<raiz do CNPJ>/).

Aprovado pelo dono em 10/12/2026. As 1,5 mil empresas "relevantes" já têm a página completa (gerar_paginas_empresas.py,
versionada no repositório). Este script cobre TODAS as outras pessoas jurídicas pagas por alguma base do site —
cotas de parlamentares, Prefeitura de CG, Governo de MS, emendas e prefeituras e câmaras do interior — com um modelo
leve (estilo num arquivo compartilhado, /empresa/leve.css), gerado na hora da publicação, FORA do repositório:
  python3 scripts/gerar_fornecedores_leves.py _site        (pasta de saída = a pasta do site montado)
- Pessoa física fica fora (só agregada nas próprias bases).
- Nunca remove página criada: dados/fornecedores_lista.json (versionado) só cresce; empresa que deixa de receber
  continua com página, com "sem pagamento nas bases do site em <ano>".
- Sinais de atenção já calculados (Auditoria) aparecem com o link; linguagem "sinal de atenção", nunca "fraude".
Uso para só atualizar a lista (na coleta): python3 scripts/gerar_fornecedores_leves.py --lista
"""
import glob, json, re, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gerar_paginas_empresas as ge  # noqa: E402
import bloco_doacao  # noqa: E402
from gerar_paginas_parlamentares import ANO, GA_TAG, SITE, brl, e  # noqa: E402
from datas_cg import hoje as _hoje_cg  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
LISTA = DADOS / "fornecedores_lista.json"
CSS = """:root{--bg:#07090f;--surface:#11151e;--border:#232a38;--ink:#e8ecf3;--ink-soft:#a6b0c3;--amber:#f5c542;--blue:#5b8cff}
@media (prefers-color-scheme: light){:root:not([data-theme="dark"]){--bg:#f7f8fb;--surface:#fff;--border:#dde2ec;--ink:#121722;--ink-soft:#4b5568;--amber:#a86b00;--blue:#2453d6}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 Inter,system-ui,sans-serif}
.p{max-width:900px;margin:0 auto;padding:0 16px}header{display:flex;justify-content:space-between;align-items:center;padding:16px 0;border-bottom:1px solid var(--border)}
header a{color:var(--ink);text-decoration:none;font-weight:800}a{color:var(--blue)}h1{font-size:1.6rem;line-height:1.25;margin:20px 0 4px}
h2{font-size:1.1rem;margin:24px 0 8px}.sub{color:var(--ink-soft);margin:0 0 14px}.tw{overflow-x:auto;border:1px solid var(--border);border-radius:12px;background:var(--surface)}
table{width:100%;border-collapse:collapse;font-size:.9rem}th,td{padding:9px 12px;border-bottom:1px solid var(--border);text-align:left}th{color:var(--ink-soft);font-size:.72rem;text-transform:uppercase}
td.n,th.n{text-align:right;white-space:nowrap}td.n{color:var(--amber);font-weight:700}.av{border:1px solid var(--border);border-radius:10px;padding:10px 12px;background:var(--surface);font-size:.9rem}
footer{border-top:1px solid var(--border);margin-top:30px;padding:18px 0;font-size:.8rem;color:var(--ink-soft)}"""


# entes públicos que não pegam o padrão da página completa (autarquias municipais, regimes de previdência, consórcios)
PUBLICO_EXTRA = re.compile(r"SERVI[CÇ]O MUNICIPAL|\bSAAE\b|AUTARQUIA|PREVID[EÊ]NCIA (SOCIAL )?(DOS )?SERV|FUNPREV|\bINCRA\b|INSTITUTO NAC|"
                           r"CONS[OÓ]RCIO (INTER)?MUNICIPAL|CONS[OÓ]RCIO P[UÚ]BLICO|CONFEDERA[CÇ][AÃ]O NACIONAL DE MUNIC", re.I)


def publico(raiz, cnpjs, nome):
    nat = next((ge.CNPJ_CAD[c].get("natureza") or "" for c in sorted(cnpjs) if c in ge.CNPJ_CAD), "")
    if nat:  # natureza jurídica da Receita, quando já consultada
        return bool(re.search(r"Autarquia|Órgão Público|Fundação Pública|Município|Estado|União|Poder|Consórcio Público|Fundo Público", nat, re.I))
    return bool(ge.PUBLICO_RE.search(nome or "") or PUBLICO_EXTRA.search(nome or ""))


def _norm(t):
    import unicodedata
    return re.sub(r"[^A-Z0-9 ]", "", unicodedata.normalize("NFKD", (t or "").upper()).encode("ascii", "ignore").decode()).split()


def cpf_com_zeros(cnpjs, nome):
    """Algumas fontes gravam o CPF de pessoa física completado com zeros à esquerda (000 + 11 dígitos), e às vezes o
    resultado passa no dígito do CNPJ. Documento que começa com 000 só vale como empresa se a Receita (cnpj_cache)
    tem esse CNPJ com razão social que bate com o nome pago; senão é pessoa física e fica fora (nem a raiz vai para a lista)."""
    for c in cnpjs:
        if not c.startswith("000"):
            return False
        razao = (ge.CNPJ_CAD.get(c) or {}).get("razao")
        if razao and _norm(razao)[:1] == _norm(nome)[:1]:
            return False
    return True


def sem_cpf(nome):
    """MEI antigo levava o CPF do dono no nome: os dígitos nunca vão para a página."""
    return re.sub(r"\s{2,}", " ", re.sub(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}", "", nome or "")).strip(" -")


def mapa_completo():
    """Tudo o que cada empresa (raiz do CNPJ) recebeu, por pagador, nas bases do site no ano."""
    m = ge.coletar()
    extra = defaultdict(lambda: {"pagadores": defaultdict(float), "maiores": [], "nomes": defaultdict(int), "cnpjs": set()})
    for f in sorted(glob.glob(str(DADOS / "prefeituras" / "*.json"))):
        d = json.load(open(f, encoding="utf-8"))
        for x in (d.get("despesas") or {}).get("lista") or []:
            dg = re.sub(r"\D", "", x.get("documento") or "")
            if len(dg) == 14 and ge.cnpj_valido(dg) and (x.get("empenhado") or 0) > 0:
                y = extra[dg[:8]]
                y["pagadores"][f"Prefeitura de {d['cidade']}"] += x["empenhado"]
                y["nomes"][x.get("fornecedor") or ""] += 1
                y["cnpjs"].add(dg)
                y["maiores"].append((x["empenhado"], x.get("data"), f"Prefeitura de {d['cidade']}", (x.get("descricao") or "")[:140]))
    for f in sorted(glob.glob(str(DADOS / "camaras" / "*.json"))):
        d = json.load(open(f, encoding="utf-8"))
        for x in ((d.get("despesasInstitucionais") or {}).get("despesas") or []):
            dg = re.sub(r"\D", "", x.get("cnpj") or x.get("documento") or "")
            if len(dg) == 14 and ge.cnpj_valido(dg) and (x.get("valor") or 0) > 0:
                y = extra[dg[:8]]
                y["pagadores"][f"Câmara de {d['cidade']}"] += x["valor"]
                y["nomes"][x.get("fornecedor") or ""] += 1
                y["cnpjs"].add(dg)
                y["maiores"].append((x["valor"], x.get("data"), f"Câmara de {d['cidade']}", (x.get("categoria") or "")[:140]))
    return m, extra


def pagadores(x, y):
    out = defaultdict(float)
    if x:
        for p in x["parl"].values():
            out[f"{p['rotulo']} {p['nome']}"] += p["total"]
        if x["pref"]["total"]:
            out["Prefeitura de Campo Grande"] += x["pref"]["total"]
        if x["gov"]["pago"]:
            out["Governo de MS"] += x["gov"]["pago"]
        for a, v in x["emendas"]["autores"].items():
            out[f"Emenda de {a}"] += v
    if y:
        for k, v in y["pagadores"].items():
            out[k] += v
    return dict(out)


def nome_de(x, y, raiz):
    n = ""
    if x and x["nomes"]:
        n = x["nomes"].most_common(1)[0][0]
    elif y and y["nomes"]:
        n = max(y["nomes"].items(), key=lambda kv: kv[1])[0]
    return sem_cpf(n) or f"Empresa {raiz}"


def _slug(t):
    import unicodedata
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", (t or "").lower()).encode("ascii", "ignore").decode()).strip("-")


def link_pagador(k):
    """Link interno do pagador quando a página dele existe no site (SEO 24/12/2026)."""
    if k == "Governo de MS":
        return f"<a href='/governo-ms/'>{e(k)}</a>"
    if k == "Prefeitura de Campo Grande":
        return f"<a href='/prefeitura-campo-grande/'>{e(k)}</a>"
    m = re.match(r"(Prefeitura|Câmara) de (.+)$", k)
    if m:
        secao = "prefeitura-municipal" if m.group(1) == "Prefeitura" else "camara-municipal"
        slug = _slug(m.group(2))
        if (ROOT / secao / slug / "index.html").exists():
            return f"<a href='/{secao}/{slug}/'>{e(k)}</a>"
        if slug == "campo-grande":
            alvo = "/prefeitura-campo-grande/" if secao == "prefeitura-municipal" else "/orgao/camara-campo-grande/"
            return f"<a href='{alvo}'>{e(k)}</a>"
    return e(k)


def pagina(raiz, nome, cnpjs, pg, maiores, sinais):
    total = sum(pg.values())
    url = f"/empresa/{raiz}/"
    desc = (f"{nome}: {brl(total)} recebidos do poder público em MS em {ANO}, por pagador, nas bases do Cofre Aberto MS." if total
            else f"{nome}: sem pagamento nas bases do Cofre Aberto MS em {ANO}.")
    linhas = "".join(f"<tr><td>{link_pagador(k)}</td><td class='n'>{brl(v)}</td></tr>" for k, v in sorted(pg.items(), key=lambda kv: -kv[1]))
    # SEO 24/12/2026: OG/Twitter + schema (Organization/Breadcrumb/FAQ) e FAQ visível
    # com os mesmos números da página — antes a página leve (12 mil+) não tinha nenhum.
    pagadores_txt = ", ".join(f"{k} ({brl(v)})" for k, v in sorted(pg.items(), key=lambda kv: -kv[1])[:5])
    faq = [(f"Quanto {nome} recebeu do poder público em MS em {ANO}?",
            f"{brl(total)} nas bases do Cofre Aberto MS em {ANO}, somando as filiais pela raiz do CNPJ." if total
            else f"Sem pagamento nas bases do Cofre Aberto MS em {ANO}. A página continua no ar com o histórico de quando a empresa recebeu."),
           (f"Quem pagou {nome} em {ANO}?",
            f"Os pagadores nas bases do site foram: {pagadores_txt}." if pagadores_txt
            else f"Nenhum pagador nas bases do site em {ANO}.")]
    schema = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "name": nome, "url": SITE + url,
         "taxID": ", ".join(ge.fmt_cnpj(c) for c in sorted(cnpjs)) or raiz},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Início", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": "Empresas", "item": SITE + "/empresa/"},
            {"@type": "ListItem", "position": 3, "name": nome, "item": SITE + url}]},
        {"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]}]}
    faq_html = "<h2>Perguntas frequentes</h2>" + "".join(f"<h3>{e(q)}</h3><p>{e(a)}</p>" for q, a in faq)
    og_img = SITE + "/og-cofre-aberto-ms-2026-12-19.jpg"
    mai = "".join(f"<tr><td>{e(str(d or '')[:10])}</td><td>{link_pagador(p)}</td><td>{e(sem_cpf(h))}</td><td class='n'>{brl(v)}</td></tr>"
                  for v, d, p, h in sorted(maiores, key=lambda t: -t[0])[:10])
    doa = bloco_doacao.bloco([s_ for s_ in sinais if s_.get("teste") in bloco_doacao.TESTES and s_.get("doacao")], "empresa").replace("class='aviso'", "class='av'")
    sinais = [s_ for s_ in sinais if s_.get("teste") not in bloco_doacao.TESTES]
    sin = "".join(f"<li>{e(s_.get('titulo') or s_.get('tipo') or 'sinal de atenção')} — <a href='/cofre-aberto-ms.html#aba=auditoria&sinal={e(str(s_.get('id')))}'>ver na Auditoria</a></li>" for s_ in sinais)
    return f"""<!doctype html><html lang="pt-br"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(nome)} — quanto recebeu do poder público em MS em {ANO} | Cofre Aberto MS</title>
<meta name="description" content="{e(desc)}"><link rel="canonical" href="{SITE}{url}"><link rel="stylesheet" href="/empresa/leve.css">
<meta name="robots" content="index,follow,max-image-preview:large">
<meta property="og:type" content="website"><meta property="og:locale" content="pt_BR"><meta property="og:site_name" content="Cofre Aberto MS">
<meta property="og:title" content="{e(nome)} — quanto recebeu do poder público em MS em {ANO}"><meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{SITE}{url}"><meta property="og:image" content="{og_img}">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(nome)} — quanto recebeu do poder público em MS em {ANO}">
<meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{og_img}">
<script type="application/ld+json">{json.dumps(schema, ensure_ascii=False)}</script>
{GA_TAG}</head><body><div class="p"><header><a href="/">Cofre Aberto MS</a><a href="/cofre-aberto-ms.html">Painel →</a></header>
<p class="sub" style="margin-top:12px"><a href="/">Início</a> / <a href="/empresa/">Empresas</a> / {e(nome)}</p>
<h1>{e(nome)}</h1><p class="sub">CNPJ {e(", ".join(ge.fmt_cnpj(c) for c in sorted(cnpjs)) or raiz)}</p>
{"<p>" + e(desc) + "</p>" if total else f"<p class='av'>Sem pagamento nas bases do site em {ANO}. A página continua no ar com o histórico de quando a empresa recebeu.</p>"}
{f"<h2>Total por pagador em {ANO}</h2><div class='tw'><table><thead><tr><th>Pagador</th><th class='n'>Valor</th></tr></thead><tbody>{linhas}</tbody></table></div>" if linhas else ""}
{f"<h2>Maiores pagamentos</h2><div class='tw'><table><thead><tr><th>Data</th><th>Pagador</th><th>Descrição</th><th class='n'>Valor</th></tr></thead><tbody>{mai}</tbody></table></div>" if mai else ""}
{doa}
{f"<h2>Sinais de atenção</h2><p class='av'>Sinal de atenção não é acusação: muitos têm explicação legal.</p><ul>{sin}</ul>" if sin else ""}
{faq_html}
<p class="sub">Veja também: <a href="/empresa/">todas as empresas que recebem dinheiro público em MS</a> ·
<a href="/orgao/">órgãos públicos de MS</a> · <a href="/municipio/">municípios de MS</a> ·
<a href="/prefeitura-municipal/">prefeituras de MS</a> · <a href="/camara-municipal/">câmaras municipais de MS</a> ·
<a href="/perguntas/">perguntas sobre dinheiro público em MS</a></p>
<p class="sub">Fontes: as bases do Cofre Aberto MS (cotas de parlamentares, Prefeitura de Campo Grande, Governo de MS, emendas, prefeituras e
câmaras do interior), cada uma com a fonte oficial na sua página. Valores do ano de {ANO}; filiais somadas pela raiz do CNPJ.</p>
<footer>© {ANO} Cofre Aberto MS — dados públicos de fontes oficiais. Dados sob CC BY 4.0.</footer></div></body></html>"""


def carregar_lista():
    if LISTA.exists():
        return json.load(open(LISTA, encoding="utf-8"))
    return {"_doc": "Raízes de CNPJ com página em /empresa/ (só cresce; nunca remover). Gerada por scripts/gerar_fornecedores_leves.py --lista.", "raizes": {}}


def urls_leves():
    """(url, desde) das páginas leves, para o sitemap (gerar_sitemap.py)."""
    completas = set(json.load(open(DADOS / "empresas_index.json", encoding="utf-8")).keys())
    return [(f"/empresa/{r}/", i["desde"]) for r, i in sorted(carregar_lista()["raizes"].items()) if r not in completas]


def main(args):
    m, extra = mapa_completo()
    lista = carregar_lista()
    completas = set((json.load(open(DADOS / "empresas_index.json", encoding="utf-8")) or {}).keys())
    sinais = defaultdict(list)
    for s_ in ge.SINAIS:
        sinais[(s_.get("cnpj") or "")[:8]].append(s_)
    atuais = {}
    for raiz in set(m) | set(extra):
        x, y = m.get(raiz), extra.get(raiz)
        if x and ge.eh_publico(x):
            continue
        nome = nome_de(x, y, raiz)
        if raiz.startswith("000") and cpf_com_zeros((x["cnpjs"] if x else set()) | (y["cnpjs"] if y else set()), nome):
            continue
        if publico(raiz, (x["cnpjs"] if x else set()) | (y["cnpjs"] if y else set()), nome):
            continue
        atuais[raiz] = nome
    novas = [r for r in atuais if r not in lista["raizes"]]
    if "--lista" in args:
        hoje = _hoje_cg().isoformat()
        for r in novas:
            lista["raizes"][r] = {"nome": atuais[r], "desde": hoje}
        LISTA.write_text(json.dumps(lista, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
        print(f"✅ fornecedores: {len(lista['raizes'])} raízes na lista ({len(novas)} novas)")
        return
    saida = Path(args[0]) if args else ROOT / "_site"
    (saida / "empresa").mkdir(parents=True, exist_ok=True)
    (saida / "empresa" / "leve.css").write_text(CSS, encoding="utf-8")
    n = 0
    for raiz, info in lista["raizes"].items():
        nome = info["nome"]
        if raiz in completas:
            continue  # a página completa (versionada) já está no site
        x, y = m.get(raiz), extra.get(raiz)
        cnpjs = (x["cnpjs"] if x else set()) | (y["cnpjs"] if y else set())
        html = pagina(raiz, atuais.get(raiz) or nome, cnpjs, pagadores(x, y), (y or {}).get("maiores") or [], sinais.get(raiz, []))
        d = saida / "empresa" / raiz
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(html, encoding="utf-8")
        n += 1
    print(f"✅ fornecedores: {n} páginas leves em {saida / 'empresa'} ({len(lista['raizes'])} raízes na lista, {len(novas)} novas)")


if __name__ == "__main__":
    main(sys.argv[1:])
