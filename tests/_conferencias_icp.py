"""Cofre Aberto MS — conferências por base que completam os 5 tipos de teste do ICP (estrutura, totais, contagem,
duplicidade, faixa). Chamado por tests/test_integridade_dados.py.

Cada conferência testa uma regra que vale nos dados de verdade (registros únicos, valores não negativos, datas que não
estão no futuro, partes que não passam do todo, totais que batem com a soma). O nome de cada conferência começa pelo id
da base, para o ICP atribuí-la (tests/_bases.py). Regras que podem variar legitimamente na fonte são "aviso", não "erro".
"""
import collections, glob, json
from datetime import date
from pathlib import Path

# relógio de verdade em Campo Grande (varredura da virada, 01/01/2027): frescor do dado mede o tempo real, e a data
# simulada (COFRE_HOJE) não pode envelhecer os dados de mentira; sem fuso UTC (das 20h à meia-noite já é outro dia)
def _agora_real():
    from datetime import datetime as _d, timezone as _t
    from zoneinfo import ZoneInfo as _Z
    return _d.now(_t.utc).astimezone(_Z("America/Campo_Grande")).replace(tzinfo=None)




def rodar(D: Path, checa, igual, soma):
    H = _agora_real().date().isoformat()

    def J(n):
        try:
            return json.load(open(D / n, encoding="utf-8"))
        except FileNotFoundError:
            return None

    def repetidos(xs):
        return [k for k, c in collections.Counter(xs).items() if c > 1]

    def num(x):
        return isinstance(x, (int, float)) and not isinstance(x, bool)

    def campos(lista, obrig):
        return [i for i, x in enumerate(lista) if any(x.get(c) in (None, "") for c in obrig)]

    def futuras(datas):
        return [d for d in datas if d and str(d)[:10] > H]

    # ── Câmara de Campo Grande ──
    cm = J("camara_municipal.json")
    if cm:
        vs, ano = cm.get("vereadores") or [], cm.get("ano")
        r = repetidos([v.get("id") for v in vs]) + repetidos([v.get("nome") for v in vs])
        checa("camara: nenhum vereador repetido (id e nome únicos)", not r, f"repetidos: {r[:3]}")
        neg = [v["nome"] for v in vs if (v.get("verbaIndenizatoria") or {}).get(f"gastoPago{ano}", 0) < 0]
        checa("camara: nenhuma verba paga negativa", not neg, f"negativas: {neg[:3]}")
        desp = [d for v in vs for d in v.get("despesas") or []]
        f = futuras(d.get("data") for d in desp)
        checa("camara: nenhuma nota com data no futuro", not f, f"{len(f)} notas com data futura")
        acima = [v["nome"] for v in vs if (v.get("verbaIndenizatoria") or {}).get(f"gastoPago{ano}", 0) > (v.get("verbaIndenizatoria") or {}).get(f"cotaAnual{ano}", float("inf")) + 0.01]
        checa("camara: verba paga não passa do limite anual da cota", not acima, f"acima do limite: {acima[:3]}", nivel="aviso")

    # ── Assembleia (deputados estaduais) ──
    de = J("deputados_estaduais_ms.json")
    if de:
        vs = de.get("vereadores") or []
        r = repetidos([v.get("nome") for v in vs])
        checa("deputados-estaduais: nenhum deputado repetido (nome único)", not r, f"repetidos: {r[:3]}")
        neg = [v["nome"] for v in vs for k, x in (v.get("verbaIndenizatoria") or {}).items() if num(x) and x < 0]
        checa("deputados-estaduais: nenhum valor de verba negativo", not neg, f"negativos: {neg[:3]}")
        desp = [d for v in vs for d in v.get("despesas") or []]
        f = futuras(d.get("data") for d in desp)
        checa("deputados-estaduais: nenhuma despesa com data no futuro", not f, f"{len(f)} despesas com data futura")

    # ── Senadores de MS ──
    se = J("senadores_ms.json")
    if se:
        ss = se.get("senadores") or []
        neg = [s["nome"] for s in ss if (s.get("cotaGastaAno") or 0) < 0]
        checa("senadores: nenhuma cota gasta negativa", not neg, f"negativas: {neg}")
        checa("senadores: 3 senadores de MS, sem repetidos", len(ss) == 3 and not repetidos([s.get("nome") for s in ss]), f"{len(ss)} senadores")

    # ── Contratos e licitações da Prefeitura ──
    pc = J("prefeitura_contratos.json")
    if pc:
        cs = pc.get("contratos") or []
        sem = campos(cs, ("objeto", "fornecedor", "valor", "registro"))
        checa("contratos-cg: todo contrato tem campos obrigatórios (objeto, fornecedor, valor, registro)", not sem, f"{len(sem)} contratos sem campo")
        r = repetidos([c.get("registro") for c in cs])
        checa("contratos-cg: nenhum contrato repetido (registro único)", not r, f"repetidos: {r[:3]}")
        neg = [c.get("registro") for c in cs if num(c.get("valor")) and c["valor"] < 0]
        checa("contratos-cg: nenhum valor de contrato negativo", not neg, f"negativos: {neg[:3]}")
        inv = [c.get("registro") for c in cs if c.get("inicio") and c.get("fim") and str(c["fim"])[:10] < str(c["inicio"])[:10]]
        checa("contratos-cg: nenhum contrato com fim antes do início (datas)", not inv, f"{len(inv)} contratos", nivel="aviso")
        res = pc.get("resumo") or {}
        checa("contratos-cg: total do resumo = soma dos contratos", igual(soma(c.get("valor") for c in cs), (res.get("valorCompras") or 0) + (res.get("valorNaoCompras") or 0)),
              f"{soma(c.get('valor') for c in cs)} x {(res.get('valorCompras') or 0) + (res.get('valorNaoCompras') or 0)}")

    # ── Governo do Estado ──
    g = J("governo_ms.json")
    if g:
        os_ = g.get("orgaos") or []
        r = repetidos([o.get("codigo") for o in os_])
        checa("governo-ms: nenhum órgão repetido (código único)", not r, f"repetidos: {r[:3]}")
        r = repetidos([c.get("cnpj") for c in g.get("credores") or []])
        checa("governo-ms: nenhum credor repetido (CNPJ/CPF único)", not r, f"{len(r)} repetidos")
        neg = [o["orgao"] for o in os_ if min(o.get("empenhado") or 0, o.get("liquidado") or 0, o.get("pago") or 0) < 0]
        checa("governo-ms: nenhum valor negativo por órgão", not neg, f"negativos: {neg[:3]}")
        fora = [o["orgao"] for o in os_ if (o.get("pago") or 0) > (o.get("liquidado") or 0) + 0.01 or (o.get("liquidado") or 0) > (o.get("empenhado") or 0) + 0.01]
        checa("governo-ms: por órgão, pago ≤ liquidado ≤ empenhado (limite das fases da despesa)", not fora, f"fora da ordem: {fora[:3]}")

    # ── Emendas ──
    em = J("emendas_municipios.json")
    if em:
        ms = em.get("municipios") or []
        r = repetidos([m.get("municipio") for m in ms])
        checa("emendas: nenhum município repetido", not r, f"repetidos: {r[:3]}")
        r = repetidos([a.get("autor") for a in em.get("autores") or []])
        checa("emendas: nenhum autor repetido", not r, f"repetidos: {r[:3]}")
        neg = [m["municipio"] for m in ms if (m.get("total") or 0) < 0]
        checa("emendas: nenhum total de município negativo", not neg, f"negativos: {neg[:3]}")
        checa("emendas: nº de municípios ≤ 79 (municípios de MS)", len(ms) <= 79, f"{len(ms)} municípios")

    # ── Supersalários ──
    sp = J("supersalarios.json")
    if sp:
        os_ = (sp.get("orgaos") or []) + (sp.get("orgaosGoverno") or [])
        r = repetidos([(o.get("orgao"), o.get("mes")) for o in os_])
        checa("supersalarios: nenhum órgão repetido no mesmo mês", not r, f"repetidos: {r[:3]}")
        fora = [o["orgao"] for o in os_ if (o.get("acimaTeto") or 0) > (o.get("pessoas") or 0)]
        checa("supersalarios: pessoas acima do teto ≤ pessoas do órgão", not fora, f"fora: {fora[:3]}")

    # ── Arrecadação (Siconfi) ──
    rc = J("receitas.json")
    if rc:
        for ente, partes in (("estado", ("icms", "ipva", "itcd", "irrf")), ("cg", ("iptu", "iss", "itbi", "irrf"))):
            e = (rc.get("entes") or {}).get(ente) or {}
            ms = e.get("meses") or {}
            sem = [k for k, x in ms.items() if any(c not in x for c in ("impostos", "correntes"))]
            checa(f"arrecadacao {ente}: todo mês tem os campos impostos e correntes", not sem, f"meses sem campo: {sem[:3]}")
            neg = [k for k, x in ms.items() if any(num(v) and v < 0 for v in x.values())]
            checa(f"arrecadacao {ente}: nenhuma receita negativa", not neg, f"meses: {neg[:3]}")
            fora = [k for k, x in ms.items() if num(x.get("impostos")) and num(x.get("correntes")) and x["impostos"] > x["correntes"] + 1]
            checa(f"arrecadacao {ente}: impostos ≤ receitas correntes (parte não passa do total)", not fora, f"meses: {fora[:3]}")
            fora = [k for k, x in ms.items() if num(x.get("impostos")) and soma(x.get(c) for c in partes) > x["impostos"] + 1]
            checa(f"arrecadacao {ente}: soma dos impostos próprios listados ≤ total de impostos", not fora, f"meses: {fora[:3]}", nivel="aviso")
            checa(f"arrecadacao {ente}: último mês informado = mês mais recente da série (contagem de meses)", not ms or e.get("ultimoMes") == max(ms), f"{e.get('ultimoMes')} x {max(ms) if ms else None}")
            checa(f"arrecadacao {ente}: nenhum mês no futuro", not [k for k in ms if k > H[:7]], "mês futuro na série")

    # ── Aluguéis ──
    al = J("alugueis.json")
    if al:
        pn = (al.get("pncp") or {}).get("lista") or []
        r = repetidos([x.get("id") for x in pn])
        checa("alugueis: nenhuma contratação PNCP repetida (nº de controle único)", not r, f"repetidas: {r[:3]}")
        neg = [x.get("id") for x in pn if (x.get("valor") or 0) < 0]
        checa("alugueis: nenhum valor negativo (PNCP)", not neg, f"negativos: {neg[:3]}")
        f = futuras(x.get("data") for x in pn)
        checa("alugueis: nenhuma contratação com data no futuro", not f, f"{len(f)} com data futura")
        pf = (al.get("prefeitura") or {}).get("lista") or []
        r = repetidos([(x.get("doc"), x.get("nome")) for x in pf])
        checa("alugueis: nenhum locador da Prefeitura repetido", not r, f"{len(r)} repetidos")
        neg = [x.get("nome") for x in pf if (x.get("valor") or 0) < 0]
        checa("alugueis: nenhum valor pago a locador negativo", not neg, f"{len(neg)} negativos")

    # ── Produção legislativa ──
    pl = J("producao_legislativa.json")
    if pl:
        ps = pl.get("parlamentares") or []
        r = repetidos([(p.get("grupo"), p.get("id")) for p in ps])
        checa("producao: nenhum parlamentar repetido", not r, f"repetidos: {r[:3]}")
        neg = [p["nome"] for p in ps if any(num(p.get(k)) and p[k] < 0 for k in ("proposicoes", "requerimentos", "outras", "projetos", "leis"))]
        checa("producao: nenhuma contagem negativa", not neg, f"negativas: {neg[:3]}")
        fora = [p["nome"] for p in ps if (p.get("leis") or 0) > (p.get("projetos") or 0)]
        checa("producao: leis aprovadas ≤ projetos apresentados (limite)", not fora, f"fora: {fora[:3]}")

    # ── Votações ──
    vt = J("votacoes.json")
    if vt:
        ps = vt.get("parlamentares") or []
        r = repetidos([(p.get("grupo"), p.get("id")) for p in ps])
        checa("votacoes: nenhum parlamentar repetido", not r, f"repetidos: {r[:3]}")
        fora = [p["nome"] for p in ps if (p.get("votou") or 0) + (p.get("ausente") or 0) > (p.get("nominais") or 0)]
        checa("votacoes: votou + ausente ≤ total de votações nominais (limite)", not fora, f"fora: {fora[:3]}")
        dif = [p["nome"] for p in ps if p.get("nominais") and p.get("participacao") is not None and abs(100 * p["votou"] / p["nominais"] - p["participacao"]) > 0.051]
        checa("votacoes: participação = votou ÷ total de votações (×100)", not dif, f"diferem: {dif[:3]}")
        qv = ((vt.get("quadroCamara") or {}).get("votacoes") or [])
        r = repetidos([x.get("id") for x in qv])
        checa("votacoes: nenhuma votação da Câmara repetida (id único)", not r, f"repetidas: {r[:3]}")
        f = futuras(x.get("data") for x in qv + ((vt.get("quadroSenado") or {}).get("votacoes") or []))
        checa("votacoes: nenhuma votação com data no futuro", not f, f"{len(f)} com data futura")

    # ── Obras ──
    ob = J("obras.json")
    if ob:
        r = repetidos([(x.get("numero"), x.get("orgao"), x.get("processo")) for x in ob.get("obras") or []])
        checa("obras: nenhuma obra do Estado repetida (nº, órgão e processo únicos)", not r, f"{len(r)} repetidas")
        r = repetidos([x.get("registro") for x in (ob.get("prefeitura") or {}).get("obras") or []])
        checa("obras: nenhuma obra da Prefeitura repetida (registro único)", not r, f"{len(r)} repetidas")

    # ── Publicidade ──
    pu = J("publicidade.json")
    if pu:
        ag, pg = pu.get("agencias") or [], pu.get("pagamentosPrefeitura") or []
        sem = campos(ag, ("cnpj", "nome")) + campos(pg, ("data", "fornecedor", "valor"))
        checa("publicidade: toda agência e todo pagamento têm os campos obrigatórios", not sem, f"{len(sem)} registros sem campo")
        r = repetidos([x.get("cnpj") for x in ag])
        checa("publicidade: nenhuma agência repetida (CNPJ único)", not r, f"repetidas: {r[:3]}")
        neg = [x.get("fornecedor") for x in pg if (x.get("valor") or 0) < 0] + [x.get("nome") for x in ag if (x.get("estado") or 0) < 0]
        checa("publicidade: nenhum valor negativo", not neg, f"negativos: {neg[:3]}")
        f = futuras(x.get("data") for x in pg)
        checa("publicidade: nenhum pagamento com data no futuro", not f, f"{len(f)} com data futura")

    # ── Entidades ──
    en = J("entidades.json")
    if en:
        es = en.get("entidades") or []
        sem = campos(es, ("cnpj", "nome", "area"))
        checa("entidades: campos obrigatórios em toda entidade (CNPJ, nome e área)", not sem, f"{len(sem)} sem campo")
        r = repetidos([x.get("cnpj") for x in es])
        checa("entidades: nenhuma entidade repetida (CNPJ único)", not r, f"{len(r)} repetidas")
        f = futuras(x.get("abertura") for x in es)
        neg = [x.get("cnpj") for x in es if num(x.get("idadeAnos")) and x["idadeAnos"] < 0]
        checa("entidades: nenhuma data de abertura no futuro nem idade negativa", not f and not neg, f"{len(f)} futuras, {len(neg)} negativas")

    # ── Câmaras do interior ──
    rep = []
    for f in sorted(glob.glob(str(D / "camaras" / "*.json"))):
        try:
            c = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        r = repetidos([v.get("nome") for v in c.get("vereadores") or []])
        if r:
            rep.append((Path(f).stem, r[:2]))
    checa("camaras-ms: nenhum vereador repetido na mesma câmara", not rep, f"repetidos: {rep[:3]}")

    # ── Camada básica: câmaras e prefeituras pelas fontes nacionais (10/12/2026) ──
    cb = (J("camada_basica.json").get("municipios") or {})
    if cb:
        ms = list(cb.values())
        checa("camada-basica: os 79 municípios de MS (IBGE de 7 dígitos, começando por 50)", len(cb) == 79 and all(str(k).startswith("50") and len(str(k)) == 7 for k in cb),
              f"{len(cb)} municípios")
        sem = [m.get("cidade") or m.get("ibge") for m in ms if not m.get("cidade") or not m.get("ibge") or not (m.get("tse") or {}).get("vagas")
               or not isinstance(m.get("siconfi"), dict)]
        checa("camada-basica: campos obrigatórios em todo município (cidade, IBGE, vagas do TSE e bloco do SICONFI)", not sem, f"sem campo: {sem[:3]}")
        rep_c = repetidos([m.get("cidade") for m in ms]) + repetidos([m.get("ibge") for m in ms])
        checa("camada-basica: nenhum município repetido (cidade e IBGE únicos)", not rep_c, f"repetidos: {rep_c[:3]}")
        vag = [m.get("cidade") for m in ms if len((m.get("tse") or {}).get("eleitos") or []) != (m.get("tse") or {}).get("vagas")]
        checa("camada-basica: eleitos do TSE = vagas da câmara", not vag, f"diferem: {vag[:3]}")
        pref = [m.get("cidade") for m in ms if not ((m.get("tse") or {}).get("prefeito") or {}).get("nome")]
        checa("camada-basica: prefeito eleito do TSE em todo município", not pref, f"sem prefeito: {pref[:3]}")
        pes = [m.get("cidade") for m in ms for a_ in ("ano2025", "ano2026") for k_ in ("camara", "prefeitura")
               if (((m.get("siconfi") or {}).get(a_) or {}).get(k_) or {}).get("pessoal", 0) > (((m.get("siconfi") or {}).get(a_) or {}).get(k_) or {}).get("total", 0) + 0.01]
        checa("camada-basica: despesa com pessoal nunca maior que a despesa total (SICONFI)", not pes, f"maior: {sorted(set(pes))[:3]}")
        neg = [m.get("cidade") for m in ms for a_ in ("ano2025", "ano2026") for k_ in ("camara", "prefeitura")
               if (((m.get("siconfi") or {}).get(a_) or {}).get(k_) or {}).get("total", 0) < 0]
        checa("camada-basica: nenhum total negativo no SICONFI", not neg, f"negativos: {neg[:3]}")
        fut = [m.get("cidade") for m in ms if (m.get("siconfi") or {}).get("mesReferencia")
               and (int(m["siconfi"]["mesReferencia"][3:]), int(m["siconfi"]["mesReferencia"][:2])) > (_agora_real().date().year, _agora_real().date().month)]
        checa("camada-basica: nenhum mês de referência no futuro", not fut, f"no futuro: {fut[:3]}")
        sf = [m.get("cidade") for m in ms if not (m.get("siconfi") or {}).get("mesReferencia")]
        checa("camada-basica: SICONFI lido em todo município", not sf, f"sem SICONFI: {sf[:5]}", "aviso")

    # ── Prefeituras do interior (03/12/2026) ──
    pref = []
    for f in sorted(glob.glob(str(D / "prefeituras" / "*.json"))):
        try:
            pref.append((Path(f).stem, json.load(open(f, encoding="utf-8"))))
        except Exception:
            continue
    if pref:
        sem = [s for s, p in pref if not p.get("cidade") or not p.get("ibge") or not isinstance(p.get("despesas"), dict)]
        checa("prefeituras-ms: campos obrigatórios em toda prefeitura (cidade, IBGE e despesas)", not sem, f"sem campo: {sem[:3]}")
        tot = [s for s, p in pref if not igual(soma(x.get("empenhado") for x in (p.get("despesas") or {}).get("lista") or []),
                                                 (p.get("despesas") or {}).get("totalEmpenhado"))]
        checa("prefeituras-ms: total empenhado = soma dos empenhos", not tot, f"diferem: {tot[:3]}")
        cnt = [s for s, p in pref if len((p.get("despesas") or {}).get("lista") or []) != (p.get("despesas") or {}).get("empenhos")]
        checa("prefeituras-ms: número de empenhos = registros da lista", not cnt, f"diferem: {cnt[:3]}")
        rep_e = [(s, r[:2]) for s, p in pref if (r := repetidos([(x.get("empenho"), x.get("data")) for x in (p.get("despesas") or {}).get("lista") or []
                                                                 if x.get("empenho")]))]
        checa("prefeituras-ms: nenhum empenho repetido (número e data)", not rep_e, f"repetidos: {rep_e[:3]}", "aviso")
        fut = [s for s, p in pref if futuras(x.get("data") for x in (p.get("despesas") or {}).get("lista") or [])]
        checa("prefeituras-ms: nenhuma data de empenho no futuro", not fut, f"com data futura: {fut[:3]}")

    # ── Judiciário (TJMS) ──
    tj = J("tjms_magistrados.json")
    if tj:
        ms, res = tj.get("magistrados") or [], tj.get("resumo") or {}
        sem = campos(ms, ("nome", "cargo", "remuneracaoBruta"))
        checa("judiciario: campos obrigatórios em todo magistrado (nome, cargo e remuneração bruta)", not sem, f"{len(sem)} sem campo")
        checa("judiciario: total da folha bruta = soma dos magistrados", igual(soma(m.get("remuneracaoBruta") for m in ms), res.get("totalFolhaMensalBruta")),
              f"{soma(m.get('remuneracaoBruta') for m in ms)} x {res.get('totalFolhaMensalBruta')}")
        r = repetidos([(m.get("nome"), m.get("lotacao")) for m in ms])
        checa("judiciario: nenhum magistrado repetido", not r, f"{len(r)} repetidos")
        neg = [m.get("cargo") for m in ms if (m.get("remuneracaoBruta") or 0) < 0]
        checa("judiciario: nenhuma remuneração bruta negativa", not neg, f"{len(neg)} negativas")

    # ── Eleições (TSE) ──
    el = J("eleicoes.json")
    if el:
        ei, at = el.get("eleitos2026") or [], el.get("atuais") or []
        sem = campos(ei + at, ("chave", "nome", "cargo"))
        checa("eleicoes: campos obrigatórios em todo candidato (chave, nome e cargo)", not sem, f"{len(sem)} sem campo")
        r = repetidos([x.get("chave") for x in ei]) + repetidos([x.get("chave") for x in at])
        checa("eleicoes: nenhum candidato repetido (chave única)", not r, f"repetidos: {r[:3]}")
        neg = [x["nome"] for x in ei + at for p in x.get("patrimonio") or [] if (p.get("patrimonio") or 0) < 0]
        checa("eleicoes: nenhum patrimônio declarado negativo", not neg, f"negativos: {neg[:3]}")
        fora = [x["nome"] for x in ei if num(x.get("receitas")) and soma(d.get("valor") for d in x.get("doadores") or []) > x["receitas"] + 0.01]
        checa("eleicoes: soma dos maiores doadores ≤ total arrecadado na campanha", not fora, f"fora: {fora[:3]}")

    # ── Sinais de atenção (auditoria) ──
    au = J("auditoria.json")
    if au:
        sn = au.get("sinais") or []
        sem = campos(sn, ("id", "teste", "nivel", "titulo"))
        checa("auditoria: todo sinal tem id, teste, nível e título", not sem, f"{len(sem)} sem campo")
        r = repetidos([x.get("id") for x in sn])
        checa("auditoria: nenhum sinal repetido (id único)", not r, f"{len(r)} repetidos")
        cont = collections.Counter(x.get("teste") for x in sn)
        dif = {k: (v, cont.get(k, 0)) for k, v in (au.get("resumo") or {}).items() if v != cont.get(k, 0)}
        checa("auditoria: total por regra no resumo = sinais da regra", not dif, f"diferem: {list(dif.items())[:3]}")
        fora = [x.get("id") for x in sn if x.get("nivel") not in ("forte", "médio")]
        checa("auditoria: nível de todo sinal é 'forte' ou 'médio' (valores permitidos)", not fora, f"{len(fora)} fora")
        desc = set(cont) - set(au.get("regras") or {})
        checa("auditoria: toda regra usada está na lista de regras", not desc, f"desconhecidas: {sorted(desc)[:3]}")

    # ── Presidência (cartão corporativo) ──
    pr = J("presidencia.json")
    if pr:
        se_, pp = (pr.get("cartao") or {}).get("serie") or [], (pr.get("cartao") or {}).get("porPresidente") or []
        sem = campos(se_, ("mes", "presidente", "pr"))
        checa("presidencia: campos obrigatórios em todo mês do cartão (mês, presidente, valor)", not sem, f"{len(sem)} meses sem campo")
        r = repetidos([x.get("mes") for x in se_])
        checa("presidencia: nenhum mês do cartão repetido", not r, f"repetidos: {r[:3]}")
        for p in pp:
            meus = [x for x in se_ if x.get("presidente") == p.get("presidente")]
            checa(f"presidencia {p.get('presidente')}: total do cartão = soma dos meses", igual(soma(x.get("pr") for x in meus), p.get("total")), f"{soma(x.get('pr') for x in meus)} x {p.get('total')}")
            checa(f"presidencia {p.get('presidente')}: nº de meses = meses da série", p.get("meses") == len(meus), f"{p.get('meses')} x {len(meus)}")
            checa(f"presidencia {p.get('presidente')}: gasto sigiloso ≤ total (parte não passa do todo)", (p.get("sigiloso") or 0) <= (p.get("total") or 0) + 0.01, "sigiloso maior que o total")
        neg = [x.get("mes") for x in se_ if any(num(x.get(k)) and x[k] < 0 for k in ("pr", "prSig", "vice", "viceSig"))]
        checa("presidencia: nenhum valor mensal negativo", not neg, f"meses: {neg[:3]}")


    # ── Emendas impositivas dos vereadores (CG e interior; bases no ICP desde 15/12/2026) ──
    ev = J("emendas_vereadores_cg.json")
    if ev:
        itens = ev.get("itens") or []
        sem = campos(itens, ("numero", "vereador", "valor", "fonte"))
        checa("emendas-vereadores-cg: campos obrigatórios em todo item (número, vereador, valor, fonte)", not sem, f"{len(sem)} itens sem campo")
        r = repetidos([i.get("numero") for i in itens])
        checa("emendas-vereadores-cg: nenhum número de emenda repetido (único)", not r, f"repetidos: {r[:3]}")
        checa("emendas-vereadores-cg: total indicado = soma dos itens", igual(soma(i.get("valor") for i in itens), ev.get("totalIndicado")),
              f"soma {soma(i.get('valor') for i in itens)} x total {ev.get('totalIndicado')}")
        neg = [i.get("numero") for i in itens if num(i.get("valor")) and i["valor"] < 0]
        checa("emendas-vereadores-cg: nenhum valor negativo", not neg, f"itens: {neg[:3]}")
        checa("emendas-vereadores-cg: nº de itens = registros da lista", len(itens) == 322, f"{len(itens)} itens")  # 320 + 105-A e 173-A (Lei 7.710/2026)
    evi = J("emendas_vereadores_interior.json")
    if evi:
        cidades = evi.get("cidades") or []
        todos = [(c.get("cidade"), i) for c in cidades for i in c.get("itens") or []]
        sem = [f"{cid}/{i.get('numero')}" for cid, i in todos if not i.get("vereador") or not i.get("fonte")]
        checa("emendas-vereadores-interior: campos obrigatórios em todo item (vereador, fonte)", not sem, f"{len(sem)} itens sem campo: {sem[:3]}")
        # número repete em emenda coletiva (vários autores) e sem número no PDF: único é o item inteiro,
        # incluindo área e texto — mesmo vereador pode destinar o mesmo valor a objetos diferentes
        # (Rio Verde, Antônio João e Rochedo em 16/12/2026; sem texto, o teste marcava repetição falsa).
        r = repetidos([f"{cid}|{i.get('numero')}|{i.get('vereador')}|{i.get('entidade')}|{i.get('valor')}|{i.get('area')}|{i.get('texto')}" for cid, i in todos])
        checa("emendas-vereadores-interior: nenhum item repetido (cidade+número+vereador+entidade+valor+área+texto únicos)", not r, f"repetidos: {r[:3]}")
        neg = [f"{cid}/{i.get('numero')}" for cid, i in todos if num(i.get("valor")) and i["valor"] < 0]
        checa("emendas-vereadores-interior: nenhum valor negativo", not neg, f"itens: {neg[:3]}")
        checa("emendas-vereadores-interior: triagem cobre as 78 câmaras (contagem)", len((evi.get("triagem") or {}).get("cidades") or []) == 78,
              f"{len((evi.get('triagem') or {}).get('cidades') or [])} na triagem")

    # ── STF ──
    st = J("stf.json")
    if st:
        ms = (st.get("remuneracao") or {}).get("ministros") or []
        sem = campos(ms, ("nome", "base", "liquido"))
        checa("stf: campos obrigatórios em todo ministro (nome, base, líquido)", not sem, f"{len(sem)} sem campo")
        r = repetidos([m.get("nome") for m in ms])
        checa("stf: nenhum ministro repetido", not r, f"repetidos: {r[:3]}")
        dif = [m["nome"] for m in ms if not igual((m.get("base") or 0) + (m.get("outras") or 0) - (m.get("descontos") or 0), m.get("liquido"), 0.05)]
        checa("stf: líquido = base + outras verbas − descontos (total por ministro)", not dif, f"diferem: {dif[:3]}")
        dif = [m["nome"] for m in ms if len(m.get("serie") or []) != m.get("meses")]
        checa("stf: nº de meses = meses da série de cada ministro", not dif, f"diferem: {dif[:3]}")
        neg = [m["nome"] for m in ms if any((x.get("bruto") or 0) < 0 for x in m.get("serie") or [])]
        checa("stf: nenhum contracheque bruto negativo", not neg, f"negativos: {neg[:3]}")
        ps = (st.get("pessoal") or {}).get("serie") or []
        dif = [x.get("periodo") for x in ps if not igual((x.get("ativos") or 0) + (x.get("inativos") or 0), x.get("bruta"), 1)]
        checa("stf: despesa com pessoal bruta = ativos + inativos", not dif, f"períodos: {dif[:3]}")
