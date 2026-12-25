#!/usr/bin/env python3
"""Cofre Aberto MS — regra de fonte fora do ar das câmaras (02/12/2026), sem rede.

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
m.cd.DADOS = tmp  # 05/12/2026: sem ler dados/camaras/*.json reais (a data da última coleta real mudava a contagem de dias)
falham = set()
m.coletar = lambda cfg: ({"status": "sem_resposta", "motivo": "sem resposta", "segundos": 1} if m.cd._slug(cfg["cidade"]) in falham
                         else {"status": "ok", "vereadores": 9, "diarias": 1, "despesas": 1, "subsidio": True, "segundos": 1})
m.testar_fora_do_ar = lambda cfg: {"status": "fora_do_ar", "motivo": "sem resposta"}
# 19/12/2026: Juti voltou, foi confirmada e entrou na coleta; a regra da câmara nunca
# coletada segue simulada com uma cidade fictícia, sem depender de uma câmara real fora do ar.
m.cd.FIORILLI_FORA_DO_AR = [{"cidade": "Cidade Simulada", "portalOficial": "https://example.invalid",
                             "primeiraFalha": "2026-12-02"}]
dia = {"v": "2026-12-03T00:40:00"}
# 03/12/2026: a hora vem de datas_cg (Campo Grande) — simula a função usada pelo coletor
m._agora_local_cg = lambda: __import__("datetime").datetime.fromisoformat(dia["v"])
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
check(st["juti"]["situacao"] == "no_ar" and not st["juti"]["semRespostaDesde"],
      "Juti coletada em 19/12/2026: no ar, sem falha antiga presa no status")
check(st["cidade-simulada"]["situacao"] == "fora_do_ar" and st["cidade-simulada"]["semRespostaDesde"] == "2026-12-02",
      "nunca coletada: fora do ar a partir da 1ª falha (02/12)")

# ── 03/12/2026: câmara na 1ª falha ("sem resposta", como Jardim) não derruba a base; nenhuma câmara no ar, sim ──
import contextlib, io, queue  # noqa: E402
import registrar_execucao as rx  # noqa: E402


def estado_do_log(saida):
    """Estado da base camaras-ms pelo mesmo leitor de logs do ICP (registrar_execucao)."""
    texto = "2026-12-03T04:40:00.0Z ##[group]Run python3 scripts/coletar_camaras_ms.py\n" + "".join(
        f"2026-12-03T04:41:{i % 60:02d}.0Z {l}\n" for i, l in enumerate(saida.splitlines()))
    an = rx.analisar_log(texto)
    estado, _ = rx.classificar({"conclusion": "success", "status": "completed", "steps": []}, "ok", an)
    return rx.estado_bases("coletar_camaras_ms", estado, an, {})["camaras-ms"]


def jardim_sem_resposta(cfg):  # o que o coletor escreve quando o portal não responde (log real de 03/12/2026)
    m.cd.log(f"  ⚠️ Diárias indisponível para {cfg['cidade']}: HTTPConnectionPool(host='x', port=8079): Max retries exceeded")
    m.cd.log(f"  ⚠️ Nenhum dado coletado para {cfg['cidade']} — mantendo dados anteriores")
    return None


log_original, coletor_original = m.cd.log, m.cd.coletar_camara_fiorilli
try:
    m.cd.coletar_camara_fiorilli = jardim_sem_resposta
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        m.cd.log = log_original
        m._trabalho({"cidade": "Jardim"}, queue.Queue())
    saida = buf.getvalue()
    check("ℹ️ [sem resposta] Nenhum dado coletado para Jardim" in saida, "1ª falha: a linha de 'nenhum dado' sai como informação (ℹ️)")
    check("⚠️ Diárias indisponível para Jardim" in saida, "1ª falha: o aviso da parte do portal continua visível (⚠️)")
    e = estado_do_log(saida)
    check(e not in rx.RUIM, f"1ª falha de uma câmara não derruba a base (estado: {e})")
    bruto = ("⚠️ Diárias indisponível para Jardim: Max retries exceeded\n"
             "⚠️ Nenhum dado coletado para Jardim — mantendo dados anteriores\n")
    check(estado_do_log(bruto) in rx.RUIM, "sem a correção, as mesmas linhas derrubariam a base (o teste distingue os casos)")
finally:
    m.cd.log, m.cd.coletar_camara_fiorilli = log_original, coletor_original
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    rodar("2026-12-12T00:40:00", {m.cd._slug(c["cidade"]) for c in m.cd.FIORILLI_CAMARAS} |
      {m.cd._slug(c["cidade"]) for arq in ("betha_portais.json", "quality_portais.json", "megasoft_portais.json", "elotech_portais.json", "agili_portais.json")
       for c in json.load(open(m.cd.ROOT / "config" / arq))["portais"]
       if c["tipo"] == "camara" and c.get("coletar")})  # Betha/Quality ligadas também precisam falhar
e = estado_do_log(buf.getvalue())
check(e in rx.RUIM, f"nenhuma câmara respondeu: continua falha da base (estado: {e})")
# 25/12/2026: orçamento total da coleta (CAMARAS_ORCAMENTO_SEG) — a câmara que não cabe não é tentada, fica com o registro
# anterior (marcado naoTentadaEm) e o status é gravado mesmo assim, para o job seguir para cifrar e enviar o que coletou
st_antes = rodar("2026-12-13T00:40:00", set())
_relogio = {"t": 0.0}
_tempo_orig, _orc_orig, _tmax_orig, _col_orig = m.time.monotonic, m.ORCAMENTO, m.TEMPO_MAX, m.coletar
def _coletar_lento(cfg):
    _relogio["t"] += 100.0  # cada câmara "leva" 100 s
    return {"status": "ok", "vereadores": 9, "diarias": 1, "despesas": 1, "subsidio": True, "segundos": 100}
try:
    m.time.monotonic = lambda: _relogio["t"]
    m._T0, m.ORCAMENTO, m.TEMPO_MAX, m.coletar = 0.0, 1000, 240, _coletar_lento
    buf2 = io.StringIO()
    with contextlib.redirect_stdout(buf2):
        st2 = rodar("2026-12-14T00:40:00", set())
    tentadas = [k for k, v in st2.items() if v.get("ultimaTentativa") == "2026-12-14T00:40:00" and not v.get("naoTentadaEm")]
    nao = [k for k, v in st2.items() if v.get("naoTentadaEm") == "2026-12-14T00:40:00"]
    check(len(tentadas) == 8 + 1, f"orçamento de 1000 s com câmaras de até 240 s: 8 coletadas + a simulada testada ({len(tentadas)})")
    check(len(nao) == len(st_antes) - 9 and all(st2[k]["ultimaTentativa"] == st_antes[k]["ultimaTentativa"]
                                                 and st2[k]["situacao"] == st_antes[k]["situacao"] for k in nao),
          "câmara fora do orçamento mantém o registro anterior (situação e última tentativa)")
    check(json.load(open(m.STATUS, encoding="utf-8"))["naoTentadasNestaColeta"] == len(nao) and "não tentada(s) nesta coleta" in buf2.getvalue(),
          "status gravado com a contagem de não tentadas e aviso no log")
finally:
    m.time.monotonic, m.ORCAMENTO, m.TEMPO_MAX, m.coletar = _tempo_orig, _orc_orig, _tmax_orig, _col_orig
# 23/12/2026 (pedido do dono): câmara com fonte fora do ar mostra a data e a LAI pronta na página (dados fictícios)
import gerar_paginas_camaras as _gpc  # noqa: E402
_html = _gpc.pagina("Cidade Teste", "cidade-teste", {"cidade": "Cidade Teste", "portal": "https://camara.exemplo/"}, {},
                    {"situacao": "fora_do_ar", "semRespostaDesde": "2026-10-27", "diasSemResposta": 57})
_html = _html if isinstance(_html, str) else str(_html)
check("Fonte fora do ar desde 27/10/2026" in _html, "página da câmara fora do ar sem a data desde quando")
check("LAI pronta</b> para pedir os dados enquanto o portal está fora do ar" in _html and "Lei nº 12.527/2011" in _html
      and "desde 27/10/2026" in _html, "página da câmara fora do ar sem a LAI pronta")
_html2 = _gpc.pagina("Cidade Teste", "cidade-teste", {"cidade": "Cidade Teste"}, {}, {"situacao": "no_ar"})
_html2 = _html2 if isinstance(_html2, str) else str(_html2)
check("para pedir os dados enquanto o portal está fora do ar" not in _html2, "câmara no ar não pode mostrar a LAI de fonte fora do ar")
print(f"{'✅' if not erros else '❌'} {ok} checagens OK · {len(erros)} erros")
sys.exit(1 if erros else 0)
