#!/usr/bin/env python3
"""
Cofre Aberto MS — conferência dos deputados federais: "leitura incompleta" da API da Câmara (regra de 03/12/2026), sem rede.

Só é leitura incompleta (deputado não verificado, com o motivo) quando falta página / erro HTTP / tempo esgotado, ou a API
devolve zero itens ou R$ 0,00 para quem tem gastos no arquivo anual no mesmo período — e só depois de 3 leituras.
Número diferente mas plausível continua sendo comparado (divergência). O ICP mostra quantas houve nos últimos 14 dias.
Uso: python3 tests/test_leitura_incompleta_camara.py
"""
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import validar_fontes as vf  # noqa: E402
import gerar_icp as gi  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
dep = {"id": 1, "nome": "Fulano", "despesas": [{"valor": 500.0, "mes": 1, "data": "2026-01-10"},
                                                {"valor": 900.0, "mes": 2, "data": "2026-02-10", "origem": "API"}]}
item = lambda v: {"valorLiquido": v, "tipoDespesa": "COMBUSTÍVEIS", "valorDocumento": abs(v)}
pagina = lambda dados, prox=False: {"dados": dados, "links": [{"rel": "next"}] if prox else []}
nada = lambda s: None


def leitor(respostas):
    """respostas: lista (uma por leitura completa) de funções (mes, pag) → resposta."""
    estado = {"n": -1, "mes1": 0}
    def ler(mes, pag):
        if mes == 1 and pag == 1:
            estado["n"] += 1
        return respostas[min(estado["n"], len(respostas) - 1)](mes, pag)
    return ler, estado


ok_resp = lambda mes, pag: pagina([item(100.0)] if mes == 1 else [])
ler, est = leitor([ok_resp])
t, ok, m = vf.ler_camara_deputado(dep, 2026, 2, ler=ler, espera=nada)
check(ok and len(t) == 1 and est["n"] == 0, "leitura completa: vale na primeira")

ler, est = leitor([lambda mes, pag: None if mes == 2 else pagina([item(100.0)]), ok_resp])
t, ok, m = vf.ler_camara_deputado(dep, 2026, 2, ler=ler, espera=nada)
check(ok and est["n"] == 1, "página que não veio: lê de novo e vale a segunda leitura")

ler, est = leitor([lambda mes, pag: pagina([item(1.0)], prox=True) if pag == 1 else None])
t, ok, m = vf.ler_camara_deputado(dep, 2026, 2, ler=ler, espera=nada)
check(not ok and est["n"] == 2 and "página 2 do mês 1" in m and "3 leitura(s)" in m, f"falta página nas 3 leituras: incompleta, com o motivo ({m})")

ler, est = leitor([lambda mes, pag: pagina([])])
t, ok, m = vf.ler_camara_deputado(dep, 2026, 2, ler=ler, espera=nada)
check(not ok and "zero itens" in m and "500,00" in m, f"zero itens com gastos no arquivo anual: incompleta ({m})")

ler, est = leitor([lambda mes, pag: pagina([item(0.0)])])
t, ok, m = vf.ler_camara_deputado(dep, 2026, 2, ler=ler, espera=nada)
check(not ok and "R$ 0,00" in m, f"R$ 0,00 com gastos no arquivo anual: incompleta ({m})")

sem_arquivo = {**dep, "despesas": [dep["despesas"][1]]}  # só nota vinda da API, nada no arquivo anual
ler, est = leitor([lambda mes, pag: pagina([])])
t, ok, m = vf.ler_camara_deputado(sem_arquivo, 2026, 2, ler=ler, espera=nada)
check(ok, "zero itens sem gastos no arquivo anual: não é leitura incompleta")

ler, est = leitor([lambda mes, pag: pagina([item(37.0)] if mes == 1 else [])])
t, ok, m = vf.ler_camara_deputado(dep, 2026, 2, ler=ler, espera=nada)
check(ok and est["n"] == 0, "número diferente mas plausível (R$ 37 × R$ 500): segue para a comparação (divergência), sem nova leitura")

# v_camara: o deputado incompleto fica não obtido (não verificado), com o motivo; os outros são comparados
d = {"ano": 2026, "deputados": [dep, {**dep, "id": 2, "nome": "Beltrano"}]}
_J, _ler, _um = vf.J, vf.ler_camara_deputado, vf._um_a_um
try:
    vf.J = lambda n: d
    vf.ler_camara_deputado = lambda p, ano, ult: (([], False, "página 1 do mês 1 não veio (erro HTTP ou tempo esgotado); 3 leitura(s)")
                                                 if p["id"] == 1 else ([item(1400.0)], True, None))
    vf._um_a_um = lambda *a, **k: None
    r = vf.v_camara()
finally:
    vf.J, vf.ler_camara_deputado, vf._um_a_um = _J, _ler, _um
check(r["naoObtidos"] == 1 and r["conferidos"] == 1, f"1 não verificado, 1 conferido ({r.get('naoObtidos')}, {r.get('conferidos')})")
check(r["leiturasIncompletas"] == [{"deputado": "Fulano", "motivo": "página 1 do mês 1 não veio (erro HTTP ou tempo esgotado); 3 leitura(s)"}],
      "motivo gravado por deputado")
check(not any(x["item"] == "Fulano" for x in r.get("divergentes") or []), "leitura incompleta não vira divergência")
check("Fulano" in r["nota"], "a nota da conferência diz quem não foi verificado")

# regra de 09/12/2026: tipo de despesa inteiro (que o site tem em 2+ deputados) com zero itens na API para TODOS → leitura
# incompleta, depois de 2 novas leituras; número diferente mas plausível continua divergência
def comb(v):
    return {"valorLiquido": v, "tipoDespesa": "COMBUSTÍVEIS E LUBRIFICANTES.", "valorDocumento": abs(v)}


def pas(v):
    return {"valorLiquido": v, "tipoDespesa": "PASSAGEM AÉREA - SIGEPA", "valorDocumento": abs(v)}


site = lambda i, n: {"id": i, "nome": n, "cotaGastaAno": 300.0, "despesas": [
    {"valor": 100.0, "mes": 1, "data": "2026-01-10", "categoria": "COMBUSTÍVEIS E LUBRIFICANTES."},
    {"valor": 200.0, "mes": 1, "data": "2026-01-11", "categoria": "PASSAGEM AÉREA - SIGEPA"}]}
d2 = {"ano": 2026, "deputados": [site(1, "Fulano"), site(2, "Beltrano")]}
_J, _um = vf.J, vf._um_a_um


def rodar(respostas):
    cont, esperas = {"n": 0}, []
    def ler_dep(p):
        cont["n"] += 1
        return respostas[min((cont["n"] - 1) // 2, len(respostas) - 1)](p)
    vf.J, vf._um_a_um = (lambda n: d2), (lambda *a, **k: None)
    try:
        r = vf.v_camara(ler_dep=ler_dep, espera=esperas.append)
    finally:
        vf.J, vf._um_a_um = _J, _um
    return r, cont["n"], esperas


sem_passagem = lambda p: ([comb(100.0)], True, None)
com_passagem = lambda p: ([comb(100.0), pas(200.0)], True, None)
r, n, esp = rodar([sem_passagem])
check(n == 6 and len(esp) == 2, f"passagens zeradas para todos: 3 leituras de todos os deputados ({n} leituras, {len(esp)} esperas)")
check(r["resultado"] == "indisponivel" and len(r["leiturasIncompletas"]) == 2 and not r.get("divergentes"),
      f"passagens zeradas para todos: ninguém em divergência, todos não verificados ({r['resultado']})")
check("passagem aérea - sigepa" in r["nota"] and "o site tem 2" in r["nota"] and r["nota"].startswith("leitura incompleta"),
      f"motivo visível na nota ({r['nota'][:120]})")
check(r.get("tiposZerados") == {"PASSAGEM AÉREA - SIGEPA": 2}, "tipo zerado registrado")
r, n, esp = rodar([sem_passagem, com_passagem])
check(n == 4 and r["resultado"] == "confere", f"passagens voltam na 2ª leitura: vale a 2ª leitura, comparada normalmente ({n}, {r['resultado']})")
um_sem = lambda p: ([comb(100.0)] if p["id"] == 1 else [comb(100.0), pas(200.0)], True, None)
r, n, esp = rodar([um_sem])
check(n == 2 and r["resultado"] == "diverge" and [x["item"] for x in r["divergentes"]] == ["Fulano"],
      "só um deputado sem passagens: continua divergência (não é tipo zerado para todos)")
plausivel = lambda p: ([comb(100.0), pas(150.0)], True, None)
r, n, esp = rodar([plausivel])
check(n == 2 and r["resultado"] == "diverge", "número diferente mas plausível: divergência, sem nova leitura")
um_dep = {"ano": 2026, "deputados": [site(1, "Fulano"), {**site(2, "Beltrano"), "despesas": site(2, "B")["despesas"][:1]}]}
vf.J, vf._um_a_um = (lambda n: um_dep), (lambda *a, **k: None)
try:
    r = vf.v_camara(ler_dep=sem_passagem, espera=lambda s: None)
finally:
    vf.J, vf._um_a_um = _J, _um
check(r["resultado"] == "diverge" and not r.get("tiposZerados"), "tipo que o site tem em só 1 deputado: não entra na regra (divergência)")

# ICP: contagem dos últimos 14 dias (sempre aparece, mesmo zero)
ag = datetime(2026, 12, 4, 2, 0)
hist = [{"base": "deputados", "em": "2026-12-03T01:15:00", "leiturasIncompletas": [{"deputado": "A"}, {"deputado": "B"}]},
        {"base": "deputados", "em": "2026-11-25T01:15:00", "leiturasIncompletas": [{"deputado": "C"}]},
        {"base": "deputados", "em": "2026-11-15T01:15:00", "leiturasIncompletas": [{"deputado": "D"}]},   # fora dos 14 dias
        {"base": "deputados", "em": "2026-12-02T01:15:00"}, {"base": "emendas", "em": "2026-12-03T01:00:00", "leiturasIncompletas": [{}]}]
t = gi.leituras_incompletas_14d(hist, "deputados", ag)
check(t.startswith("Leituras incompletas da API da Câmara nos últimos 14 dias: 3 (em 2 de 3 conferências)."), f"contagem de 14 dias ({t[:80]})")
check(gi.leituras_incompletas_14d([], "deputados", ag).startswith("Leituras incompletas da API da Câmara nos últimos 14 dias: 0 (em 0 de 0"),
      "sem nenhuma: mostra zero")

for e in erros:
    print("❌", e)
print(f"{'✅' if not erros else '❌'} {len(oks)} checagens OK · {len(erros)} erros")
sys.exit(1 if erros else 0)
