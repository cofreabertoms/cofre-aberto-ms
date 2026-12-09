#!/usr/bin/env python3
"""Transição de mandatos 2027 — item 1 (sem rede, casos simulados; complementa tests/test_senado_suplente.py).

Regra: as notas e os gastos de TODOS que exerceram mandato no ano ficam no site, não só de quem está em exercício hoje.
  - Deputados federais: a lista vem do arquivo anual da Câmara filtrado pela UF (MS) e da coleta anterior do mesmo ano;
    quem saiu de exercício (fim de mandato, licença, troca com o suplente) continua, marcado, com as notas do período;
  - ALEMS: quem tem gasto no ano continua; cada nota registra a legislatura (janeiro = legislatura anterior);
  - Senado: quem saiu continua (20/11/2026) e, no fim do mandato, a página diz "mandato encerrado em ...";
  - gerar_historico.py: o histórico do ano tem todos que exerceram (federais pelo arquivo anual; senadores pela lista
    das legislaturas do ano).
"""
import json, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import coletar_dados as cd  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
tmp = Path(tempfile.mkdtemp(prefix="transicao-"))
cd.DADOS = tmp
cd.time.sleep = lambda *_: None
cd.log = lambda *_: None


class Resp:
    def __init__(self, j):
        self.j = j

    def raise_for_status(self):
        pass

    def json(self):
        return self.j


def nota(d, v, doc, cat="COMBUSTÍVEIS E LUBRIFICANTES."):
    return {"data": d, "mes": int(d[5:7]), "categoria": cat, "fornecedor": "POSTO X", "cnpjCpfFornecedor": "11.037.808/0001-60",
            "doc": doc, "valor": v, "urlNotaFiscal": None, "codDocumento": doc}


def ceap(notas):
    return {"cotaGastaAno": round(sum(n["valor"] for n in notas), 2), "ceapCategorias": [], "totalNotasFiscais": len(notas), "despesas": notas}


# ---------- deputados federais ----------
# A (1) exerceu até março e saiu (fim de mandato/licença); B (2) em exercício; C (3) suplente que exerceu em maio (só no
# arquivo anual); D (4) saiu, estava na coleta anterior do mesmo ano e ainda não aparece no arquivo anual
BULK = {1: ceap([nota("2026-01-10", 300.0, "a1"), nota("2026-03-20", 200.0, "a2")]),
        2: ceap([nota("2026-04-05", 150.0, "b1")]), 3: ceap([nota("2026-05-05", 50.0, "c1")])}
cd.carregar_ceap_bulk = lambda ano: BULK
NOMES = {1: "Deputado A", 2: "Deputado B", 3: "Suplente C", 4: "Deputado D"}
SIT = {1: "Fim de Mandato", 3: "Exercício", 4: "Licença"}


def get_api(url, **kw):
    if "deputados?siglaUf=MS" in url:
        return Resp({"dados": [{"id": 2, "nome": NOMES[2], "siglaPartido": "X", "urlFoto": None}]})
    i = int(url.rstrip("/").split("/")[-1])
    return Resp({"dados": {"nomeCivil": NOMES[i], "ultimoStatus": {"nomeEleitoral": NOMES[i], "siglaPartido": "Y", "situacao": SIT.get(i, "Exercício")}}})


cd.get_com_retry = get_api
cd.requests.get = get_api
(tmp / "deputados_federais_ms.json").write_text(json.dumps({"ano": cd.ANO, "deputados": [
    {"id": 1, "nome": NOMES[1], "despesas": BULK[1]["despesas"]}, {"id": 2, "nome": NOMES[2], "despesas": BULK[2]["despesas"]},
    {"id": 4, "nome": NOMES[4], "partido": "Z", "cotaGastaAno": 80.0, "despesas": [nota("2026-02-02", 80.0, "d1")]}]}), encoding="utf-8")
cd.coletar_dep_federais_ms()
fed = {d["id"]: d for d in json.loads((tmp / "deputados_federais_ms.json").read_text(encoding="utf-8"))["deputados"]}
check(set(fed) == {1, 2, 3, 4}, f"federais: todos que exerceram no ano continuam ({sorted(fed)})")
check(fed.get(2, {}).get("emExercicio") is True and all(fed.get(i, {}).get("emExercicio") is False for i in (1, 3, 4)),
      "federais: só B em exercício; A, C e D marcados fora de exercício")
check(abs((fed.get(1, {}).get("cotaGastaAno") or 0) - 500) < 0.01 and len(fed.get(1, {}).get("despesas") or []) == 2,
      "federais: A mantém as notas e o total do período (R$ 500)")
check("fim de mandato" in (fed.get(1, {}).get("situacaoExercicio") or "") and "10/01/2026 a 20/03/2026" in fed[1]["situacaoExercicio"],
      f"federais: página de A diz a situação e o período ({fed.get(1, {}).get('situacaoExercicio')})")
check(len(fed.get(4, {}).get("despesas") or []) == 1, "federais: D (fora do arquivo anual) continua com as notas da coleta anterior")
check(fed.get(2, {}).get("situacaoExercicio") is None, "federais: quem está em exercício não tem marca")
# lista da Câmara fora do ar: vale a marcação anterior
cd.get_com_retry = lambda url, **kw: (_ for _ in ()).throw(RuntimeError("fora")) if "siglaUf" in url else get_api(url)
cd.coletar_dep_federais_ms()
fed2 = {d["id"]: d for d in json.loads((tmp / "deputados_federais_ms.json").read_text(encoding="utf-8"))["deputados"]}
check(fed2.get(2, {}).get("emExercicio") is True and fed2.get(1, {}).get("emExercicio") is False,
      "federais: lista da Câmara fora do ar mantém a marcação da coleta anterior")

# ---------- ALEMS ----------
leg = cd.legislatura_alems
check(leg("1", None, 2027) == "12ª (2023–2027)" and leg("2", None, 2027) == "13ª (2027–2031)", "ALEMS: janeiro de 2027 é da 12ª; fevereiro, da 13ª")
check(leg(None, "2027-01-20", 2027) == "12ª (2023–2027)" and leg("", None, 2027) is None, "ALEMS: sem mês vale a data; sem nada, não inventa")
ALEMS = {"tk1": [{"categoria": "Combustível", "mes": "1", "fornecedor": "POSTO", "cpfCnpj": "11.037.808/0001-60", "documento": "1",
                  "emissao": "10/01/2027", "valor": "100,00"}],
         "tk2": [{"categoria": "Combustível", "mes": "2", "fornecedor": "POSTO", "cpfCnpj": "11.037.808/0001-60", "documento": "2",
                  "emissao": "10/02/2027", "valor": "50,00"}]}


def get_alems(url, params=None, **kw):
    if url.endswith("/data"):
        return Resp({"rows": [{"deputado": "Dep. Saiu", "detalheToken": "tk1", "total": "100,00"},
                              {"deputado": "Dep. Entrou", "detalheToken": "tk2", "total": "50,00"}], "total": 2})
    return Resp({"rows": ALEMS[params["token"]], "hasMore": False})


cd.requests.get = get_alems
_ano = cd.ANO
cd.ANO = 2027
(tmp / "deputados_estaduais_ms.json").write_text(json.dumps({"ano": 2027, "resumo": {}, "vereadores": [
    {"nome": "Saiu", "despesas": []}, {"nome": "Sem gasto", "despesas": []}]}), encoding="utf-8")
try:
    cd.coletar_dep_estaduais()
finally:
    cd.ANO = _ano
est = {d["nome"]: d for d in json.loads((tmp / "deputados_estaduais_ms.json").read_text(encoding="utf-8"))["vereadores"]}
check({"Saiu", "Entrou", "Sem gasto"} <= set(est), f"ALEMS: quem tem gasto no ano (e quem já estava) continua ({sorted(est)})")
check([n.get("legislatura") for n in est.get("Saiu", {}).get("despesas") or []] == ["12ª (2023–2027)"]
      and [n.get("legislatura") for n in est.get("Entrou", {}).get("despesas") or []] == ["13ª (2027–2031)"],
      "ALEMS: cada nota com a legislatura (janeiro na 12ª, fevereiro na 13ª)")
check(est.get("Saiu", {}).get("legislaturasNoAno") == ["12ª (2023–2027)"], "ALEMS: legislaturas em que o deputado teve gasto no ano")

# a legislatura aparece na tabela de notas (painel e página do deputado)
html = (ROOT / "cofre-aberto-ms.html").read_text(encoding="utf-8")
check("n.legislatura ? `<br><small" in html, "painel: a tabela de notas da ALEMS mostra a legislatura")
gp = (ROOT / "scripts/gerar_paginas_parlamentares.py").read_text(encoding="utf-8")
check('x.get("legislatura")' in gp and "legislatura\"" in gp, "página do deputado: a nota mostra a legislatura")

# ---------- Senado: fim de mandato ----------
cd.requests.get = lambda url, **kw: Resp({"ListaParlamentarEmExercicio": {"Parlamentares": {"Parlamentar": [
    {"IdentificacaoParlamentar": {"CodigoParlamentar": "200", "NomeParlamentar": "Novo B", "NomeParlamentarFormatado": "Novo B",
                                  "SiglaPartidoParlamentar": "X", "UfParlamentar": "MS"},
     "Mandato": {"SegundaLegislaturaDoMandato": {"DataFim": "2035-01-31"}}}]}}})
NS = {100: [{"data": "2026-01-10", "mes": 1, "categoria": "Locomoção", "fornecedor": "P", "cnpjCpf": "x", "doc": "1", "valor": 70.0}],
      200: [{"data": "2026-02-10", "mes": 2, "categoria": "Locomoção", "fornecedor": "P", "cnpjCpf": "x", "doc": "2", "valor": 30.0}]}
cd.carregar_notas_ceaps_senado = lambda ano: NS
cd.buscar_recursos_senador = lambda sid, ano: {"ceaps": {}, "gastosExtras": {}, "pessoal": {}, "beneficios": {},
                                               "totalCeaps": sum(n["valor"] for n in NS[sid]), "totalExtras": 0, "ano": ano}
(tmp / "senadores_ms.json").write_text(json.dumps({"ano": cd.ANO, "senadores": [
    {"id": 100, "nome": "Antigo A", "notasCeaps": NS[100], "mandatoFim": "2026-01-31"}]}), encoding="utf-8")
cd.coletar_senadores_ms()
sen = {s["id"]: s for s in json.loads((tmp / "senadores_ms.json").read_text(encoding="utf-8"))["senadores"]}
check(sen.get(100, {}).get("emExercicio") is False and "mandato encerrado em 31/01/2026" in (sen.get(100, {}).get("situacaoExercicio") or ""),
      f"Senado: fim de mandato aparece na página ({sen.get(100, {}).get('situacaoExercicio')})")
check(sen.get(200, {}).get("mandatoFim") == "2035-01-31", "Senado: fim do mandato gravado para quem está em exercício")

# ---------- gerar_historico.py ----------
import gerar_historico as gh  # noqa: E402
h = gh.federais_ms(bulk=BULK, atuais=[{"id": 2, "nome": NOMES[2]}], nome_api=lambda i: NOMES[i])
check(set(h) == {"1", "2", "3"} and h["1"].get("exerceuNoAno") and h["1"]["mensal"][0] == 300.0 and not h["2"].get("exerceuNoAno"),
      "histórico: federais de todo o arquivo anual de MS, inclusive quem saiu")
check(gh.legislaturas_do_ano(2026) == [57] and gh.legislaturas_do_ano(2027) == [57, 58], "histórico: legislaturas do Congresso em cada ano")
lista = gh.senadores_lista_ms(2026, get=lambda url: {"ListaParlamentarLegislatura": {"Parlamentares": {"Parlamentar": [
    {"IdentificacaoParlamentar": {"CodigoParlamentar": "100", "NomeParlamentar": "Antigo A", "UfParlamentar": "MS"}},
    {"IdentificacaoParlamentar": {"CodigoParlamentar": "999", "NomeParlamentar": "De SP", "UfParlamentar": "SP"}}]}}})
hs = gh.senadores_ms(notas=NS, atuais=[{"id": 200, "nome": "Novo B"}], lista=lista)
check(set(hs) == {"100", "200"} and hs["100"].get("exerceuNoAno") and hs["100"]["mensal"][0] == 70.0,
      "histórico: senador de MS que saiu entra pela lista da legislatura (o de SP não)")

for m in oks:
    print("✓", m)
for m in erros:
    print("✗", m)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
