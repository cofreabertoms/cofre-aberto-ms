#!/usr/bin/env python3
"""Nomeações cruzadas — método 3: comissionado doador de campanha (aprovado pelo dono em 30/12/2026; só fila privada).

Fonte: prestações de contas do TSE de 2022 e 2024 (receitas de pessoa física dos eleitos de MS que o site acompanha,
`dados/tse_campanhas.json`, lido por `scripts/coletar_tse.py`); os 6 dígitos do CPF do doador vêm do cofre cifrado
(`cpf6-tse`, parte "doadores") SÓ EM MEMÓRIA.
Casamento doador × comissionado: nome completo + 6 dígitos quando a folha traz o CPF parcial (forte); sem CPF, só nome
completo único no cruzamento e com um só CPF parcial entre as doações (fraco); o resto = não verificado (homônimo).
Para cada comissionado doador: a quem doou, valor e eleição, e se o candidato é
  (a) o chefe de quem o nomeou (vereador do gabinete; prefeito; governador para o Executivo estadual),
  (b) agente do mesmo órgão, (c) agente de outro órgão de um par recíproco do cruzamento de sobrenomes.
Agregado por gabinete/órgão: % de comissionados doadores do próprio chefe, com linha de base do acaso (permutação
do gabinete/órgão entre os comissionados que têm chefe eleito) e Bonferroni.
Nada daqui vai ao site; nome de doador pessoa física NUNCA é publicado.
"""
import json
import random
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gerar_paginas_notas_camara_cg as regra  # noqa: E402
import pf_socios_cruzados as psc  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
CIDADE_ORG = {"TRES LAGOAS": "tres_lagoas", "PONTA PORA": "ponta_pora", "CORUMBA": "corumba", "DOURADOS": "dourados"}
GABINETE = re.compile(r"gabinete de (.+)$", re.I)


def _j(p, padrao=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _ascii(t):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()).strip()


def nome(n):
    return regra._nome_completo(n)


def candidatos(cofre_doadores=None):
    """{chave: {'nome','cargo','ano','orgaosChefe':[...], 'doacoes': [(nome_norm, valor, anos, cpf6|None)]}}."""
    parl = (_j(DADOS / "tse_campanhas.json", {}) or {}).get("parlamentares") or {}
    out = {}
    for k, d in parl.items():
        if not isinstance(d, dict):
            continue
        doa = []
        for nm, x in (d.get("doadores") or {}).items():
            if not isinstance(x, list) or len(x) < 2:
                continue
            c6 = (cofre_doadores or {}).get(f"{k}|{nm}") or (x[2] if len(x) > 2 else None)
            doa.append((nome(x[0] or nm), float(x[1] or 0), x[3] if len(x) > 3 else [d.get("ano")], psc.cpf6(c6)))
        out[k] = {"nome": d.get("nomeCompleto") or d.get("urna"), "urna": d.get("urna"), "cargo": d.get("cargo"),
                  "ano": d.get("ano"), "doacoes": doa}
    return out


def chefes(cands):
    """{órgão: [chaves de candidato que chefiam o órgão]} e {(órgão 'camara_cg', urna do vereador): chave}."""
    por_org, gab = defaultdict(list), {}
    for k, c in cands.items():
        p = k.split("|")
        if k.startswith("executivo|Governador") and "2026" not in k:
            por_org["__estado__"].append(k)
        elif k.startswith("executivo|Prefeito(a) de Campo Grande"):
            por_org["prefeitura_cg"].append(k)
        elif k.startswith("vereador|"):
            gab[_ascii(p[1])] = k
        elif k.startswith("interior|") and len(p) >= 3 and p[2] == "Prefeito":
            org = CIDADE_ORG.get(_ascii(p[1]))
            if org:
                por_org["pref_" + org].append(k)
    return por_org, gab


def agentes_dos_candidatos(cands, ag):
    """{chave de candidato: {órgãos em que é agente}} pelo nome completo (mesma regra TSE × folha do cruzamento)."""
    import pf_nepotismo as N
    idx = defaultdict(set)
    for org, lst in ag.items():
        for p in lst:
            idx[nome(p.get("nome"))].add(org)
    out = {}
    for k, c in cands.items():
        orgs = set(idx.get(nome(c["nome"]), ()))
        if not orgs:
            for org, lst in ag.items():
                if any(N.mesma_pessoa(c["nome"], p.get("nome")) for p in lst):
                    orgs.add(org)
        if k.startswith("executivo|Governador") and "2026" not in k:
            orgs |= {o for o in ag if o == "governo_ms" or o.startswith("est_")}
        out[k] = orgs
    return out


def casar(com, ag, rotulo, pares_rec=(), cofre_doadores=None, rodadas=1000, semente=11):
    cands = candidatos(cofre_doadores)
    chefe_org, chefe_gab = chefes(cands)
    ag_de = agentes_dos_candidatos(cands, ag)
    outro = defaultdict(set)
    for a, b in pares_rec:
        outro[a].add(b)
        outro[b].add(a)
    pessoas = [(org, p) for org, lst in com.items() for p in lst]
    freq = Counter(nome(p.get("nome")) for lst in list(com.values()) + list(ag.values()) for p in lst)
    por_doador = defaultdict(list)                    # nome do doador → [(chave, valor, anos, cpf6)]
    cpfs = defaultdict(set)
    for k, c in cands.items():
        for nn, v, anos, c6 in c["doacoes"]:
            por_doador[nn].append((k, v, anos, c6))
            if c6:
                cpfs[nn].add(c6)

    def chefe_de(org, p):
        if org == "camara_cg":
            m = GABINETE.search(str(p.get("cargo") or ""))
            k = chefe_gab.get(_ascii(m.group(1))) if m else None
            return ([k] if k else []), (f"gabinete de {m.group(1)}" if m else None)
        if org == "governo_ms" or org.startswith("est_"):
            return chefe_org.get("__estado__", []), rotulo.get(org, org)
        return chefe_org.get(org, []), rotulo.get(org, org)

    casos, n = [], Counter()
    unidade = {}                                      # índice da pessoa → (unidade, chefes)
    doou_a = {}                                       # índice da pessoa → {chaves de candidato}
    for i, (org, p) in enumerate(pessoas):
        ch, un = chefe_de(org, p)
        if ch:
            unidade[i] = (un, tuple(ch))
        nn = nome(p.get("nome"))
        doas = por_doador.get(nn) or []
        if not doas:
            continue
        mc = p.get("_cpf6")
        if mc:
            doas = [x for x in doas if x[3] == mc]
            forca = "forte: nome completo + 6 dígitos do CPF"
            if not doas:
                n["mesmoNomeCpfDiferente"] += 1
                continue
        elif freq[nn] > 1 or len(cpfs[nn]) > 1:
            n["naoVerificadoHomonimo"] += 1
            continue
        else:
            forca = "fraco: só nome completo único"
        doou_a[i] = {k for k, *_ in doas}
        itens = []
        for k, v, anos, _c6 in doas:
            c = cands[k]
            orgs_k = ag_de.get(k, set())
            itens.append({"candidato": c["nome"], "urna": c.get("urna"), "cargo": c.get("cargo"), "eleicao": anos, "valor": round(v, 2),
                          "a_chefe": k in ch, "b_mesmoOrgao": org in orgs_k,
                          "c_outroLadoDePar": sorted(rotulo.get(o, o) for o in orgs_k & outro.get(org, set()))})
        caso = {"comissionado": p.get("nome"), "orgao": rotulo.get(org, org), "cargo": p.get("cargo"), "unidade": un,
                "casamento": forca, "doacoes": sorted(itens, key=lambda x: -x["valor"])}
        caso["a"] = any(x["a_chefe"] for x in itens)
        caso["b"] = any(x["b_mesmoOrgao"] for x in itens)
        caso["c"] = any(x["c_outroLadoDePar"] for x in itens)
        casos.append(caso)
        n["comissionadosDoadores"] += 1
        n["forte" if mc else "fraco"] += 1
        n["a_doouAoChefe"] += caso["a"]
        n["b_doouAAgenteDoMesmoOrgao"] += caso["b"]
        n["c_doouAAgenteDoOutroLado"] += caso["c"]
    # agregado por gabinete/órgão com chefe eleito + linha de base (permutação da unidade entre os comissionados com chefe)
    idx = sorted(unidade)
    tam = Counter(unidade[i][0] for i in idx)
    chefes_un = {unidade[i][0]: unidade[i][1] for i in idx}
    obs = Counter(unidade[i][0] for i in idx if doou_a.get(i, set()) & set(unidade[i][1]))
    rnd, labels = random.Random(semente), [unidade[i][0] for i in idx]
    soma, acima = Counter(), Counter()
    doadores_idx = [i for i in idx if i in doou_a]
    for _ in range(rodadas):
        rnd.shuffle(labels)
        m = dict(zip(idx, labels))
        c = Counter(m[i] for i in doadores_idx if doou_a[i] & set(chefes_un[m[i]]))
        for u in tam:
            soma[u] += c[u]
            acima[u] += c[u] >= obs[u]
    from pf_nepotismo import limiar_bonferroni
    testadas = [u for u in tam if obs[u]]
    lim = limiar_bonferroni(len(testadas))
    agregado = []
    for u in sorted(tam, key=lambda u: (-obs[u], u)):
        esp = soma[u] / rodadas if rodadas else 0
        p_ = round((1 + acima[u]) / (1 + rodadas), 4)
        agregado.append({"unidade": u, "comissionados": tam[u], "doadoresAoChefe": obs[u],
                         "percentual": round(100 * obs[u] / tam[u], 2) if tam[u] else 0, "esperado": round(esp, 2),
                         "p": p_ if obs[u] else None, "limiarBonferroni": round(lim, 5),
                         "acimaDoAcaso": bool(obs[u] and p_ < lim and (esp == 0 or obs[u] >= 3 * esp))})
    n["unidadesComChefeEleito"] = len(tam)
    n["comissionadosComChefeEleito"] = len(idx)
    n["candidatos"] = len(cands)
    n["doacoesPessoaFisica"] = sum(len(c["doacoes"]) for c in cands.values())
    n["doacoesComCpfParcial"] = sum(1 for c in cands.values() for x in c["doacoes"] if x[3])
    casos.sort(key=lambda c: (not c["a"], not c["c"], not c["b"], -sum(x["valor"] for x in c["doacoes"])))
    return casos, agregado, dict(n)
