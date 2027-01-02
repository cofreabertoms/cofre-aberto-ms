#!/usr/bin/env python3
"""Transição de mandatos 2027 — item 5 (aprovado pelo dono em 31/12/2026): teste completo da virada com dados de
jan/fev de 2027 INVENTADOS SÓ AQUI (pasta temporária; nada vai ao site). Datas forçadas em 31/01/2027 e 01/02/2027.

Cenário: 1 deputado federal, 1 senador e 1 deputado estadual que saem em 31/01/2027 (notas de dez/2026 e jan/2027);
1 de cada que entra em 01/02/2027 (notas de fev); 1 suplente que exerceu no meio do ano; 1 secretaria do Governo que
muda de sigla/código na posse do governador, 06/01/2027 (EC 111/2021). Confere: histórico de 2026 com todos, aviso na página de quem sai (antes e depois
da posse), notas por legislatura, ranking de 2027 separado por legislatura, série do Governo pela equivalência e
órgão novo como aviso. Nenhuma regra muda na virada: os mesmos códigos rodam nas duas datas.
"""
import json, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import coletar_dados as cd  # noqa: E402
import gerar_historico as gh  # noqa: E402
import transicao_mandatos as tm  # noqa: E402
import orgaos_equivalencias as oe  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
tmp = Path(tempfile.mkdtemp(prefix="virada2027-"))
cd.DADOS = tmp
cd.time.sleep = lambda *_: None
cd.log = lambda *_: None
FICT = ("Federal Sai Ficticio", "Federal Entra Ficticio", "Suplente Ficticio", "Senador Sai Ficticio", "Senador Entra Ficticio",
        "Estadual Sai Ficticio", "Estadual Entra Ficticio")


class Resp:
    def __init__(self, j): self.j = j
    def raise_for_status(self): pass
    def json(self): return self.j


def nota(d, v, doc):
    return {"data": d, "mes": int(d[5:7]), "categoria": "COMBUSTÍVEIS E LUBRIFICANTES.", "fornecedor": "POSTO FICTICIO",
            "cnpjCpfFornecedor": "11.037.808/0001-60", "doc": doc, "valor": v, "urlNotaFiscal": None, "codDocumento": doc}


def ceap(ns):
    return {"cotaGastaAno": round(sum(n["valor"] for n in ns), 2), "ceapCategorias": [], "totalNotasFiscais": len(ns), "despesas": ns}


# ---------- deputados federais: histórico de 2026 tem todos (quem sai em 31/01/2027 também) ----------
B2026 = {11: ceap([nota("2026-06-10", 400.0, "s1"), nota("2026-12-10", 100.0, "s2")]),   # sai em 31/01/2027
         13: ceap([nota("2026-07-05", 90.0, "p1")])}                                       # suplente no meio do ano
NOMES = {11: FICT[0], 12: FICT[1], 13: FICT[2]}
h26 = gh.federais_ms(bulk=B2026, atuais=[], nome_api=lambda i: NOMES[i])
check(set(h26) == {"11", "13"} and h26["11"]["mensal"][11] == 100.0 and h26["13"]["mensal"][6] == 90.0,
      f"histórico 2026: quem sai e o suplente do meio do ano continuam ({sorted(h26)})")
B2027 = {11: ceap([nota("2027-01-15", 70.0, "s3")]), 12: ceap([nota("2027-02-10", 60.0, "e1")])}
h27 = gh.federais_ms(bulk=B2027, atuais=[{"id": 12, "nome": NOMES[12]}], nome_api=lambda i: NOMES[i])
check(set(h27) == {"11", "12"} and h27["11"]["mensal"][0] == 70.0 and h27["12"]["mensal"][1] == 60.0,
      "histórico 2027: quem saiu (jan) e quem entrou (fev) no mesmo ano")
check(gh.legislaturas_do_ano(2027) == [57, 58], "2027 tem as duas legislaturas do Congresso")

# ---------- aviso na página de quem sai, nas duas datas ----------
ms = [{"legislatura": "57ª", "inicio": "2023-02-01", "fim": "2027-01-31", "fimPrevisto": "2027-01-31", "situacao": "em exercício"}]
for grupo, nome in (("federal", FICT[0]), ("senador", FICT[3]), ("estadual", FICT[5])):
    p = {"grupo": grupo, "nome": nome, "ms": True}
    a31, a01 = tm.aviso(p, ms, None, date(2027, 1, 31)), tm.aviso(p, ms, None, date(2027, 2, 1))
    check("Mandato até 31/01/2027" in a31 and "Mandato encerrado em 31/01/2027" in a01,
          f"{grupo}: 31/01 'mandato até', 01/02 'mandato encerrado'")
check(tm.legislatura("federal", "2027-01-31").startswith("57ª") and tm.legislatura("federal", "2027-02-01").startswith("58ª")
      and tm.legislatura("estadual", "2027-01-31").startswith("12ª") and tm.legislatura("estadual", "2027-02-01").startswith("13ª"),
      "legislatura pela data: 31/01 é a que sai, 01/02 a que entra (federal e estadual)")

# ---------- ranking de 2027 separado por legislatura (quem sai, quem entra, suplente) ----------
pess = [{"nome": FICT[0], "url": "/s/", "partido": "X", "mensal": {2027: [70.0] + [0.0] * 11}, "periodos": [("2023-02-01", "2027-01-31")]},
        {"nome": FICT[1], "url": "/e/", "partido": "Y", "mensal": {2027: [0.0, 60.0] + [0.0] * 10}, "periodos": [("2027-02-01", "2031-01-31")]},
        {"nome": FICT[2], "url": "/p/", "partido": "Z", "mensal": {2027: [0.0] * 5 + [30.0, 30.0] + [0.0] * 5}, "periodos": [("2027-06-01", "2027-07-31")]}]
lr = tm.linhas_ranking("federal", pess, 2027, ultimo_mes=2)
leg = {x["nome"]: x["legislatura"][:3] for x in lr}
check(leg.get(FICT[0]) == "57ª" and leg.get(FICT[1]) == "58ª", f"ranking 2027 (até fev): quem sai na 57ª, quem entra na 58ª ({leg})")
lr12 = tm.linhas_ranking("federal", pess, 2027)
check(any(x["nome"] == FICT[2] and x["meses"] == 2 for x in lr12), "ranking 2027: suplente com os 2 meses de exercício")

# ---------- ALEMS: jan/2027 na 12ª, fev/2027 na 13ª ----------
AL = {"tk1": [{"categoria": "Combustível", "mes": "12", "fornecedor": "POSTO", "cpfCnpj": "11.037.808/0001-60", "documento": "1",
               "emissao": "10/12/2026", "valor": "10,00"}],
      "tk2": [{"categoria": "Combustível", "mes": "1", "fornecedor": "POSTO", "cpfCnpj": "11.037.808/0001-60", "documento": "2",
               "emissao": "20/01/2027", "valor": "100,00"}],
      "tk3": [{"categoria": "Combustível", "mes": "2", "fornecedor": "POSTO", "cpfCnpj": "11.037.808/0001-60", "documento": "3",
               "emissao": "10/02/2027", "valor": "50,00"}]}


def get_alems(url, params=None, **kw):
    if url.endswith("/data"):
        return Resp({"rows": [{"deputado": FICT[5], "detalheToken": "tk2", "total": "100,00"},
                              {"deputado": FICT[6], "detalheToken": "tk3", "total": "50,00"}], "total": 2})
    return Resp({"rows": AL[params["token"]], "hasMore": False})


cd.requests.get = get_alems
_ano, _hoje = cd.ANO, cd._hoje_cg
cd.ANO = 2027
(tmp / "deputados_estaduais_ms.json").write_text(json.dumps({"ano": 2027, "resumo": {}, "vereadores": []}), encoding="utf-8")
try:
    cd._hoje_cg = lambda: date(2027, 2, 1)
    cd.coletar_dep_estaduais()
finally:
    cd.ANO, cd._hoje_cg = _ano, _hoje
est = {d["nome"]: d for d in json.loads((tmp / "deputados_estaduais_ms.json").read_text(encoding="utf-8"))["vereadores"]}
check([n.get("legislatura") for n in (est.get(FICT[5]) or {}).get("despesas") or []] == ["12ª (2023–2027)"]
      and [n.get("legislatura") for n in (est.get(FICT[6]) or {}).get("despesas") or []] == ["13ª (2027–2031)"],
      "ALEMS: nota de jan/2027 de quem sai na 12ª; de fev/2027 de quem entra na 13ª")

# ---------- Senado: quem sai em 31/01/2027, com a data forçada ----------
NS = {300: [{"data": "2027-01-10", "mes": 1, "categoria": "Locomoção", "fornecedor": "P", "cnpjCpf": "x", "doc": "1", "valor": 40.0}],
      301: [{"data": "2027-02-10", "mes": 2, "categoria": "Locomoção", "fornecedor": "P", "cnpjCpf": "x", "doc": "2", "valor": 20.0}]}
cd.requests.get = lambda url, **kw: Resp({"ListaParlamentarEmExercicio": {"Parlamentares": {"Parlamentar": [
    {"IdentificacaoParlamentar": {"CodigoParlamentar": "301", "NomeParlamentar": FICT[4], "NomeParlamentarFormatado": FICT[4],
                                  "SiglaPartidoParlamentar": "X", "UfParlamentar": "MS"},
     "Mandato": {"SegundaLegislaturaDoMandato": {"DataFim": "2035-01-31"}}}]}}})
cd.carregar_notas_ceaps_senado = lambda ano: NS
cd.buscar_recursos_senador = lambda sid, ano: {"ceaps": {}, "gastosExtras": {}, "pessoal": {}, "beneficios": {},
                                               "totalCeaps": sum(n["valor"] for n in NS[sid]), "totalExtras": 0, "ano": ano}
sit = {}
for dia in (date(2027, 1, 31), date(2027, 2, 1)):
    (tmp / "senadores_ms.json").write_text(json.dumps({"ano": 2027, "senadores": [
        {"id": 300, "nome": FICT[3], "notasCeaps": NS[300], "mandatoFim": "2027-01-31"}]}), encoding="utf-8")
    cd.ANO, cd._hoje_cg = 2027, (lambda d=dia: d)
    try:
        cd.coletar_senadores_ms()
    finally:
        cd.ANO, cd._hoje_cg = _ano, _hoje
    sen = {s["id"]: s for s in json.loads((tmp / "senadores_ms.json").read_text(encoding="utf-8"))["senadores"]}
    sit[dia] = sen.get(300, {}).get("situacaoExercicio") or ""
    check(300 in sen and 301 in sen, f"Senado em {dia}: quem sai continua com as notas e quem entra aparece")
check("mandato encerrado" not in sit[date(2027, 1, 31)] and "mandato encerrado em 31/01/2027" in sit[date(2027, 2, 1)],
      f"Senado: 'mandato encerrado' só a partir de 01/02/2027 ({sit})")

# ---------- Governo: secretaria que muda de sigla/código na posse do governador, 06/01/2027 (EC 111/2021) ----------
t = oe.Tabela({"equivalencias": [{"de": [{"codigo": 290101, "sigla": "SED"}], "para": [{"codigo": 290901, "sigla": "SEDUC"}],
                                  "desde": "2027-01-06", "motivo": "troca de código", "fonte": "decreto fictício só do teste"}]})
s = t.serie({2026: [{"codigo": 290101, "pago": 100.0}], 2027: [{"codigo": 290901, "pago": 30.0}, {"codigo": 999999, "pago": 5.0}]})
check(s.get("290901") == {2026: 100.0, 2027: 30.0}, "Governo: a série da secretaria atravessa a troca de código pela equivalência")
check(t.casa(290101, 290901, date(2027, 1, 6)) and not t.casa(290101, 290901, date(2027, 1, 5)),
      "conferência do ICP casa o código antigo com o novo só a partir da posse, 06/01/2027")
av = t.avisos([{"codigo": 290101}], [{"codigo": 290901}, {"codigo": 999999, "orgao": "SECRETARIA FICTICIA NOVA"}], date(2027, 1, 6))
check(av == ["órgão novo — série começa em 06/01/2027: SECRETARIA FICTICIA NOVA"], f"órgão novo sem equivalência vira aviso ({av})")
check(oe.Tabela(oe.carregar()).serie({2026: [{"codigo": 290101, "pago": 100.0}], 2027: [{"codigo": 290901, "pago": 30.0}]})
      == {"290101": {2026: 100.0}, "290901": {2027: 30.0}}, "com a tabela publicada (vazia), nada é somado: séries separadas")

# ---------- nada inventado chega ao site ----------
for f in ("deputados_federais_ms.json", "senadores_ms.json", "deputados_estaduais_ms.json", "historico_2026.json", "governo_ms.json"):
    p = ROOT / "dados" / f
    if p.exists():
        txt = p.read_text(encoding="utf-8")
        check(not any(n in txt for n in FICT), f"dados/{f}: nenhum nome fictício do teste")
check(str(tmp).startswith(tempfile.gettempdir()), "o teste grava só na pasta temporária")

for m in erros:
    print("✗", m)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
