#!/usr/bin/env python3
"""Diário Oficial da ASSOMASUL (municípios de MS) — aprovado pelo dono em
17/12/2026, fase 2 depois do piloto DIOGRANDE.

Edição diária gigante (centenas de páginas, edital de seletivo misturado e
CPF em lista de candidatos): o CPF é descartado na entrada (diarios_comum)
e só ato de fiscalização entra. Município identificado pelo sumário da
edição e conferido contra a lista de municípios de MS já coletados
(IBGE iniciado em 50); seção fora da lista fica sem município, nunca
inventada. PDF original não gravado: metadados, SHA-256 e link oficial.
"""
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from datas_cg import agora_local  # noqa: E402
import diarios_comum as dc  # noqa: E402

SAIDA = dc.DADOS / "assomasul.json"
LISTA = "https://www.diariooficialms.com.br"


def municipios_ms():
    nomes = {}
    for f in (dc.DADOS / "prefeituras").glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        if str(d.get("ibge") or "").startswith("50") and d.get("cidade"):
            nomes[dc.norm(d["cidade"])] = (d["cidade"], str(d["ibge"]))
    return nomes


def edicoes_do_dia(sessao, dia):
    r = sessao.get(LISTA, params={"data": dia.strftime("%d/%m/%Y")}, timeout=60,
                   headers={"X-Requested-With": "XMLHttpRequest",
                            "Referer": LISTA + "/assomasul"})
    if r.status_code != 200:
        return []
    out = []
    for url in re.findall(r'href="([^"]+\.pdf)"', r.text):
        nome = url.rsplit("/", 1)[-1]
        m = re.match(r"(\d+)---", nome)
        if not m:
            continue
        out.append({"numero": int(m.group(1)), "data": dia.isoformat(), "url": url,
                    "suplemento": "SUPLEMENTO" in nome.upper()})
    return out


def secoes_do_sumario(paginas, municipios):
    secoes = []
    for p in paginas[:3]:
        for m in re.finditer(r"(Prefeitura Municipal de|Câmara Municipal de|Camara Municipal de)\s+"
                             r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-ZÁÉÍÓÚÂÊÔÃÕÇ ]{2,40}?)\s+(\d{1,4})\s*(?:\n|$)", p):
            nome = dc.norm(m.group(2))
            if nome in municipios:
                cidade, ibge = municipios[nome]
                tipo = "Câmara" if "mara" in m.group(1) else "Prefeitura"
                secoes.append((int(m.group(3)), f"{tipo} de {cidade}"))
    return sorted(set(secoes))


def coletar(dias=4):
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "CofreAbertoMS/1.0 (transparencia publica)"
    atual = {}
    if SAIDA.exists():
        try:
            atual = json.loads(SAIDA.read_text(encoding="utf-8"))
        except Exception:
            atual = {}
    edicoes = {(e["numero"], e["data"], e["url"]): e for e in atual.get("edicoes") or []}
    atos = {a["id"] + a["data"]: a for a in atual.get("atos") or []}
    municipios = municipios_ms()
    hoje = agora_local().date()
    for delta in range(dias, -1, -1):
        dia = hoje - timedelta(days=delta)
        for ed in edicoes_do_dia(s, dia):
            chave = (ed["numero"], ed["data"], ed["url"])
            if chave in edicoes:
                continue
            try:
                r = s.get(ed["url"], timeout=300)
            except Exception as exc:
                print(f"⚠️ download falhou ({type(exc).__name__}) — edição não gravada"); continue
            if r.status_code != 200 or not r.content.startswith(b"%PDF"):
                print(f"⚠️ ASSOMASUL n. {ed['numero']} {ed['data']}: download falhou — não gravado")
                continue
            paginas, cpf_removidos = dc.paginas_texto(r.content)
            secoes = secoes_do_sumario(paginas, municipios)
            novos = dc.extrair_atos(paginas, ed["numero"], ed["data"], ed["url"], secoes)
            for a in novos:
                a["municipio"] = (a.get("secao") or "").split(" de ", 1)[-1] if a.get("secao") else None
                atos[a["id"] + a["data"]] = a
            edicoes[chave] = {**ed, "paginas": len(paginas), "bytes": len(r.content),
                              "sha256": dc.sha256(r.content), "atos": len(novos),
                              "cpfDescartadosNaEntrada": cpf_removidos,
                              "municipiosNoSumario": len({x[1] for x in secoes})}
            print(f"ASSOMASUL n. {ed['numero']} ({ed['data']}{' suplemento' if ed['suplemento'] else ''}): "
                  f"{len(paginas)} páginas, {len(novos)} atos, {cpf_removidos} CPF descartados na entrada")
    saida = dc.gravar(SAIDA, "Diário Oficial da ASSOMASUL (diariooficialms.com.br/assomasul)",
                      "Aprovado pelo dono em 17/12/2026. CPF descartado na entrada, antes da extração; "
                      "edital de processo seletivo/concurso fora do recorte. Nome de nomeação/exoneração "
                      "publicado por autorização de 17/12/2026, sem CPF. PDF não gravado no repo: "
                      "metadados, SHA-256 e link oficial com página exata. Janela móvel das últimas edições.",
                      edicoes, list(atos.values()),
                      agora_local().strftime("%Y-%m-%dT%H:%M:%S"))
    print(f"✅ assomasul.json: {len(saida['edicoes'])} edições, {len(saida['atos'])} atos")
    return saida


if __name__ == "__main__":
    coletar(int(sys.argv[1]) if len(sys.argv) > 1 else 4)
