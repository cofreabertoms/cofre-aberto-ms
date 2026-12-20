"""
Cofre Aberto MS — ângulos do Instagram (28/11/2026): de 3 a 5 por base, cada um com um número principal próprio.

Regra do dono: nada repetido em 7 dias — nem o mesmo tema (mesmo com ângulo diferente), nem nenhum número do post
(o principal e os da legenda). E a mesma combinação base + ângulo com o mesmo número principal de um post anterior
não volta nunca: número inalterado é o mesmo post de novo (foi o caso do TJMS com 215 pessoas, repetido em
19/12/2026, 16 dias depois da primeira vez). O rodízio escolhe a combinação base + ângulo usada há mais tempo
(nunca usada primeiro); sem combinação nova, o horário fica sem post (e sem story). Só entram bases com o ICP
liberado ("confere"), pela mesma regra de antes (tema_liberado).
Cada ângulo devolve o post no formato de gerar_posts_instagram.py (capa, lista, final, legenda) ou None sem dados.
"""
import re
from collections import Counter, defaultdict

_MULT = {"mil": 1e3, "milhão": 1e6, "milhões": 1e6, "bilhão": 1e9, "bilhões": 1e9}
_UNID = r"pessoas|obras|shows|dias|processos|contratos|entidades|cidades"


def numeros(texto):
    """Números de um texto como (valor, unidade): "R$ 1.500.000" e "R$ 1,5 milhão" são o mesmo (1.500.000, "R$");
    "215 pessoas" → (215, "pessoas"); "54% feita" → (54, "%")."""
    out, t = [], str(texto or "")
    for m in re.finditer(r"R\$\s*([\d.]+(?:,\d+)?)(?:\s*(mil|milhão|milhões|bilhão|bilhões)\b)?", t):
        v = float(m.group(1).replace(".", "").replace(",", "."))
        out.append((round(v * _MULT.get(m.group(2) or "", 1), 2), "R$"))
    for m in re.finditer(rf"(?<![\d.,$])(\d[\d.]*)\s+({_UNID})\b", t):
        out.append((float(m.group(1).replace(".", "")), m.group(2)))
    for m in re.finditer(r"(\d+(?:,\d+)?)%", t):
        out.append((float(m.group(1).replace(",", ".")), "%"))
    return out


def mesmo_numero(a, b):
    """Mesma unidade e diferença de até 0,5% (um valor arredondado na legenda conta como o mesmo número)."""
    return a[1] == b[1] and abs(a[0] - b[0]) <= 0.005 * max(abs(a[0]), abs(b[0]), 1)


# número mínimo do ângulo (pedido de 28/11/2026): abaixo disso o número é fraco e o ângulo é pulado naquele dia.
# Valores em R$: pelo menos R$ 100 mil. Contagens: o mínimo da tabela (padrão 5). "%" é o máximo executado.
MINIMO_RS = 100000
MINIMO = {("obras", "cidade com mais obras atrasadas"): 5, ("obras", "obra com mais dias de atraso"): 90,
          ("obras", "prazo vencido e pouco executado"): ("max%", 50), ("shows", "mês com mais shows"): 50,
          ("supersalarios", "órgão com mais líquidos acima do teto"): 10, ("supersalarios", "pessoas acima do teto"): 10,
          ("contratos-cg", "modalidades de compra"): 50}


def fraco(tema, angulo, numero):
    """Motivo se o número principal for fraco para o ângulo; None se passa."""
    ns = numeros(numero)
    if not ns:
        return None
    v, u = ns[0]
    regra = MINIMO.get((tema, angulo))
    if isinstance(regra, tuple):
        return f"{numero} executado (o máximo para este ângulo é {regra[1]}%)" if v > regra[1] else None
    if u == "R$":
        return f"{numero} (mínimo R$ 100 mil)" if v < MINIMO_RS else None
    m = regra or 5
    return f"{numero} (mínimo {m} {u})" if v < m else None


def montar(g):
    """g = o módulo gerar_posts_instagram (carregar, brl, curto, mil, titulo_nome). Devolve [(tema, angulo, rotulo, fn)]."""
    C, brl, curto, mil, tn = g.carregar, g.brl, g.curto, g.mil, g.titulo_nome
    MES = "jan fev mar abr mai jun jul ago set out nov dez".split()

    def post(tema, kicker, titulo, numero, rotulo, lista_titulo, lista, fonte, aba, nota, legenda):
        return {"tema": tema, "kicker": kicker, "titulo": titulo, "numero": numero, "rotulo": rotulo, "lista_titulo": lista_titulo,
                "lista": lista[:5], "fonte": fonte, "aba": aba, "nota": nota, "legenda": legenda}

    # ── Shows ──
    F_SH = "Portal Nacional de Contratações Públicas (PNCP), contratações por inexigibilidade"
    N_SH = "Contratar artista sem licitação é permitido por lei (inexigibilidade). O que mostramos é quanto foi pago, a quem e para qual evento."

    def sh_total():
        return g.t_shows(0)

    def sh_maior():
        d = C("shows.json"); s = sorted([x for x in d.get("shows") or [] if x.get("artista")], key=lambda x: -x["valor"])
        if not s:
            return None
        x = s[0]
        return post("shows", "SHOWS COM DINHEIRO PÚBLICO", f"O maior cachê pago em MS em {d['ano']}", brl(x["valor"]),
                    f"para {tn(x['artista'])}, em {x.get('cidade') or 'MS'} ({tn(x.get('evento') or 'show')})", "Os 5 maiores cachês do ano",
                    [(tn(y["artista"]), f"{y.get('cidade') or ''} · {tn(y.get('evento') or '')}".strip(" ·"), brl(y["valor"])) for y in s],
                    F_SH, "shows", N_SH, f"O maior cachê pago por um órgão público de MS em {d['ano']}: {brl(x['valor'])} para {tn(x['artista'])}, "
                    f"em {x.get('cidade') or 'MS'}.\n\nNo site estão todos os shows, com o contrato de cada um.")

    def sh_cidade():
        d = C("shows.json"); r = [x for x in d.get("ranking") or [] if x.get("esfera") != "E"]
        if not r:
            return None
        x = r[0]
        return post("shows", "SHOWS COM DINHEIRO PÚBLICO", f"A cidade de MS que mais gastou com shows em {d['ano']}", curto(x["valor"]),
                    f"pagos por {x['nome']} em {mil(x['shows'])} shows", "As 5 cidades que mais gastaram",
                    [(y["nome"], f"{mil(y['shows'])} shows" + (f" · {brl(y['porHabitante'], True)} por habitante" if y.get("porHabitante") else ""), curto(y["valor"])) for y in r],
                    F_SH, "shows", N_SH, f"{x['nome']} foi a cidade de MS que mais gastou com shows em {d['ano']}: {curto(x['valor'])} em {mil(x['shows'])} contratações.\n\n"
                    "No site está o gasto de cada cidade, por habitante.")

    def sh_artista():
        d = C("shows.json"); r = sorted([x for x in d.get("artistasEmVariosOrgaos") or [] if x["maior"] > x["menor"]], key=lambda x: -(x["maior"] - x["menor"]))
        if not r:
            return None
        x = r[0]
        return post("shows", "SHOWS COM DINHEIRO PÚBLICO", "O mesmo artista, preços diferentes", curto(x["maior"] - x["menor"]),
                    f"de diferença entre o maior ({brl(x['maior'])}) e o menor ({brl(x['menor'])}) cachê de {tn(x['artista'])} em MS",
                    "Maior e menor cachê do mesmo artista", [(tn(y["artista"]), f"menor {brl(y['menor'])} · {y['contratacoes']} contratos", brl(y["maior"])) for y in r],
                    F_SH, "shows", "Data, duração e o que está incluído (estrutura, transporte) mudam o preço; a diferença é um ponto para perguntar, não prova de irregularidade.",
                    f"{tn(x['artista'])} foi contratado {x['contratacoes']} vezes por órgãos de MS; o cachê variou de {brl(x['menor'])} a {brl(x['maior'])}.\n\n"
                    "No site está o contrato de cada show.")

    def sh_mes():
        d = C("shows.json"); c, v = Counter(), Counter()
        for x in d.get("shows") or []:
            m = str(x.get("dataShow") or "")[:7]
            if len(m) == 7:
                c[m] += 1; v[m] += x["valor"]
        if not c:
            return None
        top = c.most_common()
        m = top[0][0]
        nome = lambda k: f"{MES[int(k[5:]) - 1]}/{k[:4]}"
        return post("shows", "SHOWS COM DINHEIRO PÚBLICO", f"O mês com mais shows pagos em MS em {d['ano']}", f"{mil(top[0][1])} shows",
                    f"em {nome(m)}, somando {curto(v[m])} em cachês", "Os 5 meses com mais shows",
                    [(nome(k), curto(v[k]), f"{mil(n)} shows") for k, n in top], F_SH, "shows", N_SH,
                    f"{nome(m).capitalize()} foi o mês com mais shows pagos por órgãos de MS em {d['ano']}: {mil(top[0][1])} contratações, {curto(v[m])} em cachês.")

    # ── Obras ──
    F_OB = "Portal da Transparência do Estado de MS, contratos de obras (prazo, aditivos e % executado)"
    N_OB = "Usamos o % executado e as datas que o próprio Estado publica. Atraso pode ter motivo técnico; vale cobrar a explicação."

    def obras_lista():
        return [o for o in (C("obras.json").get("obras") or []) if {"paralisada", "vencida"} & set(o.get("marcas") or [])]

    def cid(o):
        return (o.get("municipios") or "MS").split(",")[0].replace("/MS", "")

    def ob_total():
        return g.t_obras(0)

    def ob_atraso():
        ob = sorted([o for o in obras_lista() if o.get("diasVencida")], key=lambda o: -o["diasVencida"])
        if not ob:
            return None
        o = ob[0]
        return post("obras", "OBRAS ATRASADAS", "A obra do Governo de MS com o prazo vencido há mais tempo", f"{mil(o['diasVencida'])} dias",
                    f"de atraso: {o['objeto'].capitalize()[:90]} ({cid(o)}), {o.get('executado') or 0:.0f}% feita", "As 5 com mais dias de atraso",
                    [(x["objeto"].capitalize(), f"{cid(x)} · {x.get('executado') or 0:.0f}% feita", f"{mil(x['diasVencida'])} dias") for x in ob], F_OB, "obras", N_OB,
                    f"Uma obra do Governo de MS em {cid(o)} está com o prazo vencido há {mil(o['diasVencida'])} dias e {o.get('executado') or 0:.0f}% feita.\n\n"
                    "No site estão todas as obras atrasadas, com empresa e prazo.")

    def ob_cidade():
        c, v = Counter(), Counter()
        for o in obras_lista():
            c[cid(o)] += 1; v[cid(o)] += o.get("valor") or 0
        if not c:
            return None
        top = sorted(c, key=lambda k: (-c[k], -v[k]))
        k = top[0]
        return post("obras", "OBRAS ATRASADAS", "A cidade de MS com mais obras do Estado atrasadas ou paradas", f"{mil(c[k])} obras",
                    f"em {k}, somando {curto(v[k])} em contratos", "As 5 cidades com mais obras atrasadas",
                    [(x, curto(v[x]), f"{mil(c[x])} obras") for x in top], F_OB, "obras", N_OB,
                    f"{k} é a cidade de MS com mais obras do Governo do Estado paradas ou com prazo vencido: {mil(c[k])}, somando {curto(v[k])}.")

    def ob_executado():
        ob = sorted([o for o in obras_lista() if "vencida" in (o.get("marcas") or []) and (o.get("valor") or 0) >= 1e6], key=lambda o: o.get("executado") or 0)
        if not ob:
            return None
        o = ob[0]
        return post("obras", "OBRAS ATRASADAS", "Prazo vencido e quase nada feito", f"{o.get('executado') or 0:.0f}% feita",
                    f"{o['objeto'].capitalize()[:90]} ({cid(o)}), contrato de {curto(o['valor'])}", "Obras de R$ 1 mi ou mais com o prazo vencido e menos executadas",
                    [(x["objeto"].capitalize(), f"{cid(x)} · {curto(x['valor'])}", f"{x.get('executado') or 0:.0f}%") for x in ob], F_OB, "obras", N_OB,
                    f"Uma obra de {curto(o['valor'])} do Governo de MS em {cid(o)} passou do prazo com {o.get('executado') or 0:.0f}% executado, segundo o próprio Estado.")

    # ── Publicidade ──
    N_PU = "Publicidade de governo é permitida por lei e deve ter caráter informativo. Mostramos quanto foi pago e a quem."
    F_PU = "Portal da Transparência do Estado de MS e SIG-Transparência da Prefeitura de Campo Grande"

    def pu_total():
        return g.t_publicidade(0)

    def pu_agencia():
        d = C("publicidade.json"); ag = d.get("agencias") or []
        if not ag:
            return None
        a = ag[0]
        return post("publicidade", "PUBLICIDADE", f"A agência que mais recebeu do Governo de MS e da Prefeitura de CG em {d['ano']}", curto(a["total"]),
                    f"pagos a {tn(a['nome'])}", "As 5 agências que mais receberam",
                    [(tn(x["nome"]), f"Estado {curto(x['estado'])} · Prefeitura {curto(x['prefeitura'])}", curto(x["total"])) for x in ag], F_PU, "publicidade", N_PU,
                    f"{tn(a['nome'])} recebeu {curto(a['total'])} do Governo de MS e da Prefeitura de Campo Grande em publicidade em {d['ano']}.")

    def pu_prefeitura():
        d = C("publicidade.json"); p_ = d.get("prefeitura") or {}
        ag = sorted([a for a in d.get("agencias") or [] if a.get("prefeitura")], key=lambda a: -a["prefeitura"])
        if not ag:
            return None
        return post("publicidade", "PUBLICIDADE", f"Quanto a Prefeitura de Campo Grande pagou em propaganda em {d['ano']}", curto(p_["total"]),
                    f"pagos a agências de publicidade pela Prefeitura de CG", "As agências que mais receberam da Prefeitura",
                    [(tn(a["nome"]), "Prefeitura de CG", curto(a["prefeitura"])) for a in ag], F_PU, "publicidade", N_PU,
                    f"A Prefeitura de Campo Grande pagou {curto(p_['total'])} a agências de publicidade em {d['ano']}. A que mais recebeu: {tn(ag[0]['nome'])}.")

    # ── Entidades ──
    F_EN = "Portal da Transparência do Estado de MS, SIG-Transparência da Prefeitura de CG, emendas (CGU) e cadastro da Receita Federal"
    N_EN = "Boa parte desse dinheiro paga hospitais e serviços de saúde e assistência. No site está quanto cada entidade recebeu e de quem."

    def en_total():
        return g.t_entidades(0)

    def en_area():
        d = C("entidades.json"); v, c = Counter(), Counter()
        for e in d.get("entidades") or []:
            v[e.get("area") or "Outras"] += e["total"]; c[e.get("area") or "Outras"] += 1
        if not v:
            return None
        top = v.most_common()
        return post("entidades", "ONGS E ENTIDADES", f"Para que área vai o dinheiro público das entidades de MS em {d['ano']}", curto(top[0][1]),
                    f"para entidades de {top[0][0].lower()} ({mil(c[top[0][0]])} entidades)", "As 5 áreas que mais receberam",
                    [(a, f"{mil(c[a])} entidades", curto(x)) for a, x in top], F_EN, "entidades", N_EN,
                    f"Das entidades sem fins lucrativos que receberam dinheiro público em MS em {d['ano']}, as de {top[0][0].lower()} ficaram com {curto(top[0][1])}.")

    def en_municipio():
        d = C("entidades.json"); v, c = Counter(), Counter()
        for e in d.get("entidades") or []:
            k = tn(e.get("municipio") or "—"); v[k] += e["total"]; c[k] += 1
        top = [x for x in v.most_common() if x[0] != "—"]
        if not top:
            return None
        return post("entidades", "ONGS E ENTIDADES", f"A cidade com as entidades que mais receberam dinheiro público em {d['ano']}", curto(top[0][1]),
                    f"para {mil(c[top[0][0]])} entidades com sede em {top[0][0]}", "As 5 cidades",
                    [(a, f"{mil(c[a])} entidades", curto(x)) for a, x in top], F_EN, "entidades", N_EN,
                    f"Entidades sem fins lucrativos com sede em {top[0][0]} receberam {curto(top[0][1])} de dinheiro público em {d['ano']}.")

    # ── Emendas ──
    F_EM, N_EM = "Portal da Transparência do Governo Federal (CGU), emendas parlamentares pagas", "No site está quem mandou cada emenda, para qual cidade e quem recebeu o dinheiro."

    def em_municipio():
        return g.t_emendas(0)

    def em_parlamentar():
        d = C("emendas_municipios.json"); a = sorted([x for x in d.get("autores") or [] if x.get("atual")], key=lambda x: -(x.get("totalMS") or 0))
        if not a:
            return None
        x = a[0]
        return post("emendas", "EMENDAS PARLAMENTARES", f"O parlamentar de MS que mais mandou emendas pagas em {d['ano']}", curto(x["totalMS"]),
                    f"em emendas de {x['autor']} ({x.get('partido') or ''}) pagas para MS", "Os 5 que mais mandaram",
                    [(y["autor"], f"{y.get('cargo') or ''} · {y.get('partido') or ''}".strip(" ·"), curto(y["totalMS"])) for y in a], F_EM, "emendas", N_EM,
                    f"{x['autor']} foi o parlamentar de MS com mais emendas pagas para o estado em {d['ano']}: {curto(x['totalMS'])}.")

    def em_tipo():
        d = C("emendas_municipios.json"); v = Counter()
        for m in d.get("municipios") or []:
            for t in m.get("tipos") or []:
                v[t["tipo"]] += t["valor"]
        if not v:
            return None
        top = v.most_common()
        return post("emendas", "EMENDAS PARLAMENTARES", f"Que tipo de emenda mais levou dinheiro para as cidades de MS em {d['ano']}", curto(top[0][1]),
                    f"em emendas do tipo {top[0][0].lower()}", "Por tipo de emenda", [(t, "", curto(x)) for t, x in top], F_EM, "emendas", N_EM,
                    f"Em {d['ano']}, as emendas do tipo {top[0][0].lower()} somaram {curto(top[0][1])} pagos às cidades de MS.")

    def em_pix():
        d = C("emendas_municipios.json"); px = ((d.get("pix") or {}).get("porAno") or {}).get(str(d.get("ano"))) or {}
        mun = sorted(px.get("municipios") or [], key=lambda m: -m["valor"])
        if not mun:
            return None
        return post("emendas", "EMENDAS PIX", f"As Emendas Pix pagas às cidades de MS em {d['ano']}", curto(px.get("valor") or sum(m["valor"] for m in mun)),
                    "em transferências direto para o caixa das prefeituras, sem convênio", "As 5 cidades que mais receberam Emendas Pix",
                    [(m["municipio"], "", curto(m["valor"])) for m in mun], F_EM, "pg-municipios", "Emenda Pix é permitida por lei; por não ter convênio, é mais difícil de acompanhar.",
                    f"As cidades de MS receberam {curto(px.get('valor') or 0)} em Emendas Pix em {d['ano']}. A que mais recebeu: {mun[0]['municipio']}.")

    # ── Supersalários ──
    F_SS = "Portais da transparência do Estado, do TCE-MS e da Câmara de CG, e o DadosJusBr (TJMS e TRT24)"
    N_SS = "Parte das verbas fica fora do teto por lei (férias, indenizações e atrasados). No site está o detalhe de cada pagamento."

    def ss_total():
        return g.t_supersalarios(0)

    def ss_orgao():
        d = C("supersalarios.json"); o = sorted([x for x in d.get("orgaos") or [] if x.get("liquidoAcimaTeto")], key=lambda x: -x["liquidoAcimaTeto"])
        if not o:
            return None
        return post("supersalarios", "SUPERSALÁRIOS", "O órgão de MS com mais salários líquidos acima do teto", f"{mil(o[0]['liquidoAcimaTeto'])} pessoas",
                    f"no {o[0]['orgao']} ({o[0].get('mes') or ''}) receberam líquido acima de {brl(d['teto'])}", "Órgãos com mais líquidos acima do teto",
                    [(x["orgao"], x.get("mes") or "", f"{mil(x['liquidoAcimaTeto'])} pessoas") for x in o], F_SS, "supersalarios", N_SS,
                    f"No {o[0]['orgao']}, {mil(o[0]['liquidoAcimaTeto'])} pessoas receberam valor líquido acima do teto de {brl(d['teto'])} no mês publicado.")

    def ss_media():
        d = C("supersalarios.json"); o = sorted([x for x in d.get("orgaos") or [] if x.get("mediaBruta")], key=lambda x: -x["mediaBruta"])
        if not o:
            return None
        return post("supersalarios", "SUPERSALÁRIOS", "O órgão de MS com o maior salário bruto médio", brl(o[0]["mediaBruta"]),
                    f"de média bruta no {o[0]['orgao']} ({o[0].get('mes') or ''})", "Os 5 maiores salários brutos médios",
                    [(x["orgao"], f"{mil(x['pessoas'])} pessoas", brl(x["mediaBruta"])) for x in o], F_SS, "supersalarios", N_SS,
                    f"O {o[0]['orgao']} tem a maior média de salário bruto entre os órgãos de MS acompanhados: {brl(o[0]['mediaBruta'])}.")

    # ── Parlamentares (deputados federais, senadores, vereadores) ──
    def parl(tema, arq, chave, kicker, cargo, campo, fonte, aba, nota):
        def lst():
            d = C(arq); return d, sorted([x for x in d.get(chave) or [] if float(x.get(campo) or 0)], key=lambda x: -float(x[campo]))

        def total():
            d, l = lst()
            if not l:
                return None
            s = sum(float(x[campo]) for x in l)
            return post(tema, kicker, f"Quanto os {cargo} de MS gastaram da cota em {d['ano']}", curto(s), f"somando os {mil(len(l))} {cargo}, além do salário",
                        "Quem mais gastou", [(x["nome"], x.get("partido") or "", brl(float(x[campo]))) for x in l], fonte, aba, nota,
                        f"Os {mil(len(l))} {cargo} de MS já usaram {curto(s)} da cota parlamentar em {d['ano']}, além do salário.")

        def top():
            d, l = lst()
            if not l:
                return None
            x = l[0]
            return post(tema, kicker, f"Quem dos {cargo} de MS mais gastou da cota em {d['ano']}", brl(float(x[campo])),
                        f"de cota usada por {x['nome']} ({x.get('partido') or ''})", "O ranking", [(y["nome"], y.get("partido") or "", brl(float(y[campo]))) for y in l],
                        fonte, aba, nota, f"Entre os {cargo} de MS, quem mais usou a cota parlamentar em {d['ano']} foi {x['nome']}: {brl(float(x[campo]))}.")

        def categoria():
            d, l = lst(); v = Counter()
            for x in l:
                for c in x.get("ceapCategorias") or x.get("ceapsCategorias") or []:
                    v[c["categoria"].rstrip(".").capitalize()] += c["valor"]
            if not v:
                return None
            t = v.most_common()
            return post(tema, kicker, f"Com o que os {cargo} de MS mais gastam a cota", curto(t[0][1]), f"em {t[0][0].lower()} em {d['ano']}",
                        "Os 5 maiores tipos de gasto", [(k[:60], "", curto(x)) for k, x in t], fonte, aba, nota,
                        f"O maior gasto da cota dos {cargo} de MS em {d['ano']} é {t[0][0].lower()}: {curto(t[0][1])}.")
        return total, top, categoria

    dep = parl("deputados", "deputados_federais_ms.json", "deputados", "DEPUTADOS FEDERAIS DE MS", "deputados federais", "cotaGastaAno",
               "Câmara dos Deputados (CEAP), arquivo anual e API de dados abertos", "deputados",
               "A cota parlamentar é permitida e reembolsa despesas do mandato. No site estão as notas fiscais de cada um.")
    sen = parl("senadores", "senadores_ms.json", "senadores", "SENADORES DE MS", "senadores", "cotaGastaAno", "Senado Federal (CEAPS), dados abertos",
               "senadores", "A cota parlamentar (CEAPS) é permitida e reembolsa despesas do mandato. No site estão as notas de cada um.")

    def ve_total():
        return g.t_vereadores(0)

    # ── Contratos da Prefeitura de CG ──
    F_CT, N_CT = "SIG-Transparência da Prefeitura de Campo Grande (contratos e licitações)", "No site estão o objeto, o prazo e a empresa de cada contrato."

    def ct_fornecedor():
        d = C("prefeitura_contratos.json"); f = sorted(d.get("fornecedores") or [], key=lambda x: -x["valorContratos"])
        if not f:
            return None
        return post("contratos-cg", "PREFEITURA DE CAMPO GRANDE", f"A empresa com mais dinheiro em contratos com a Prefeitura de CG em {d['ano']}", curto(f[0]["valorContratos"]),
                    f"em {mil(f[0]['contratos'])} contratos de {tn(f[0]['nome'])}", "As 5 empresas com mais valor em contratos",
                    [(tn(x["nome"]), f"{mil(x['contratos'])} contratos", curto(x["valorContratos"])) for x in f], F_CT, "contratos-cg", N_CT,
                    f"{tn(f[0]['nome'])} tem {curto(f[0]['valorContratos'])} em {mil(f[0]['contratos'])} contratos com a Prefeitura de Campo Grande em {d['ano']}.")

    def ct_maior():
        d = C("prefeitura_contratos.json"); c = sorted([x for x in d.get("contratos") or [] if x.get("compra")], key=lambda x: -x["valor"])
        if not c:
            return None
        x = c[0]
        return post("contratos-cg", "PREFEITURA DE CAMPO GRANDE", f"O maior contrato de compra da Prefeitura de CG em {d['ano']}", curto(x["valor"]),
                    f"{(x.get('objeto') or '').capitalize()[:90]} ({tn(x['fornecedor'])})", "Os 5 maiores contratos de compra",
                    [((y.get("objeto") or "").capitalize()[:70], tn(y["fornecedor"]), curto(y["valor"])) for y in c], F_CT, "contratos-cg", N_CT,
                    f"O maior contrato de compra da Prefeitura de Campo Grande em {d['ano']} é de {curto(x['valor'])}, com {tn(x['fornecedor'])}.")

    def ct_modalidade():
        d = C("prefeitura_contratos.json"); r = d.get("resumo") or {}; m = sorted((r.get("porModalidade") or {}).items(), key=lambda kv: -kv[1])
        if not m:
            return None
        disp = (r.get("porModalidade") or {}).get("Dispensa", 0)
        return post("contratos-cg", "PREFEITURA DE CAMPO GRANDE", f"Como a Prefeitura de CG compra: licitações de {d['ano']}", f"{mil(r.get('licitacoes') or 0)} processos",
                    f"de compra publicados, {mil(disp)} deles por dispensa de licitação", "Por modalidade", [(k, "", mil(n)) for k, n in m], F_CT, "contratos-cg",
                    "Dispensa e inexigibilidade são permitidas por lei em casos definidos; no site está o processo de cada compra.",
                    f"A Prefeitura de Campo Grande publicou {mil(r.get('licitacoes') or 0)} processos de compra em {d['ano']}; {mil(disp)} por dispensa de licitação.")

    # ── Aluguéis ──
    F_AL, N_AL = "SIG-Transparência da Prefeitura de CG e PNCP (contratos de locação)", "Alugar imóvel é permitido por lei; no site estão o locador, o órgão e o valor."

    def al_prefeitura():
        d = C("alugueis.json"); p_ = d.get("prefeitura") or {}; l = sorted(p_.get("locadores") or [], key=lambda x: -(x.get("valor") or x.get("total") or 0)) if isinstance(p_.get("locadores"), list) else []
        if not p_.get("total"):
            return None
        return post("alugueis", "ALUGUÉIS", f"Quanto a Prefeitura de CG pagou de aluguel em {d['ano']}", curto(p_["total"]), "em aluguel de imóveis",
                    "Os locadores que mais receberam", [(tn(x.get("nome") or ""), "", curto(x.get("valor") or x.get("total") or 0)) for x in l] or [("Prefeitura de CG", "", curto(p_["total"]))],
                    F_AL, "alugueis", N_AL, f"A Prefeitura de Campo Grande pagou {curto(p_['total'])} em aluguel de imóveis em {d['ano']}.")

    def al_cidade():
        d = C("alugueis.json"); pc = (d.get("pncp") or {}).get("porCidade") or []
        pc = sorted(pc, key=lambda x: -(x.get("valor") or 0)) if isinstance(pc, list) else []
        if not pc:
            return None
        return post("alugueis", "ALUGUÉIS", f"A cidade de MS que mais contratou aluguel em {d['ano']}", curto(pc[0]["valor"]),
                    f"em contratos de locação em {pc[0].get('cidade') or pc[0].get('nome')}", "As 5 cidades",
                    [(x.get("cidade") or x.get("nome") or "", f"{mil(x.get('contratacoes') or x.get('n') or 0)} contratos", curto(x["valor"])) for x in pc], F_AL, "alugueis", N_AL,
                    f"{pc[0].get('cidade') or pc[0].get('nome')} foi a cidade de MS com mais valor em contratos de aluguel publicados no PNCP em {d['ano']}.")

    return [
        ("shows", "total do ano", sh_total), ("shows", "maior cachê", sh_maior), ("shows", "cidade que mais gastou", sh_cidade),
        ("shows", "mesmo artista, preços diferentes", sh_artista), ("shows", "mês com mais shows", sh_mes),
        ("obras", "total de obras atrasadas", ob_total), ("obras", "obra com mais dias de atraso", ob_atraso), ("obras", "cidade com mais obras atrasadas", ob_cidade),
        ("obras", "prazo vencido e pouco executado", ob_executado),
        ("publicidade", "total do ano", pu_total), ("publicidade", "agência que mais recebeu", pu_agencia), ("publicidade", "Prefeitura de CG", pu_prefeitura),
        ("entidades", "total do ano", en_total), ("entidades", "área que mais recebeu", en_area), ("entidades", "cidade das entidades", en_municipio),
        ("emendas", "município que mais recebeu", em_municipio), ("emendas", "parlamentar que mais destinou", em_parlamentar),
        ("emendas", "tipo de emenda", em_tipo), ("emendas", "Emendas Pix", em_pix),
        ("supersalarios", "pessoas acima do teto", ss_total), ("supersalarios", "órgão com mais líquidos acima do teto", ss_orgao),
        ("supersalarios", "maior salário médio por órgão", ss_media),
        ("deputados", "total da cota", dep[0]), ("deputados", "quem mais gastou", dep[1]), ("deputados", "maior tipo de gasto", dep[2]),
        ("senadores", "total da cota", sen[0]), ("senadores", "quem mais gastou", sen[1]), ("senadores", "maior tipo de gasto", sen[2]),
        ("vereadores", "total da verba", ve_total),
        ("contratos-cg", "empresa com mais contratos", ct_fornecedor), ("contratos-cg", "maior contrato", ct_maior), ("contratos-cg", "modalidades de compra", ct_modalidade),
        ("alugueis", "Prefeitura de CG", al_prefeitura), ("alugueis", "cidade que mais contratou", al_cidade),
    ]


def escolher(pautas, hist, agora, liberado, dias=7):
    """Combinação base + ângulo usada há mais tempo, sem repetir em `dias` dias o tema nem nenhum número do post
    (principal e legenda), e sem repetir nunca a mesma combinação com o mesmo número principal de um post anterior.
    hist: lista de publicados ({tema, angulo, numero, data}). Posts antigos sem ângulo contam como o 1º ângulo da base.
    Devolve (tema, angulo, post) ou (None, None, motivo)."""
    from datetime import datetime, timedelta
    primeiro = {}
    for t, a, _ in pautas:
        primeiro.setdefault(t, a)
    ultimo, recentes_temas, recentes_num, principais = {}, set(), [], {}
    for x in hist:
        k = (x.get("tema"), x.get("angulo") or primeiro.get(x.get("tema")))
        ultimo[k] = max(ultimo.get(k, ""), x.get("data") or "")
        # número principal de cada combinação já publicada (para nunca repetir o mesmo post com o número inalterado)
        principal = numeros(x.get("numero"))[:1] or [tuple(n) for n in (x.get("numeros") or [])[:1]]
        if principal:
            principais.setdefault(k, []).append(principal[0])
        try:
            if agora - datetime.fromisoformat(str(x.get("data"))[:19]) < timedelta(days=dias):
                recentes_temas.add(x.get("tema"))
                # todos os números do post (o principal e os da legenda), também dos posts de antes da regra nova
                recentes_num += numeros(x.get("numero")) + [tuple(n) for n in x.get("numeros") or []]
        except ValueError:
            pass
    # empate entre combinações nunca usadas: alterna as bases (o 1º ângulo de cada base, depois o 2º...) e evita
    # a mesma base do post anterior, para não fazer posts seguidos da mesma base
    pos, ranque = defaultdict(int), {}
    for i, (t, a, _) in enumerate(pautas):
        ranque[i] = pos[t]; pos[t] += 1
    ultima_base = max(hist, key=lambda x: x.get("data") or "").get("tema") if hist else None
    pulados = []
    for i in sorted(range(len(pautas)), key=lambda i: (ultimo.get(pautas[i][:2], ""), pautas[i][0] == ultima_base, ranque[i], i)):
        t, a, fn = pautas[i]
        if t in recentes_temas:
            pulados.append(f"{t} / {a}: tema já publicado nos últimos {dias} dias"); continue
        ok, motivo = liberado(t)
        if not ok:
            pulados.append(f"{t}: {motivo}"); continue
        p = fn()
        if not p:
            continue
        principal = numeros(p["numero"])[:1]
        if principal and any(mesmo_numero(principal[0], n) for n in principais.get((t, a), [])):
            pulados.append(f"{t} / {a}: número principal {p['numero']} igual ao de um post anterior (número inalterado não repete)"); continue
        repetido = [n for n in numeros(p["numero"]) + numeros(p.get("legenda"))
                    if any(mesmo_numero(n, r) for r in recentes_num)]
        if repetido:
            pulados.append(f"{t} / {a}: número {p['numero']} (ou da legenda) já usado nos últimos {dias} dias"); continue
        f = fraco(t, a, p["numero"])
        if f:
            pulados.append(f"{t} / {a}: número fraco hoje — {f}"); continue
        p["angulo"] = a
        p["numeros"] = [list(n) for n in numeros(p["numero"]) + numeros(p.get("legenda"))]
        return t, a, p
    return None, None, "nenhuma combinação base + ângulo nova nos últimos 7 dias" + (f" (puladas: {'; '.join(sorted(set(pulados))[:6])})" if pulados else "")
