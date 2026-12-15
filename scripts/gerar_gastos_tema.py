#!/usr/bin/env python3
"""Cofre Aberto MS — gastos por tema amplo, pela atividade (CNAE) da empresa.

15/12/2026 (aprovado pelo dono): software/tecnologia, limpeza e vigilância,
treinamentos, alimentação, locação de veículos, combustível e outros temas
grandes que o dado sustenta, reaproveitando credores e o CNAE já coletado do
cadastro da Receita (dados/cnpj_cache.json).

Universo, declarado na página: Governo do Estado (maiores credores fornecedores
listados), Prefeitura de Campo Grande (despesas pagas) e prefeituras/câmaras do
interior com portal coletado (empenhos pagos, entidade principal). Classificação
só pelo CNAE PRINCIPAL, na ordem da tabela TEMAS — cada fornecedor entra em no
máximo um tema, sem dupla contagem; CNAE secundário não classifica. Fornecedor
sem CNAE consultado fica "não verificado" com o motivo e fora dos temas; a
cobertura de cada universo é publicada para o total não parecer completo.
Classificação por atividade da empresa não prova o objeto comprado: empresa de
software paga por outra coisa entra em software — a regra fica escrita na página
e correção é aceita. Só pessoa jurídica; sem CPF.

Gera dados/gastos_tema.json; a página é /gastos-por-tema-ms/
(scripts/gerar_paginas_temas.py). Datas em America/Campo_Grande.
"""
import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from datas_cg import hoje as _hoje_cg  # noqa: E402
import caminho_dinheiro as cd  # noqa: E402
from gerar_alertas_interior import orgaos  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
HOJE = _hoje_cg()

# ordem importa: prefixo específico antes do amplo; primeiro que casa vence
TEMAS = [
    ("combustivel", "Combustível", ("4731", "4681"),
     "CNAE principal 4731 (comércio varejista de combustíveis) ou 4681 (atacadista de combustíveis)"),
    ("locacao_veiculos", "Locação de veículos e máquinas", ("771",),
     "CNAE principal 771 (locação de meios de transporte sem condutor)"),
    ("software_tecnologia", "Software e tecnologia", ("62", "63"),
     "CNAE principal 62 (tecnologia da informação) ou 63 (serviços de informação)"),
    ("limpeza_vigilancia", "Limpeza, vigilância e apoio a edifícios", ("80", "81"),
     "CNAE principal 80 (vigilância e segurança) ou 81 (serviços para edifícios e paisagismo)"),
    ("treinamentos", "Educação e treinamentos", ("85",),
     "CNAE principal 85 (educação, incluindo cursos e treinamentos)"),
    ("alimentacao", "Alimentação", ("56", "471", "472", "463", "10"),
     "CNAE principal 56 (alimentação), 471/472 (varejo de alimentos), 463 (atacado de alimentos) "
     "ou 10 (indústria de alimentos)"),
    ("saude_medicamentos", "Saúde e medicamentos", ("86", "464", "477"),
     "CNAE principal 86 (saúde), 464 (atacado farmacêutico e de artigos médicos) ou 477 (varejo farmacêutico)"),
    ("obras_construcao", "Obras e construção", ("41", "42", "43"),
     "CNAE principal 41, 42 ou 43 (construção)"),
    ("energia_agua_residuos", "Energia, água e resíduos", ("35", "36", "37", "38", "39"),
     "CNAE principal 35 a 39 (energia, água, esgoto e resíduos)"),
    ("transporte", "Transporte e logística", ("49", "50", "51", "52"),
     "CNAE principal 49 a 52 (transporte terrestre, aquaviário, aéreo e armazenagem)"),
    ("publicidade_comunicacao", "Publicidade e comunicação", ("73", "60", "61"),
     "CNAE principal 73 (publicidade), 60 (rádio e TV) ou 61 (telecomunicações)"),
    ("servicos_administrativos", "Serviços administrativos e profissionais", ("69", "70", "71", "74", "78", "82"),
     "CNAE principal 69 a 74, 78 ou 82 (jurídico, consultoria, engenharia, seleção de pessoal e apoio administrativo)"),
]
ROTULO = {t[0]: t[1] for t in TEMAS}


def classifica(cnae):
    """Tema pelo CNAE principal (prefixos em TEMAS, na ordem); None fora dos temas."""
    c = re.sub(r"\D", "", str(cnae or ""))
    if len(c) < 2:
        return None
    for chave, _rotulo, prefixos, _regra in TEMAS:
        if c.startswith(prefixos):
            return chave
    return None


def _dig(t):
    return re.sub(r"\D", "", str(t or ""))


def main():
    cache = cd._jload(DADOS / "cnpj_cache.json") or {}
    temas = {t[0]: {"pago": 0.0, "registros": 0, "cnpjs": set(),
                    "porUniverso": collections.Counter()} for t in TEMAS}
    forn = {}
    cobertura = {}

    def registra(universo, doc, nome, pago, cidade=None):
        doc = _dig(doc)
        cov = cobertura.setdefault(universo, {"pagoRecorte": 0.0, "pagoComCnae": 0.0,
                                              "pagoEmTema": 0.0, "registros": 0,
                                              "registrosSemCnae": 0, "pagoSemCnae": 0.0})
        cov["pagoRecorte"] += pago
        cov["registros"] += 1
        if len(doc) != 14 or cd.sa(nome).startswith(("FOLHA", "PESSOAL")):
            cov["registrosSemCnae"] += 1
            cov["pagoSemCnae"] += pago
            return
        info = cache.get(doc) or {}
        cnae = info.get("cnae")
        if not cnae:
            cov["registrosSemCnae"] += 1
            cov["pagoSemCnae"] += pago
            return
        cov["pagoComCnae"] += pago
        tema = classifica(cnae)
        if not tema:
            return
        cov["pagoEmTema"] += pago
        t = temas[tema]
        t["pago"] += pago
        t["registros"] += 1
        t["cnpjs"].add(doc)
        t["porUniverso"][universo] += pago
        f = forn.setdefault(doc, {"cnpj": doc, "nome": cd.sem_cpf(info.get("razao") or nome),
                                  "tema": tema, "cnae": str(cnae),
                                  "cnaeDesc": info.get("cnaeDesc"),
                                  "pago": 0.0, "registros": 0, "cidades": set(),
                                  "porUniverso": collections.Counter()})
        f["pago"] += pago
        f["registros"] += 1
        f["porUniverso"][universo] += pago
        if cidade:
            f["cidades"].add(cidade)

    gov = cd._jload(DADOS / "governo_ms.json")
    for c in gov.get("credores") or []:
        if c.get("tipo") == "fornecedor":
            registra("governo", c.get("cnpj"), c.get("credor"), c.get("pago") or 0)
    pref = cd._jload(DADOS / "prefeitura.json")
    for x in pref.get("despesas") or []:
        registra("campo_grande", x.get("cnpj"), x.get("fornecedor"), x.get("valor") or 0,
                 "Campo Grande")
    n_orgaos = {"prefeitura": 0, "camara": 0}
    for ente, _slug, d, empenhos in orgaos():
        n_orgaos[ente] += 1
        for x in empenhos:
            registra("interior", x.get("documento") or x.get("cnpj"),
                     x.get("fornecedor"), x.get("pago") or 0, d["cidade"])

    ranking = sorted(forn.values(), key=lambda f: -f["pago"])
    for f in ranking:
        f["pago"] = round(f["pago"], 2)
        f["nCidades"] = len(f.pop("cidades"))
        f["porUniverso"] = {k: round(v, 2) for k, v in f["porUniverso"].items()}
    for cov in cobertura.values():
        for k in ("pagoRecorte", "pagoComCnae", "pagoEmTema", "pagoSemCnae"):
            cov[k] = round(cov[k], 2)
        cov["pctComCnae"] = round(cov["pagoComCnae"] / cov["pagoRecorte"] * 100, 1) if cov["pagoRecorte"] else None
    saida = {
        "geradoEm": HOJE.isoformat(), "ano": HOJE.year, "orgaosInterior": n_orgaos,
        "criterio": "classificação só pelo CNAE principal da empresa no cadastro da Receita, "
                    "na ordem da tabela de temas; cada fornecedor entra em no máximo um tema; "
                    "CNAE secundário não classifica; fornecedor sem CNAE consultado fica não "
                    "verificado e fora dos temas. Atividade da empresa não prova o objeto comprado.",
        "temas": {chave: {"rotulo": ROTULO[chave], "regra": regra,
                          "pago": round(t["pago"], 2), "registros": t["registros"],
                          "cnpjs": len(t["cnpjs"]),
                          "porUniverso": {k: round(v, 2) for k, v in t["porUniverso"].items()}}
                  for chave, _r, _p, regra in TEMAS for t in [temas[chave]]},
        "totalEmTemas": round(sum(t["pago"] for t in temas.values()), 2),
        "cobertura": cobertura,
        "ranking": ranking[:80],
        "porTema": {chave: [f for f in ranking if f["tema"] == chave][:15] for chave in ROTULO},
    }
    (DADOS / "gastos_tema.json").write_text(
        json.dumps(saida, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ gastos_tema.json — R$ {saida['totalEmTemas']:,.2f} em temas | " +
          " | ".join(f"{ROTULO[k]} R$ {v['pago']:,.0f}" for k, v in
                     sorted(saida["temas"].items(), key=lambda kv: -kv[1]["pago"])[:6]))
    for u, cov in cobertura.items():
        print(f"   {u}: recorte R$ {cov['pagoRecorte']:,.0f}, com CNAE {cov['pctComCnae']}%")


if __name__ == "__main__":
    main()
