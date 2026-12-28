#!/usr/bin/env python3
"""Consulta privada na folha oficial da Câmara de Campo Grande (28/12/2026, pedido do dono).

Só leitura: não grava nada no repositório. Para os servidores de config/lotacao_a_confirmar_cg.json
(identificados pelo SHA-256 do nome normalizado, sem nome no código), lê a folha do Portal da
Transparência (Fiorilli, /VersaoJson/Pessoal) de 10/2026 até o mês atual, nas duas formas de
parâmetro, e grava os registros encontrados (sem CPF, matrícula nem documento) num JSON que o
workflow cifra e entrega só na fila privada. O log do Actions é público: mostra só contagens e os
nomes das colunas, nunca valores.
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
alvos = {i["nomeSha256"]: f"servidor {k + 1}" for k, i in enumerate(cfg["itens"])}
norm = lambda t: re.sub(r"[^A-Z0-9 ]", "", c._sem_acento(t)).strip()
PROIBIDO = re.compile(r"CPF|MATRIC|IDENT|\bRG\b|^RG|PIS|PASEP|DOC|CNPJ", re.I)
SAIDA = os.environ.get("SAIDA", "consulta.json")

s = requests.Session()
s.headers.update({"User-Agent": c.HEADERS_AJAX["User-Agent"]})
hoje = c._hoje_cg()
resultado = {"geradoEm": hoje.isoformat(), "fonte": f"{c.BASE_URL}/VersaoJson/Pessoal (Listagem=Servidores)",
             "meses": []}
meses = [(2026, m) for m in range(10, 13) if (2026, m) <= (hoje.year, hoje.month)]
for ano, mes in meses:
    for param in (f"Ano={ano}&ConectarExercicio={ano}", f"Exercicio={ano}"):
        url = (f"{c.BASE_URL}/VersaoJson/Pessoal/?Listagem=Servidores&Empresa={c.EMPRESA_CAMARA}"
               f"&{param}&MesFinalPeriodo={mes:02d}")
        rotulo = f"{mes:02d}/{ano} ({param.split('=')[0]})"
        try:
            r = s.get(url, timeout=120)
            dados = r.json() if r.status_code == 200 else None
        except Exception as e:
            print(f"{rotulo}: erro na fonte ({type(e).__name__})")
            dados = None
        time.sleep(5)
        if not isinstance(dados, list) or not dados:
            print(f"{rotulo}: fonte não entregou a folha")
            continue
        campos = sorted(dados[0].keys())
        achados = []
        for reg in dados:
            h = hashlib.sha256(norm(reg.get("NOME")).encode()).hexdigest()
            if h in alvos:
                achados.append({"alvo": alvos[h], **{k: v for k, v in reg.items() if not PROIBIDO.search(k)}})
        print(f"{rotulo}: {len(dados)} registros; {len(achados)} registro(s) dos {len(alvos)} servidores; campos: {campos}")
        resultado["meses"].append({"mes": f"{mes:02d}/{ano}", "parametro": param.split("=")[0],
                                   "registros": len(dados), "campos": campos, "achados": achados})
json.dump(resultado, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("consulta gravada (cifrada no passo seguinte)")
