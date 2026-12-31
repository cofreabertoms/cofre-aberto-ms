#!/usr/bin/env python3
"""Nomeações cruzadas — pontuação v2, triângulos, retrato mensal e cobertura (pedido do dono em 30/12/2026; só fila privada).

Separa dois indícios que antes saíam somados numa "força" só:
* indício de PARENTESCO (por ligação): peso pela raridade do sobrenome nas nossas bases (−log10 da maior frequência nas
  duas amostras locais; 3 = 0,1%, 4 = 0,01%) e se há parentesco confirmado em fonte oficial (arquivo privado da fila,
  preenchido à mão a partir de documento oficial — nunca rede social nem árvore genealógica).
* indício de TROCA (por par de órgãos): reciprocidade, janela entre as nomeações dos dois lados (90, 180 e 365 dias) e
  autoria dos atos (quem assinou), verificada no PDF do Diário.

Níveis (v2):
* alto   — recíproco + nomeações dos dois lados com até 365 dias entre si + autoria verificada nos dois lados +
           parentesco confirmado em fonte oficial nos dois lados + acima do acaso (Bonferroni) + base estável.
* médio  — recíproco + sobrenome raro (≤0,1%) nos dois sentidos + pelo menos um fator além do sobrenome (datas até
           365 dias, autoria verificada em um lado ou p nominal < 0,05). Sem data ou sem autoria nunca passa de médio.
* baixo  — o resto: sobrenome igual, sozinho, é sempre baixo (mesmo recíproco).
* cargo político (Tema 1000 do STF, sem conclusão confirmada) — ligações cujo nomeado ocupa cargo político
  (secretário municipal/estadual, adjunto, executivo, subsecretário) saem da conta e ficam em categoria separada.
* concursado sem função ou cargo em comissão já fica fora na leitura das bases (regra de vínculo de 28/12/2026).

Nada aqui afirma parentesco. Nenhum CPF é lido ou gravado.
"""
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date

POLITICO = re.compile(r"SECRET[AÁ]RI[OA][\s-]+(MUNICIPAL|DE\s+ESTADO|ESTADUAL|ADJUNT[OA]|EXECUTIV[OA]|ESPECIAL|EXTRAORDIN)|"
                      r"SUBSECRET[AÁ]RI|\bSECRET[AÁ]RI[OA]\s+D[EOA]S?\s+(?!GABINETE|COMISS|MESA|PARLAMENT|APOIO|SESS|EXPEDIENTE|ADMINISTRATIV[OA]\b)|"
                      r"\bMINISTR[OA]\b|\bSEC\.?\s*MUN", re.I)
JANELAS = (90, 180, 365)
RARO = 3.0          # −log10(0,1%)
VERIFICADA = "verificada no PDF"


def _norm(t):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()).strip()


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def cargo_politico(cargo):
    return bool(POLITICO.search(str(cargo or "")))


def _data_lig(x):
    return _d(x.get("dataNomeacao")) or _d((x.get("ato") or {}).get("data"))


def peso_parentesco(x):
    r = x.get("raridade")
    if r is None:   # rodada antiga sem o número: regra antiga (raro ≈ 0,1%; composto abaixo)
        return RARO if x.get("regra") == "raro" else RARO - 0.5
    return float(r)


def confirmado(x, confirmados):
    """Parentesco confirmado em fonte oficial: par (nomeado, agente) presente no arquivo privado `confirmados`."""
    return (_norm(x.get("comissionado")), _norm(x.get("agente"))) in confirmados


def carregar_confirmados(dado):
    """[{comissionado, agente, fonteOficial}] → {(nome, nome)}; entrada sem fonte oficial é ignorada."""
    out = set()
    for c in (dado or {}).get("confirmados") or []:
        if c.get("fonteOficial") and c.get("comissionado") and c.get("agente"):
            out.add((_norm(c["comissionado"]), _norm(c["agente"])))
    return out


def janela(ab, ba):
    """Menor distância em dias entre uma nomeação de A←B e uma de B←A; None sem data dos dois lados."""
    da = [d for d in map(_data_lig, ab) if d]
    db = [d for d in map(_data_lig, ba) if d]
    if not da or not db:
        return None
    return min(abs((x - y).days) for x in da for y in db)


def faixa(dias):
    if dias is None:
        return "sem data"
    for j in JANELAS:
        if dias <= j:
            return f"≤{j} dias"
    return ">365 dias"


def autoria_lado(lst):
    if any((x.get("ato") or {}).get("autoriaSituacao") == VERIFICADA for x in lst):
        return "verificada"
    if any((x.get("ato") or {}).get("autoria") for x in lst):
        return "inferida (não verificada)"
    return "sem ato no Diário"


def _assinante_casa(lst, outros):
    """O assinante verificado de um lado tem o mesmo nome de um agente do outro sentido (quem nomeia é quem tem o parente lá)."""
    agentes = {_norm(x.get("agente")) for x in outros}
    for x in lst:
        a = x.get("ato") or {}
        if a.get("autoriaSituacao") == VERIFICADA and _norm(re.sub(r"\s*\(.*", "", a.get("autoria") or "")) in agentes:
            return True
    return False


def nivel_v2(ab, ba, confirmados, acaso=None, instavel=False):
    """Classifica um conjunto recíproco (ab = ligações A←B, ba = B←A). Devolve (nível, detalhes)."""
    dias = janela(ab, ba)
    aut_a, aut_b = autoria_lado(ab), autoria_lado(ba)
    raro_a, raro_b = max(map(peso_parentesco, ab)), max(map(peso_parentesco, ba))
    conf_a, conf_b = any(confirmado(x, confirmados) for x in ab), any(confirmado(x, confirmados) for x in ba)
    p = (acaso or {}).get("p")
    bonf = bool((acaso or {}).get("passaBonferroni"))
    extra = [f for f, ok in (("datas até 365 dias", dias is not None and dias <= 365),
                             ("autoria verificada", "verificada" in (aut_a, aut_b)),
                             ("p nominal < 0,05", p is not None and p < 0.05)) if ok]
    det = {"indicioParentesco": {"pesoRaridadeAparaB": round(raro_a, 2), "pesoRaridadeBparaA": round(raro_b, 2),
                                 "raroNosDoisSentidos": raro_a >= RARO and raro_b >= RARO,
                                 "confirmadoFonteOficial": {"AparaB": conf_a, "BparaA": conf_b}},
           "indicioTroca": {"reciproco": True, "diasEntreNomeacoes": dias, "janela": faixa(dias),
                            "janelasTestadas": {str(j): dias is not None and dias <= j for j in JANELAS},
                            "autoriaAparaB": aut_a, "autoriaBparaA": aut_b,
                            "assinanteCasaComAgente": _assinante_casa(ab, ba) or _assinante_casa(ba, ab),
                            "pNominal": p, "passaBonferroni": bonf},
           "fatoresAlemDoSobrenome": extra}
    if instavel:
        return "não verificado", {**det, "motivo": "base instável"}
    if (dias is not None and dias <= 365 and aut_a == aut_b == "verificada" and conf_a and conf_b and bonf):
        return "alto", det
    falta = [m for m, ok in (("data dos dois lados até 365 dias", dias is not None and dias <= 365),
                             ("autoria verificada nos dois lados", aut_a == aut_b == "verificada"),
                             ("parentesco confirmado em fonte oficial", conf_a and conf_b),
                             ("acima do acaso (Bonferroni)", bonf)) if not ok]
    det["faltaParaAlto"] = falta
    if det["indicioParentesco"]["raroNosDoisSentidos"] and extra:
        return "médio", det
    det["motivoBaixo"] = ("sobrenome igual, sozinho" if not extra else "sobrenome não é raro nos dois sentidos")
    return "baixo", det


def classificar_v2(pares, confirmados=frozenset()):
    """Reclassifica os pares recíprocos; guarda o nível antigo. Tira as ligações de cargo político (categoria à parte).
    Devolve (pares, politicos)."""
    politicos = []
    for p in pares:
        p.setdefault("nivelAnterior", p.get("nivel"))
        ab_all, ba_all = p.get("ligacoesAparaB") or [], p.get("ligacoesBparaA") or []
        ab = [x for x in ab_all if not cargo_politico(x.get("cargo"))]
        ba = [x for x in ba_all if not cargo_politico(x.get("cargo"))]
        pol = [x for x in ab_all + ba_all if cargo_politico(x.get("cargo"))]
        if pol:
            politicos.append({"orgaoA": p["orgaoA"], "orgaoB": p["orgaoB"], "ligacoes": pol,
                              "categoria": "cargo político — Tema 1000 do STF sem conclusão confirmada"})
        if not (ab and ba):
            p["nivel"] = "cargo político (Tema 1000)"
            p["v2"] = {"motivo": "sem as ligações de cargo político o par deixa de ser recíproco"}
            continue
        nv, det = nivel_v2(ab, ba, confirmados, p.get("acaso"), p.get("baseInstavel"))
        p["nivel"], p["v2"] = nv, det
        p["textoPublicoProposto"] = (f"sinal de atenção · nível {nv}: nomeações recíprocas entre {p['orgaoA']} e {p['orgaoB']} "
                                     "com sobrenome em comum (nada afirma parentesco)")
    return pares, politicos


def triangulos(ligacoes, confirmados=frozenset(), recip=frozenset()):
    """Ciclos de 3 órgãos: agente de X com sobrenome num comissionado de Y, de Y em Z e de Z em X.
    `ligacoes` = lista plana com orgaoComissionado/orgaoAgente. Mesma regra de nível; sem linha de base do acaso para
    ciclos, nenhum triângulo passa de médio. `recip` = pares já recíprocos (o triângulo que os contém fica marcado)."""
    arestas = defaultdict(list)                     # (X agente, Y comissionado) → ligações
    for x in ligacoes:
        if cargo_politico(x.get("cargo")):
            continue
        arestas[(x["orgaoAgente"], x["orgaoComissionado"])].append(x)
    saida = defaultdict(set)
    for (x, y) in arestas:
        saida[x].add(y)
    vistos, out = set(), []
    for x in sorted(saida):
        for y in sorted(saida[x]):
            for z in sorted(saida.get(y, ())):
                if z in (x, y) or x not in saida.get(z, ()):
                    continue
                ciclo = (x, y, z)
                k = min(ciclo[i:] + ciclo[:i] for i in range(3))
                if k in vistos:
                    continue
                vistos.add(k)
                a, b, c = k
                lados = [arestas[(a, b)], arestas[(b, c)], arestas[(c, a)]]
                dias = [janela(lados[i], lados[(i + 1) % 3]) for i in range(3)]
                aut = [autoria_lado(l) for l in lados]
                raro = [max(map(peso_parentesco, l)) for l in lados]
                conf = [any(confirmado(q, confirmados) for q in l) for l in lados]
                extra = [f for f, ok in (("datas até 365 dias", all(d is not None and d <= 365 for d in dias)),
                                         ("autoria verificada", "verificada" in aut)) if ok]
                nv = "médio" if all(r >= RARO for r in raro) and extra else "baixo"
                out.append({"ciclo": f"{a} → {b} → {c} → {a}", "orgaos": [a, b, c], "nivel": nv,
                            "contemParReciproco": any(frozenset(p) in recip for p in ((a, b), (b, c), (c, a))),
                            "diasEntreNomeacoes": dias, "autoria": aut, "pesoRaridade": [round(r, 2) for r in raro],
                            "confirmadoFonteOficial": conf, "fatoresAlemDoSobrenome": extra,
                            "teto": "médio (sem linha de base do acaso para ciclos de 3)",
                            "ligacoes": [l[:5] for l in lados]})
    return out


def contagem(pares, campo="nivel"):
    return dict(Counter(p.get(campo) for p in pares))


# ------------------------------------------------------------------ retrato mensal (sem CPF)
def retrato(com, ag, rotulo):
    """{órgão: [{nome, cargo, papel}]} — comissionados/funções e agentes; sem CPF, sem matrícula."""
    out = {}
    for papel, base in (("comissionado/função", com), ("agente", ag)):
        for org, lst in base.items():
            out.setdefault(rotulo.get(org, org), []).extend(
                {"nome": x["nome"], "cargo": x.get("cargo"), "papel": papel} for x in lst)
    for org in out:
        out[org].sort(key=lambda x: (x["papel"], _norm(x["nome"])))
    return out


def diferenca(antes, agora):
    """Entradas, saídas e mudanças de órgão entre dois retratos (pelo nome completo; homônimo = não verificado)."""
    def mapa(r):
        m = defaultdict(set)
        for org, lst in (r or {}).items():
            for x in lst:
                if x.get("papel", "").startswith("comissionado"):
                    m[_norm(x["nome"])].add(org)
        return m
    a, b = mapa(antes), mapa(agora)
    nomes = {}
    for org, lst in (agora or {}).items():
        for x in lst:
            nomes.setdefault(_norm(x["nome"]), x["nome"])
    for org, lst in (antes or {}).items():
        for x in lst:
            nomes.setdefault(_norm(x["nome"]), x["nome"])
    entradas = [{"nome": nomes[n], "orgaos": sorted(b[n])} for n in sorted(set(b) - set(a))]
    saidas = [{"nome": nomes[n], "orgaos": sorted(a[n])} for n in sorted(set(a) - set(b))]
    mud = [{"nome": nomes[n], "de": sorted(a[n] - b[n]), "para": sorted(b[n] - a[n]),
            "homonimoPossivel": len(a[n]) > 1 or len(b[n]) > 1}
           for n in sorted(set(a) & set(b)) if a[n] != b[n]]
    porOrgao = defaultdict(lambda: {"entradas": 0, "saidas": 0})
    for e in entradas:
        for o in e["orgaos"]:
            porOrgao[o]["entradas"] += 1
    for s in saidas:
        for o in s["orgaos"]:
            porOrgao[o]["saidas"] += 1
    return {"entradas": entradas, "saidas": saidas, "mudancasDeOrgao": mud,
            "contagens": {"entradas": len(entradas), "saidas": len(saidas), "mudancasDeOrgao": len(mud),
                          "porOrgao": dict(porOrgao)}}


# ------------------------------------------------------------------ cobertura de data e autoria por órgão
def cobertura(com, rotulo, nomeacoes, atos_idx, verificados, nome_completo):
    """Por órgão: comissionados, % com data de nomeação, % com ato no Diário, % com autoria inferida e verificada.
    `verificados` = {nome normalizado (_norm)} cujo ato teve a autoria verificada no PDF nesta rodada."""
    out = {}
    for org, lst in com.items():
        n = len(lst)
        dat = ato = inf = ver = 0
        for c in lst:
            nc = nome_completo(c["nome"])
            atos = [a for a in atos_idx.get(nc) or [] if a.get("tipo") == "nomeação/designação"]
            dat += bool(c.get("desde") or nc in nomeacoes or any(a.get("data") for a in atos))
            ato += bool(atos)
            inf += any(a.get("autoria") for a in atos)
            ver += _norm(c["nome"]) in verificados
        pct = lambda k: round(100 * k / n, 1) if n else 0.0
        out[rotulo.get(org, org)] = {"comissionados": n, "comData": dat, "pctData": pct(dat), "comAto": ato, "pctAto": pct(ato),
                                     "autoriaInferida": inf, "autoriaVerificada": ver, "pctAutoriaVerificada": pct(ver)}
    return out


def verificar_autorias(pares, verificar, limite=200):
    """Verifica no PDF a autoria dos atos ligados aos pares (no máximo `limite` páginas, 1 acesso a cada 5 s).
    `verificar` = pf_atos.verificar_autoria. Devolve {nome completo normalizado do nomeado verificado}."""
    cache, feitos, ok = {}, 0, set()
    for p in pares:
        for x in (p.get("ligacoesAparaB") or []) + (p.get("ligacoesBparaA") or []):
            for campo in ("ato", "atoAgente"):
                a = x.get(campo)
                if not a or not a.get("link") or a.get("autoriaSituacao") == VERIFICADA:
                    continue
                k = (a["link"], _norm(x["comissionado"] if campo == "ato" else x["agente"]))
                if k not in cache:
                    if feitos >= limite:
                        continue
                    feitos += 1
                    cache[k] = verificar({**a, "nome": x["comissionado"] if campo == "ato" else x["agente"]})
                novo = cache[k]
                x[campo] = {kk: novo.get(kk) for kk in a}
                if novo.get("autoriaSituacao") == VERIFICADA and campo == "ato":
                    ok.add(_norm(x["comissionado"]))
    return ok, feitos
