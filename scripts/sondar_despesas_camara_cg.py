#!/usr/bin/env python3
"""Sonda só de leitura das despesas da Câmara de Campo Grande no portal Fiorilli (45.225.6.93:8079), 24/12/2026.

Pedido do dono: diárias e pagamentos às agências de publicidade. Lê a listagem de diárias e a de despesas gerais
(empenhos) de 2025 e 2026 e mostra só totais: por elemento de despesa, por agência de publicidade (empresa, CNPJ) e
das diárias (quantidade e soma, sem nome de pessoa). Não grava nada; log sem nomes de pessoas, CPF ou matrícula.
"""
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests  # noqa: E402
import coletar_verba_camara_cg as c  # noqa: E402

s = requests.Session()
s.headers.update({"User-Agent": c.HEADERS_AJAX["User-Agent"]})


def val(x):
    try:
        return float(str(x).replace(".", "").replace(",", ".")) if isinstance(x, str) else float(x or 0)
    except Exception:
        return 0.0


for ano in (2025, 2026):
    for listagem in ("Diarias", "DespesasGerais"):
        variantes = [(p, extra, mf) for p in (f"Ano={ano}&ConectarExercicio={ano}", f"Exercicio={ano}", f"ConectarExercicio={ano}")
                     for extra in ("&MostrarFornecedor=True&MostrarCNPJFornecedor=True&ApenasIDEmpenho=False", "&MostrarFornecedor=True", "")
                     for mf in ("12", "06")]
        for param, extra, mf in variantes:
            url = (f"{c.BASE_URL}/VersaoJson/Despesas/?Listagem={listagem}&DiaInicioPeriodo=01&MesInicialPeriodo=01"
                   f"&DiaFinalPeriodo={'31' if mf == '12' else '30'}&MesFinalPeriodo={mf}&{param}&Empresa={c.EMPRESA_CAMARA}&MostraDadosConsolidado=False"
                   f"{extra}")
            try:
                r = s.get(url, timeout=180)
                dados = r.json() if r.status_code == 200 else None
            except Exception as e:
                print(f"{ano} {listagem} ({param.split('=')[0]}): erro {type(e).__name__}")
                continue
            n = len(dados) if isinstance(dados, list) else None
            print(f"{ano} {listagem} ({param.split('&')[-1].split('=')[0]}, extra={len(extra)}, até mês {mf}): HTTP {r.status_code}, {n} registros")
            if not n:
                continue
            print("   campos:", sorted(k for k in dados[0].keys() if not re.search(r"CPF|MATRIC", k, re.I)))
            if listagem == "Diarias":
                tot = sum(val(d.get("VALOR") or d.get("VALORPAGO") or d.get("PAGO") or d.get("VALORTOTAL")) for d in dados)
                print(f"   diárias: {n} registros, soma R$ {tot:,.2f}")
            else:
                por_el, pub = defaultdict(float), defaultdict(float)
                diar = []
                for d in dados:
                    el = f"{d.get('ELEMENTO')} {d.get('NOME_ELEMENTO') or ''}".strip()
                    v = val(d.get("PAGO")) or val(d.get("EMPENHADO"))
                    por_el[el] += v
                    txt = f"{el} {d.get('NOMEFOR')} {d.get('PRODU')}".upper()
                    if "PUBLICID" in txt or "PROPAGANDA" in txt:
                        pub[f"{(d.get('NOMEFOR') or '').strip()} | {d.get('CPFFORMATADO') or ''}"] += v
                    if "DIARIA" in c._sem_acento(txt) or str(d.get("ELEMENTO") or "").endswith("14"):
                        diar.append(v)
                print("   maiores elementos:", sorted(((round(v, 2), k) for k, v in por_el.items()), reverse=True)[:12])
                print(f"   diárias nos empenhos: {len(diar)} empenhos, R$ {sum(diar):,.2f}")
                for k, v in sorted(pub.items(), key=lambda x: -x[1]):
                    if re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", k):
                        k = "pessoa física (omitida)"
                    print(f"   publicidade: {k} → R$ {v:,.2f}")
            break
