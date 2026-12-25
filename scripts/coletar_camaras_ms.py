#!/usr/bin/env python3
"""
Cofre Aberto MS — Câmaras municipais do interior no sistema Fiorilli SCPI (job próprio do robô: coletar_camaras_ms).

Coleta cada câmara de FIORILLI_CAMARAS (scripts/coletar_dados.py) num processo separado, com tempo máximo por câmara
(CAMARA_TEMPO_MAX, padrão 240 s): um portal lento ou fora do ar não atrasa as outras nem o resto da coleta. Quando a
câmara não responde, o arquivo dela fica como estava (dado anterior mantido) e o status diz por quê.

Regra de fonte fora do ar (02/12/2026, igual para todas as câmaras): na primeira falha a câmara fica "sem resposta";
depois de DIAS_FORA (7) dias seguidos sem resposta — contados desde a última coleta que funcionou, ou desde a primeira
falha conhecida quando nunca foi coletada — passa a "fonte fora do ar desde DD/MM". O robô tenta de novo a cada coleta e,
quando o portal responde, a câmara volta a ser coletada sozinha. Os avisos de uma câmara já fora do ar saem no log como
informação (ℹ️), para não derrubar a base agregada inteira; a cobertura ("X de Y câmaras no ar") entra na nota do ICP.

As câmaras de FIORILLI_FORA_DO_AR só são testadas (o portal voltou a responder?): nada é coletado delas até o código
da câmara ser confirmado (nome da entidade + vereadores), como nas outras.

Grava dados/camaras/<cidade>.json (pela função de coleta) e dados/camaras_status.json (status de cada câmara).
Uso: python3 scripts/coletar_camaras_ms.py
"""

import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora as _agora_cg, agora_local as _agora_local_cg  # noqa: E402,F401 — datas em Campo Grande
import json, multiprocessing as mp, os, sys, time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import coletar_dados as cd  # noqa: E402

TEMPO_MAX = int(os.environ.get("CAMARA_TEMPO_MAX", "240"))
# Tempo total da coleta das câmaras (25/12/2026, correção de erro nosso aprovada pelo dono em 25/12/2026): na coleta
# manual de 25/12/2026 as 78 câmaras levaram 28,7 min e o job foi cancelado aos 30 min, antes de cifrar e enviar — tudo
# o que já tinha sido coletado se perdeu. Com CAMARAS_ORCAMENTO_SEG (0 = sem limite), uma câmara só começa se ainda
# couber inteira (TEMPO_MAX) no orçamento; as que não couberem não são tentadas nesta coleta e ficam com o registro
# anterior (marcado "naoTentadaEm"), e o job segue para cifrar e enviar o que foi coletado.
ORCAMENTO = int(os.environ.get("CAMARAS_ORCAMENTO_SEG", "0") or 0)
_T0 = time.monotonic()


def sem_tempo():
    """True se a próxima câmara (até TEMPO_MAX s) não cabe mais no orçamento total da coleta."""
    return bool(ORCAMENTO) and (time.monotonic() - _T0) + TEMPO_MAX > ORCAMENTO


def nao_tentada(sl, cfg, ant, agora, out):
    """Câmara que não coube no orçamento: mantém o registro anterior (dado anterior mantido) e marca a data."""
    a = ant.get(sl)
    cd.log(f"Câmara de {cfg['cidade']}: não tentada nesta coleta (tempo total de {ORCAMENTO} s da coleta das câmaras "
           "esgotado) — registro e dado anteriores mantidos")
    if a:
        out[sl] = {**a, "naoTentadaEm": agora,
                   "motivoNaoTentada": "tempo total da coleta das câmaras esgotado nesta execução; registro anterior mantido"}
DIAS_FORA = 7
STATUS = cd.DADOS / "camaras_status.json"


def _trabalho(cfg, fila):
    original = cd.log
    if cfg.get("_foraDoAr"):  # câmara já fora do ar: os avisos dela não são falha da base (regra de 02/12/2026)
        cd.log = lambda m: original(str(m).replace("⚠️", "ℹ️ [fonte fora do ar]"))
    else:
        # câmara que não devolveu nada nesta coleta fica "sem resposta" e entra na cobertura da nota (regra de 02/12/2026):
        # a linha "Nenhum dado coletado… mantendo dados anteriores" não é falha da base inteira. Os avisos de cada parte do
        # portal (diárias, folha…) continuam como ⚠️ (contam como aviso). Corrigido em 03/12/2026 (Jardim derrubou a base).
        cd.log = lambda m: original(str(m).replace("⚠️ Nenhum dado coletado", "ℹ️ [sem resposta] Nenhum dado coletado"))
    try:
        d = cd.coletar_camara_fiorilli(cfg)
        if d:
            inst = d.get("despesasInstitucionais") or {}
            fila.put({"status": "ok", "vereadores": len(d.get("vereadores") or []),
                      "diarias": sum(len(v.get("diarias") or []) for v in d.get("vereadores") or []),
                      "despesas": inst.get("totalNotas") or 0, "subsidio": "subsidio" not in (d.get("naoVerificado") or {})})
        else:
            fila.put({"status": "sem_resposta", "motivo": "o portal não devolveu dados nesta coleta; o dado anterior foi mantido"})
    except Exception as e:
        fila.put({"status": "erro", "motivo": f"{type(e).__name__}: {str(e)[:160]}"})


def _trabalho_betha(cfg, fila):
    """Câmara Betha Cloud (14/12/2026, piloto Dourados): mesmo status/regra de fonte fora do ar."""
    try:
        if cfg.get("sistema") == "Quality Sistemas":
            import coletar_quality as cq
            d = cq.coletar_camara(cfg)
        elif cfg.get("sistema") == "Megasoft":
            import coletar_megasoft as cm
            d = cm.coletar_camara(cfg)
        elif cfg.get("sistema") == "Elotech":
            import coletar_elotech as ce
            d = ce.coletar_camara(cfg)
        elif cfg.get("sistema") == "Ágili":
            import coletar_agili as ca
            d = ca.coletar_camara(cfg)
        else:
            import coletar_betha as cb
            d = cb.coletar_camara(cfg)
        inst = d.get("despesasInstitucionais") or {}
        fila.put({"status": "ok", "vereadores": len(d.get("vereadores") or []),
                  "diarias": sum(len(v.get("diarias") or []) for v in d.get("vereadores") or []),
                  "despesas": inst.get("totalNotas") or 0,
                  "subsidio": "subsidio" not in (d.get("naoVerificado") or {})})
    except Exception as e:
        fila.put({"status": "sem_resposta",
                  "motivo": f"o portal {cfg.get('sistema') or 'Betha Cloud'} não devolveu dados nesta coleta ({type(e).__name__}: {str(e)[:140]}); o dado anterior foi mantido"})


def coletar_betha(cfg):
    fila = mp.Queue()
    p = mp.Process(target=_trabalho_betha, args=(cfg, fila), daemon=True)
    t0 = time.monotonic()
    p.start()
    p.join(TEMPO_MAX)
    if p.is_alive():
        p.terminate()
        p.join(5)
        return {"status": "tempo_esgotado", "motivo": f"passou de {TEMPO_MAX} s; o dado anterior foi mantido",
                "segundos": TEMPO_MAX}
    r = fila.get() if not fila.empty() else {"status": "erro", "motivo": "o processo da coleta terminou sem resposta"}
    r["segundos"] = round(time.monotonic() - t0, 1)
    return r


def coletar(cfg):
    if cfg.get("sistema") in ("Betha Cloud", "Quality Sistemas", "Megasoft", "Elotech", "Ágili"):
        return coletar_betha(cfg)
    fila = mp.Queue()
    p = mp.Process(target=_trabalho, args=(cfg, fila), daemon=True)
    t0 = time.monotonic()
    p.start()
    p.join(TEMPO_MAX)
    if p.is_alive():
        p.terminate()
        p.join(5)
        return {"status": "tempo_esgotado", "motivo": f"passou de {TEMPO_MAX} s; o dado anterior foi mantido", "segundos": TEMPO_MAX}
    r = fila.get() if not fila.empty() else {"status": "erro", "motivo": "o processo da coleta terminou sem resposta"}
    r["segundos"] = round(time.monotonic() - t0, 1)
    return r


def testar_fora_do_ar(cfg):
    """Só verifica se o portal voltou a responder; não coleta."""
    url = cfg["urlBase"].rstrip("/") + "/"
    try:
        r = cd.requests.get(url, timeout=(8, 20), headers={"User-Agent": "Mozilla/5.0 (CofreAbertoMS)"})
        voltou = r.status_code < 400 and len(r.text) > 300
        return {"status": "respondeu_codigo_a_confirmar" if voltou else "fora_do_ar",
                "motivo": ("o portal voltou a responder; a coleta começa depois de confirmado o código da câmara" if voltou
                           else f"o portal de transparência da câmara respondeu com erro (HTTP {r.status_code})")}
    except Exception as e:
        return {"status": "fora_do_ar", "motivo": f"o portal de transparência da câmara não respondeu ({type(e).__name__})"}


def desde_ultima_ok(sl, ant):
    """Data a partir da qual a câmara está sem resposta: a última coleta que funcionou (status anterior ou o próprio
    arquivo da câmara) ou, se nunca funcionou, a primeira falha conhecida."""
    a = ant.get(sl) or {}
    if a.get("semRespostaDesde"):
        return a["semRespostaDesde"]
    if a.get("ultimaColetaOk"):
        return a["ultimaColetaOk"]
    try:
        return json.load(open(cd.DADOS / "camaras" / f"{sl}.json", encoding="utf-8")).get("ultimaAtualizacao")
    except Exception:
        return None


def situacao(desde, agora):
    """'sem_resposta' ou 'fora_do_ar' (7 dias seguidos sem resposta)."""
    try:
        dias = (datetime.fromisoformat(agora[:19]) - datetime.fromisoformat(desde[:19])).days
    except Exception:
        dias = 0
    return ("fora_do_ar" if dias >= DIAS_FORA else "sem_resposta"), dias


def main():
    agora = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    try:
        ant = json.load(open(STATUS, encoding="utf-8")).get("camaras") or {}
    except Exception:
        ant = {}
    out = {}
    for cfg in cd.FIORILLI_CAMARAS:
        sl = cd._slug(cfg["cidade"])
        a = ant.get(sl) or {}
        # já estava fora do ar (7+ dias sem resposta)? Na primeira execução da regra, sem status anterior, vale a data
        # do arquivo da câmara (última coleta que funcionou).
        d0 = desde_ultima_ok(sl, ant)
        ja_fora = a.get("situacao") == "fora_do_ar" or (a.get("situacao") is None and bool(d0) and situacao(d0, agora)[0] == "fora_do_ar")
        if sem_tempo():
            nao_tentada(sl, cfg, ant, agora, out)
            continue
        cd.log(f"Câmara de {cfg['cidade']} (até {TEMPO_MAX} s)…")
        r = coletar({**cfg, "_foraDoAr": ja_fora})
        ok = r["status"] == "ok"
        reg = {"cidade": cfg["cidade"], "sistema": "Fiorilli SCPI", "ultimaTentativa": agora, **r,
               "ultimaColetaOk": agora if ok else (a.get("ultimaColetaOk") or desde_ultima_ok(sl, ant))}
        if ok:
            reg.update(situacao="no_ar", semRespostaDesde=None)
        else:
            desde = desde_ultima_ok(sl, ant) or agora
            sit, dias = situacao(desde, agora)
            reg.update(situacao=sit, semRespostaDesde=desde, diasSemResposta=dias)
        if cfg.get("notaFonte"):
            reg["notaFonte"] = cfg["notaFonte"]
        out[sl] = reg
        cd.log(f"  → {r['status']}" + (f" ({r.get('motivo')})" if not ok else f" ({r.get('vereadores')} vereadores, {r.get('diarias')} diárias, "
                                                                            f"{r.get('despesas')} despesas, {r['segundos']} s)"))
    for cfg in cd.FIORILLI_FORA_DO_AR:
        sl = cd._slug(cfg["cidade"])
        r = testar_fora_do_ar(cfg)
        a = ant.get(sl) or {}
        reg = {"cidade": cfg["cidade"], "sistema": "Fiorilli SCPI", "ultimaTentativa": agora, "portalOficial": cfg["portalOficial"], **r,
               "ultimaColetaOk": a.get("ultimaColetaOk"), "nuncaColetada": True}
        if r["status"] == "respondeu_codigo_a_confirmar":
            reg.update(situacao="no_ar_sem_codigo", semRespostaDesde=None)
        else:
            desde = a.get("semRespostaDesde") or cfg.get("primeiraFalha") or agora
            sit, dias = situacao(desde, agora)
            reg.update(situacao=sit, semRespostaDesde=desde, diasSemResposta=dias)
        out[sl] = reg
        cd.log(f"Câmara de {cfg['cidade']}: {r['status']} — {r['motivo']}")
    # Betha Cloud e Quality Sistemas: só os portais com "coletar": true nas configs (14/12/2026).
    # Mesmo status e mesma regra de fonte fora do ar das Fiorilli.
    extras = []
    for arq, sistema in (("betha_portais.json", "Betha Cloud"), ("quality_portais.json", "Quality Sistemas"), ("megasoft_portais.json", "Megasoft"), ("elotech_portais.json", "Elotech"), ("agili_portais.json", "Ágili")):
        try:
            extras += [{**c, "sistema": sistema}
                       for c in json.load(open(cd.ROOT / "config" / arq, encoding="utf-8"))["portais"]
                       if c["tipo"] == "camara" and c.get("coletar")]
        except Exception:
            pass
    for cfg in extras:
        sl = cd._slug(cfg["cidade"])
        a = ant.get(sl) or {}
        if sem_tempo():
            nao_tentada(sl, cfg, ant, agora, out)
            continue
        cd.log(f"Câmara de {cfg['cidade']} ({cfg['sistema']}, até {TEMPO_MAX} s)…")
        r = coletar(cfg)
        ok = r["status"] == "ok"
        reg = {"cidade": cfg["cidade"], "sistema": cfg["sistema"], "ultimaTentativa": agora, **r,
               "ultimaColetaOk": agora if ok else (a.get("ultimaColetaOk") or desde_ultima_ok(sl, ant))}
        if ok:
            reg.update(situacao="no_ar", semRespostaDesde=None)
        else:
            desde = desde_ultima_ok(sl, ant) or agora
            sit, dias = situacao(desde, agora)
            reg.update(situacao=sit, semRespostaDesde=desde, diasSemResposta=dias)
        out[sl] = reg
        cd.log(f"  → {r['status']}" + (f" ({r.get('motivo')})" if not ok else
                                       f" ({r.get('vereadores')} vereadores, {r.get('diarias')} diárias, {r.get('despesas')} despesas, {r['segundos']} s)"))
    n_nt = sum(1 for v in out.values() if v.get("naoTentadaEm") == agora)
    STATUS.write_text(json.dumps({"geradoEm": agora, "tempoMaximoPorCamara": TEMPO_MAX, "orcamentoTotalSeg": ORCAMENTO or None,
                                  "naoTentadasNestaColeta": n_nt, "camaras": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    if n_nt:
        print(f"ℹ️ {n_nt} câmara(s) não tentada(s) nesta coleta (tempo total esgotado) — registro e dado anteriores mantidos")
    n_ok = sum(1 for v in out.values() if v["status"] == "ok" and v.get("naoTentadaEm") != agora)
    if cd.FIORILLI_CAMARAS and not n_ok:  # nenhuma câmara respondeu: aí sim é falha da base (não é uma câmara sem resposta)
        print("❌ nenhuma câmara Fiorilli respondeu nesta coleta — a coleta da base falhou; dados anteriores mantidos")
    print(f"✅ câmaras do interior: {n_ok} coletadas de {len(out)} acompanhadas (Fiorilli + Betha + Quality); {len(cd.FIORILLI_FORA_DO_AR)} fora do ar testadas")


if __name__ == "__main__":
    main()
