#!/usr/bin/env python3
"""Troca por [servidor] em listas "SERVIDORES X, Y e Z" (decisão do dono de 16/12/2026): nome de 2 palavras depois
de vírgula também vira [servidor]; agente político, razão social de empresa (LTDA, ME, EIRELI, S/A) e cargo/sigla
depois da vírgula ficam como estão. Casos inventados (nenhum nome real)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import anonimizar_servidores as a  # noqa: E402

AG = {a.norm("Joao Da Silva Prefeito")}
CASOS = [
    ("CURSO DOS SERVIDORES Fulano Tal, Beltrano Souza, Ciclano Ramos E Maria Pires NO CURSO",
     "CURSO DOS SERVIDORES [servidor], [servidor], [servidor] NO CURSO"),
    ("SERVIDORES [servidor], Beltrano Souza E Maria Pires NO CURSO", "SERVIDORES [servidor], [servidor] NO CURSO"),
    ("SERVIDORES Fulano Tal, Construtora Alfa LTDA, Beltrano Souza", "SERVIDORES [servidor], Construtora Alfa LTDA, [servidor]"),
    ("SERVIDORES Fulano Tal, Alfa Beta - ME, Gama Souza", "SERVIDORES [servidor], Alfa Beta - ME, [servidor]"),
    ("SERVIDORES Fulano Tal, Alfa Beta S/A, Gama Souza", "SERVIDORES [servidor], Alfa Beta S/A, [servidor]"),
    ("SERVIDORES Fulano Tal, Alfa Beta EIRELI, Gama Souza", "SERVIDORES [servidor], Alfa Beta EIRELI, [servidor]"),
    ("SERVIDORES Fulano Tal, Joao Da Silva Prefeito, Gama Souza", "SERVIDORES [servidor], Joao Da Silva Prefeito, [servidor]"),
    ("DIÁRIA AO SERVIDOR Fulano Tal, GESTOR DE RELAÇÕES INSTITUCIONAIS, PARA CAMPO GRANDE",
     "DIÁRIA AO SERVIDOR [servidor], GESTOR DE RELAÇÕES INSTITUCIONAIS, PARA CAMPO GRANDE"),
    ("DIÁRIA À SERVIDORA Fulana Tal, PORTADORA DO CPF", "DIÁRIA À SERVIDORA [servidor], PORTADORA DO CPF"),
    ("SERVIDOR Fulano Tal, CONDUTOR DE VEÍCULO OFICIAL II", "SERVIDOR [servidor], CONDUTOR DE VEÍCULO OFICIAL II"),
    ("DIÁRIA AO SERVIDOR Fulano Tal, REFERENTE A VIAGEM A CAMPO GRANDE", "DIÁRIA AO SERVIDOR [servidor], REFERENTE A VIAGEM A CAMPO GRANDE"),
]
erros = 0
for ent, esp in CASOS:
    sai = a.limpa_descricao(ent, (), AG)
    ok = sai == esp
    erros += not ok
    print(("  ✅ " if ok else "  ❌ ") + sai + ("" if ok else f"   (esperado: {esp})"))
    ok2 = a.limpa_descricao(sai, (), AG) == sai
    erros += not ok2
    if not ok2:
        print("  ❌ não é idempotente: " + sai)
print(("✅" if not erros else "❌") + f" troca em listas de servidores: {len(CASOS)} casos, {erros} erro(s)")
sys.exit(1 if erros else 0)
