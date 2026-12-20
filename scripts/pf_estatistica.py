#!/usr/bin/env python3
"""Pente-fino Fase 4 — estatística com simulação ANTES de qualquer sinal novo (fila privada).

Benford por órgão, comparação por pares (mediana/MAD) e simulação da taxa de falso sinal
sob a hipótese nula (totais log-normais ajustados aos pares) para calibrar limiares.
Nada daqui gera sinal nem vai ao site: é o relatório que o dono vê antes de aprovar uma
trilha estatística nova. Semente fixa = resultado reproduzível.
"""
import math
import random
import statistics
from collections import defaultdict

import pf_motor

BENFORD = [math.log10(1 + 1 / d) for d in range(1, 10)]


def benford(valores):
    """Primeiro dígito dos valores > 0. n < 300 = não verificado (amostra curta demais)."""
    digitos = [int(str(abs(v)).lstrip("0.")[0]) for v in valores if isinstance(v, (int, float)) and v >= 1]
    n = len(digitos)
    if n < 300:
        return {"n": n, "situacao": "não verificado: menos de 300 valores"}
    obs = [digitos.count(d) / n for d in range(1, 10)]
    mad = sum(abs(o - e) for o, e in zip(obs, BENFORD)) / 9
    qui2 = sum((o * n - e * n) ** 2 / (e * n) for o, e in zip(obs, BENFORD))
    faixa = ("conformidade próxima" if mad <= 0.006 else "conformidade aceitável" if mad <= 0.008
             else "conformidade marginal" if mad <= 0.010 else "não conformidade")
    return {"n": n, "mad": round(mad, 4), "quiQuadrado": round(qui2, 1), "faixa": faixa,
            "observado": [round(o, 3) for o in obs], "esperado": [round(e, 3) for e in BENFORD],
            "observacao": "Benford não se aplica a valores tabelados, tetos ou preços fixos; é triagem, não prova"}


def z_robusto(valores):
    """z pela mediana/MAD (0,6745 × (x − mediana) / MAD); MAD 0 = sem dispersão mensurável."""
    if len(valores) < 8:
        return [None] * len(valores)
    med = statistics.median(valores)
    mad = statistics.median([abs(v - med) for v in valores])
    if mad == 0:
        return [None] * len(valores)
    return [0.6745 * (v - med) / mad for v in valores]


def simular_falso_sinal(totais, limiares=(3.5, 5.0), repeticoes=200, semente=20261219):
    """Sob o nulo (totais log-normais com mu/sigma dos pares), quantos órgãos cruzariam
    cada limiar de z robusto só por acaso? É a taxa esperada de falso sinal do limiar."""
    logs = [math.log(v) for v in totais if v > 0]
    if len(logs) < 8:
        return {"situacao": "não verificado: menos de 8 pares"}
    mu, sigma = statistics.mean(logs), statistics.pstdev(logs) or 0.01
    rng = random.Random(semente)
    contagem = {lim: 0 for lim in limiares}
    for _ in range(repeticoes):
        amostra = [math.exp(rng.gauss(mu, sigma)) for _ in logs]
        for z in z_robusto(amostra):
            if z is None:
                continue
            for lim in limiares:
                if z >= lim:
                    contagem[lim] += 1
    return {"pares": len(logs), "repeticoes": repeticoes, "semente": semente,
            "falsoSinalEsperadoPorVarredura": {str(lim): round(contagem[lim] / repeticoes, 2) for lim in limiares},
            "observacao": "simulação sob hipótese nula; limiar só vira sinal depois de aprovado com esta taxa à vista"}


def relatorio(pg):
    por_orgao = defaultdict(list)
    totais = defaultdict(float)
    anos = defaultdict(float)
    for p in pg:
        valor = p.get("empenhado") or p.get("pago") or 0
        if valor > 0:
            por_orgao[(p["ente"], p["slug"], p["cidade"])].append(valor)
            totais[(p["ente"], p["slug"], p["cidade"])] += valor
        dt = pf_motor._d(p.get("data"))
        if dt:
            anos[dt.year] += valor
    benford_orgaos = []
    for (ente, slug, cidade), valores in sorted(por_orgao.items()):
        b = benford(valores)
        if "mad" in b:
            benford_orgaos.append({"ente": ente, "slug": slug, "cidade": cidade, **b})
    benford_orgaos.sort(key=lambda x: -x["mad"])
    simulacao = {}
    for ente in ("prefeitura", "camara"):
        ts = [v for (e, _, _), v in totais.items() if e == ente]
        simulacao[ente] = simular_falso_sinal(ts)
    return {"resumo": {"orgaosComBenford": len(benford_orgaos),
                       "orgaosNaoConformidade": sum(1 for b in benford_orgaos if b["faixa"] == "não conformidade"),
                       "anosNasBases": sorted(anos),
                       "anoEleitoral": ("não verificado: bases com um só ano; comparação eleitoral exige série de 2+ anos"
                                        if len(anos) < 2 else "comparável"),
                       "observacao": "relatório interno de calibração; nenhum sinal novo nasce daqui"},
            "benfordPorOrgao": benford_orgaos[:50], "simulacaoFalsoSinal": simulacao}
