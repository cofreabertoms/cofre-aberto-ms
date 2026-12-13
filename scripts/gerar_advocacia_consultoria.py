#!/usr/bin/env python3
"""Cofre Aberto MS — Advocacia, consultoria e assessoria no interior (item 11 aprovado pelo dono em 13/12/2026).

Universo: empenhos/despesas já coletados das prefeituras (entidade principal) e câmaras
do interior com portal coletado, no ano. Campo Grande e Governo do Estado fora do recorte.
Classificação pelo NOME do fornecedor, nesta ordem (critério escrito na página):
  advocacia/jurídico  nome contém ADVOCACIA, ADVOGADOS, JURÍDICO ou JURÍDICA
  consultoria         nome contém CONSULTORIA (e não caiu em advocacia)
  assessoria          nome contém ASSESSORIA (e não caiu nos anteriores)
Pseudo-fornecedores internos (nome começando com FOLHA ou PESSOAL — folha, não escritório)
ficam fora. Só fornecedor com CNPJ; sem CPF, sem nome de servidor.
Dois totais lado a lado: só pelo nome e nome + natureza de serviço (339035 consultoria /
339039 outros serviços de terceiros PJ) — empresa de engenharia e consultoria paga por
obra entra no primeiro e não no segundo, e a diferença fica visível.

Gera dados/advocacia_consultoria_interior.json; a página é /advocacia-e-consultoria-ms/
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
GRUPOS = {"advocacia": "Advocacia/jurídico", "consultoria": "Consultoria", "assessoria": "Assessoria"}
NATUREZAS_SERVICO = {"339035", "339039"}


def classifica(nome):
    n = cd.sa(nome)
    if n.startswith(("FOLHA", "PESSOAL")):
        return None
    if any(p in n for p in ("ADVOCACIA", "ADVOGADOS", "JURIDICO", "JURIDICA")):
        return "advocacia"
    if "CONSULTORIA" in n:
        return "consultoria"
    if "ASSESSORIA" in n:
        return "assessoria"
    return None


def main():
    grupos = {g: {"pago": 0.0, "empenhado": 0.0, "pagoServico": 0.0, "empenhos": 0,
                  "cnpjs": set(), "cidades": set(), "prefeitura": 0.0, "camara": 0.0}
              for g in GRUPOS}
    forn = {}
    peso_orgao = []
    n_orgaos = {"prefeitura": 0, "camara": 0}
    for ente, slug, d, empenhos in orgaos():
        n_orgaos[ente] += 1
        cidade = d["cidade"]
        pago_orgao = sum(x.get("pago") or 0 for x in empenhos)
        pago_grupos_orgao = 0.0
        for x in empenhos:
            g = classifica(x.get("fornecedor"))
            doc = re.sub(r"\D", "", x.get("documento") or x.get("cnpj") or "")
            if not g or len(doc) != 14:
                continue
            pago, emp = x.get("pago") or 0, x.get("empenhado") or 0
            gr = grupos[g]
            gr["pago"] += pago
            gr["empenhado"] += emp
            gr["empenhos"] += 1
            gr["cnpjs"].add(doc)
            gr["cidades"].add(cidade)
            gr[ente] += pago
            if str(x.get("natureza") or "") in NATUREZAS_SERVICO:
                gr["pagoServico"] += pago
            pago_grupos_orgao += pago
            f = forn.setdefault(doc, {"cnpj": doc, "nome": cd.sem_cpf(x.get("fornecedor")),
                                      "grupo": g, "pago": 0.0, "empenhado": 0.0, "empenhos": 0,
                                      "cidades": set(), "orgaos": set()})
            f["pago"] += pago
            f["empenhado"] += emp
            f["empenhos"] += 1
            f["cidades"].add(cidade)
            f["orgaos"].add(f"{ente}:{cidade}")
        if pago_orgao > 0 and pago_grupos_orgao > 0:
            peso_orgao.append({"ente": ente, "cidade": cidade, "slug": slug,
                               "pagoGrupos": round(pago_grupos_orgao, 2),
                               "pagoOrgao": round(pago_orgao, 2),
                               "percentual": round(pago_grupos_orgao / pago_orgao * 100, 1)})
    ranking = sorted(forn.values(), key=lambda f: -f["pago"])
    for f in ranking:
        f["pago"] = round(f["pago"], 2)
        f["empenhado"] = round(f["empenhado"], 2)
        f["nCidades"] = len(f.pop("cidades"))
        f["nOrgaos"] = len(f.pop("orgaos"))
    peso_orgao.sort(key=lambda x: -x["percentual"])
    saida = {
        "geradoEm": HOJE.isoformat(), "ano": HOJE.year, "orgaosDetalhados": n_orgaos,
        "criterio": "classificação pelo nome do fornecedor, nesta ordem: advocacia/jurídico "
                    "(ADVOCACIA, ADVOGADOS, JURÍDICO, JURÍDICA), consultoria (CONSULTORIA), "
                    "assessoria (ASSESSORIA); pseudo-fornecedores internos de folha fora; "
                    "só CNPJ. Total nome+serviço exige também a natureza 339035 ou 339039.",
        "grupos": {g: {"rotulo": GRUPOS[g], "pago": round(v["pago"], 2),
                       "empenhado": round(v["empenhado"], 2),
                       "pagoNomeServico": round(v["pagoServico"], 2),
                       "empenhos": v["empenhos"], "cnpjs": len(v["cnpjs"]),
                       "cidades": len(v["cidades"]),
                       "prefeitura": round(v["prefeitura"], 2), "camara": round(v["camara"], 2)}
                   for g, v in grupos.items()},
        "totalPago": round(sum(v["pago"] for v in grupos.values()), 2),
        "ranking": ranking[:60],
        "porGrupo": {g: [f for f in ranking if f["grupo"] == g][:20] for g in GRUPOS},
        "pesoOrgao": peso_orgao[:20],
    }
    (DADOS / "advocacia_consultoria_interior.json").write_text(
        json.dumps(saida, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ advocacia_consultoria_interior.json — total R$ {saida['totalPago']:,.2f} | " +
          " | ".join(f"{g} R$ {v['pago']:,.2f} ({v['cnpjs']} CNPJs, {v['cidades']} cidades; "
                     f"nome+serviço R$ {v['pagoNomeServico']:,.2f})"
                     for g, v in saida["grupos"].items()))


if __name__ == "__main__":
    main()
