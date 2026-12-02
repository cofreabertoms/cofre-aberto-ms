#!/usr/bin/env python3
"""
Cofre Aberto MS — Câmaras municipais do interior no sistema Fiorilli SCPI (job próprio do robô: coletar_camaras_ms).

Coleta cada câmara de FIORILLI_CAMARAS (scripts/coletar_dados.py) num processo separado, com tempo máximo por câmara
(CAMARA_TEMPO_MAX, padrão 240 s): um portal lento ou fora do ar não atrasa as outras nem o resto da coleta. Quando a
câmara não responde, o arquivo dela fica como estava (dado anterior mantido) e o status diz por quê.

As câmaras de FIORILLI_FORA_DO_AR só são testadas (o portal voltou a responder?): nada é coletado delas até o código
da câmara ser confirmado (nome da entidade + vereadores), como nas outras.

Grava dados/camaras/<cidade>.json (pela função de coleta) e dados/camaras_status.json (status de cada câmara).
Uso: python3 scripts/coletar_camaras_ms.py
"""

import json, multiprocessing as mp, os, sys, time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import coletar_dados as cd  # noqa: E402

TEMPO_MAX = int(os.environ.get("CAMARA_TEMPO_MAX", "240"))
STATUS = cd.DADOS / "camaras_status.json"


def _trabalho(cfg, fila):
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


def coletar(cfg):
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


def main():
    agora = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    try:
        ant = json.load(open(STATUS, encoding="utf-8")).get("camaras") or {}
    except Exception:
        ant = {}
    out = {}
    for cfg in cd.FIORILLI_CAMARAS:
        sl = cd._slug(cfg["cidade"])
        cd.log(f"Câmara de {cfg['cidade']} (até {TEMPO_MAX} s)…")
        r = coletar(cfg)
        ok = r["status"] == "ok"
        out[sl] = {"cidade": cfg["cidade"], "sistema": "Fiorilli SCPI", "ultimaTentativa": agora, **r,
                   "ultimaColetaOk": agora if ok else (ant.get(sl) or {}).get("ultimaColetaOk")}
        cd.log(f"  → {r['status']}" + (f" ({r.get('motivo')})" if not ok else f" ({r.get('vereadores')} vereadores, {r.get('diarias')} diárias, "
                                                                            f"{r.get('despesas')} despesas, {r['segundos']} s)"))
    for cfg in cd.FIORILLI_FORA_DO_AR:
        sl = cd._slug(cfg["cidade"])
        r = testar_fora_do_ar(cfg)
        out[sl] = {"cidade": cfg["cidade"], "sistema": "Fiorilli SCPI", "ultimaTentativa": agora, "portalOficial": cfg["portalOficial"], **r,
                   "ultimaColetaOk": (ant.get(sl) or {}).get("ultimaColetaOk")}
        cd.log(f"Câmara de {cfg['cidade']}: {r['status']} — {r['motivo']}")
    STATUS.write_text(json.dumps({"geradoEm": agora, "tempoMaximoPorCamara": TEMPO_MAX, "camaras": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    n_ok = sum(1 for v in out.values() if v["status"] == "ok")
    print(f"✅ câmaras Fiorilli: {n_ok} coletadas de {len(cd.FIORILLI_CAMARAS)}; {len(cd.FIORILLI_FORA_DO_AR)} fora do ar testadas")


if __name__ == "__main__":
    main()
