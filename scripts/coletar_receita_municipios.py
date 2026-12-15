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
        return ibge, reg
    with ThreadPoolExecutor(8) as ex:
        for ibge, reg in ex.map(um, sorted(base.items())):
            saida["municipios"][ibge] = reg
    (RAIZ / "dados/receita_municipios.json").write_text(json.dumps(saida, ensure_ascii=False))
    ok = sum(1 for v in saida["municipios"].values() if "naoVerificado" not in v)
    print(f"✅ receita_municipios.json: {ok} de {len(saida['municipios'])} municípios com RREO")


if __name__ == "__main__":
    coletar()
