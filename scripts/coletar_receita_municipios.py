#!/usr/bin/env python3
"""Receita de cada município de MS (plano item 3, 15/12/2026): FPM, ICMS, IPVA,
FUNDEB e receita corrente líquida dos últimos 12 meses, do RREO Anexo 03 que cada
prefeitura envia ao Tesouro Nacional (SICONFI). Só municípios de MS (IBGE 50).
Município sem RREO no período entra como "não verificado" com motivo.
Grava dados/receita_municipios.json."""
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent))
from datas_cg import hoje
import json, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests

RAIZ = Path(__file__).resolve().parent.parent
CONTAS = {"RO1.7.1.1.51.0.0": "fpm", "RO1.7.2.1.50.0.0": "icms",
          "RO1.7.2.1.51.0.0": "ipva", "RO1.7.5.1.00.0.0": "fundeb",
          "RO1.0.0.0.00.0.0": "receitaTotal", "RO1.1.0.0.00.0.0": "impostos"}
API = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt"
CONTAS_03 = {"RREO3CotaParteDoFPM": "fpm", "RREO3CotaParteDoICMS": "icms",
             "RREO3CotaParteDoIPVA": "ipva", "RREO3TransferenciasDoFUNDEB": "fundeb",
             "RREO3ReceitaCorrenteLiquida": "rcl"}


def _rreo(ibge, ano, periodo, anexo):
    """Itens do RREO (completo ou simplificado) na esfera municipal; consórcio fora."""
    for tipo in ("RREO", "RREO Simplificado"):
        try:
            r = requests.get(f"{API}/rreo", params={"an_exercicio": ano, "nr_periodo": periodo,
                                                    "co_tipo_demonstrativo": tipo, "co_esfera": "M",
                                                    "id_ente": ibge, "no_anexo": anexo}, timeout=60)
            it = [i for i in (r.json().get("items") or []) if i.get("esfera") == "M"
                  and str(i.get("cod_ibge")) == ibge] if r.ok else []
        except Exception:
            it = []
        if it:
            return tipo, it
    return None, []


def receita_12m(ibge, ano):
    """Últimos 12 meses correntes: total por soma móvel do RREO-Anexo 01
    (atual + ano anterior fechado − mesmo período do ano anterior) e
    FPM/ICMS/IPVA/FUNDEB/RCL do Anexo 03, com a referência real de cada um
    (simplificado só publica o Anexo 03 no fechamento do semestre)."""
    for periodo in (6, 5, 4, 3, 2, 1):
        tipo, it = _rreo(ibge, ano, periodo, "RREO-Anexo 01")
        if not it:
            continue
        atual = next((i["valor"] for i in it if i["cod_conta"] == "ReceitasExcetoIntraOrcamentarias"
                      and i["coluna"] == "Até o Bimestre (c)"), None)
        if atual is None:
            continue
        _, fechado = _rreo(ibge, ano - 1, 6, "RREO-Anexo 01")
        _, mesmo = _rreo(ibge, ano - 1, periodo, "RREO-Anexo 01")
        pega = lambda lst: next((i["valor"] for i in lst if i["cod_conta"] == "ReceitasExcetoIntraOrcamentarias"
                                 and i["coluna"] == "Até o Bimestre (c)"), None)
        f, m = pega(fechado), pega(mesmo)
        if f is None or m is None:
            return None
        reg = {"receitaTotal12m": round(atual + f - m, 2), "ano": ano, "bimestre": periodo,
               "mesReferencia": f"{periodo * 2:02d}/{ano}", "tipo": tipo}
        for p3 in (periodo, 3, 6):
            if p3 > periodo and periodo != 6:
                continue
            _, it3 = _rreo(ibge, ano, p3, "RREO-Anexo 03")
            vals = {CONTAS_03[i["cod_conta"]]: i["valor"] for i in it3
                    if i["cod_conta"] in CONTAS_03 and i["coluna"] == "TOTAL (ÚLTIMOS 12 MESES)"}
            if vals.get("fpm") is not None:
                reg["componentes12m"] = {**vals, "bimestre": p3, "mesReferencia": f"{p3 * 2:02d}/{ano}"}
                break
        return reg
    return None


def coletar():
    base = json.load(open(RAIZ / "dados/camada_basica.json"))["municipios"]
    ano = int(str(hoje())[:4]) - 1  # DCA do último ano fechado
    saida = {"geradoEm": str(hoje()), "fonte": "SICONFI/Tesouro Nacional, DCA Anexo I-C (receitas brutas realizadas do ano fechado)",
             "municipios": {}}
    def um(par):
        ibge, m = par
        if not ibge.startswith("50"):
            return ibge, {"cidade": m["cidade"], "ibge": ibge, "naoVerificado": "fora de MS"}
        reg = {"cidade": m["cidade"], "ibge": ibge}
        achou = False
        for periodo in (0,):
            url = ("https://apidatalake.tesouro.gov.br/ords/siconfi/tt/dca"
                   f"?an_exercicio={ano}&id_ente={ibge}&no_anexo=DCA-Anexo%20I-C")
            try:
                r = requests.get(url, timeout=60)
                items = r.json().get("items", []) if r.ok else []
            except Exception:
                items = []
            vals = {CONTAS[i["cod_conta"]]: i["valor"] for i in items
                    if i["cod_conta"] in CONTAS and "Brutas" in i["coluna"]}
            if vals.get("fpm") is not None:
                reg.update(vals, ano=ano, periodo=periodo, fonteUrl=url)
                achou = True
                break
            time.sleep(0.2)
        if not achou:
            reg["naoVerificado"] = ("não verificado: a prefeitura não tem DCA Anexo I-C publicado no SICONFI "
                                    f"para {ano} até esta coleta ({str(hoje())[:10]})")
        r12 = receita_12m(ibge, ano + 1)
        if r12:
            reg["ultimos12m"] = r12
        else:
            reg["ultimos12mNaoVerificado"] = ("não verificado: sem RREO-Anexo 01 bimestral no SICONFI "
                                              "para montar os últimos 12 meses")
        return ibge, reg
    with ThreadPoolExecutor(8) as ex:
        for ibge, reg in ex.map(um, sorted(base.items())):
            saida["municipios"][ibge] = reg
    (RAIZ / "dados/receita_municipios.json").write_text(json.dumps(saida, ensure_ascii=False))
    ok = sum(1 for v in saida["municipios"].values() if "naoVerificado" not in v)
    print(f"✅ receita_municipios.json: {ok} de {len(saida['municipios'])} municípios com RREO")


if __name__ == "__main__":
    coletar()
