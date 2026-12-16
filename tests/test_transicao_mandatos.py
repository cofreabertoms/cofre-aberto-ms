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
import json, re, sys, tempfile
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

# ---------- item 2 (12/12/2026): mandatos por legislatura, quem sai, quem entra ----------
from datetime import date as _date  # noqa: E402
import transicao_mandatos as tm  # noqa: E402
check(tm.legislatura("federal", "2027-01-15").startswith("57ª") and tm.legislatura("federal", "2027-02-01").startswith("58ª")
      and tm.legislatura("estadual", "2026-06-01") == "12ª (2023–2027)" and tm.legislatura("estadual", "2027-03-01") == "13ª (2027–2031)",
      "item 2: legislatura pela data (janeiro ainda é da anterior)")
lg = tm.gastos_por_legislatura("federal", {2027: [100] + [10] * 11})
check(lg == [(2027, "57ª (2023–2027)", 100), (2027, "58ª (2027–2031)", 110)], f"item 2: gastos de 2027 separados por legislatura ({lg})")
atuais = [{"grupo": "estadual", "nome": "Cel. David", "ms": True}, {"grupo": "federal", "nome": "Fulano Saindo", "ms": True},
          {"grupo": "senador", "nome": "Senador De SP", "ms": False}]
el = [{"nome": "Coronel David", "cargo": "Deputado Estadual"}, {"nome": "Beltrana Nova", "cargo": "Deputado Federal"},
      {"nome": "Senador De SP", "cargo": "Senador"}, {"nome": "Governador X", "cargo": "Governador"}]
re_, nv = tm.casar(atuais, el)
check(("estadual", "Cel. David") in re_ and [x["nome"] for x in nv] == ["Beltrana Nova", "Senador De SP"],
      "item 2: reeleito casado pelo apelido; novo sem página vira página de eleito; governador fora; senador de outro UF não casa")
ms = [{"legislatura": "57ª", "inicio": "2023-02-01", "fim": "2027-01-31", "fimPrevisto": "2027-01-31", "situacao": "em exercício"}]
saindo = {"grupo": "federal", "nome": "Fulano Saindo", "ms": True}
check("Mandato até 31/01/2027" in tm.aviso(saindo, ms, None, _date(2026, 12, 12)), "item 2: antes da posse, quem sai vê 'mandato até 31/01/2027'")
check("Mandato encerrado em 31/01/2027" in tm.aviso(saindo, ms, None, _date(2027, 2, 1)), "item 2: a partir de 01/02/2027, 'mandato encerrado em 31/01/2027'")
check("Reeleito" in tm.aviso(saindo, ms, {"nome": "x"}, _date(2026, 12, 12)), "item 2: reeleito vê o novo mandato")
check(tm.aviso(saindo, [{**ms[0], "fim": "2031-01-31", "fimPrevisto": "2031-01-31"}], None, _date(2026, 12, 12)) == "",
      "item 2: mandato que vai até 2031 não ganha aviso")
_esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;")
_brl = lambda v: f"R$ {v:,.2f}"
nova = {"nome": "Beltrana Nova", "cargo": "Deputado Federal", "partido": "XX", "situacao": "Eleito", "receitas": 1000.0, "despesas": 900.0,
        "patrimonio": [{"ano": 2026, "cargo": "Deputado Federal", "patrimonio": 5000.0}],
        "doadores": [{"nome": "PESSOA COMUM DOADORA", "valor": 300.0}],
        "fornecedores": [{"cnpj": "11222333000181", "nome": "GRAFICA X LTDA", "valor": 200.0, "descricao": "Publicidade"},
                         {"cnpj": "12345678909", "nome": "PESSOA FISICA FORNECEDORA", "valor": 50.0}]}
h = tm.pagina_eleito(nova, {"pasta": "deputado-federal", "plural": "Deputados federais"}, "/deputado-federal/beltrana-nova/", _esc, _brl, str)
check("Toma posse em 01/02/2027" in h and "PESSOA COMUM DOADORA" not in h and "PESSOA FISICA FORNECEDORA" not in h and "GRAFICA X LTDA" in h,
      "item 2: página de quem entra — posse, sem nome de doador nem de fornecedor pessoa física")
check(not re.search(r"ranking|posição|gastou|comparad|média dos", h, re.I), "item 2: página de quem entra sem ranking, comparação ou gasto")

# ---------- item 3 (15/12/2026): rankings por ano e legislatura ----------
_pess = [{"nome": "Titular A", "url": "/a/", "partido": "X", "mensal": {2027: [100.0] + [50.0] * 11}, "periodos": [("2023-02-01", "2027-01-31"), ("2027-02-01", "2031-01-31")]},
         {"nome": "Suplente B", "url": "/b/", "partido": "Y", "mensal": {2027: [0.0] * 5 + [90.0, 90.0] + [0.0] * 5}, "periodos": [("2027-06-01", "2027-07-31")]},
         {"nome": "Saiu C", "url": "/c/", "partido": "Z", "mensal": {2027: [300.0] + [0.0] * 11}, "periodos": [("2023-02-01", "2027-01-31")]}]
lr = tm.linhas_ranking("federal", _pess, 2027)
check([(x["nome"], x["legislatura"][:3], x["meses"], x["total"]) for x in lr] ==
      [("Titular A", "58ª", 11, 550.0), ("Saiu C", "57ª", 1, 300.0), ("Suplente B", "58ª", 2, 180.0), ("Titular A", "57ª", 1, 100.0)],
      f"item 3: linhas por pessoa e legislatura, meses de exercício pelo período, ordem pelo total ({[(x['nome'], x['legislatura'][:3], x['meses'], x['total']) for x in lr]})")
check(abs(lr[0]["media"] - 50.0) < 0.01 and abs(lr[2]["media"] - 90.0) < 0.01, "item 3: média por mês = total ÷ meses de exercício")
hb = tm.bloco_ranking("federal", _pess, [2027], 12, "CEAP", _esc, _brl)
check("Total da casa: R$ 1,130.00" in hb and "57ª (2023–2027): R$ 400.00" in hb and "58ª (2027–2031): R$ 730.00" in hb,
      "item 3: total da casa = soma de todos que exerceram, com a quebra por legislatura")
check("(exerceu 2 meses)" in hb and "(exerceu 1 mês)" in hb and hb.count("(exerceu") == 3, "item 3: marca 'exerceu N meses' só para quem tem menos de 3 meses")
check("ordRank(this,'total')" in hb and "ordRank(this,'media')" in hb and "data-media=" in hb, "item 3: opção de ordenar pela média (padrão: total)")
check(tm.legislatura("vereador", "2026-05-01") == "mandato 2025–2028", "item 3: vereadores com o mandato municipal (1º de janeiro)")

for m in oks:
    print("✓", m)
for m in erros:
    print("✗", m)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
