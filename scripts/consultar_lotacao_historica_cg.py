#!/usr/bin/env python3
"""Consulta, mês a mês, a lotação de servidores na folha oficial da Câmara de Campo Grande (24/12/2026).

Só leitura: não grava nada no repositório. Lê a folha do Portal da Transparência (Fiorilli,
/VersaoJson/Pessoal) de jan/2025 até o mês atual e, para cada servidor de
config/lotacao_a_confirmar_cg.json (identificado pelo SHA-256 do nome normalizado, sem nome no
código nem no log), imprime a lotação, o cargo, a admissão e a situação. Nunca imprime nome, CPF
nem matrícula: o log do Actions é público.
"""
import hashlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import requests  # noqa: E402
import coletar_verba_camara_cg as c  # noqa: E402

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
cfg = json.load(open(os.path.join(RAIZ, "config", "lotacao_a_confirmar_cg.json"), encoding="utf-8"))
alvos = {i["nomeSha256"]: f"servidor {k + 1} ({i['cargo']}, R$ {i['brutoNov2026']:.2f} em nov/2026)"
         for k, i in enumerate(cfg["itens"])}
norm = lambda t: re.sub(r"[^A-Z0-9 ]", "", c._sem_acento(t)).strip()
PROIBIDO = re.compile(r"CPF|MATRIC|NOME|IDENT|RG\b|PIS|DOC", re.I)

s = requests.Session()
s.headers.update({"User-Agent": c.HEADERS_AJAX["User-Agent"]})
hoje = c._hoje_cg()
mostrou_campos = False
for ano in range(2025, hoje.year + 1):
    for mes in range(1, 13):
        if (ano, mes) > (hoje.year, hoje.month):
            break
        dados = None
        for param in (f"Ano={ano}&ConectarExercicio={ano}", f"Exercicio={ano}"):
            url = (f"{c.BASE_URL}/VersaoJson/Pessoal/?Listagem=Servidores&Empresa={c.EMPRESA_CAMARA}"
                   f"&{param}&MesFinalPeriodo={mes:02d}")
            try:
                r = s.get(url, timeout=120)
                dados = r.json() if r.status_code == 200 else None
            except Exception as e:
                print(f"{mes:02d}/{ano}: erro na fonte ({type(e).__name__})")
                dados = None
            if isinstance(dados, list) and len(dados) >= 100:
                break
            time.sleep(3)
        if not isinstance(dados, list) or len(dados) < 100:
            print(f"{mes:02d}/{ano}: fonte não entregou a folha ({len(dados) if isinstance(dados, list) else 0} registros)")
            continue
        if not mostrou_campos:
            print("campos da folha:", sorted(dados[0].keys()))
            mostrou_campos = True
        achou = set()
        for reg in dados:
            h = hashlib.sha256(norm(reg.get("NOME")).encode()).hexdigest()
            if h not in alvos:
                continue
            achou.add(h)
            info = {k: v for k, v in reg.items() if not PROIBIDO.search(k)
                    and any(x in k.upper() for x in ("LOTA", "LOCAL", "DIVISAO", "SETOR", "CARGO", "ADMIS", "SITUA", "VINCULO", "DEPART", "UNIDADE", "SECRET"))}
            print(f"{mes:02d}/{ano}: {alvos[h]} → {json.dumps(info, ensure_ascii=False)}")
        for h in alvos:
            if h not in achou:
                print(f"{mes:02d}/{ano}: {alvos[h]} → não consta na folha deste mês ({len(dados)} registros)")
        time.sleep(3)
