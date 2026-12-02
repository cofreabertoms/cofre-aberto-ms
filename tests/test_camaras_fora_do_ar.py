#!/usr/bin/env python3
"""Cofre Aberto MS — regra de fonte fora do ar das câmaras (03/12/2026), sem rede.

Simula coletas: câmara que falha fica "sem resposta" desde a última coleta que funcionou; com 7+ dias seguidos vira
"fora do ar"; quando volta a responder, volta a "no ar" sozinha; câmara só testada (nunca coletada) segue a mesma regra
a partir da primeira falha conhecida. Uso: python3 tests/test_camaras_fora_do_ar.py
"""
import json, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import coletar_camaras_ms as m  # noqa: E402

erros, ok = [], 0


def check(c, msg):
    global ok
    if c:
        ok += 1
    else:
        erros.append(msg); print("❌ " + msg)


tmp = Path(tempfile.mkdtemp())
m.STATUS = tmp / "status.json"
falham = set()
m.coletar = lambda cfg: ({"status": "sem_resposta", "motivo": "sem resposta", "segundos": 1} if m.cd._slug(cfg["cidade"]) in falham
                         else {"status": "ok", "vereadores": 9, "diarias": 1, "despesas": 1, "subsidio": True, "segundos": 1})
m.testar_fora_do_ar = lambda cfg: {"status": "fora_do_ar", "motivo": "sem resposta"}
dia = {"v": "2026-12-03T00:40:00"}
m.datetime = type("D", (), {"now": staticmethod(lambda: __import__("datetime").datetime.fromisoformat(dia["v"])),
                            "fromisoformat": staticmethod(__import__("datetime").datetime.fromisoformat)})


def rodar(data, falhando):
    falham.clear(); falham.update(falhando); dia["v"] = data
    m.main()
    return json.load(open(m.STATUS, encoding="utf-8"))["camaras"]


st = rodar("2026-12-03T00:40:00", {"coxim"})
check(st["coxim"]["situacao"] == "sem_resposta", "1ª falha: sem resposta")
check(st["bonito"]["situacao"] == "no_ar", "câmara que responde: no ar")
desde = st["coxim"]["semRespostaDesde"]
for d in ("2026-12-04", "2026-12-06", "2026-12-08"):
    st = rodar(d + "T00:40:00", {"coxim"})
check(st["coxim"]["situacao"] == "sem_resposta" and st["coxim"]["semRespostaDesde"] == desde, "6 dias sem resposta: ainda sem resposta, desde a mesma data")
st = rodar("2026-12-10T00:40:00", {"coxim"})
check(st["coxim"]["situacao"] == "fora_do_ar", f"7+ dias sem resposta: fora do ar ({st['coxim'].get('diasSemResposta')} dias)")
st = rodar("2026-12-11T00:40:00", set())
check(st["coxim"]["situacao"] == "no_ar" and not st["coxim"]["semRespostaDesde"], "portal voltou: volta a no ar sozinha")
check(st["jaraguari"]["situacao"] == "fora_do_ar" and st["jaraguari"]["semRespostaDesde"] == "2026-12-02", "nunca coletada: fora do ar a partir da 1ª falha (02/12)")
print(f"{'✅' if not erros else '❌'} {ok} checagens OK · {len(erros)} erros")
sys.exit(1 if erros else 0)
