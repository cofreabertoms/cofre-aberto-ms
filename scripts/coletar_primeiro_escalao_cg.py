#!/usr/bin/env python3
"""Primeiro escalão da Prefeitura de Campo Grande (17/12/2026).

Fonte oficial: consulta "Remuneração dos servidores" do Portal da
Transparência de Campo Grande. A página promete lotação, cargo e
remuneração; o JavaScript oficial chama a API pública abaixo.

Privacidade: CPF, matrícula, vínculo e qualquer identificador são
descartados na leitura e nunca gravados. Só prefeita, vice e secretários
titulares (agentes políticos) podem sair da função de filtro. Servidor
comum não é gravado nem publicado.

Em 17/12/2026 a API oficial respondeu HTTP 404 para a rota indicada pelo
próprio portal (servidor/lista, servidores-outros-pagamentos e relação de
servidores). Nesse caso o arquivo registra "não verificado", o motivo e a
LAI pronta; nenhum valor é completado por outra fonte.
"""
import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg  # noqa: E402
import primeiro_escalao as pe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SAIDA = ROOT / "dados" / "prefeitura_primeiro_escalao.json"
PORTAL = "https://transparencia.campogrande.ms.gov.br/servidores/"
API = "https://data-export.campogrande.ms.gov.br/api/transparencia/servidor/lista/"
LAI_TEXTO = (
    "Solicito, com fundamento no art. 5º, XXXIII, da Constituição Federal e "
    "nos arts. 7º, 8º, 10 e 11 da Lei nº 12.527/2011, a folha de pagamento "
    "mais recente da Prefeitura de Campo Grande restrita à prefeita, à "
    "vice-prefeita e aos secretários municipais titulares, em CSV ou XLSX, "
    "com nome, cargo, órgão/lotação, competência, proventos brutos, "
    "descontos, valor líquido e outros pagamentos, um registro por pessoa. "
    "Solicito também o link direto e funcional da consulta pública de "
    "remuneração dos servidores. Não solicito CPF nem matrícula."
)


def filtrar(registros):
    """Só agentes políticos; identificadores nunca atravessam esta função."""
    saida = []
    for r in registros or []:
        cargo = str(r.get("CARGO") or r.get("cargo") or "").strip()
        funcao = str(r.get("FUNCAO") or r.get("funcao") or "").strip()
        cargo_publico = cargo if pe.eh_primeiro_escalao(cargo) else funcao
        if not pe.eh_primeiro_escalao(cargo_publico):
            continue
        nome = str(r.get("NOME") or r.get("nome") or "").strip()
        if not nome:
            continue
        saida.append(pe.item(
            nome, cargo_publico,
            r.get("PROVENTOS") or r.get("proventos"),
            r.get("DESCONTOS") or r.get("descontos"),
            r.get("LIQUIDO") or r.get("liquido"),
            orgao=r.get("LOTACAO") or r.get("ORGAO") or r.get("lotacao"),
        ))
    return pe.ordenar(saida)


def coletar(get=None):
    get = get or requests.get
    hoje = _hoje_cg()
    tentativas = []
    # Mês corrente e dois anteriores: folha fecha depois do mês.
    meses = []
    ano, mes = hoje.year, hoje.month
    for _ in range(3):
        meses.append((ano, mes))
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
    for ano, mes in meses:
        try:
            r = get(API, params={
                "consulta_post": "servidores", "draw": 1, "situacao": "Ativo",
                "mes": f"{mes:02d}", "ano": str(ano), "start": 0, "length": 10000,
            }, headers={"Referer": PORTAL, "Accept": "application/json"}, timeout=60)
            tentativas.append({"competencia": f"{ano}-{mes:02d}", "http": r.status_code})
            if r.status_code != 200:
                continue
            dados = r.json()
            itens = filtrar(dados.get("data") or [])
            if itens:
                return {
                    "status": "coletado", "competencia": f"{ano}-{mes:02d}",
                    "atualizadoEm": hoje.isoformat(), "fonte": PORTAL,
                    "itens": itens, "tentativas": tentativas,
                }
        except Exception as exc:  # erro da fonte não derruba a coleta diária
            tentativas.append({"competencia": f"{ano}-{mes:02d}",
                               "erro": type(exc).__name__})
    return {
        "status": "não verificado",
        "atualizadoEm": hoje.isoformat(),
        "fonte": PORTAL,
        "motivo": ("a consulta oficial de remuneração dos servidores não "
                   "entregou a folha separável por cargo nesta coleta "
                   "(a rota indicada pelo próprio portal respondeu erro); "
                   "sem essa folha, os secretários titulares e seus valores "
                   "não são completados por outra fonte"),
        "tentativas": tentativas,
        "itens": [],
        "laiPronta": {"canal": "https://sic.campogrande.ms.gov.br/",
                      "texto": LAI_TEXTO},
    }


def main():
    dados = coletar()
    SAIDA.parent.mkdir(parents=True, exist_ok=True)
    SAIDA.write_text(json.dumps(dados, ensure_ascii=False, indent=1) + "\n",
                     encoding="utf-8")
    print(f"primeiro escalão CG: {dados['status']} "
          f"({len(dados.get('itens') or [])} agentes políticos)")


if __name__ == "__main__":
    main()
