#!/usr/bin/env python3
"""
Cofre Aberto MS — Agências, autarquias, fundações e estatais do Governo de MS.

Para cada unidade da administração indireta que aparece no orçamento do Estado (código de unidade gestora com
"02" no 3º e 4º dígitos: autarquias, fundações e a estatal dependente MS Mineral), consulta no Portal da
Transparência de MS (a mesma API pública já usada em coletar_governo_ms.py):

  despesapororgaos        o gasto do ano por grupo e por elemento de despesa (pessoal, custeio, investimentos…)
  despesasorgaoscredores  o mesmo gasto separado por credor (CNPJ), para os maiores fornecedores

Conferência (indicador, ainda fora do ICP): a soma das linhas por credor tem de bater com o total do órgão
na mesma consulta, e o total tem de bater com o "pago" do órgão em governo_ms.json, coletado no mesmo dia.
Diferença não é corrigida: vai para o campo "divergencias" e aparece na página.

Dados pessoais: só entram credores com CNPJ de 14 dígitos; linhas de pessoa física (folha, diárias,
"PF.000.000-1") somam no total, mas nunca vão para o arquivo com identificação.

Gera dados/agencias_estatais.json. Roda depois de coletar_governo_ms.py.
"""
import sys as _sys, pathlib as _pl  # noqa: E401
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))
import json, re
from datetime import date

import coletar_governo_ms as g
import mascarar_cpf
from datas_cg import hoje as _hoje_cg, agora_local as _agora_local_cg

DADOS = _pl.Path(__file__).resolve().parent.parent / "dados"
SAIDA = DADOS / "agencias_estatais.json"


def dig(s):
    return re.sub(r"\D", "", s or "")


def indiretas(orgaos):
    """Unidades da administração indireta: código XX02XX (autarquias, fundações, estatal dependente)."""
    return [o for o in orgaos if len(str(o.get("codigo") or "")) == 6 and str(o["codigo"])[2:4] == "02"]


def sem_cpf(nome):
    """MEI antigo levava o CPF do dono no nome: os dígitos nunca vão para o arquivo."""
    return re.sub(r"\s{2,}", " ", re.sub(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}", "", nome or "")).strip(" -")


def soma(lst, campo):
    return round(sum(x.get(campo) or 0 for x in lst), 2)


def coletar_unidade(codigo, ini, fim, nomes=None):
    base = {"unidadeGestora": str(codigo), "dataInicio": g.br(ini), "dataFim": g.br(fim)}
    el = g.api(g.DESPESAS + "/despesapororgaos", base)["data"][0]
    cr = g.api(g.DESPESAS + "/despesasorgaoscredores",
               {**base, "anoconsulta": ini.year, "pageno": 1, "pagesize": 20000, "exportarcsv": "false"})["data"][0]
    linhas_el, linhas_cr = el.get("despesas") or [], cr.get("despesas") or []
    grupos, elementos = {}, {}
    for x in linhas_el:
        gk = re.sub(r"\s+", " ", x.get("grupoDespesa") or "Sem grupo").strip()
        ek = re.sub(r"\s+", " ", x.get("elementoDespesa") or "Sem elemento").strip()
        for d, k in ((grupos, gk), (elementos, ek)):
            a = d.setdefault(k, {"nome": k, "empenhado": 0.0, "pago": 0.0})
            a["empenhado"] += x.get("empenhado") or 0
            a["pago"] += x.get("pago") or 0
    credores = {}
    pf_pago = 0.0
    for x in linhas_cr:
        c = dig(x.get("credorIdentificacao"))
        # CPF completado com zeros ("000" + 11 dígitos) também passa como CNPJ: vai para pessoa física, sem identificação
        if len(c) != 14 or mascarar_cpf.cpf_do_valor(x.get("credorIdentificacao") or "", (nomes or {}).get(c)):
            pf_pago += x.get("pago") or 0
            continue
        a = credores.setdefault(c, {"cnpj": c, "nome": sem_cpf((nomes or {}).get(c)), "pago": 0.0, "empenhado": 0.0})
        a["pago"] += x.get("pago") or 0
        a["empenhado"] += x.get("empenhado") or 0
    arred = lambda d: sorted(({**v, "pago": round(v["pago"], 2), "empenhado": round(v["empenhado"], 2)} for v in d.values()),
                             key=lambda v: -v["pago"])
    return {
        "totalEmpenhado": round(el.get("totalEmpenhado") or 0, 2), "totalLiquidado": round(el.get("totalLiquidado") or 0, 2),
        "totalPago": round(el.get("totalPago") or 0, 2),
        "somaElementos": soma(linhas_el, "pago"), "somaCredores": soma(linhas_cr, "pago"),
        "totalPagoCredores": round(cr.get("totalPago") or 0, 2),
        "grupos": arred(grupos), "elementos": arred(elementos)[:15],
        "credoresCnpj": arred(credores)[:60], "qtdCredoresCnpj": len(credores), "pagoSemCnpj": round(pf_pago, 2),
    }


def main():
    gov = json.load(open(DADOS / "governo_ms.json", encoding="utf-8"))
    ano = gov["ano"]
    ini, fim = date(ano, 1, 1), min(_hoje_cg(), date(ano, 12, 31))
    unidades = indiretas(gov.get("orgaos") or [])
    try:
        nomes = {dig(x[0]): x[1] for x in json.load(open(DADOS / "governo_ms_credores.json", encoding="utf-8")).get("credores", [])}
    except Exception:
        nomes = {}
    anterior = {}
    try:
        anterior = {u["codigo"]: u for u in json.load(open(SAIDA, encoding="utf-8")).get("unidades", [])
                    if json.load(open(SAIDA, encoding="utf-8")).get("ano") == ano}
    except Exception:
        pass
    out, erros = [], 0
    for o in unidades:
        cod = o["codigo"]
        reg = {"codigo": cod, "orgao": re.sub(r"\s+", " ", o["orgao"]).strip(), "pagoPainel": o["pago"], "empenhadoPainel": o["empenhado"]}
        try:
            reg.update(coletar_unidade(cod, ini, fim, nomes))
            reg["consultadoEm"] = _agora_local_cg().isoformat(timespec="seconds")
            div = []
            if abs(reg["somaCredores"] - reg["totalPago"]) > 0.01:
                div.append(f"soma por credor {reg['somaCredores']:.2f} ≠ total {reg['totalPago']:.2f}")
            if abs(reg["somaElementos"] - reg["totalPago"]) > 0.01:
                div.append(f"soma por elemento {reg['somaElementos']:.2f} ≠ total {reg['totalPago']:.2f}")
            if abs(reg["totalPago"] - o["pago"]) > 0.01:
                div.append(f"total do órgão {reg['totalPago']:.2f} ≠ pago no painel {o['pago']:.2f}")
            reg["divergencias"] = div
            print(f"  {cod} {reg['orgao'][:50]}: pago {reg['totalPago']:,.2f} · {reg['qtdCredoresCnpj']} credores com CNPJ"
                  + (f" · ⚠️ {'; '.join(div)}" if div else " · ✅ somas batem"))
        except Exception as e:
            erros += 1
            print(f"  ⚠️ {cod}: {e}")
            if cod in anterior:  # mantém o anterior, marcado como não atualizado
                reg = {**anterior[cod], "naoAtualizado": True}
            else:
                reg["erro"] = str(e)[:200]
        out.append(reg)
    if erros == len(unidades) and unidades:
        print("❌ nenhuma unidade consultada — arquivo anterior mantido")
        return 1
    SAIDA.write_text(json.dumps({"ano": ano, "ultimaAtualizacao": _agora_local_cg().isoformat(timespec="seconds"),
                                 "fonte": "Portal da Transparência do Estado de MS (despesas por órgão e por credor)",
                                 "fonteUrl": g.PORTAL, "periodo": [ini.isoformat(), fim.isoformat()], "unidades": out},
                                ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"✅ agências e estatais: {len(out) - erros} de {len(out)} unidades consultadas")
    return 0


if __name__ == "__main__":
    _sys.exit(main())
