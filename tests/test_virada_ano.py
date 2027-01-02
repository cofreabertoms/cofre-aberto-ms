#!/usr/bin/env python3
"""Virada do ano (pedido do dono, 01/01/2027), sem rede: nas bases que filtram pelo ano corrente, em 1º de janeiro (ano
novo ainda sem registro na fonte) a base mostra o ano anterior com "dados de 2026; 2027 ainda sem registros na fonte" —
nunca página vazia; quando entra o 1º registro do ano novo, mostra o ano novo e o anterior fica acessível."""
import contextlib, io, json, sys, tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import virada_ano as V  # noqa: E402

erros, oks = [], 0


def ok(c, m):
    global oks
    if c:
        oks += 1
    else:
        erros.append(m)


AVISO = "dados de 2026; 2027 ainda sem registros na fonte"
ok(V.aviso(2027) == AVISO, f"texto do aviso: {V.aviso(2027)}")

# 1) helper: 31/12 grava 2026; 01/01 sem registro → 2026 com aviso; registro novo → 2027 + 2026 acessível
with tempfile.TemporaryDirectory() as td:
    s = Path(td) / "base.json"
    V.gravar(s, {"ano": 2026, "ultimaAtualizacao": "2026-12-31T10:00:00", "lista": [1, 2, 3]}, tem_dados=True, ano=2026)
    o = V.gravar(s, {"ano": 2027, "ultimaAtualizacao": "2027-01-01T10:00:00", "lista": []}, tem_dados=False, ano=2027)
    ok(o["ano"] == 2026 and o["lista"] == [1, 2, 3] and o["avisoAno"] == AVISO, f"1º de janeiro deveria mostrar 2026 com aviso: {o}")
    ok(o["ultimaAtualizacao"] == "2027-01-01T10:00:00" and o["ultimaAtualizacaoAnoAnterior"] == "2026-12-31T10:00:00",
       "data da coleta de hoje e data do dado de 2026 separadas")
    o = V.gravar(s, {"ano": 2027, "ultimaAtualizacao": "2027-01-02T10:00:00", "lista": []}, tem_dados=False, ano=2027)
    ok(o["ano"] == 2026 and o["lista"] == [1, 2, 3], "2º dia sem registro: a cópia com aviso não pode apagar o 2026 guardado")
    a = json.loads(V.arquivo_anterior(s).read_text(encoding="utf-8"))
    ok(a["ano"] == 2026 and "avisoAno" not in a, "arquivo do ano anterior deve ser a versão completa, sem aviso")
    o = V.gravar(s, {"ano": 2027, "ultimaAtualizacao": "2027-01-03T10:00:00", "lista": [9]}, tem_dados=True, ano=2027)
    ok(o["ano"] == 2027 and o["lista"] == [9] and "avisoAno" not in o and o["anoAnterior"]["ano"] == 2026,
       f"1º registro de 2027 deveria mostrar 2027 com 2026 acessível: {o}")
    ok(json.loads(V.arquivo_anterior(s).read_text(encoding="utf-8"))["lista"] == [1, 2, 3], "2026 continua acessível")
    # sem arquivo do ano anterior: grava o que tem (não inventa)
    s2 = Path(td) / "nova.json"
    o = V.gravar(s2, {"ano": 2027, "lista": []}, tem_dados=False, ano=2027)
    ok(o["ano"] == 2027 and "avisoAno" not in o, "sem ano anterior guardado não pode inventar dado")

# 2) coletor de shows de verdade em 1º de janeiro (fonte simulada sem nenhuma inexigibilidade em 2027)
import coletar_shows as cs  # noqa: E402
with tempfile.TemporaryDirectory() as td:
    t = Path(td)
    (t / "shows.json").write_text(json.dumps({"ano": 2026, "ultimaAtualizacao": "2026-12-31T11:58:48", "totalShows": 2,
                                              "shows": [{"id": "A"}, {"id": "B"}]}), encoding="utf-8")
    hoje = date(2027, 1, 1)
    cs.HOJE, cs.ANO, cs.SAIDA, cs.CACHE = hoje, 2027, t / "shows.json", t / "shows_cache.json"
    cs.populacoes = lambda: {}
    cs.contratos_orgao = lambda cnpj, desde: {}
    cs.listar = lambda ini, fim: ([], True, None)
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            cs.main()
        except SystemExit:
            pass
    d = json.loads((t / "shows.json").read_text(encoding="utf-8"))
    ok(d["ano"] == 2026 and d["totalShows"] == 2 and d.get("avisoAno") == AVISO, f"shows em 1º/01: {str(d)[:200]}")

# 3) as bases que filtram pelo ano corrente usam a regra; o painel mostra o aviso e o link do ano anterior
for f in ("coletar_alugueis", "coletar_shows", "coletar_precos", "coletar_transferencias_uniao_ms", "coletar_votacoes"):
    src = (ROOT / f"scripts/{f}.py").read_text(encoding="utf-8")
    ok("virada_ano.gravar(SAIDA" in src, f"{f} não usa virada_ano.gravar")
html = (ROOT / "cofre-aberto-ms.html").read_text(encoding="utf-8")
ok("function comAno(" in html, "painel sem comAno")
for tab in ("alugueis", "shows", "precos", "votacoes"):
    ok(f'comAno("{tab}"' in html, f"aba {tab} sem a faixa do ano")

# 4) suplente assume no meio do ano (pedido do dono de 01/01/2027): titular sai em 31/01, suplente entra em 01/02;
#    ranking pela média dos meses exercidos, casa com o mesmo número de cadeiras, gabinete sem servidor repetido no mês.
import suplencia as SP  # noqa: E402
TR = [{"grupo": "teste", "sai": {"nome": "Titular Fictício", "motivo": "eleito para outro cargo"},
       "entra": {"nome": "Suplente Fictícia"}, "ultimoDia": "2027-01-31", "posse": "2027-02-01", "dataConfirmada": True}]
ok(SP.meses_exercidos("Titular Fictício", date(2027, 1, 1), date(2027, 12, 31), trocas=TR) == 1, "titular: 1 mês em 2027")
ok(SP.meses_exercidos("Suplente Fictícia", date(2027, 1, 1), date(2027, 12, 31), trocas=TR) == 11, "suplente: 11 meses em 2027")
ok(SP.meses_exercidos("Outro Vereador", date(2027, 1, 1), date(2027, 12, 31), trocas=TR) == 12, "quem não troca: 12 meses")
ok(SP.meses_exercidos("Titular Fictício", date(2025, 1, 1), date(2026, 12, 31), trocas=TR) == 24, "2025–2026 intacto para o titular")
ok(SP.meses_exercidos("Suplente Fictícia", date(2025, 1, 1), date(2026, 12, 31), trocas=TR) == 0, "suplente sem meses antes da posse")
custo = {"Titular Fictício": 30000.0, "Suplente Fictícia": 330000.0, "Outro Vereador": 360000.0}  # total do ano
media = {n: round(v / SP.meses_exercidos(n, date(2027, 1, 1), date(2027, 12, 31), trocas=TR), 2) for n, v in custo.items()}
ok(media == {"Titular Fictício": 30000.0, "Suplente Fictícia": 30000.0, "Outro Vereador": 30000.0},
   f"ranking pela média dos meses exercidos: {media}")
em_jan = [n for n in custo if SP.em_exercicio(n, date(2027, 1, 31), trocas=TR)]
em_fev = [n for n in custo if SP.em_exercicio(n, date(2027, 2, 1), trocas=TR)]
ok(len(em_jan) == len(em_fev) == 2 and "Titular Fictício" in em_jan and "Suplente Fictícia" in em_fev,
   f"mesmo número de cadeiras antes e depois: {em_jan} / {em_fev}")
gs = [{"nome": "SERVIDOR A"}, {"nome": "SERVIDOR B"}]
ge = [{"nome": "SERVIDOR B"}, {"nome": "SERVIDOR C"}]
a, b = SP.gabinetes_do_mes("2027-02", gs, ge, TR[0])
ok(len({x["nome"] for x in a} | {x["nome"] for x in b}) == len(a) + len(b) == 3, "mês da troca: servidor B conta uma vez só")
a, b = SP.gabinetes_do_mes("2027-03", gs, ge, TR[0])
ok(len(a) + len(b) == 4, "fora do mês da troca, nada é mexido")
ok(SP.linha_topo("Titular Fictício", date(2027, 1, 31), trocas=TR) == "", "antes da posse do suplente nada muda")
ok(SP.linha_topo("Titular Fictício", date(2027, 2, 1), trocas=TR).startswith("Exerceu até 31/01/2027 — eleito para outro cargo"),
   SP.linha_topo("Titular Fictício", date(2027, 2, 1), trocas=TR))
ok("suplente em exercício desde 01/02/2027" in SP.linha_topo("Suplente Fictícia", date(2027, 2, 1), trocas=TR), "linha de quem entra")
ok("indicadas pelo antecessor, Titular Fictício" in SP.nota_emendas_antecessor("Suplente Fictícia", 2027, trocas=TR)
   and SP.nota_emendas_antecessor("Titular Fictício", 2027, trocas=TR) == "", "emendas de 2027: autoria do antecessor, nota só em quem entra")
cfg = SP.carregar()
ok(any(t["sai"]["nome"] == "André Salineiro" and t["entra"]["nome"] == "Cassy Monteiro" and t["posse"] == "2027-02-01" for t in cfg),
   "config/suplencias.json com a troca Salineiro → Cassy Monteiro")

# 5) ICP e monitoramento (pedido do dono, 01/01/2027): base que mostra o ano anterior pela regra da virada é avaliada
#    pelo dado exibido — a conferência usa os registros do arquivo publicado, e o monitoramento não a marca como
#    "aguardando a fonte" só porque o dado mais recente é de dezembro.
import validar_fontes as VF  # noqa: E402
al = json.loads((ROOT / "dados/alugueis.json").read_text(encoding="utf-8"))
ids_pub = {str(x.get("id")) for x in (al.get("pncp") or {}).get("lista") or [] if x.get("id")}
ok(set(VF.registros_por_id("alugueis")) == ids_pub and (not al.get("avisoAno") or len(ids_pub) > 0),
   "conferência de Aluguéis usa os registros exibidos (2026 durante a virada), nunca uma lista vazia")
mon = (ROOT / "scripts/gerar_monitoramento.py").read_text(encoding="utf-8")
ok('and not d0.get("anoSemRegistros")' in mon, "monitoramento não marca 'aguardando a fonte' a base em virada do ano")
gda = (ROOT / "scripts/gerar_dados_abertos.py").read_text(encoding="utf-8")
ok(gda.count("_ano_aviso(") >= 5, "cards de fonte de Shows, Preços, Aluguéis e Votações dizem 'dados de 2026; 2027 ainda sem registros na fonte'")
vsrc = (ROOT / "scripts/coletar_votacoes.py").read_text(encoding="utf-8")
ok('str(q.get("data") or "")[:4] == str(ANO)' in vsrc, "Votações: só votação com data do ano novo conta como registro do ano (02/01/2027)")
if erros:
    print("\n".join("❌ " + e for e in erros)); print(f"❌ virada do ano: {oks} OK · {len(erros)} erro(s)"); sys.exit(1)
print(f"✅ virada do ano (1º de janeiro simulado): {oks} checagens OK")
