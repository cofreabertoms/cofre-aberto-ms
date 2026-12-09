#!/usr/bin/env python3
"""
Cofre Aberto MS — histórico de um ano fechado (padrão: 2025)

Gera dados/historico_<ano>.json com o gasto MENSAL de cada parlamentar de MS
no ano informado, a partir das mesmas fontes oficiais usadas na coleta diária:

  - Deputados federais de MS — arquivo completo da Câmara (camara.leg.br/cotas)
  - Senadores de MS          — API de dados abertos do Senado (despesas_ceaps)
  - Deputados estaduais      — Portal da Transparência da ALEMS (/ceap/data + /ceap/notas)

Ano fechado não muda, então basta rodar uma vez (ou de novo se a fonte
corrigir algo):   python3 scripts/gerar_historico.py 2025

A Câmara Municipal de CG não entra: a verba indenizatória de anos anteriores
só existe em PDFs escaneados, sem a mesma qualidade de leitura.
"""

import json, re, sys, time
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent))
import coletar_dados as cd  # reaproveita downloads/parsers da coleta diária

from ano_ref import ano_referencia
_args = [a for a in sys.argv[1:] if not a.startswith("--")]
ANO = int(_args[0]) if _args else ano_referencia() - 1
SE_FALTAR = "--se-faltar" in sys.argv   # usado na coleta diária: só gera uma vez por ano fechado
DADOS = cd.DADOS


def mensal_vazio():
    return [0.0] * 12


def normaliza_nome(n):
    return re.sub(r"^Dep\.?\s*", "", n or "", flags=re.I).strip()


# Transição de mandatos (05/12/2026, item 1): o histórico do ano tem TODOS que exerceram mandato no ano, não só quem
# está em exercício hoje — federais pelo arquivo anual da Câmara filtrado pela UF (MS), senadores pela lista do Senado
# de cada legislatura do ano (UF MS) somada aos do arquivo do site, estaduais por quem tem gasto no ano na ALEMS.
def nome_deputado_api(dep_id):
    try:
        x = cd.get_com_retry(f"https://dadosabertos.camara.leg.br/api/v2/deputados/{dep_id}").json().get("dados", {})
        us = x.get("ultimoStatus") or {}
        return us.get("nomeEleitoral") or us.get("nome") or x.get("nomeCivil")
    except Exception:
        return None


def federais_ms(bulk=None, atuais=None, nome_api=None):
    if bulk is None:
        bulk = cd.carregar_ceap_bulk(ANO) or {}   # o arquivo anual já vem filtrado por UF = MS
    if atuais is None:
        atuais = json.load(open(DADOS / "deputados_federais_ms.json", encoding="utf-8"))["deputados"]
    nomes = {d["id"]: d.get("nome") for d in atuais}
    saida = {}
    for dep_id in sorted(set(bulk) | set(nomes)):
        m = mensal_vazio()
        for n in (bulk.get(dep_id) or {}).get("despesas", []):
            if n.get("mes"):
                m[n["mes"] - 1] += n["valor"] or 0
        nome = nomes.get(dep_id) or (nome_api or nome_deputado_api)(dep_id) or str(dep_id)
        saida[str(dep_id)] = {"nome": nome, "mensal": [round(x, 2) for x in m],
                              **({} if dep_id in nomes else {"exerceuNoAno": True})}
    return saida


def legislaturas_do_ano(ano):
    """Legislaturas do Congresso que cobrem o ano (a 57ª vai de 01/02/2023 a 31/01/2027)."""
    return sorted({57 + (ano - 1 - 2023) // 4, 57 + (ano - 2023) // 4})


def senadores_lista_ms(ano, get=None):
    """{id: nome} dos senadores de MS (titulares e suplentes que exerceram) nas legislaturas do ano, pela API do Senado."""
    get = get or (lambda url: requests.get(url, headers={**cd.HEADERS, "Accept": "application/json"}, timeout=60).json())
    ids = {}
    for leg in legislaturas_do_ano(ano):
        try:
            ps = get(f"https://legis.senado.leg.br/dadosabertos/senador/lista/legislatura/{leg}")
            ps = ((ps.get("ListaParlamentarLegislatura") or {}).get("Parlamentares") or {}).get("Parlamentar") or []
            for p in ps if isinstance(ps, list) else [ps]:
                ip = p.get("IdentificacaoParlamentar") or {}
                if ip.get("UfParlamentar") == "MS" and ip.get("CodigoParlamentar"):
                    ids[int(ip["CodigoParlamentar"])] = ip.get("NomeParlamentar")
        except Exception as e:
            cd.log(f"  ⚠️ lista do Senado da {leg}ª legislatura indisponível: {e} — vale a lista do site")
    return ids


def senadores_ms(notas=None, atuais=None, lista=None):
    notas = (cd.carregar_notas_ceaps_senado(ANO) or {}) if notas is None else notas
    if atuais is None:
        atuais = json.load(open(DADOS / "senadores_ms.json", encoding="utf-8"))["senadores"]
    lista = senadores_lista_ms(ANO) if lista is None else lista
    nomes = {int(s["id"]): s["nome"] for s in atuais}
    extra = [{"id": i, "nome": n, "_lista": True} for i, n in lista.items() if i not in nomes and notas.get(i)]
    saida = {}
    for s in [{"id": int(x["id"]), "nome": x["nome"]} for x in atuais] + extra:
        m = mensal_vazio()
        for n in notas.get(s["id"], []):
            if n.get("mes"):
                m[int(n["mes"]) - 1] += n["valor"] or 0
        saida[str(s["id"])] = {"nome": s["nome"], "mensal": [round(x, 2) for x in m], **({"exerceuNoAno": True} if s.get("_lista") else {})}
    return saida


def estaduais():
    base = "https://transparencia2.al.ms.gov.br/ceap"
    h = {**cd.HEADERS, "Accept": "application/json"}
    linhas, pagina = [], 1
    while True:
        r = requests.get(f"{base}/data", params={"ano": ANO, "page": pagina, "perPage": 50}, headers=h, timeout=60)
        r.raise_for_status()
        pag = r.json()
        linhas.extend(pag.get("rows", []))
        if len(linhas) >= pag.get("total", len(linhas)) or not pag.get("rows"):
            break
        pagina += 1
    cd.log(f"  ALEMS {ANO}: {len(linhas)} deputados com gastos")
    saida = {}
    for i, linha in enumerate(linhas):
        nome = normaliza_nome(linha.get("deputado"))
        token = linha.get("detalheToken")
        if not token:
            continue
        m, pagina = mensal_vazio(), 1
        while True:
            r = requests.get(f"{base}/notas", params={"ano": ANO, "token": token, "page": pagina, "perPage": 50},
                             headers=h, timeout=60)
            r.raise_for_status()
            pag = r.json()
            for n in pag.get("rows", []):
                try:
                    mes = int(str(n.get("mes") or "").strip()[:2])
                except ValueError:
                    data = cd._alems_parse_data(n.get("emissao", ""))
                    mes = int(data[5:7]) if re.match(r"\d{4}-\d{2}", data or "") else None
                if mes and 1 <= mes <= 12:
                    m[mes - 1] += cd._alems_parse_valor(n.get("valor"))
            if not pag.get("hasMore"):
                break
            pagina += 1
            time.sleep(0.2)
        saida[nome] = {"nome": nome, "mensal": [round(x, 2) for x in m]}
        cd.log(f"  [{i + 1}/{len(linhas)}] {nome}: R$ {sum(m):,.2f}")
    return saida


if __name__ == "__main__":
    destino = DADOS / f"historico_{ANO}.json"
    if SE_FALTAR and destino.exists():
        atual = json.load(open(destino, encoding="utf-8"))
        if all(atual.get(k) for k in ("federaisMS", "senadoresMS", "estaduais")):
            cd.log(f"Histórico de {ANO} já existe — nada a fazer")
            sys.exit(0)
    cd.log(f"Gerando histórico de {ANO}...")
    dados = {"ano": ANO, "geradoEm": cd.hoje,
             "fontes": {"federais": f"camara.leg.br/cotas/Ano-{ANO}.csv.zip",
                        "senadores": f"adm.senado.gov.br/adm-dadosabertos/api/v1/senadores/despesas_ceaps/{ANO}",
                        "estaduais": f"transparencia2.al.ms.gov.br/ceap (ano={ANO})"}}
    for chave, func in (("federaisMS", federais_ms), ("senadoresMS", senadores_ms), ("estaduais", estaduais)):
        try:
            dados[chave] = func()
            cd.log(f"✅ {chave}: {len(dados[chave])} parlamentares, R$ "
                   f"{sum(sum(x['mensal']) for x in dados[chave].values()):,.2f}")
        except Exception as e:
            cd.log(f"⚠️ {chave}: {e}")
    with open(DADOS / f"historico_{ANO}.json", "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, separators=(",", ":"))
    cd.log(f"✅ historico_{ANO}.json salvo")
