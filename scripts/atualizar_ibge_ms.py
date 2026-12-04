#!/usr/bin/env python3
"""
Cofre Aberto MS — malha dos municípios de MS e população (IBGE), salvas no site.

Baixa da API de serviços do IBGE (servicodados.ibge.gov.br):
  - malha municipal de MS (UF 50), qualidade intermediária, em GeoJSON;
  - nomes e códigos dos 79 municípios;
  - população residente estimada (tabela 6579, variável 9324), último ano publicado.

Simplifica a malha sem abrir buracos entre vizinhos (as divisas compartilhadas são
simplificadas uma vez só e usadas pelos dois municípios), projeta em SVG e grava
dados/ibge_ms.json. A página /municipio/ (gerar_paginas_municipios.py) desenha o mapa a
partir desse arquivo: nada é buscado fora do site quando a página carrega.

Não faz parte da coleta diária: rode à mão quando o IBGE publicar nova estimativa de
população (em geral em agosto) ou nova malha.
    python3 scripts/atualizar_ibge_ms.py
"""

import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora as _agora_cg, agora_local as _agora_local_cg  # noqa: E402,F401 — datas em Campo Grande
import json, math, sys, urllib.request
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAIDA = ROOT / "dados" / "ibge_ms.json"
API = "https://servicodados.ibge.gov.br/api"
URL_MALHA = f"{API}/v3/malhas/estados/50?intrarregiao=municipio&formato=application/vnd.geo+json&qualidade=intermediaria"
URL_MUN = f"{API}/v1/localidades/estados/50/municipios"
URL_POP = f"{API}/v3/agregados/6579/periodos/-1/variaveis/9324?localidades=N6[N3[50]]"
LARGURA = 600          # largura do viewBox do SVG
TOLERANCIA = 0.9       # Douglas-Peucker, em unidades do viewBox (≈ 1,1 km)


def baixar(url):
    req = urllib.request.Request(url, headers={"User-Agent": "CofreAbertoMS/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def dp(pts, tol):
    """Douglas-Peucker iterativo (mantém o primeiro e o último ponto)."""
    if len(pts) < 3:
        return list(pts)
    manter = [False] * len(pts)
    manter[0] = manter[-1] = True
    pilha = [(0, len(pts) - 1)]
    while pilha:
        i, j = pilha.pop()
        (x1, y1), (x2, y2) = pts[i], pts[j]
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy)
        mx, mk = -1.0, -1
        for k in range(i + 1, j):
            x, y = pts[k]
            d = abs(dy * (x - x1) - dx * (y - y1)) / n if n else math.hypot(x - x1, y - y1)
            if d > mx:
                mx, mk = d, k
        if mx > tol:
            manter[mk] = True
            pilha += [(i, mk), (mk, j)]
    return [p for p, m in zip(pts, manter) if m]


def simplificar(aneis, tol):
    """aneis: {(codigo, nº do anel): [ponto, ...]} (anel fechado sem repetir o 1º ponto no fim).
    Divide cada anel em trechos entre 'nós' (pontos onde muda o conjunto de municípios que
    passam por ali) e simplifica cada trecho uma vez só, para os dois lados da divisa."""
    donos = {}
    for cod, anel in aneis.items():
        for p in anel:
            donos.setdefault(p, set()).add(cod)
    cache, saida = {}, {}
    for cod, anel in aneis.items():
        n = len(anel)
        nos = [i for i in range(n) if donos[anel[i]] != donos[anel[i - 1]] or donos[anel[i]] != donos[anel[(i + 1) % n]]
               or len(donos[anel[i]]) > 2]
        if not nos:  # anel sem vizinho mudando (todo dentro da divisa do estado): fixa dois pontos opostos
            nos = [0, n // 2]
        novo = []
        for a, b in zip(nos, nos[1:] + [nos[0] + n]):
            trecho = [anel[k % n] for k in range(a, b + 1)]
            chave = tuple(trecho)
            inv = chave[::-1]
            if chave in cache:
                s = cache[chave]
            elif inv in cache:
                s = cache[inv][::-1]
            else:
                base = min(chave, inv)
                s0 = dp(list(base), tol)
                cache[base] = s0
                s = s0 if base == chave else s0[::-1]
            novo.extend(s[:-1])
        if len(novo) < 3:
            novo = [anel[i] for i in sorted(set(nos))][:3]
        saida[cod] = novo
    return saida


def caminho(pts):
    """Caminho SVG compacto: 1º ponto absoluto, depois deslocamentos relativos (1 casa decimal)."""
    q = [(round(x * 10), round(y * 10)) for x, y in pts]
    s = [f"M{q[0][0] / 10:g} {q[0][1] / 10:g}l"]
    px, py = q[0]
    partes = []
    for x, y in q[1:]:
        dx, dy = x - px, y - py
        if dx or dy:
            partes.append(f"{dx / 10:g} {dy / 10:g}")
        px, py = x, y
    return s[0] + " ".join(partes).replace(" -", "-") + "z"


def main():
    malha, muns, pop = baixar(URL_MALHA), baixar(URL_MUN), baixar(URL_POP)
    nomes = {str(m["id"]): m["nome"] for m in muns}
    serie = pop[0]["resultados"][0]["series"]
    ano_pop = max(int(a) for s in serie for a in s["serie"])
    populacao = {s["localidade"]["id"]: int(s["serie"][str(ano_pop)]) for s in serie if (s["serie"].get(str(ano_pop)) or "").isdigit()}

    feats = malha["features"]
    if len(feats) != 79 or len(nomes) != 79:
        sys.exit(f"⛔ esperava 79 municípios; veio malha={len(feats)} nomes={len(nomes)}")
    todos = [(lon, lat) for f in feats for anel in f["geometry"]["coordinates"] for lon, lat in anel]
    lon0, lon1 = min(p[0] for p in todos), max(p[0] for p in todos)
    lat0, lat1 = min(p[1] for p in todos), max(p[1] for p in todos)
    k = math.cos(math.radians((lat0 + lat1) / 2))
    esc = LARGURA / ((lon1 - lon0) * k)
    altura = (lat1 - lat0) * esc

    def proj(lon, lat):
        return ((lon - lon0) * k * esc, (lat1 - lat) * esc)

    aneis = {}
    for f in feats:
        g = f["geometry"]
        polis = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        n = 0
        for poli in polis:
            for anel in poli:  # contorno e buracos (ex.: Ladário fica dentro de Corumbá)
                anel = [tuple(p) for p in anel]
                if anel[0] == anel[-1]:
                    anel = anel[:-1]
                aneis[(f["properties"]["codarea"], n)] = anel
                n += 1
    simples = simplificar(aneis, TOLERANCIA / esc)
    por_mun = {}
    for (cod, n), pts in sorted(simples.items()):
        por_mun.setdefault(cod, []).append(pts)

    municipios = []
    for cod in sorted(por_mun, key=lambda c: nomes[c]):
        aneis_p = [[proj(*p) for p in anel] for anel in por_mun[cod]]
        pts = aneis_p[0]
        cx = sum(x for x, _ in pts) / len(pts)
        cy = sum(y for _, y in pts) / len(pts)
        municipios.append({"codigo": cod, "nome": nomes[cod], "populacao": populacao.get(cod),
                           "d": "".join(caminho(a) for a in aneis_p), "cx": round(cx, 1), "cy": round(cy, 1)})
    saida = {
        "fonte": "IBGE — malha municipal (API de malhas, qualidade intermediária) e população residente estimada (tabela 6579)",
        "urls": {"malha": URL_MALHA, "municipios": URL_MUN, "populacao": URL_POP},
        "baixadoEm": _hoje_cg().isoformat(), "anoPopulacao": ano_pop,
        "viewBox": f"0 0 {LARGURA} {math.ceil(altura)}",
        "pontosOriginais": len(todos), "pontosSimplificados": sum(len(v) for v in simples.values()),
        "municipios": municipios,
    }
    SAIDA.write_text(json.dumps(saida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    sem_pop = [m["nome"] for m in municipios if not m["populacao"]]
    print(f"✅ {SAIDA.relative_to(ROOT)} — {len(municipios)} municípios, população {ano_pop}, "
          f"{saida['pontosOriginais']} → {saida['pontosSimplificados']} pontos, {SAIDA.stat().st_size // 1024} KB"
          + (f"; sem população: {sem_pop}" if sem_pop else ""))


if __name__ == "__main__":
    main()
