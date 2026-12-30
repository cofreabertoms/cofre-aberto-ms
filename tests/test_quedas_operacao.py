#!/usr/bin/env python3
"""Queda de fonte registrada em docs/OPERACAO.md (pedido do dono, 28/12/2026): a reserva não refaz o job só por ela e o
Testar site trata a falha de coleta como aviso por até 7 dias do registro; depois, volta a ser falha."""
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import quedas_operacao as Q  # noqa: E402
import coleta_por_base as C  # noqa: E402

erros, oks = [], 0


def ok(c, m):
    global oks
    if c:
        oks += 1
    else:
        erros.append(m)


T = """# x
## Fontes fora do ar, velhas ou bloqueadas (tentar 1x por dia)

| Desde | Fonte | Situação | Última tentativa |
|---|---|---|---|
| 27/12/2026 | Folha X | sem conexão · `passo: Coletar X` · `monitor: fx` | 28/12/2026 |
| 25/12/2026 | Folha Y | HTTP 500 | 25/12/2026 |

## Outra seção
| 01/12/2026 | não é queda · `passo: Coletar Z` | | |
"""
ok(Q.passos_em_queda(T) == {"Coletar X"}, "passos em queda lidos errado (ou de fora da seção)")
ok(Q.monitor_em_aviso(date(2026, 12, 27), T) == {"fx": (date(2026, 12, 27), date(2027, 1, 3))}, "aviso no dia do registro")
ok("fx" in Q.monitor_em_aviso(date(2027, 1, 3), T), "aviso no 7º dia")
ok(Q.monitor_em_aviso(date(2027, 1, 4), T) == {}, "depois de 7 dias deveria voltar a ser falha")
ok(Q.quedas("") == [], "arquivo sem a seção")
real = Q.passos_em_queda()
ok(isinstance(real, set), "leitura do docs/OPERACAO.md real")
src = (ROOT / "scripts/coleta_por_base.py").read_text(encoding="utf-8")
ok("pendentesComQuedaRegistrada" in src and "QUEDAS = quedas_operacao.passos_em_queda()" in src, "coleta_por_base não usa as quedas")
tv = (ROOT / "tests/test_variacoes.py").read_text(encoding="utf-8")
ok("monitor_em_aviso(" in tv and 'c == "falha_coleta" and fid in EM_QUEDA' in tv, "Testar site não trata a queda registrada")
# reserva: passo em queda sai dos pendentes
C.QUEDAS = {"Coletar X"}
cfg = {"job1|Coletar X": {"job": "job1", "passo": "Coletar X", "base": "b"}, "job1|Coletar W": {"job": "job1", "passo": "Coletar W", "base": "w"}}
try:
    r = C.montar(cfg, {"job1": {"result": "success"}}, {"job1": {"Coletar X": {"situacao": "falhou"}, "Coletar W": {"situacao": "ok"}}},
                 {}, {}, __import__("datetime").datetime(2026, 12, 28, 12, 0, tzinfo=__import__("datetime").timezone.utc))
    j = r["jobs"]["job1"]
    ok(j["refazer"] is False and j.get("pendentesComQuedaRegistrada") == ["Coletar X"], f"reserva ainda refaz por passo em queda: {j}")
    C.QUEDAS = set()
    r2 = C.montar(cfg, {"job1": {"result": "success"}}, {"job1": {"Coletar X": {"situacao": "falhou"}, "Coletar W": {"situacao": "ok"}}},
                  {}, {}, __import__("datetime").datetime(2026, 12, 28, 12, 0, tzinfo=__import__("datetime").timezone.utc))
    ok(r2["jobs"]["job1"]["refazer"] is True, "sem queda registrada, o passo que falhou deveria fazer a reserva refazer")
except Exception as e:  # noqa: BLE001
    erros.append(f"montar() com passo em queda: {type(e).__name__}: {e}")
if erros:
    print("\n".join("❌ " + e for e in erros)); print(f"❌ quedas registradas: {oks} OK · {len(erros)} erro(s)"); sys.exit(1)
print(f"✅ quedas registradas em docs/OPERACAO.md: {oks} checagens OK")
