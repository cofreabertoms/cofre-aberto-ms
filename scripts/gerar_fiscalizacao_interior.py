#!/usr/bin/env python3
"""Fiscalização do interior (plano 15/12/2026, itens 4-10): cruza os dados já
coletados das prefeituras/câmaras do interior. Sinal de atenção, nunca acusação.
Grava dados/fiscalizacao_interior.json."""
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent))
from datas_cg import hoje
import collections, glob, json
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
    return {"totalPago": round(sum(por_cidade.values()), 2), "cidades": len(por_cidade),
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
        mes = max(pm); v = pm[mes]
        if (v.get("servidores") or 0) >= 50:  # abaixo disso a folha coletada é parcial (ex.: Jardim, 7)
            linhas.append({"cidade": d["cidade"], "mes": mes, "servidores": v["servidores"],
                           "proventos": round(v.get("proventos") or 0, 2),
                           "media": round((v.get("proventos") or 0) / v["servidores"], 2)})
    linhas.sort(key=lambda x: -x["media"])
    return {"cidades": len(linhas), "porCidade": linhas,
            "nota": "Folha agregada do último mês coletado em cada portal. Comissionados por cargo, supersalário "
                    "nominal e acúmulo entre órgãos: não verificado — o nome do servidor comum não é gravado; "
                    "o cruzamento exige a folha nominal na coleta, com CPF mascarado só no cofre cifrado."}


def main():
    saida = {"geradoEm": str(hoje()), "obras": obras(), "folha": folha()}
    (RAIZ / "dados/fiscalizacao_interior.json").write_text(json.dumps(saida, ensure_ascii=False))
    print("✅ fiscalizacao_interior.json", saida["obras"]["totalPago"])


if __name__ == "__main__":
    main()
