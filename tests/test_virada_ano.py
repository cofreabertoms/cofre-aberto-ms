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
if erros:
    print("\n".join("❌ " + e for e in erros)); print(f"❌ virada do ano: {oks} OK · {len(erros)} erro(s)"); sys.exit(1)
print(f"✅ virada do ano (1º de janeiro simulado): {oks} checagens OK")
