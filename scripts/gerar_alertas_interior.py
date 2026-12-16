#!/usr/bin/env python3
"""Cofre Aberto MS — Alertas de contrato do interior (item 10 aprovado pelo dono em 13/12/2026).

Critérios objetivos do desenho aprovado, linguagem de sinal de atenção (nenhum alerta
indica irregularidade), sem CPF e sem nome de servidor — fornecedor só pessoa jurídica:

  A1 contrato sem empenho   contrato PNCP >= R$ 50 mil assinado há 90+ dias e nenhum
                            empenho/despesa do mesmo CNPJ no portal coletado no ano
                            (prefeitura: só os contratos já guardados, declarado)
  A3 dispensa/inexig.       câmara: modalidade no PNCP, valor >= R$ 50 mil;
                            prefeitura: só agregado "citado na descrição do empenho"
                            (texto livre do portal, não é a modalidade oficial)
  A4 aditivo citado         descrição do empenho cita "aditivo" (agregado por órgão)
  A5 concentração           maior fornecedor >= 15% do pago em compras/serviços/obras,
                            ou mesmo CNPJ pago em 4+ cidades
  A6 empenho antigo         empenhado >= R$ 100 mil até 31/08 do ano e pago = 0
  A9 órgão sem PNCP         prefeitura com 0 contrato ou câmara não encontrada/0 contrato
  A2 pago acima do contrato SÓ com ressalva em destaque e só onde a coleta de contratos
                            está completa: o pago ao fornecedor pode incluir outros
                            contratos e anos — não é o pago deste contrato
  A7 dispensa repetida      3+ empenhos do mesmo órgão ao mesmo fornecedor com dispensa/
                            inexigibilidade citada na descrição (citado, não é a
                            modalidade oficial), somando R$ 50 mil ou mais pagos
  A8 fracionamento          3+ empenhos do mesmo órgão ao mesmo fornecedor em 30 dias,
                            cada um entre R$ 5 mil e R$ 60 mil, somando R$ 100 mil ou
                            mais empenhados (compra recorrente pode explicar)
  A10 empresa recém-criada  CNPJ aberto há 12 meses ou menos na data do primeiro empenho
                            do órgão e R$ 100 mil ou mais pagos no ano (só CNPJs já
                            consultados na Receita; cobertura declarada)
  A12 aditivo com %         descrição do empenho cita aditivo e percentual de 25% ou
                            mais (percentual citado no texto, não conferido no contrato)
  A11 sócio servidor/doador 15/12/2026, sem aprovação do dono; desde 16/12/2026 sem nome do servidor: sócio de
                            empresa de natureza empresarial que recebeu R$ 50 mil ou mais
                            pagos de um órgão do interior e é servidor estadual ativo
                            confirmado por nome + 6 dígitos do CPF (folha do Estado ×
                            Receita, cruzamento já gravado em servidores_socios.json).
                            Nome publicado só neste bloco, por autorização do dono; sem
                            CPF. Servidor municipal e doador de campanha municipal:
                            "não verificado" até a coleta nominal/doadores do interior
                            fechar — homônimo sem confirmação nunca vira caso.

14/12/2026 (Bloco 3 do plano de excelência aprovado pelo dono): A7, A8, A10 e A12 novos,
nos mesmos critérios objetivos e linguagem de sinal de atenção.

Gera dados/alertas_contratos_interior.json; a página é /alertas-de-contratos-ms/
(scripts/gerar_paginas_temas.py). Datas em America/Campo_Grande (scripts/datas_cg.py).
"""
import collections
import cpf_privado  # noqa: E402  cruzamento servidores × sócios só no cofre (16/12/2026)
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from datas_cg import hoje as _hoje_cg  # noqa: E402
import caminho_dinheiro as cd  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
HOJE = _hoje_cg()
ANO = str(HOJE.year)


def _dig(t):
    return re.sub(r"\D", "", t or "")


def orgaos():
    """Órgãos detalhados coletados: (ente, slug, dados, empenhos)."""
    for ente, pasta, chave in (("prefeitura", "prefeituras", "despesas"),
                               ("camara", "camaras", "despesasInstitucionais")):
        for p in sorted((DADOS / pasta).glob("*.json")):
            d = cd._jload(p)
            lista = (d.get(chave) or {}).get("lista") or (d.get(chave) or {}).get("despesas") or []
            if d.get("cidade") and lista:
                yield ente, p.stem, d, lista


def main():
    pncp = (cd._jload(DADOS / "pncp_entes.json").get("municipios") or {})
    por_cidade = {cd.sa(r.get("cidade")): r for r in pncp.values()}
    cnpj_cache = cd._jload(DADOS / "cnpj_cache.json") or {}
    a1, a3_cam, a3_pref, a4, a5, a6, a2 = [], [], [], [], [], [], []
    a7, a8, a10, a12 = [], [], [], []
    pago_orgao_cnpj = {}  # (ente, slug, cidade, cnpj) -> [pago, empenhos, nome] p/ o A11
    cidades_por_cnpj = collections.defaultdict(set)
    nome_por_cnpj = {}
    corte_a1 = (HOJE - timedelta(days=90)).isoformat()
    n_orgaos = {"prefeitura": 0, "camara": 0}

    for ente, slug, d, empenhos in orgaos():
        n_orgaos[ente] += 1
        cidade = d["cidade"]
        reg = por_cidade.get(cd.sa(cidade)) or {}
        bloco = reg.get(ente) or {}
        contratos = bloco.get("contratos") or []
        cnpjs_empenho = {_dig(x.get("documento") or x.get("cnpj")) for x in empenhos}
        # A1 — contrato sem empenho do fornecedor
        for c in contratos:
            if (c.get("valor") or 0) >= 50_000 and (c.get("assinatura") or "9999") <= corte_a1 \
                    and c.get("cnpjFornecedor") and c["cnpjFornecedor"] not in cnpjs_empenho:
                a1.append({"ente": ente, "cidade": cidade, "slug": slug, "numero": c.get("numero"),
                           "fornecedor": cd.sem_cpf(c.get("fornecedor")), "valor": round(c["valor"], 2),
                           "assinatura": c.get("assinatura"), "link": c.get("link"),
                           "coletaCompleta": len(contratos) >= (bloco.get("totalContratos") or 0)})
        # A3 câmara — modalidade oficial no PNCP
        if ente == "camara":
            for c in bloco.get("contratacoes") or []:
                mod = cd.sa(c.get("modalidade"))
                valor = c.get("valorHomologado") or c.get("valorEstimado") or 0
                if ("DISPENSA" in mod or "INEXIG" in mod) and valor >= 50_000:
                    a3_cam.append({"cidade": cidade, "slug": slug, "modalidade": c.get("modalidade"),
                                   "objeto": cd.sem_cpf((c.get("objeto") or "")[:220]),
                                   "valor": round(valor, 2),
                                   "valorTipo": "homologado" if c.get("valorHomologado") else "estimado",
                                   "publicacao": c.get("publicacao"), "link": c.get("link")})
        # agregados da descrição (A3 prefeitura, A4) + A6 + concentração (A5)
        agg = {"dispensa": [0, 0.0], "aditivo": [0, 0.0]}
        antigo = [0, 0.0]
        pago_recorte = collections.Counter()
        total_recorte = 0.0
        for x in empenhos:
            desc = cd.sa(x.get("descricao"))
            doc = _dig(x.get("documento") or x.get("cnpj"))
            if ente == "prefeitura" and ("DISPENSA" in desc or "INEXIGIBILIDADE" in desc):
                agg["dispensa"][0] += 1
                agg["dispensa"][1] += x.get("pago") or 0
            if "ADITIVO" in desc:
                agg["aditivo"][0] += 1
                agg["aditivo"][1] += x.get("pago") or 0
            if (x.get("empenhado") or 0) >= 100_000 and (x.get("data") or "9999") <= f"{ANO}-08-31" \
                    and not (x.get("pago") or 0) and len(doc) == 14:
                antigo[0] += 1
                antigo[1] += x["empenhado"]
                a6.append({"ente": ente, "cidade": cidade, "slug": slug, "data": x.get("data"),
                           "empenho": str(x.get("empenho") or ""),
                           "fornecedor": cd.sem_cpf(x.get("fornecedor")),
                           "empenhado": round(x["empenhado"], 2),
                           "descricao": cd.sem_cpf((x.get("descricao") or "")[:180])})
            if len(doc) == 14 and str(x.get("natureza") or "") in cd.NATUREZAS:
                pago_recorte[doc] += x.get("pago") or 0
                total_recorte += x.get("pago") or 0
                if (x.get("pago") or 0) > 0:
                    cidades_por_cnpj[doc].add(cidade)
                    nome_por_cnpj.setdefault(doc, cd.sem_cpf(x.get("fornecedor")))
        if agg["dispensa"][0]:
            a3_pref.append({"cidade": cidade, "slug": slug, "empenhos": agg["dispensa"][0],
                            "pago": round(agg["dispensa"][1], 2)})
        if agg["aditivo"][0]:
            a4.append({"ente": ente, "cidade": cidade, "slug": slug, "empenhos": agg["aditivo"][0],
                       "pago": round(agg["aditivo"][1], 2)})
        if pago_recorte and total_recorte > 0:
            doc, pago = pago_recorte.most_common(1)[0]
            pct = pago / total_recorte * 100
            if pct >= 15:
                a5.append({"ente": ente, "cidade": cidade, "slug": slug,
                           "fornecedor": nome_por_cnpj.get(doc) or doc, "cnpj": doc,
                           "pago": round(pago, 2), "totalRecorte": round(total_recorte, 2),
                           "percentual": round(pct, 1)})
        # A2 — só coleta completa, com ressalva (ver página)
        if contratos and len(contratos) >= (bloco.get("totalContratos") or 0):
            ls, _meta = cd.linhas(ente, d, reg)
            for f in ls:
                if f["contratos"] and f["pago"] > f["totalContratos"] + 0.005 and f["pago"] >= 50_000:
                    a2.append({"ente": ente, "cidade": cidade, "slug": slug,
                               "fornecedor": cd.sem_cpf(f["nome"]), "cnpj": f["cnpj"],
                               "contratos": len(f["contratos"]),
                               "totalContratos": f["totalContratos"], "pago": f["pago"]})
        # A7/A8/A10/A12 — por fornecedor (só CNPJ) dentro do órgão
        por_forn = collections.defaultdict(list)
        for x in empenhos:
            doc = _dig(x.get("documento") or x.get("cnpj"))
            if len(doc) == 14:
                por_forn[doc].append(x)
        for doc, xs in por_forn.items():
            nome = cd.sem_cpf(xs[0].get("fornecedor"))
            pago_orgao_cnpj[(ente, slug, cidade, doc)] = [
                sum(x.get("pago") or 0 for x in xs), len(xs), nome]
            disp = [x for x in xs if "DISPENSA" in cd.sa(x.get("descricao"))
                    or "INEXIGIBILIDADE" in cd.sa(x.get("descricao"))]
            if len(disp) >= 3 and sum(x.get("pago") or 0 for x in disp) >= 50_000:
                a7.append({"ente": ente, "cidade": cidade, "slug": slug, "fornecedor": nome,
                           "cnpj": doc, "empenhos": len(disp),
                           "pago": round(sum(x.get("pago") or 0 for x in disp), 2)})
            # A8: janela de 30 dias com 3+ empenhos de R$ 5–60 mil somando R$ 100 mil+
            cand = sorted((x for x in xs if 5_000 <= (x.get("empenhado") or 0) <= 60_000
                           and x.get("data")), key=lambda x: x["data"])
            melhor = None
            for i, x in enumerate(cand):
                ini = date.fromisoformat(x["data"][:10])
                janela = [y for y in cand[i:] if (date.fromisoformat(y["data"][:10]) - ini).days <= 30]
                soma = sum(y.get("empenhado") or 0 for y in janela)
                if len(janela) >= 3 and soma >= 100_000 and (melhor is None or soma > melhor[0]):
                    melhor = (soma, len(janela), x["data"][:10])
            if melhor:
                a8.append({"ente": ente, "cidade": cidade, "slug": slug, "fornecedor": nome,
                           "cnpj": doc, "empenhos": melhor[1], "empenhado": round(melhor[0], 2),
                           "janelaInicio": melhor[2]})
            # A10: CNPJ aberto há ≤12 meses no primeiro empenho e pago ≥ R$ 100 mil no ano
            reg_cnpj = cnpj_cache.get(doc) or {}
            abertura = (reg_cnpj.get("abertura") or "")[:10]
            datas = sorted(x["data"][:10] for x in xs if x.get("data"))
            pago_total = sum(x.get("pago") or 0 for x in xs)
            if abertura and datas and pago_total >= 100_000:
                idade = (date.fromisoformat(datas[0]) - date.fromisoformat(abertura)).days
                if 0 <= idade <= 365:
                    a10.append({"ente": ente, "cidade": cidade, "slug": slug, "fornecedor": nome,
                                "cnpj": doc, "abertura": abertura, "primeiroEmpenho": datas[0],
                                "idadeDias": idade, "pago": round(pago_total, 2)})
            # A12: aditivo com percentual citado de 25% ou mais na descrição
            for x in xs:
                desc = x.get("descricao") or ""
                if "ADITIVO" not in cd.sa(desc):
                    continue
                pcts = [float(p.replace(",", ".")) for p in
                        re.findall(r"(\d{1,3}(?:[.,]\d+)?)\s*%", desc)]
                if pcts and max(pcts) >= 25:
                    a12.append({"ente": ente, "cidade": cidade, "slug": slug, "data": x.get("data"),
                                "fornecedor": nome, "cnpj": doc, "percentual": max(pcts),
                                "empenhado": round(x.get("empenhado") or 0, 2),
                                "descricao": cd.sem_cpf(desc[:180])})

    # A9 — órgão sem contrato no PNCP (todas as cidades, não só as detalhadas)
    a9 = {"prefeituraZero": [], "camaraNaoEncontrada": [], "camaraZero": []}
    for r in pncp.values():
        if cd.sa(r.get("cidade")) == "CAMPO GRANDE":
            continue  # CG tem bases próprias
        pf, cm = r.get("prefeitura") or {}, r.get("camara") or {}
        if (pf.get("totalContratos") or 0) == 0:
            a9["prefeituraZero"].append(r["cidade"])
        if not cm.get("cnpj"):
            a9["camaraNaoEncontrada"].append({"cidade": r["cidade"], "motivo": cm.get("motivo")})
        elif (cm.get("totalContratos") or 0) == 0:
            a9["camaraZero"].append(r["cidade"])
    # A11 — sócio servidor estadual confirmado recebendo de órgão do interior (15/12/2026)
    empresarial = re.compile(r"Limitada|Empres[aá]rio|EIRELI|Unipessoal|Sociedade Simples|An[oô]nima Fechada", re.I)
    serv = cpf_privado.servidores_socios()
    a11 = []
    for ach in serv.get("achados") or []:
        doc = _dig(ach.get("cnpj"))
        info = cnpj_cache.get(doc) or {}
        if not empresarial.search(info.get("natureza") or ""):
            continue  # associação/cooperativa/economia mista fora, como na auditoria
        for (ente, slug, cidade, cnpj), (pago, n_emp, nome) in pago_orgao_cnpj.items():
            if cnpj == doc and pago >= 50_000:
                # 16/12/2026 (decisão do dono de 16/12/2026): sem nome, cargo ou órgão do servidor — só a
                # empresa, o CNPJ, o valor e o sinal. Um sócio servidor basta: a linha é por órgão + empresa.
                a11.append({"ente": ente, "cidade": cidade, "slug": slug,
                            "fornecedor": cd.sem_cpf(nome or ach.get("empresa")), "cnpj": doc,
                            "pago": round(pago, 2), "empenhos": n_emp,
                            "sinal": "sócio é servidor estadual ativo",
                            "confirmacao": "confirmado por nome e 6 dígitos do CPF (folha do Estado × Receita Federal)"})
    _vistos = set()
    a11 = [x for x in sorted(a11, key=lambda x: -x["pago"])
           if (x["ente"], x["slug"], x["cnpj"]) not in _vistos and not _vistos.add((x["ente"], x["slug"], x["cnpj"]))]
    recorrentes = sorted(
        ({"fornecedor": nome_por_cnpj.get(doc) or doc, "cnpj": doc, "cidades": len(cs),
          "listaCidades": sorted(cs)} for doc, cs in cidades_por_cnpj.items() if len(cs) >= 4),
        key=lambda x: -x["cidades"])

    a1.sort(key=lambda x: -x["valor"])
    a3_cam.sort(key=lambda x: -x["valor"])
    a3_pref.sort(key=lambda x: -x["pago"])
    a4.sort(key=lambda x: -x["pago"])
    a5.sort(key=lambda x: -x["percentual"])
    a6.sort(key=lambda x: -x["empenhado"])
    a2.sort(key=lambda x: -(x["pago"] - x["totalContratos"]))
    a7.sort(key=lambda x: -x["pago"])
    a8.sort(key=lambda x: -x["empenhado"])
    a10.sort(key=lambda x: -x["pago"])
    a12.sort(key=lambda x: -x["percentual"])
    saida = {
        "geradoEm": HOJE.isoformat(), "ano": int(ANO),
        "nota": "Sinais de atenção por critérios objetivos. Nenhum deles indica irregularidade.",
        "orgaosDetalhados": n_orgaos,
        "criterios": {
            "a1": "contrato PNCP de R$ 50 mil ou mais, assinado há 90 dias ou mais, sem empenho/despesa do mesmo CNPJ no portal coletado no ano (prefeitura: só contratos já guardados)",
            "a3camara": "contratação da câmara no PNCP com modalidade dispensa ou inexigibilidade e valor homologado (ou estimado) de R$ 50 mil ou mais",
            "a3prefeitura": "empenho da prefeitura cuja descrição cita dispensa ou inexigibilidade — citado na descrição, não é a modalidade oficial",
            "a4": "empenho cuja descrição cita aditivo",
            "a5": "maior fornecedor com 15% ou mais do pago em compras, serviços e obras do órgão; ou mesmo CNPJ pago em 4 ou mais cidades",
            "a6": "empenho de R$ 100 mil ou mais emitido até 31/08 do ano e pago igual a zero na coleta (pode ser obra em andamento)",
            "a9": "prefeitura com zero contrato no PNCP; câmara não encontrada no PNCP ou com zero contrato, na consulta registrada",
            "a2": "pago ao fornecedor no ano acima da soma dos contratos guardados no PNCP, só onde a coleta de contratos está completa — com a ressalva de que o pago pode incluir outros contratos e anos",
            "a7": "3 ou mais empenhos do mesmo órgão ao mesmo fornecedor com dispensa ou inexigibilidade citada na descrição, somando R$ 50 mil ou mais pagos — citado na descrição, não é a modalidade oficial",
            "a8": "3 ou mais empenhos do mesmo órgão ao mesmo fornecedor em 30 dias, cada um entre R$ 5 mil e R$ 60 mil, somando R$ 100 mil ou mais empenhados — compra recorrente pode explicar",
            "a10": "empresa aberta há 12 meses ou menos na data do primeiro empenho do órgão, com R$ 100 mil ou mais pagos no ano — só entre os CNPJs já consultados na Receita Federal",
            "a12": "descrição do empenho cita aditivo e percentual de 25% ou mais — percentual citado no texto, não conferido no contrato original",
            "a11": "sócio de empresa de natureza empresarial que recebeu R$ 50 mil ou mais pagos de um órgão do interior no ano e é servidor estadual ativo, confirmado por nome e 6 dígitos do CPF (folha do Estado × Receita Federal); sem nome, cargo ou CPF do servidor (decisão do dono de 16/12/2026: o nome publicado em 15/12/2026 foi retirado). Servidor municipal e doador de campanha municipal ficam não verificados até a coleta nominal e a de doadores do interior fecharem — homônimo sem confirmação não é caso"},
        "a1": {"total": len(a1), "valor": round(sum(x["valor"] for x in a1), 2), "itens": a1[:60]},
        "a3camara": {"total": len(a3_cam), "valor": round(sum(x["valor"] for x in a3_cam), 2),
                     "itens": a3_cam[:60]},
        "a3prefeitura": {"orgaos": len(a3_pref), "empenhos": sum(x["empenhos"] for x in a3_pref),
                         "pago": round(sum(x["pago"] for x in a3_pref), 2), "itens": a3_pref},
        "a4": {"orgaos": len(a4), "empenhos": sum(x["empenhos"] for x in a4),
               "pago": round(sum(x["pago"] for x in a4), 2), "itens": a4},
        "a5": {"orgaos": len(a5), "itens": a5, "recorrentes": recorrentes[:30],
               "totalRecorrentes": len(recorrentes)},
        "a6": {"total": len(a6), "empenhado": round(sum(x["empenhado"] for x in a6), 2),
               "itens": a6[:60]},
        "a9": a9,
        "a2": {"total": len(a2), "itens": a2[:60],
               "ressalva": "O pago ao fornecedor pode incluir outros contratos e outros anos — "
                           "não é o pago deste contrato. Este alerta só aparece onde a coleta de "
                           "contratos do PNCP está completa e nunca deve ser lido sem esta ressalva."},
        "a7": {"total": len(a7), "valor": round(sum(x["pago"] for x in a7), 2), "itens": a7[:60]},
        "a8": {"total": len(a8), "valor": round(sum(x["empenhado"] for x in a8), 2), "itens": a8[:60]},
        "a10": {"total": len(a10), "valor": round(sum(x["pago"] for x in a10), 2),
                "cnpjsConsultados": len(cnpj_cache), "itens": a10[:60]},
        "a12": {"total": len(a12), "itens": a12[:60]},
        "a11": {"total": len(a11), "valor": round(sum(x["pago"] for x in a11), 2),
                "mesFolhaEstado": serv.get("mesFolha"),
                "naoVerificado": "servidor municipal: a folha nominal do interior ainda não é cruzada "
                                 "(só totais são gravados); doador de campanha municipal: a coleta de "
                                 "doadores de prefeito/vereador do interior entrou na rotina em "
                                 "15/12/2026 e o cruzamento confirmado (nome + 6 dígitos do CPF) "
                                 "começa quando ela fechar. Homônimo sem confirmação não é publicado.",
                "itens": a11[:60]},
    }
    (DADOS / "alertas_contratos_interior.json").write_text(
        json.dumps(saida, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ alertas_contratos_interior.json — A1 {len(a1)}, A3 câmara {len(a3_cam)}, "
          f"A3 prefeitura {saida['a3prefeitura']['empenhos']} empenhos, A4 {saida['a4']['empenhos']}, "
          f"A5 {len(a5)} órgãos + {len(recorrentes)} recorrentes, A6 {len(a6)}, "
          f"A9 pref {len(a9['prefeituraZero'])} / câm não encontrada {len(a9['camaraNaoEncontrada'])} "
          f"/ câm zero {len(a9['camaraZero'])}, A2 {len(a2)} (com ressalva), "
          f"A7 {len(a7)}, A8 {len(a8)}, A10 {len(a10)}, A12 {len(a12)}, A11 sócio servidor {len(a11)}")


if __name__ == "__main__":
    main()
