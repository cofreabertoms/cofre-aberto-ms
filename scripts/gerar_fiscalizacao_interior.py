#!/usr/bin/env python3
"""Fiscalização do interior (plano 15/12/2026, itens 4-10): cruza os dados já
coletados das prefeituras/câmaras do interior. Sinal de atenção, nunca acusação.
Grava dados/fiscalizacao_interior.json."""
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent))
from datas_cg import hoje
import collections, glob, json, re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def prefeituras():
    for f in sorted(glob.glob(str(RAIZ / "dados/prefeituras/*.json"))):
        yield json.load(open(f))


def obras():
    # Item 4: empenho de obra (natureza 4.4.90.51) pago por cidade; sinal quando
    # o pago passa do liquidado (pagamento sem liquidação registrada no portal).
    por_cidade, sinais = collections.Counter(), []
    for d in prefeituras():
        for e in (d.get("despesas") or {}).get("lista") or []:
            if not str(e.get("natureza", "")).startswith("449051"):
                continue
            por_cidade[d["cidade"]] += e.get("pago") or 0
            if (e.get("pago") or 0) > (e.get("liquidado") or 0) + 0.01:
                sinais.append({"cidade": d["cidade"], "empenho": e.get("empenho"),
                               "fornecedor": e.get("fornecedor"), "pago": e.get("pago"),
                               "liquidado": e.get("liquidado"), "descricao": (e.get("descricao") or "")[:160]})
    por_fornecedor, maiores = collections.Counter(), []
    for d in prefeituras():
        for e in (d.get("despesas") or {}).get("lista") or []:
            if str(e.get("natureza", "")).startswith("449051") and (e.get("pago") or 0) > 0:
                por_fornecedor[e.get("fornecedor") or "não informado"] += e["pago"]
                maiores.append({"cidade": d["cidade"], "fornecedor": e.get("fornecedor"),
                                "pago": e["pago"], "empenhado": e.get("empenhado"),
                                "descricao": (e.get("descricao") or "")[:160]})
    maiores.sort(key=lambda x: -x["pago"])
    return {"totalPago": round(sum(por_cidade.values()), 2), "cidades": len(por_cidade),
            "porFornecedor": [{"fornecedor": f, "pago": round(v, 2)}
                              for f, v in por_fornecedor.most_common(20)],
            "maioresEmpenhos": maiores[:20],
            "porCidade": [{"cidade": c, "pago": round(v, 2)} for c, v in por_cidade.most_common()],
            "pagoSemLiquidacao": sorted(sinais, key=lambda x: -(x["pago"] - x["liquidado"]))[:30],
            "nota": "Obra aqui é o empenho de natureza 4.4.90.51 (obras e instalações) no portal da prefeitura. "
                    "Medição, prazo e entrega não são publicados em formato aberto pelos portais do interior: "
                    "não verificado. Pago maior que liquidado é sinal de atenção, não prova de irregularidade."}


def folha():
    # Item 5: folha agregada do último mês coletado por prefeitura. Nome de servidor
    # comum não é gravado (regra do projeto): supersalário nominal e acúmulo entre
    # órgãos ficam "não verificado" até cruzamento na coleta com CPF6 no cofre.
    linhas = []
    for d in prefeituras():
        pm = (d.get("folha") or {}).get("porMes") or {}
        if not pm:
            continue
        completos = [m for m in pm if (pm[m].get("servidores") or 0) >= 50]
        if completos:  # mês mais recente completo; mês parcial posterior não apaga a folha
            mes = max(completos); v = pm[mes]
            linhas.append({"cidade": d["cidade"], "mes": mes, "mesParcialPosterior": max(pm) if max(pm) > mes else None, "servidores": v["servidores"],
                           "proventos": round(v.get("proventos") or 0, 2),
                           "media": round((v.get("proventos") or 0) / v["servidores"], 2)})
    linhas.sort(key=lambda x: -x["media"])
    com_folha = {v["cidade"] for v in linhas}
    sem_folha = sorted(d["cidade"] for d in prefeituras() if d["cidade"] not in com_folha)
    return {"cidades": len(linhas), "porCidade": linhas, "semFolhaColetada": sem_folha,
            "nota": "Folha agregada do último mês coletado em cada portal. Comissionados por cargo, supersalário "
                    "nominal e acúmulo entre órgãos: não verificado — o nome do servidor comum não é gravado; "
                    "o cruzamento exige a folha nominal na coleta, com CPF mascarado só no cofre cifrado."}


def empresas():
    # Item 6: empresa recebendo de várias prefeituras; situação cadastral na Receita
    # (cache do site) quando consultada — inapta/baixada recebendo é sinal de atenção.
    emp = {}
    for d in prefeituras():
        for e in (d.get("despesas") or {}).get("lista") or []:
            doc = re.sub(r"\D", "", e.get("documento") or "")
            if len(doc) != 14:
                continue
            r = emp.setdefault(doc, {"fornecedor": e.get("fornecedor"), "cnpj": doc, "cidades": set(), "pago": 0.0})
            r["cidades"].add(d["cidade"]); r["pago"] += e.get("pago") or 0
    cache = json.load(open(RAIZ / "dados/cnpj_cache.json"))
    multi = sorted(({"fornecedor": v["fornecedor"], "cnpj": k, "cidades": len(v["cidades"]),
                     "pago": round(v["pago"], 2)} for k, v in emp.items() if len(v["cidades"]) >= 10),
                   key=lambda x: -x["cidades"])[:30]
    inaptas = []
    for k, v in emp.items():
        sit = (cache.get(k) or {}).get("situacao") or ""
        if sit and sit.upper() not in ("ATIVA",) and v["pago"] >= 50000:
            inaptas.append({"fornecedor": v["fornecedor"], "cnpj": k, "situacao": sit,
                            "cidades": len(v["cidades"]), "pago": round(v["pago"], 2)})
    inaptas.sort(key=lambda x: -x["pago"])
    return {"variasPrefeituras": multi, "situacaoNaoAtiva": inaptas[:30],
            "sancionadas": sancionadas(), "mesmoSocio": mesmo_socio(),
            "nota": "Situação cadastral da Receita Federal só para CNPJ já consultado pelo site; fora disso, "
                    "não verificado. Dívida ativa: não verificado (sem fonte aberta consultada nesta leva)."}


def _empenhos_interior():
    """Empenhos com CNPJ das prefeituras e câmaras do interior já coletadas."""
    for ente, pasta, chave in (("Prefeitura", "prefeituras", None), ("Câmara", "camaras", None)):
        for f in sorted(glob.glob(str(RAIZ / f"dados/{pasta}/*.json"))):
            d = json.load(open(f))
            lista = (d.get("despesas") or {}).get("lista") if ente == "Prefeitura" \
                else (d.get("despesasInstitucionais") or {}).get("despesas")
            for e in lista or []:
                doc = re.sub(r"\D", "", e.get("documento") or e.get("cnpj") or "")
                if len(doc) == 14:
                    yield {"ente": ente, "cidade": d.get("cidade"), "data": e.get("data"),
                           "cnpj": doc, "fornecedor": e.get("fornecedor"), "pago": e.get("pago") or 0}


def sancionadas():
    # Item 6: empresa no CEIS/CNEP (CGU) paga em empenho emitido durante a vigência
    # da sanção que impede contratar. "Vale para o pagador" só quando a abrangência
    # alcança todas as esferas; o resto é histórico de outro ente, sinal de atenção.
    impede = re.compile(r"IMPEDIMENTO|SUSPENS|INIDONE|PROIBI", re.I)
    sanc = json.load(open(RAIZ / "dados/sancoes.json")).get("empresas") or []
    por_cnpj = collections.defaultdict(list)
    for e in _empenhos_interior():
        if e["pago"] > 0:
            por_cnpj[e["cnpj"]].append(e)
    agg = {}
    for x in sanc:
        if not impede.search(x.get("categoria") or ""):
            continue
        for e in por_cnpj.get(x["cnpj"], []):
            if not e["data"] or e["data"] < (x.get("inicio") or "") or (x.get("fim") and e["data"] > x["fim"]):
                continue
            a = agg.setdefault(x["cnpj"], {"fornecedor": x["nome"], "cnpj": x["cnpj"], "pago": 0.0,
                                           "orgaos": collections.Counter(), "sancoes": {}, "_vistos": set()})
            chave = (e["ente"], e["cidade"], e["data"], e["pago"])
            if chave not in a["_vistos"]:
                a["_vistos"].add(chave)
                a["pago"] += e["pago"]
                a["orgaos"][f"{e['ente']} de {e['cidade']}"] += e["pago"]
            a["sancoes"][(x["cadastro"], x["categoria"], x["inicio"], x["fim"])] = {
                "cadastro": x["cadastro"], "categoria": x["categoria"], "inicio": x["inicio"],
                "fim": x["fim"], "orgao": x["orgao"], "uf": x.get("uf"), "abrangencia": x.get("abrangencia"),
                "valeParaPagador": "TODAS AS ESFERAS" in (x.get("abrangencia") or "").upper()}
    linhas = []
    for a in agg.values():
        linhas.append({"fornecedor": a["fornecedor"], "cnpj": a["cnpj"], "pago": round(a["pago"], 2),
                       "orgaos": [{"orgao": k, "pago": round(v, 2)}
                                  for k, v in a["orgaos"].most_common()],
                       "sancoes": sorted(a["sancoes"].values(), key=lambda s: s["inicio"] or ""),
                       "valeParaPagador": any(s["valeParaPagador"] for s in a["sancoes"].values())})
    linhas.sort(key=lambda x: -x["pago"])
    return {"empresas": len(linhas), "pagoTotal": round(sum(v["pago"] for v in linhas), 2),
            "valeParaPagador": sum(1 for v in linhas if v["valeParaPagador"]), "porEmpresa": linhas,
            "nota": "Empresa no CEIS/CNEP da CGU paga em empenho emitido durante a vigência de sanção que impede "
                    "contratar (a data é a do empenho, o portal não traz a data do pagamento). Só a sanção com "
                    "abrangência em todas as esferas alcança o pagador do interior; as demais valem para o ente "
                    "que puniu e entram como histórico — sinal de atenção, não prova de irregularidade. Pode haver "
                    "decisão judicial suspendendo a punição. Cobertura parcial: portal sem CNPJ do fornecedor e "
                    "fornecedor ainda não consultado na Receita ficam fora — é um piso, não o total."}


def mesmo_socio():
    # Item 6: mesmo sócio em várias empresas que recebem do interior. Nome do sócio
    # NÃO é publicado (decisão pendente do dono): só empresas, CNPJs, valores e
    # cidades. Agrupamento por nome normalizado no quadro da Receita — homônimo
    # possível, por isso "sócio em comum pelo nome, não verificado por CPF".
    import unicodedata
    def norm(t):
        return re.sub(r"\s+", " ", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper()).strip()
    empresarial = re.compile(r"Limitada|Empres[aá]rio|EIRELI|Unipessoal|Sociedade Simples|An[oô]nima Fechada", re.I)
    pago, orgaos = collections.Counter(), collections.defaultdict(collections.Counter)
    for e in _empenhos_interior():
        pago[e["cnpj"]] += e["pago"]
        orgaos[e["cnpj"]][f"{e['ente']} de {e['cidade']}"] += e["pago"]
    cache = json.load(open(RAIZ / "dados/cnpj_cache.json"))
    grupos = collections.defaultdict(dict)
    for cnpj, total in pago.items():
        info = cache.get(cnpj) or {}
        if total < 50000 or not empresarial.search(info.get("natureza") or ""):
            continue
        for q in info.get("socios") or []:
            grupos[norm(q.get("nome"))][cnpj] = q.get("qualificacao")
    conjuntos = {}
    socios = 0
    for nome, cs in grupos.items():
        por_raiz = {}
        for c in cs:
            if c[:8] not in por_raiz or pago[c] > pago[por_raiz[c[:8]]]:
                por_raiz[c[:8]] = c
        cs = {c: cs[c] for c in por_raiz.values()}
        if len(cs) < 2:
            continue
        socios += 1
        chave = tuple(sorted(cs))
        if chave in conjuntos:
            conjuntos[chave]["sociosEmComum"] += 1
            continue
        empresas = [{"fornecedor": (cache.get(c) or {}).get("razao") or c, "cnpj": c,
                     "pago": round(pago[c], 2),
                     "orgaos": [k for k, _ in orgaos[c].most_common(4)]} for c in cs]
        empresas.sort(key=lambda x: -x["pago"])
        conjuntos[chave] = {"sociosEmComum": 1, "total": round(sum(v["pago"] for v in empresas), 2),
                            "empresas": empresas}
    linhas = sorted(conjuntos.values(), key=lambda x: -x["total"])
    return {"socios": socios, "conjuntos": len(linhas), "porConjunto": linhas,
            "nota": "Empresas de natureza empresarial com o mesmo sócio no quadro da Receita Federal, cada uma com "
                    "R$ 50 mil ou mais pagos pelo interior em 2026. O nome do sócio não é publicado; o agrupamento "
                    "é pelo nome, sem conferência por CPF — homônimo possível, não verificado. Cobertura parcial: "
                    "só CNPJ já consultado na Receita entra — é um piso."}


def precos():
    # Item 7: preço fora da curva entre cidades (PNCP, itens homologados).
    # Sinal: maior preço pago >= 2x a mediana do produto em MS.
    d = json.load(open(RAIZ / "dados/precos.json"))
    linhas = []
    for pr in d.get("produtos") or []:
        if not pr.get("mediana"):
            continue
        razao = (pr.get("maior") or 0) / pr["mediana"]
        maior_item = max(pr.get("itens") or [{}], key=lambda i: i.get("precoUnidade") or 0)
        linhas.append({"produto": pr["nome"], "compras": pr.get("compras"), "mediana": pr["mediana"],
                       "maior": pr.get("maior"), "razao": round(razao, 2),
                       "cidadeMaior": maior_item.get("cidade"), "orgaoMaior": maior_item.get("orgao")})
    linhas.sort(key=lambda x: -x["razao"])
    # 16/12/2026: coleta religada em rodízio de meses — a página declara data, contagens e meses pendentes
    meses = d.get("meses") or []
    atrasados = [m["mes"] for m in meses if m.get("situacao") == "atrasado"]
    em_dia = [m["mes"] for m in meses if m.get("situacao") == "em_dia"]
    return {"atualizadoEm": d.get("ultimaAtualizacao"), "produtos": linhas,
            "totalPrecos": d.get("totalPrecos") or sum(x["compras"] or 0 for x in linhas),
            "totalProdutos": len(linhas), "mesesAtrasados": atrasados, "mesesEmDia": em_dia,
            "comprasPendentes": (d.get("comprasPendentes") or {}).get("quantidade"),
            "nota": "Preço unitário homologado no PNCP, com unidade comparável. Maior preço 2x ou mais a mediana "
                    "é sinal de atenção: pode ser embalagem, frete ou urgência — conferir o item na fonte. "
                    "A coleta lê os meses em rodízio (mês atual e anterior todo dia; os fechados, pela leitura "
                    "completa mais antiga)"
                    + (f"; meses ainda sem leitura completa nesta rodada: {', '.join(atrasados)} — valem os preços "
                       "já guardados, e o resto fica não verificado até o rodízio passar" if atrasados else "")
                    + (f"; meses fechados em dia no rodízio, com a última leitura completa há até 7 dias: "
                       f"{', '.join(em_dia)}" if em_dia else "")
                    + (f"; {(d.get('comprasPendentes') or {}).get('quantidade')} compras da cesta ainda aguardam "
                       "a leitura dos itens no rodízio diário (as mais novas são lidas primeiro), e os preços "
                       "delas ficam não verificados até lá" if (d.get("comprasPendentes") or {}).get("quantidade") else "") + "."}


def limites_prefeitura():
    # Item 8 completo: pessoal/RCL (RGF, limite 54%), saúde 15%, educação 25% e
    # FUNDEB 70% (RREO-Anexo 14) e endividamento DCL/RCL (RGF-Anexo 06, limite
    # 120%), como cada prefeitura declarou ao Tesouro (dados/limites_prefeituras.json).
    base = json.load(open(RAIZ / "dados/camada_basica.json"))["municipios"]
    linhas = []
    for m in base.values():
        rgf = ((m.get("siconfi") or {}).get("rgf") or {}).get("prefeitura") or {}
        if rgf.get("percentualRCL") is not None:
            linhas.append({"cidade": m["cidade"], "percentualRCL": rgf["percentualRCL"],
                           "periodo": rgf.get("periodo"), "ano": rgf.get("ano")})
    linhas.sort(key=lambda x: -x["percentualRCL"])
    saida = {"limitePessoal": 54, "acimaDoLimite": [v for v in linhas if v["percentualRCL"] > 54],
             "porCidade": linhas,
             "nota": "Percentual da receita corrente líquida gasto com pessoal, como a própria prefeitura declarou "
                     "no Relatório de Gestão Fiscal ao Tesouro Nacional. Acima de 54% é sinal de atenção (limite da "
                     "Lei de Responsabilidade Fiscal para o Executivo municipal)."}
    try:
        lim = json.load(open(RAIZ / "dados/limites_prefeituras.json"))["municipios"]
    except Exception:
        lim = {}
    minimos, divida = [], []
    for v in lim.values():
        mn = v.get("minimos") or {}
        if mn.get("saude") is not None:
            minimos.append({"cidade": v["cidade"], "saude": mn["saude"], "educacao": mn.get("educacao"),
                            "fundeb": mn.get("fundeb"), "ano": mn["ano"], "bimestre": mn["bimestre"],
                            "entregaAtrasada": mn.get("entregaAtrasada")})
        dv = v.get("endividamento") or {}
        if dv.get("dcl") is not None:
            divida.append({"cidade": v["cidade"], "dcl": dv["dcl"], "percentualRCL": dv.get("percentualRCL"),
                           "ano": dv["ano"], "periodo": dv["periodo"]})
    saida["minimos"] = {
        "cidades": len(minimos),
        "abaixoSaude": sorted([v for v in minimos if v["saude"] < 15], key=lambda x: x["saude"]),
        "abaixoEducacao": sorted([v for v in minimos if (v["educacao"] or 0) < 25], key=lambda x: x["educacao"] or 0),
        "abaixoFundeb": sorted([v for v in minimos if (v["fundeb"] or 0) < 70], key=lambda x: x["fundeb"] or 0),
        "porCidade": sorted(minimos, key=lambda x: x["saude"]),
        "nota": "Percentual aplicado até o bimestre declarado, do RREO-Anexo 14 que a prefeitura enviou ao Tesouro. "
                "O mínimo é anual: bimestre intermediário abaixo do mínimo é sinal de atenção, o fechamento é o "
                "6º bimestre. Município pequeno só publica esse anexo no fechamento do semestre. "
                + ("Sinal de atenção, entrega atrasada ao Tesouro: " + "; ".join(
                    f"{v['cidade']} (última entrega {v['ano']})" for v in minimos if v.get("entregaAtrasada")) + "."
                   if any(v.get("entregaAtrasada") for v in minimos) else "")}
    saida["endividamento"] = {
        "cidades": len(divida), "limite": 120,
        "acimaDoLimite": [v for v in divida if (v["percentualRCL"] or 0) > 120],
        "porCidade": sorted(divida, key=lambda x: -(x["percentualRCL"] or -999))[:20],
        "nota": "Dívida consolidada líquida sobre a receita corrente líquida ajustada, do RGF-Anexo 06 declarado "
                "ao Tesouro. Limite do Senado: 120%. Valor negativo é caixa maior que a dívida, como declarado."}
    return saida


def emendas():
    # Item 9: emenda até o município (CGU) e, onde o portal municipal cita a
    # emenda na descrição do empenho, até a ponta. Vínculo só quando a fonte
    # declara; o resto é compatibilidade/não verificado, nunca ligação inventada.
    d = json.load(open(RAIZ / "dados/emendas_municipios.json"))
    ms = sorted(d.get("municipios") or [], key=lambda m: -(m.get("total") or 0))[:20]
    codigos = {p.get("emenda"): p for p in d.get("pagamentosMS") or []}
    pat = re.compile(r"\bEMENDA\b", re.I)
    por_cidade, exemplos, total_emp, total_val, com_codigo = collections.Counter(), [], 0, 0.0, 0
    for pref in prefeituras():
        for e in (pref.get("despesas") or {}).get("lista") or []:
            desc = str(e.get("descricao") or "")
            if not pat.search(desc):
                continue
            total_emp += 1
            total_val += e.get("empenhado") or 0
            por_cidade[pref["cidade"]] += e.get("empenhado") or 0
            cod = [c for c in re.findall(r"\d{12}", desc) if c in codigos]
            if cod:
                com_codigo += 1
                if len(exemplos) < 20:
                    doc = re.sub(r"\D", "", str(e.get("documento") or e.get("cnpj") or ""))
                    exemplos.append({"cidade": pref["cidade"], "emenda": cod[0],
                                     "autor": codigos[cod[0]].get("autor"),
                                     "fornecedor": e.get("fornecedor") if len(doc) == 14 else "pessoa física",
                                     "empenhado": e.get("empenhado"), "pago": e.get("pago"),
                                     "descricao": desc[:200]})
    fundo = sum(p.get("valor") or 0 for p in d.get("pagamentosMS") or []
                if "FUNDO" in (p.get("favorecido") or ""))
    # 16/12/2026 (decisão do dono, item 4): ponta pela fonte de recurso do
    # empenho (principal e fundos) + consulta Betha de emendas + planos Pix
    # do Transferegov, coletados em dados/emendas_ponta.json. Resumo aqui;
    # registro a registro fica no arquivo de dados abertos.
    ponta_nova = None
    try:
        pn = json.load(open(RAIZ / "dados/emendas_ponta.json"))
        t, cob = pn.get("totais") or {}, pn.get("cobertura") or []
        tg = pn.get("transferegovPix") or {}
        ponta_nova = {
            "geradoEm": pn.get("geradoEm"), "registros": t.get("registros"),
            "empenhado": t.get("empenhado"), "pago": t.get("pago"),
            "cidadesComRegistro": t.get("cidadesComRegistro"),
            "comCodigoEmenda": t.get("comCodigoEmenda"),
            "comAutorIdentificado": t.get("comAutorIdentificado"),
            "emFundos": t.get("emFundos"), "porSistema": t.get("porSistema"),
            "porTipo": t.get("porTipo"), "porCidade": (t.get("porCidade") or [])[:20],
            "compativeisSemVinculo": t.get("compativeisSemVinculo"),
            "cidadesOk": sum(1 for c in cob if c.get("status") == "ok"),
            "cidadesTotal": len(cob),
            "naoVerificadas": [{"cidade": c["cidade"], "sistema": c.get("sistema"),
                                "motivo": c.get("motivo")} for c in cob if c.get("status") != "ok"],
            "maioresRegistros": [{k: r.get(k) for k in
                                  ("cidade", "entidade", "fornecedor", "tipoEmenda", "codigoEmenda",
                                   "autor", "empenhado", "pago", "aviso")}
                                 for r in (pn.get("registros") or [])[:20]],
            "transferegovPix": {k: tg.get(k) for k in
                                ("planos", "municipiosComPlano", "valorTotal", "empenhadoFederal",
                                 "semPlanoTrabalho", "porSituacaoPlanoTrabalho", "nota")} if tg else None,
            "maioresPlanosPix": [{k: x.get(k) for k in
                                  ("cidade", "autor", "codigoEmenda", "objeto", "valorTotal",
                                   "empenhadoFederal")}
                                 | {"situacaoPlanoTrabalho":
                                    (x.get("planoTrabalho") or {}).get("situacao")}
                                 for x in (tg.get("lista") or [])[:15]],
            "nota": "A ponta fecha onde a fonte declara o vínculo: complemento/fonte de recurso "
                    "de emenda no empenho da prefeitura e dos fundos (fonte 706 é a Emenda Pix), "
                    "código de 12 dígitos casado na CGU, consulta de execução de emendas do "
                    "portal Betha com origem Federal e plano de ação/trabalho do Transferegov. "
                    "Autor só pelo código da emenda ou pelo plano do Transferegov; nenhum vínculo "
                    "por CNPJ ou nome sozinho. Empenho que só cita emenda na descrição, sem código "
                    "nem fonte, é compatível e fica contado à parte. Cidade/sistema que não "
                    "respondeu fica não verificado com o motivo. Registro a registro em "
                    "dados/emendas_ponta.json (dados abertos)."}
    except Exception:
        ponta_nova = None
    return {"ano": d.get("ano"), "totalMS": d.get("totalMS"), "pontaNova": ponta_nova,
            "porMunicipio": [{"cidade": m["municipio"], "total": m.get("total"),
                              "maiorAutor": (m.get("autores") or [{}])[0].get("autor")} for m in ms],
            "ponta": {"empenhosCitamEmenda": total_emp, "empenhado": round(total_val, 2),
                      "comCodigoDaEmenda": com_codigo,
                      "porCidade": [{"cidade": c, "empenhado": round(v, 2)}
                                    for c, v in por_cidade.most_common(20)],
                      "exemplosComCodigo": exemplos,
                      "pagoAFundos": round(fundo, 2)},
            "nota": "Valor pago de emenda parlamentar por município, da base da CGU. A ponta pela descrição "
                    "do empenho da entidade principal fecha em poucos casos com código; a ponta pela fonte "
                    "de recurso do empenho, incluindo os fundos municipais, está no bloco seguinte "
                    "(coleta de 16/12/2026). Empenho que cita emenda sem código nem fonte de emenda é "
                    "compatível, não vínculo provado."}


def licitacoes():
    # Licitações/contratos do interior pelo PNCP (campo próprio, sem duplicar
    # contrato): quantos contratos cada prefeitura/câmara declarou, valor e
    # quem não declarou nenhum — ausência no PNCP é sinal de atenção, não prova
    # de que não houve licitação.
    try:
        d = json.load(open(RAIZ / "dados/pncp_entes.json"))
    except Exception:
        return {}
    linhas, sem = [], []
    # 16/12/2026: licitações da prefeitura no PNCP, em rodízio, com cobertura declarada
    cob = d.get("contratacoesPrefeitura") or {}
    lic_pref, pref_lidas, pref_total, pref_sem_leitura = [], 0, 0, []
    for ibge, m in sorted((d.get("municipios") or {}).items()):
        if not str(ibge).startswith("50"):
            continue
        pf = m.get("prefeitura") or {}
        pref_total += 1
        if pf.get("contratacoesLidasEm"):
            pref_lidas += 1
            lic = pf.get("contratacoes") or []
            lic_pref.append({"cidade": m.get("cidade"), "licitacoes": len(lic),
                             "valorHomologado": round(sum(c.get("valorHomologado") or 0 for c in lic), 2),
                             "lidasEm": pf.get("contratacoesLidasEm"),
                             "erro": pf.get("erroContratacoes")})
        else:
            pref_sem_leitura.append(m.get("cidade"))
        for ente, rotulo in (("prefeitura", "Prefeitura"), ("camara", "Câmara")):
            v = m.get(ente) or {}
            cs = v.get("contratos") or []
            if cs:
                linhas.append({"cidade": m.get("cidade"), "ente": rotulo, "contratos": len(cs),
                               "valor": round(sum(c.get("valor") or 0 for c in cs), 2),
                               "coletaCompleta": bool(v.get("coletaCompleta"))})
            elif v.get("totalContratos") is not None:
                sem.append({"cidade": m.get("cidade"), "ente": rotulo,
                            "coletaCompleta": bool(v.get("coletaCompleta"))})
    linhas.sort(key=lambda x: -x["valor"])
    lic_pref.sort(key=lambda x: -x["licitacoes"])
    return {"desde": d.get("desde"), "porEnte": linhas[:40], "semContratoDeclarado": sem,
            "totalContratos": sum(x["contratos"] for x in linhas),
            "licitacoesPrefeitura": {"lidas": cob.get("lidas", pref_lidas), "total": cob.get("total", pref_total),
                                     "totalLicitacoes": sum(x["licitacoes"] for x in lic_pref),
                                     "porCidade": lic_pref[:40], "semLeitura": pref_sem_leitura},
            "nota": "Contratos declarados no PNCP desde a data indicada, por prefeitura e câmara. "
                    f"Licitações e contratações diretas das prefeituras no PNCP: lidas em {pref_lidas} das "
                    f"{pref_total} prefeituras no rodízio (concorrência, pregão, dispensa, inexigibilidade e "
                    "credenciamento, desde 01/01/2025); nas demais, não verificado até a leitura passar — "
                    "ausência aqui não é prova de que não houve licitação. Edital, participantes e ata não são "
                    "coletados separadamente nos portais do interior: não verificado. Ente sem contrato "
                    "declarado no PNCP é sinal de atenção — pode ser coleta incompleta do rodízio, declarado "
                    "na tabela."}


def mudancas():
    # Item 10: portal parado/sem resposta com data (mudança no dado visível).
    linhas = []
    for arq, chave, ente in (("camaras_status.json", "camaras", "Câmara"),
                             ("prefeituras_status.json", "prefeituras", "Prefeitura")):
        try:
            d = json.load(open(RAIZ / "dados" / arq))
        except Exception:
            continue
        for v in (d.get(chave) or {}).values():
            if v.get("status") and v["status"] != "ok":
                linhas.append({"ente": ente, "cidade": v.get("cidade"), "status": v["status"],
                               "desde": v.get("semRespostaDesde") or v.get("ultimaColetaOk") or "",
                               "motivo": (v.get("motivo") or "")[:160]})
    linhas.sort(key=lambda x: x["desde"])
    # 15/12/2026: retrato diário dos empenhos por prefeitura (quantidade e pago
    # total) para flagrar valor que cai ou empenho que some entre coletas.
    import hashlib
    atual = {}
    for d in prefeituras():
        lista = (d.get("despesas") or {}).get("lista") or []
        atual[d["cidade"]] = {"empenhos": len(lista),
                              "pago": round(sum(e.get("pago") or 0 for e in lista), 2),
                              "hash": hashlib.sha256(json.dumps(
                                  sorted((str(e.get("empenho")), e.get("data"), e.get("pago")) for e in lista),
                                  ensure_ascii=False).encode()).hexdigest()[:16]}
    arq = RAIZ / "dados/historico_snapshot_empenhos.json"
    anterior = {}
    if arq.exists():
        anterior = json.load(open(arq)).get("prefeituras") or {}
    alteradas = []
    for cidade, v in atual.items():
        a = anterior.get(cidade)
        if a and (v["empenhos"] < a["empenhos"] or v["pago"] < a["pago"] - 0.01):
            alteradas.append({"cidade": cidade, "empenhosAntes": a["empenhos"], "empenhosAgora": v["empenhos"],
                              "pagoAntes": a["pago"], "pagoAgora": v["pago"]})
    arq.write_text(json.dumps({"geradoEm": str(hoje()), "prefeituras": atual}, ensure_ascii=False))
    return {"portaisParados": linhas, "empenhosQueSumiram": alteradas,
            "nota": "Portal que não devolveu dado na última coleta, com a data em que parou. O retrato diário "
                    "dos empenhos de cada prefeitura é guardado e comparado: quantidade ou pago total que cai "
                    "entre coletas aparece como sinal de atenção (pode ser correção da fonte). " +
                    ("Primeiro retrato guardado hoje; a comparação vale a partir da próxima coleta."
                     if not anterior else f"Comparação com o retrato anterior: {len(alteradas)} prefeitura(s) com queda.")}


def main():
    saida = {"geradoEm": str(hoje()), "obras": obras(), "folha": folha(), "empresas": empresas(), "precos": precos(), "limitesPrefeitura": limites_prefeitura(), "emendas": emendas(), "licitacoes": licitacoes(), "mudancas": mudancas()}
    (RAIZ / "dados/fiscalizacao_interior.json").write_text(json.dumps(saida, ensure_ascii=False))
    print("✅ fiscalizacao_interior.json", saida["obras"]["totalPago"])


if __name__ == "__main__":
    main()
