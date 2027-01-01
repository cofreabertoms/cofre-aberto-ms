#!/usr/bin/env python3
"""Cofre Aberto MS — leitura das inexigibilidades do PNCP em Shows (03/12/2026), sem rede.

  shows   leitura completa não é falha; leitura incompleta do mês atual aparece no log como falha de Shows (não de
          Aluguéis, que lê as mesmas inexigibilidades no mesmo robô); show já publicado não some do site nem das páginas
          de cachê, nem com o cache perdido (dados anteriores mantidos, registrado como falha)
Uso: python3 tests/test_shows_leitura.py
"""
import contextlib, io, json, sys, tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import pncp_meses as pm  # noqa: E402
import registrar_execucao as rx  # noqa: E402

erros, ok = [], 0


def check(c, msg):
    global ok
    if c:
        ok += 1
    else:
        erros.append(msg); print("❌ " + msg)


def estado_base(saida, script, base, job="coletar_contratos_cg"):
    texto = f"2026-12-04T04:40:00.0Z ##[group]Run python3 -u scripts/{script}.py\n" + "".join(
        f"2026-12-04T04:41:{i % 60:02d}.0Z {l}\n" for i, l in enumerate(saida.splitlines()))
    an = rx.analisar_log(texto)
    estado, _ = rx.classificar({"conclusion": "success", "status": "completed", "steps": []}, "ok", an)
    return rx.estado_bases(job, estado, an, {})[base]


hoje = date(2026, 12, 4)
# ── shows ──
import coletar_shows as cs  # noqa: E402

tmp = Path(tempfile.mkdtemp())
cs.HOJE, cs.ANO, cs.SAIDA, cs.CACHE = hoje, hoje.year, tmp / "shows.json", tmp / "shows_cache.json"  # ANO junto (virada 2027)
cs.populacoes = lambda: {}
cs.contratos_orgao = lambda cnpj, desde: {}
show = lambda k, d: {"numeroControlePNCP": k, "objetoCompra": "show da banda Teste", "amparoLegal": {"codigo": 7},
                     "orgaoEntidade": {"cnpj": "2", "razaoSocial": "Prefeitura", "esferaId": "M"}, "unidadeOrgao": {},
                     "anoCompra": 2026, "dataPublicacaoPncp": d + "T00:00:00", "valorTotalEstimado": 5000}


def rodar_shows(incompletos, faltam=()):
    def listar(ini, fim):
        m = ini.strftime("%Y-%m")
        if m in incompletos:
            print(f"  ℹ️ shows: inexigibilidades de {m}, página 1: tempo do passo esgotado")
            return [], False, "página 1: tempo do passo esgotado"
        return ([] if m in faltam else [show(f"S-{m}", f"{m}-10")]), True, None
    cs.listar = listar
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cs.main()
    return json.load(open(cs.SAIDA, encoding="utf-8")), buf.getvalue()


d1, s1 = rodar_shows(set())
check(d1["totalShows"] == 12 and len(d1["meses"]) == 12, f"shows: leitura completa ({d1['totalShows']} shows)")
check(estado_base(s1, "coletar_shows", "shows") not in rx.RUIM, "shows: leitura completa não é falha")
d2, s2 = rodar_shows({"2026-12", "2026-11"})
check(estado_base(s2, "coletar_shows", "shows") in rx.RUIM, "shows: leitura incompleta do mês atual aparece como falha de Shows")
check(estado_base(s2, "coletar_shows", "alugueis") not in rx.RUIM, "shows: a falha não é atribuída a Aluguéis")
check({x["id"] for x in d1["shows"]} <= {x["id"] for x in d2["shows"]}, "shows: leitura incompleta não tira show publicado")
c = json.load(open(cs.CACHE, encoding="utf-8"))
c.pop("S-2026-05")
cs.CACHE.write_text(json.dumps(c), encoding="utf-8")
d3, s3 = rodar_shows(set(), faltam={"2026-05"})
check("S-2026-05" in {x["id"] for x in d3["shows"]}, "shows: mesmo com o cache perdido, show publicado não some (dados anteriores mantidos)")
check(estado_base(s3, "coletar_shows", "shows") in rx.RUIM, "shows: show que sumiu da fonte fica registrado como falha")
# 10/12/2026: nome do artista para antes de "-Data", "DATA" não é artista, nome de empresa não é artista
for txt, esperado in [
    ('Apresentação Musical com a dupla Alex e Yvan -Data: no dia 18 de janeiro de 2026', "Alex e Yvan"),
    ('Apresentação musical com o cantor Surungo Bueno -Local: praça central', "Surungo Bueno"),
    ('show artístico com a MAA PRODUÇÕES ARTISTICA EIRELI a ser executado no dia 09', None),
    ('Contratação da empresa MARIANA FAGUNDES PRODUÇOES LTDA com apresentação da Cantora MARIANA FAGUNDES, para realização do Show', "MARIANA FAGUNDES"),
    ('Contratação da dupla Chitãozinho & Xororó para show no aniversário da cidade', "Chitãozinho & Xororó"),
]:
    got = cs.artista(txt)
    check(got == esperado, f"shows: artista em {txt[:45]!r}… = {got!r} (esperado {esperado!r})")
print(f"{'✅' if not erros else '❌'} {ok} checagens OK · {len(erros)} erros")
sys.exit(1 if erros else 0)
