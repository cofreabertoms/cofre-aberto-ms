#!/usr/bin/env python3
"""Nomeações cruzadas — método 2: empresa de comissionado (ou agente) paga por órgão público (só fila privada).

Aprovado pelo dono em 30/12/2026. Casa os sócios dos fornecedores (quadro da Receita em dados/cnpj_cache.json, com os 6
dígitos do meio do CPF tirados do cofre cifrado SÓ EM MEMÓRIA) com os comissionados e agentes de todos os órgãos do
cruzamento:
  - pessoa com CPF parcial na fonte (folha do Governo de MS e autarquias; eleitos pelo cofre do TSE; folha municipal
    quando traz o CPF): mesmo nome completo E mesmos 6 dígitos → casamento forte;
  - pessoa sem CPF na fonte: só se o nome completo for único entre as pessoas do cruzamento e entre os sócios
    (um só CPF parcial no cofre para aquele nome); o resto fica "não verificado (homônimo)".
Para cada casamento: empresa (CNPJ, razão, situação), vínculo do sócio (comissionado/agente, órgão, cargo, data) e os
pagamentos à empresa por órgão (contratos, empenhos, verba indenizatória), com valores e datas. Destaques:
  (a) empresa paga pelo PRÓPRIO órgão do sócio;
  (b) empresa paga pelo órgão do "outro lado" de um par recíproco do cruzamento de sobrenomes.
Nada daqui vai ao site; nenhum dígito de CPF é gravado (a saída é conferida antes de gravar).
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gerar_paginas_notas_camara_cg as regra  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
CIDADES = {"pref_tres_lagoas": "tres-lagoas", "pref_ponta_pora": "ponta-pora", "pref_corumba": "corumba", "pref_dourados": "dourados"}


def _j(p, padrao=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def cnpj14(v):
    d = re.sub(r"\D", "", str(v or ""))
    return d if len(d) == 14 else None


def cpf6(v):
    """6 dígitos do meio do CPF, a partir do formato mascarado (***.123.456-**) ou completo; só em memória."""
    d = re.sub(r"\D", "", str(v or ""))
    if len(d) == 6:
        return d
    if len(d) == 11:
        return d[3:9]
    return None


def nome(n):
    return regra._nome_completo(n)


# ------------------------------------------------------------------ pagamentos por CNPJ
def _p(lst, cnpj, org, tipo, valor, data, detalhe=None):
    c = cnpj14(cnpj)
    if c:
        try:
            v = float(valor or 0)
        except (TypeError, ValueError):
            v = 0.0
        lst[c].append({"orgao": org, "tipo": tipo, "valor": round(v, 2), "data": str(data or "")[:10] or None, "detalhe": detalhe})


def pagamentos(orgao_estado):
    """{cnpj: [pagamento]}; `orgao_estado(sigla)` devolve a chave do órgão (autarquia separada ou governo_ms)."""
    pg = defaultdict(list)
    g = _j(DADOS / "governo_ms_contratos.json", {}) or {}
    sigla_por_nome = {regra._nome_completo(o.get("nome")): o.get("sigla") for o in g.get("orgaos") or []}
    for c in g.get("contratos") or []:
        _p(pg, c.get("cnpj"), orgao_estado(c.get("orgao")), "contrato (Governo de MS)", c.get("valor"), c.get("inicio"), c.get("numero"))
    for cnpj, lst in (g.get("pagadores") or {}).items():
        for x in lst or []:
            nm = x[0] if isinstance(x, list) else None
            sig = sigla_por_nome.get(regra._nome_completo(nm)) or next((s for s in (re.findall(r"\(([A-Z/-]+)\)", nm or "")) ), None)
            _p(pg, cnpj, orgao_estado(sig), "pagamento do ano (Governo de MS)", x[1], None, nm)   # [órgão, pago, empenhado, elemento, modalidade]
    for d in (_j(DADOS / "prefeitura.json", {}) or {}).get("despesas") or []:
        _p(pg, d.get("cnpj"), "prefeitura_cg", "empenho (Prefeitura de CG)", d.get("valor"), d.get("data"), d.get("orgao"))
    for c in (_j(DADOS / "prefeitura_contratos.json", {}) or {}).get("contratos") or []:
        _p(pg, c.get("cnpj"), "prefeitura_cg", "contrato (Prefeitura de CG)", c.get("valor"), c.get("inicio"), None)
    for c in (_j(DADOS / "camara_cg_contratos.json", {}) or {}).get("contratos") or []:
        _p(pg, c.get("cnpj"), "camara_cg", "contrato (Câmara de CG)", c.get("valor"), c.get("assinatura") or c.get("vigenciaInicial"), None)
    for ano, a in ((_j(DADOS / "camara_cg_portal.json", {}) or {}).get("anos") or {}).items():
        for d in ((a or {}).get("despesas") or {}).get("itens") or []:
            _p(pg, d.get("cnpj"), "camara_cg", "empenho (Câmara de CG)", d.get("pago") or d.get("empenhado"), d.get("data"), None)
    for v in (_j(DADOS / "camara_municipal.json", {}) or {}).get("vereadores") or []:
        for d in v.get("despesas") or []:
            _p(pg, d.get("cnpj"), "camara_cg", "verba indenizatória (Câmara de CG)", d.get("valor"), d.get("data"), f"gabinete de {v.get('nome')}")
    for dep, notas in (_j(DADOS / "ceap_notas_estaduais.json", {}) or {}).items():
        for d in notas if isinstance(notas, list) else []:
            _p(pg, d.get("cnpj"), "alems", "verba indenizatória (ALEMS)", d.get("valor"), d.get("data"), f"gabinete de {dep}")
    for org, cid in CIDADES.items():
        m = _j(DADOS / "prefeituras" / f"{cid}.json", {}) or {}
        for d in ((m.get("despesas") or {}).get("lista") or []):
            _p(pg, d.get("documento"), org, "empenho (prefeitura)", d.get("pago") or d.get("empenhado"), d.get("data"), None)
        for d in ((m.get("contratos") or {}).get("lista") or []) if isinstance(m.get("contratos"), dict) else []:
            _p(pg, d.get("cnpj") or d.get("documento"), org, "contrato (prefeitura)", d.get("valor"), d.get("data") or d.get("inicio"), None)
    return pg


COBERTURA_PAGAMENTOS = ("Governo de MS e autarquias (contratos e pagamentos do ano), Prefeitura de CG (empenhos e contratos), "
                        "Câmara de CG (contratos, empenhos e verba indenizatória por gabinete), ALEMS (verba indenizatória por "
                        "gabinete), prefeituras de Três Lagoas, Ponta Porã e Corumbá (empenhos). Não verificado: Prefeitura de "
                        "Dourados (o Betha não publica o CNPJ do credor) e, sem pagamentos coletados, TCE-MS, MPMS, TJMS, "
                        "Defensoria, Sanesul e as câmaras do interior.")


# ------------------------------------------------------------------ sócios
def socios(cofre_socios):
    """[(cnpj, nome_norm, cpf6|None, qualificação, entrada)] dos sócios pessoa física do cache, com os dígitos do cofre."""
    cache = _j(DADOS / "cnpj_cache.json", {}) or {}
    out = []
    for c, info in cache.items():
        if not isinstance(info, dict):
            continue
        for q in info.get("socios") or []:
            if not q.get("nome"):
                continue
            d = cofre_socios.get(f"{c}|{q['nome']}") if cofre_socios else None
            out.append((c, nome(q["nome"]), cpf6(d), q.get("qualificacao"), q.get("entrada")))
    return out, cache


# ------------------------------------------------------------------ casamento
def casar(com, ag, cofre_socios, rotulo, orgao_estado, pares_rec=()):
    """Devolve (casos, contagens). com/ag: {org: [{'nome','cargo','desde', '_cpf6'?}]} (dígitos só em memória)."""
    lst_socios, cache = socios(cofre_socios)
    pg = pagamentos(orgao_estado)
    por_nome = defaultdict(list)
    cpfs_por_nome = defaultdict(set)
    for c, nn, d, q, e in lst_socios:
        por_nome[nn].append((c, d, q, e))
        if d:
            cpfs_por_nome[nn].add(d)
    pessoas = [(papel, org, p) for papel, base in (("comissionado", com), ("agente", ag)) for org, lst in base.items() for p in lst]
    freq_pessoa = Counter(nome(p.get("nome")) for _pa, _o, p in pessoas)
    outro_lado = defaultdict(set)
    for a, b in pares_rec:
        outro_lado[a].add(b)
        outro_lado[b].add(a)
    casos, n = [], Counter()
    for papel, org, p in pessoas:
        nn = nome(p.get("nome"))
        cand = por_nome.get(nn) or []
        if not cand:
            continue
        mc = p.get("_cpf6")
        if mc:
            achados = [x for x in cand if x[1] == mc]
            forca = "forte: nome completo + 6 dígitos do CPF"
            if not achados:
                n["semCasamentoCpfDiferente"] += 1
                continue
        else:
            if freq_pessoa[nn] > 1 or len(cpfs_por_nome[nn]) > 1:
                n["naoVerificadoHomonimo"] += 1
                continue
            achados, forca = cand, "só nome completo, único no cruzamento e entre os sócios"
        for c, _d, qual, entrada in achados:
            pags = pg.get(c) or []
            if not pags:
                n["socioSemPagamentoColetado"] += 1
                continue
            por_org = defaultdict(list)
            for x in pags:
                por_org[x["orgao"]].append(x)
            resumo_pg = []
            for o, xs in sorted(por_org.items(), key=lambda kv: -sum(x["valor"] for x in kv[1])):
                datas = sorted(x["data"] for x in xs if x["data"])
                resumo_pg.append({"orgaoPagador": rotulo.get(o, o), "tipos": sorted({x["tipo"] for x in xs}),
                                  "valor": round(sum(x["valor"] for x in xs), 2), "pagamentos": len(xs),
                                  "primeiraData": datas[0] if datas else None, "ultimaData": datas[-1] if datas else None,
                                  "gabinetes": sorted({x["detalhe"] for x in xs if x["detalhe"] and x["detalhe"].startswith("gabinete")})[:5],
                                  "proprioOrgao": o == org, "outroLadoDePar": o in outro_lado.get(org, ())})
            info = cache.get(c) or {}
            caso = {"empresa": {"cnpj": c, "razao": regra_sem_cpf(info.get("razao")), "situacao": info.get("situacao"),
                                "abertura": info.get("abertura")},
                    "socio": {"nome": p.get("nome"), "papel": papel, "orgao": rotulo.get(org, org), "cargo": p.get("cargo"),
                              "desde": p["desde"].isoformat() if hasattr(p.get("desde"), "isoformat") else p.get("desde"),
                              "qualificacaoNaEmpresa": qual, "entradaNaEmpresa": entrada},
                    "casamento": forca, "pagamentos": resumo_pg,
                    "destaqueProprioOrgao": any(x["proprioOrgao"] for x in resumo_pg),
                    "destaqueOutroLado": any(x["outroLadoDePar"] for x in resumo_pg)}
            casos.append(caso)
            n["casos"] += 1
            n["casamentoForte" if mc else "casamentoSoNome"] += 1
            n["destaqueProprioOrgao"] += caso["destaqueProprioOrgao"]
            n["destaqueOutroLado"] += caso["destaqueOutroLado"]
    n["sociosNoCache"] = len(lst_socios)
    n["sociosComCpfParcial"] = sum(1 for x in lst_socios if x[2])
    n["empresasComPagamento"] = len(pg)
    n["pessoasComCpfParcial"] = sum(1 for _pa, _o, p in pessoas if p.get("_cpf6"))
    n["pessoas"] = len(pessoas)
    casos, cargo, dup = limpar_casos(casos, cache)
    n["duplicadosJuntados"], n["vinculoPorCargo"], n["casos"] = dup, len(cargo), len(casos)
    n["casamentoForte"] = sum("forte" in c["casamento"] for c in casos)
    n["casamentoSoNome"] = len(casos) - n["casamentoForte"]
    n["destaqueProprioOrgao"] = sum(c["destaqueProprioOrgao"] for c in casos)
    n["destaqueOutroLado"] = sum(c["destaqueOutroLado"] for c in casos)
    casos.sort(key=lambda c: (not c["destaqueOutroLado"], not c["destaqueProprioOrgao"], -sum(x["valor"] for x in c["pagamentos"])))
    casar.vinculo_por_cargo = cargo
    return casos, dict(n)


NATUREZA_PUBLICA = re.compile(r"ECONOMIA MISTA|EMPRESA P[UÚ]BLICA|AUTARQUIA|FUNDA[CÇ][AÃ]O P[UÚ]BLICA|CONS[OÓ]RCIO P[UÚ]BLICO|"
                              r"[OÓ]RG[AÃ]O P[UÚ]BLICO|SERVI[CÇ]O SOCIAL AUT[OÔ]NOMO", re.I)
ENTIDADE_DE_ORGAOS = re.compile(r"COHABS?\b|AGENTES P[UÚ]BLICOS|CONS[OÓ]RCIO|ASSOCIA[CÇ][AÃ]O (DOS|DAS) (MUNIC[IÍ]PIOS|C[AÂ]MARAS)|"
                                r"F[OÓ]RUM (NACIONAL|ESTADUAL)|COL[EÉ]GIO (NACIONAL|DE PRESIDENTES|DE PROCURADORES)|"
                                r"CONSELHO (NACIONAL|ESTADUAL) DE (SECRET|PRESID|DIRIG)", re.I)
CARGO_DE_REPRESENTACAO = re.compile(r"CONSELHEIR|DIRETOR|PRESIDENTE|ADMINISTRADOR|REPRESENTANTE", re.I)


def vinculo_por_cargo(info, qualificacao):
    """31/12/2026 (dono): sócio/dirigente que só está no cadastro por causa do cargo público — estatal ou empresa
    pública (conselho de administração, diretoria) ou associação/consórcio de órgãos públicos (ex.: associação de
    Cohabs). Não é sinal de empresa de comissionado: sai da lista de casos para a lista "vínculo por cargo"."""
    if not CARGO_DE_REPRESENTACAO.search(str(qualificacao or "")):
        return None
    if NATUREZA_PUBLICA.search(str(info.get("natureza") or "")):
        return f"{info.get('natureza')}: {qualificacao} pelo cargo"
    if ENTIDADE_DE_ORGAOS.search(str(info.get("razao") or "")):
        return f"entidade de órgãos públicos: {qualificacao} pelo cargo"
    return None


def limpar_casos(casos, cache):
    """31/12/2026 (dono): (1) junta duplicados — a mesma pessoa e o mesmo CNPJ (ex.: dirigente de autarquia contado
    como agente e como comissionado) viram uma linha, com os papéis somados; (2) tira o "vínculo por cargo".
    Devolve (casos, vinculoPorCargo, duplicadosJuntados)."""
    por_chave, ordem, dup = {}, [], 0
    for c in casos:
        k = (nome(c["socio"]["nome"]), c["empresa"]["cnpj"])
        if k in por_chave:
            dup += 1
            s0, s1 = por_chave[k]["socio"], c["socio"]
            papeis = sorted(set(str(s0["papel"]).split(" e ")) | {s1["papel"]})
            s0["papel"] = " e ".join(papeis)
            orgs = [o for o in dict.fromkeys(str(s0["orgao"]).split(" / ") + [s1["orgao"]])]
            s0["orgao"] = " / ".join(orgs)
            cargos = [x for x in dict.fromkeys(str(s0.get("cargo") or "").split(" / ") + [s1.get("cargo") or ""]) if x]
            s0["cargo"] = " / ".join(cargos) or None
            if "forte" in c["casamento"]:
                por_chave[k]["casamento"] = c["casamento"]
            continue
        por_chave[k] = c
        ordem.append(k)
    out, cargo = [], []
    for k in ordem:
        c = por_chave[k]
        motivo = vinculo_por_cargo(cache.get(c["empresa"]["cnpj"]) or {}, c["socio"].get("qualificacaoNaEmpresa"))
        if motivo:
            cargo.append({**c, "vinculoPorCargo": motivo})
        else:
            out.append(c)
    return out, cargo, dup


def regra_sem_cpf(t):
    """Razão social de MEI traz o CPF do dono: tira qualquer sequência de 11 dígitos (com ou sem pontuação)."""
    return re.sub(r"\s*\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b", "", str(t or "")).strip() or None


def sem_digitos(texto):
    """Trava antes de gravar: nenhum CPF (completo ou parcial) pode estar na saída."""
    if re.search(r"(?<![\d./-])\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?![\d./-])", texto) or '"_cpf6"' in texto or '"cpf"' in texto:
        raise SystemExit("❌ dígito de CPF na saída do método 2 — nada é gravado")
    return texto


# ------------------------------------------------------------------ método 1: sócios em comum (Receita completa)
def metodo1(com, ag, rotulo, arquivos=range(10), leitor=None, rodadas=1000, semente=7):
    """Comissionado do órgão A e agente de OUTRO órgão B sócios da mesma empresa (aprovado pelo dono em 30/12/2026).

    Lê os arquivos Socios0..9 da Receita em fluxo (`pf_receita.linhas`); os 6 dígitos do CPF do sócio pessoa física
    são comparados SÓ EM MEMÓRIA com os da pessoa (folha do Estado, cofre do TSE, folha municipal) e descartados.
    Sem CPF na fonte, vale o nome completo único no cruzamento e com um só CPF parcial na Receita para aquele nome;
    o resto fica "não verificado (homônimo)". Grava só os casamentos (empresa = raiz do CNPJ), sem dígitos."""
    import random
    if leitor is None:
        import pf_receita
        leitor = lambda n: pf_receita.linhas(f"Socios{n}.zip")
    pessoas = [(papel, org, p) for papel, base in (("comissionado", com), ("agente", ag)) for org, lst in base.items() for p in lst]
    freq = Counter(nome(p.get("nome")) for _a, _o, p in pessoas)
    idx_cpf, idx_nome = defaultdict(list), {}
    for i, (papel, org, p) in enumerate(pessoas):
        nn = nome(p.get("nome"))
        if p.get("_cpf6"):
            idx_cpf[(nn, p["_cpf6"])].append(i)
        elif freq[nn] == 1:
            idx_nome[nn] = i
    por_empresa = defaultdict(list)                 # raiz do CNPJ → [(i pessoa, qualificação, entrada, forte)]
    cpfs_nome = defaultdict(set)                    # nome sem CPF na fonte → CPFs parciais distintos na Receita
    pend = []                                       # casamentos só por nome (decididos no fim)
    lidos = 0
    for n in arquivos:
        for r in leitor(n):
            if len(r) < 11 or r[1] != "2":
                continue
            lidos += 1
            nn = nome(r[2])
            c6 = cpf6(r[3])
            if c6 and (nn, c6) in idx_cpf:
                for i in idx_cpf[(nn, c6)]:
                    por_empresa[r[0]].append((i, r[4], r[5], True))
            if nn in idx_nome:
                cpfs_nome[nn].add(c6)
                pend.append((r[0], idx_nome[nn], r[4], r[5], nn))
    nv = set()
    for basico, i, q, e, nn in pend:
        if len(cpfs_nome[nn]) == 1:
            por_empresa[basico].append((i, q, e, False))
        else:
            nv.add(i)   # pessoa (não linha) cujo nome aparece com mais de um CPF parcial na Receita
    nv = len(nv)
    # empresas com comissionado de A e agente de B ≠ A
    casos, obs = [], Counter()
    for basico, lst in por_empresa.items():
        coms = [(i, q, e, f) for i, q, e, f in lst if pessoas[i][0] == "comissionado"]
        ags = [(i, q, e, f) for i, q, e, f in lst if pessoas[i][0] == "agente"]
        pares_emp = {(pessoas[a][1], pessoas[b][1]) for a, *_ in coms for b, *_ in ags if pessoas[a][1] != pessoas[b][1]}
        if not pares_emp:
            continue
        for pr in pares_emp:
            obs[pr] += 1
        ficha = lambda i, q, e, f: {"nome": pessoas[i][2].get("nome"), "papel": pessoas[i][0], "orgao": rotulo.get(pessoas[i][1], pessoas[i][1]),
                                    "cargo": pessoas[i][2].get("cargo"), "qualificacaoNaEmpresa": q, "entradaNaEmpresa": e,
                                    "casamento": "forte: nome completo + 6 dígitos do CPF" if f else "só nome completo único"}
        casos.append({"empresaRaizCnpj": basico, "pares": sorted(f"{rotulo.get(a, a)} × {rotulo.get(b, b)}" for a, b in pares_emp),
                      "socios": [ficha(*x) for x in coms + ags]})
    # linha de base: embaralha o órgão entre os comissionados sócios (mantém quantos cada órgão tem)
    soc_com = sorted({i for lst in por_empresa.values() for i, *_ in lst if pessoas[i][0] == "comissionado"})
    org_de = {i: pessoas[i][1] for i in soc_com}
    rnd, rot_orgs = random.Random(semente), [org_de[i] for i in soc_com]
    soma, acima = Counter(), Counter()
    emp_lst = [([i for i, *_ in lst if pessoas[i][0] == "comissionado"], {pessoas[i][1] for i, *_ in lst if pessoas[i][0] == "agente"})
               for lst in por_empresa.values()]
    for _ in range(rodadas if obs else 0):
        rnd.shuffle(rot_orgs)
        m = dict(zip(soc_com, rot_orgs))
        c = Counter()
        for cs, gs in emp_lst:
            for pr in {(m[a], b) for a in cs for b in gs if m[a] != b}:
                c[pr] += 1
        for pr in obs:
            soma[pr] += c[pr]
            acima[pr] += c[pr] >= obs[pr]
    from pf_nepotismo import limiar_bonferroni
    lim = limiar_bonferroni(len(obs))
    pares = []
    for (a, b), o in sorted(obs.items(), key=lambda kv: -kv[1]):
        esp = soma[(a, b)] / rodadas if rodadas else 0
        p = round((1 + acima[(a, b)]) / (1 + rodadas), 4)
        pares.append({"comissionadoDe": rotulo.get(a, a), "agenteDe": rotulo.get(b, b), "observado": o, "esperado": round(esp, 2),
                      "razao": round(o / esp, 2) if esp else None, "p": p, "limiarBonferroni": round(lim, 5),
                      "acimaDoAcaso": bool(p < lim and (esp == 0 or o >= 3 * esp))})
    n = {"sociosPessoaFisicaLidos": lidos, "empresasComPessoaDoCruzamento": len(por_empresa), "casos": len(casos),
         "naoVerificadoHomonimo": nv, "paresDeOrgaos": len(pares), "rodadas": rodadas,
         "pessoasComCpfParcial": sum(1 for _a, _o, p in pessoas if p.get("_cpf6"))}
    return casos, pares, n
