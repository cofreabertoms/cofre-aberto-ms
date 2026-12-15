#!/usr/bin/env python3
"""Limites constitucionais/LRF das prefeituras de MS (plano item 8 completo,
15/12/2026): saúde 15%, educação/MDE 25% e FUNDEB 70% do RREO-Anexo 14 e
endividamento (DCL/RCL, limite 120%) do RGF-Anexo 06, como cada prefeitura
declarou ao Tesouro Nacional (SICONFI). Só MS (IBGE 50), esfera municipal
(consórcio com o mesmo id_ente fica fora). Município pequeno entrega o
simplificado: Anexo 14 só no fechamento do semestre (3º/6º bimestre) — vale
o último período entregue, com a referência explícita; sem entrega, "não
verificado" com motivo. Grava dados/limites_prefeituras.json."""
import sys as _s, pathlib as _p
_s.path.insert(0, str(_p.Path(__file__).resolve().parent))
from datas_cg import hoje
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests

RAIZ = Path(__file__).resolve().parent.parent
API = "https://apidatalake.tesouro.gov.br/ords/siconfi/tt"
CONTAS_14 = {
    "AplicacaoTotalDasDespesasComAcoesEServicosPublicosDeSaude": "saude",
    "MinimoAnualDasReceitasDeImpostosNaManutencaoEDesenvolvimentoDoEnsinoDemonstrativoSimplificado": "educacao",
    "MinimoAnualDoFUNDEBNaRemuneracaoDoMagisterioComEducacaoInfantilEnsinoFundamentalEMedioDemonstrativoSimplificado": "fundeb",
}


def get(caminho, params):
    try:
        r = requests.get(f"{API}/{caminho}", params=params, timeout=(10, 90))
        return r.json().get("items") or [] if r.ok else []
    except Exception:
        return []


def anexo14(ibge, ano):
    """Último RREO-Anexo 14 entregue (completo ou simplificado), esfera M."""
    for periodo in (6, 5, 4, 3, 2, 1):
        for tipo in ("RREO", "RREO Simplificado"):
            it = [i for i in get("rreo", {"an_exercicio": ano, "nr_periodo": periodo,
                                          "co_tipo_demonstrativo": tipo, "co_esfera": "M",
                                          "id_ente": ibge, "no_anexo": "RREO-Anexo 14"})
                  if i.get("esfera") == "M" and str(i.get("cod_ibge")) == ibge]
            vals = {}
            for i in it:
                chave = CONTAS_14.get(i.get("cod_conta"))
                if not chave:
                    continue
                col = i.get("coluna") or ""
                if col.startswith("% Aplicado"):
                    vals[chave] = i["valor"]
                elif col.startswith("Valor Apurado"):
                    vals[chave + "Valor"] = i["valor"]
            if vals.get("saude") is not None:
                return {**vals, "ano": ano, "bimestre": periodo, "tipo": tipo,
                        "fonteUrl": f"{API}/rreo?an_exercicio={ano}&nr_periodo={periodo}"
                                    f"&co_tipo_demonstrativo={tipo.replace(' ', '%20')}&co_esfera=M"
                                    f"&id_ente={ibge}&no_anexo=RREO-Anexo%2014"}
    return None


def endividamento(ibge, ano):
    """DCL e % sobre a RCL ajustada do RGF-Anexo 06 (poder E), último período."""
    for tipo, per, n in (("RGF", "Q", 3), ("RGF Simplificado", "S", 2), ("RGF", "S", 2),
                         ("RGF", "Q", 2), ("RGF Simplificado", "S", 1), ("RGF", "S", 1), ("RGF", "Q", 1)):
        todos = get("rgf", {"an_exercicio": ano, "in_periodicidade": per, "nr_periodo": n,
                            "co_tipo_demonstrativo": tipo, "co_poder": "E", "id_ente": ibge})
        it = [i for i in todos
              if i.get("anexo") == "RGF-Anexo 06"
              and i.get("cod_conta") == "DividaConsolidadaLiquidaDemonstrativoSimplificado"
              and "consorcio" not in (i.get("instituicao") or "").lower()]
        if not it:
            continue
        valor = next((i["valor"] for i in it if (i.get("coluna") or "").upper().startswith("VALOR")), None)
        pct = next((i["valor"] for i in it if "%" in (i.get("coluna") or "")), None)
        if valor is None:
            continue
        dcl2 = next((i["valor"] for i in todos if i.get("anexo") == "RGF-Anexo 02"
                     and i.get("cod_conta") == "DividaConsolidadaLiquida"
                     and (i.get("coluna") or "").lower().startswith("até")), None)
        div = None
        if dcl2 is not None and abs(dcl2 - valor) > 1:
            div = {"dclAnexo06": valor, "dclAnexo02": dcl2,
                   "nota": "problema na fonte: o valor da DCL do Anexo 06 diverge do Anexo 02; "
                           "o percentual declarado acompanha o Anexo 02"}
            valor = dcl2
        return {"dcl": valor, "percentualRCL": pct, "limite": 120, "ano": ano, "divergenciaFonte": div,
                "periodo": f"{n}º {'quadrimestre' if per == 'Q' else 'semestre'}", "tipo": tipo,
                "fonteUrl": f"{API}/rgf?an_exercicio={ano}&in_periodicidade={per}&nr_periodo={n}"
                            f"&co_tipo_demonstrativo={tipo.replace(' ', '%20')}&co_poder=E&id_ente={ibge}"}
    return None


def coletar():
    base = json.load(open(RAIZ / "dados/camada_basica.json"))["municipios"]
    ano = int(str(hoje())[:4])
    saida = {"geradoEm": str(hoje()),
             "fonte": "SICONFI/Tesouro Nacional: RREO-Anexo 14 (saúde, educação, FUNDEB) e RGF-Anexo 06 (endividamento)",
             "municipios": {}}

    def um(par):
        ibge, m = par
        reg = {"cidade": m["cidade"], "ibge": ibge}
        if not ibge.startswith("50"):
            reg["naoVerificado"] = "fora de MS"
            return ibge, reg
        a14 = anexo14(ibge, ano) or anexo14(ibge, ano - 1) or anexo14(ibge, ano - 2) or anexo14(ibge, ano - 3)
        if a14:
            reg["minimos"] = a14
            if a14["ano"] < ano - 1:
                reg["minimos"]["entregaAtrasada"] = (
                    f"sinal de atenção: última entrega do RREO-Anexo 14 é de {a14['ano']}; "
                    f"sem entrega de {ano - 1} nem de {ano} até esta coleta")
        else:
            reg["minimosNaoVerificado"] = ("não verificado: a prefeitura não entregou o RREO-Anexo 14 "
                                           f"de {ano - 3} a {ano} ao SICONFI até esta coleta")
        div = endividamento(ibge, ano) or endividamento(ibge, ano - 1)
        if div:
            reg["endividamento"] = div
        else:
            reg["endividamentoNaoVerificado"] = ("não verificado: a prefeitura não entregou o RGF-Anexo 06 "
                                                 f"de {ano - 1} nem de {ano} ao SICONFI até esta coleta")
        return ibge, reg

    with ThreadPoolExecutor(8) as ex:
        for ibge, reg in ex.map(um, sorted(base.items())):
            saida["municipios"][ibge] = reg
    (RAIZ / "dados/limites_prefeituras.json").write_text(json.dumps(saida, ensure_ascii=False))
    com_min = sum(1 for v in saida["municipios"].values() if "minimos" in v)
    com_div = sum(1 for v in saida["municipios"].values() if "endividamento" in v)
    print(f"✅ limites_prefeituras.json: mínimos {com_min}/79, endividamento {com_div}/79")


if __name__ == "__main__":
    coletar()
