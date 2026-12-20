#!/usr/bin/env python3
"""Base prefeituras-ms (03/12/2026): páginas /prefeitura-municipal/ e regras da coleta, com dados sintéticos.

- diárias: o site não publica nome de servidor (só prefeito e vice); o coletor só grava nome de agente político;
- conferência com o Tesouro: "total igual, só a classificação muda" é divergência, com a explicação e os tipos que trocaram;
- trava da consolidada: entidade com empenho e não lida → "não verificado" com o nome; consolidada indisponível → regra por código;
- prefeitura sem resposta e sem dado anterior aparece no índice como "sem resposta desde".
"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
erros = 0


def check(nome, ok, det=""):
    global erros
    print(("✅ " if ok else "❌ ") + nome + ("" if ok else f" — {det}"))
    erros += 0 if ok else 1


import coletar_prefeituras_ms as cp  # noqa: E402
import conferir_siconfi_municipios as cs  # noqa: E402

# trava da consolidada
faltam, erro = cp.entidades_nao_lidas("x", "1", ["PREFEITURA MUNICIPAL DE TESTE"], {"4": {"nome": "FUNDO MUNICIPAL DE SAUDE"}},
                                      ler=lambda: [{"EMPRESA": "1", "NOMEEMPRESA": "PREFEITURA MUNICIPAL DE TESTE", "EMPENHADO": "10,00"},
                                                   {"EMPRESA": "4", "NOMEEMPRESA": "FUNDO MUNICIPAL DE SAUDE", "EMPENHADO": "5,00"},
                                                   {"EMPRESA": "15", "NOMEEMPRESA": "FUNDO MUNICIPAL DO TURISMO - FUNTUR", "EMPENHADO": "8.200,00"},
                                                   {"EMPRESA": "3", "NOMEEMPRESA": "CAMARA MUNICIPAL DE TESTE", "EMPENHADO": "99,00"}])
check("consolidada: fundo com empenho e não lido sai com o nome e o código", erro is None and len(faltam) == 1 and "FUNTUR" in faltam[0]
      and "código 15" in faltam[0], faltam)


# 10/12/2026: entidade que a consulta por código não devolve é lida das linhas da consolidada (mesma fonte)
_out = {"4": {"nome": "FUNDO MUNICIPAL DE SAUDE"}}
f3, e3 = cp.entidades_nao_lidas("x", "1", ["PREFEITURA MUNICIPAL DE TESTE"], _out, completar=True,
                                ler=lambda: [{"EMPRESA": "1", "NOMEEMPRESA": "PREFEITURA MUNICIPAL DE TESTE", "EMPENHADO": "10,00"},
                                             {"EMPRESA": "15", "NOMEEMPRESA": "FUNDO MUNICIPAL DO TURISMO - FUNTUR", "EMPENHADO": "8.200,00",
                                              "DATAE": "15/03/2026", "CATEGORIA": "3", "GRUPONATUREZA": "3", "MODALIDADE": "90", "ELEMENTO": "39"},
                                             {"EMPRESA": "3", "NOMEEMPRESA": "CAMARA MUNICIPAL DE TESTE", "EMPENHADO": "99,00"}])
check("consolidada completa: fundo com erro na consulta por código entra pelas linhas da consolidada, com a origem",
      e3 is None and "15" in _out and _out["15"].get("origem") and "3" not in _out, (f3, _out))


def _falha():
    raise RuntimeError("fora")


f2, e2 = cp.entidades_nao_lidas("x", "1", [], {}, ler=_falha)
check("consolidada indisponível: vale a regra por código (sem faltas, com o erro)", f2 == [] and e2, (f2, e2))
r = cs.conferir("prefeitura", "Teste", {"avisos": ["outras entidades do Executivo não lidas (aparecem com empenho na consulta consolidada): "
                                                    "FUNDO MUNICIPAL DO TURISMO - FUNTUR (código 15): R$ 8.200,00"]}, 1, 2026, 10, {})
check("conferência: não verificado repete o aviso com o nome do fundo", r["resultado"] == "nao_verificado" and "FUNTUR" in r["motivo"], r)

# páginas
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp)
    (d / "prefeituras").mkdir()
    base = {"ibge": 1, "ultimaAtualizacao": "2026-12-03T05:00:00", "sistema": "Fiorilli SCPI", "entidadeNosRegistros": ["PREFEITURA MUNICIPAL"],
            "despesas": {"totalEmpenhado": 1000.0, "totalPago": 900.0, "empenhos": 2,
                         "lista": [{"data": "2026-10-01", "fornecedor": "FULANO 12345678901", "natureza": "339039", "empenhado": 600.0, "pago": 500.0}]},
            "diarias": {"total": 300.0, "quantidade": 2, "lista": [
                {"data": "2026-09-01", "favorecido": None, "cargo": "MOTORISTA", "valor": 100.0},
                {"data": "2026-09-02", "favorecido": "PREFEITO DE TESTE", "cargo": "PREFEITO MUNICIPAL", "valor": 200.0}]},
            "folha": {"porMes": {"11": {"servidores": 500, "proventos": 1e6, "descontos": 1e5, "porOrgao": {"SAUDE": {"servidores": 100, "proventos": 2e5, "descontos": 0}}}},
                      "mesesSemPublicacao": ["12 (erro HTTPError)"], "prefeitoVice": {"11": [{"nome": "PREFEITO DE TESTE", "cargo": "PREFEITO", "proventos": 30000, "descontos": 8000}]}},
            "naoVerificado": {}, "avisos": []}
    for sl, cid in (("bonito", "Bonito"), ("gloria-de-dourados", "Glória de Dourados")):
        (d / "prefeituras" / f"{sl}.json").write_text(json.dumps({**base, "cidade": cid}), encoding="utf-8")
    conf = {"entidades": {
        "prefeitura:bonito": {"resultado": "diverge", "mesReferencia": "10/2026", "totalSite": 500.0, "totalSiconfi": 500.0, "diferencaTotal": 0.0,
                              "naturezasConferidas": 3, "naturezasDivergentes": 2,
                              "naturezas": [{"natureza": "469171", "site": 100.0, "siconfi": 0.0, "diferenca": 100.0},
                                            {"natureza": "469100", "site": 0.0, "siconfi": 100.0, "diferenca": -100.0}]},
        "prefeitura:gloria-de-dourados": {"resultado": "nao_verificado", "motivo": r["motivo"]},
        "rpps:bonito": {"resultado": "confere", "mesReferencia": "10/2026", "totalSiconfi": 50.0, "naturezasConferidas": 4}}}
    (d / "siconfi_conferencia_prefeituras.json").write_text(json.dumps(conf), encoding="utf-8")
    (d / "prefeituras_status.json").write_text(json.dumps({"prefeituras": {"amambai": {"situacao": "sem_resposta", "semRespostaDesde": "2026-12-03T04:40:00"}}}), encoding="utf-8")
    out = d / "saida"
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "gerar_paginas_prefeituras.py")], capture_output=True, text=True,
                       env={**os.environ, "PREF_DADOS": str(d), "PREF_SAIDA": str(out)}, cwd=ROOT)
    check("gerador roda", p.returncode == 0, p.stderr[-400:])
    b = (out / "bonito" / "index.html").read_text(encoding="utf-8") if (out / "bonito" / "index.html").exists() else ""
    g = (out / "gloria-de-dourados" / "index.html").read_text(encoding="utf-8") if (out / "gloria-de-dourados" / "index.html").exists() else ""
    i = (out / "index.html").read_text(encoding="utf-8") if (out / "index.html").exists() else ""
    check("só classificação: texto 'o total bate com o Tesouro' e tipos que trocaram",
          "O total bate com o Tesouro; a diferença está só na classificação das despesas" in b and "Principal da dívida contratual" in b
          and "sem elemento" in b, "")
    check("diárias por cargo, sem nome de servidor; prefeito com nome", "MOTORISTA".capitalize() in b and "PREFEITO DE TESTE" in b, "")
    check("CPF na razão social sai mascarado", "12345678901" not in b, "")
    check("previdência que confere aparece", "Previdência própria × Tesouro Nacional" in b, "")
    check("Glória: não verificado com o nome do fundo", "Não verificado:" in g and "FUNTUR" in g, "")
    check("índice: Amambai sem dado aparece como sem resposta", "Amambai" in i and "sem resposta desde 03/12/2026" in i, "")
    check("mês com erro de folha vira nome do mês", "dezembro (o portal deu erro na consulta)" in b, "")

# 16/12/2026 (item 5): reteste dos faltantes e da folha das 7 — motivo exato e datado
# 19/12/2026: reconferência destravou câmaras de Bataguassu, Juti e Rio Verde de Mato
# Grosso e a prefeitura de Juti; resta só a prefeitura de Batayporã, com motivo datado.
_mot = json.load(open(ROOT / "config" / "motivos_faltantes.json", encoding="utf-8"))
check("motivos dos faltantes datados (resta só a prefeitura de Batayporã)",
      all(re.search(r"\d{2}/\d{2}/2026", v) for grupo in ("camaras", "prefeituras")
          for v in _mot[grupo].values())
      and set(_mot["camaras"]) == set()
      and set(_mot["prefeituras"]) == {"bataypora"}, "")
for _s in ("itaquirai", "bonito", "miranda", "anaurilandia", "douradina", "jatei", "vicentina"):
    _d = json.load(open(ROOT / "dados" / "prefeituras" / f"{_s}.json", encoding="utf-8"))
    _nv = (_d.get("naoVerificado") or {}).get("folha") or ""
    # 17/12/2026 (erro nosso no teste): a coleta reescreve a data da tentativa a cada dia; o que vale é ter motivo datado
    check(f"folha de {_s} não verificada com motivo datado",
          not (_d.get("folha") or {}).get("porMes") and bool(re.search(r"\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2}", _nv)), "")


print(f"{'✅' if not erros else '❌'} prefeituras-ms: {erros} erro(s)")
sys.exit(1 if erros else 0)
