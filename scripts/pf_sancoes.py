#!/usr/bin/env python3
"""Pente-fino — sanções além de CEIS/CNEP (fontes aprovadas pelo dono em 17/12/2026, uso interno até nova aprovação).

- CEPIM (CGU): entidades sem fins lucrativos impedidas de receber transferências — arquivo diário do Portal da Transparência.
- Acordos de leniência (CGU) — arquivo diário do Portal da Transparência.
- TCU (licitantes inidôneos) e CNJ (CNIA — condenações por improbidade): certidão consolidada por CNPJ, API pública
  certidoes-apf.apps.tcu.gov.br; consultada só para fornecedores pagos por órgãos de MS (cache de 30 dias por CNPJ).
- TCE-MS (impedidos): não há lista pública localizada em 18/12/2026 — fica como lacuna registrada.

Saída (fora do Git): DIR/sancoes_extra.json  {cnpj14 ou raiz8: [ {fonte, situacao, detalhe, link} ]}
Uso: pf_sancoes.py [--tcu N] [--threads 12] [--minutos 50]  (prazo interno: para de consultar e grava o que já voltou)
"""
import csv, io, json, os, re, sys, time, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturoTimeout
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import datas_cg  # noqa: E402

DIR = Path(os.environ.get("PF_SANCOES_DIR", ROOT / "pente_fino_tmp" / "sancoes"))
PT = "https://portaldatransparencia.gov.br/download-de-dados/{}/{}"
TCU = "https://certidoes-apf.apps.tcu.gov.br/api/rest/publico/certidoes/{}?seEmitirCertidao=false"
UA = {"User-Agent": "cofre-aberto-ms (dados abertos)"}


def _baixar_cgu(cadastro):
    for k in range(10):
        d = (datas_cg.hoje() - timedelta(days=k)).strftime("%Y%m%d")
        try:
            b = urllib.request.urlopen(urllib.request.Request(PT.format(cadastro, d), headers=UA), timeout=180).read()
        except OSError:
            continue
        if b[:2] == b"PK":
            return d, zipfile.ZipFile(io.BytesIO(b))
    raise RuntimeError(f"{cadastro}: nenhum arquivo nos últimos 10 dias")


def _csv(z, sufixo):
    n = next(x for x in z.namelist() if x.endswith(sufixo))
    return list(csv.DictReader(io.TextIOWrapper(z.open(n), encoding="latin-1"), delimiter=";"))


def cepim():
    d, z = _baixar_cgu("cepim")
    out = {}
    for r in _csv(z, ".csv"):
        c = re.sub(r"\D", "", r.get("CNPJ ENTIDADE") or "")
        if len(c) == 14:
            out.setdefault(c, []).append({"fonte": "CEPIM (CGU)", "situacao": "impedida de receber transferências",
                                          "detalhe": f"{(r.get('MOTIVO DO IMPEDIMENTO') or '').strip()} — convênio {r.get('NÚMERO CONVÊNIO')}, {r.get('ÓRGÃO CONCEDENTE')}",
                                          "link": "https://portaldatransparencia.gov.br/sancoes/cepim", "arquivo": d})
    return out


def leniencia():
    d, z = _baixar_cgu("acordos-leniencia")
    out = {}
    for r in _csv(z, "_Acordos.csv"):
        c = re.sub(r"\D", "", r.get("CNPJ DO SANCIONADO") or "")
        if len(c) == 14:
            sit = next((v for k, v in r.items() if k and k.startswith("SITUA")), "")
            out.setdefault(c, []).append({"fonte": "Acordo de leniência (CGU)", "situacao": sit,
                                          "detalhe": f"acordo de {r.get('DATA DE INÍCIO DO ACORDO')} a {r.get('DATA DE FIM DO ACORDO')}, {r.get('ÓRGÃO SANCIONADOR')}",
                                          "link": "https://portaldatransparencia.gov.br/sancoes/acordos-leniencia", "arquivo": d})
    return out


def tcu(cnpjs, cache, maximo=None, threads=12, minutos=50, checkpoint=None):
    hoje = datas_cg.hoje()
    alvo = [c for c in cnpjs if not (cache.get(c) and (hoje - hoje.fromisoformat(cache[c]["em"])).days < 30)]
    no_cache = len(cnpjs) - len(alvo)
    if maximo:
        alvo = alvo[:maximo]
    print(f"TCU/CNJ: {len(alvo)} CNPJs a consultar nesta execução ({no_cache} já no cache de 30 dias, {len(cnpjs)} fornecedores)")

    def um(c):
        for t in range(2):
            try:
                d = json.loads(urllib.request.urlopen(urllib.request.Request(TCU.format(c), headers=UA), timeout=25).read())
                return c, {"em": hoje.isoformat(), "certidoes": [{k: x.get(k) for k in ("tipo", "emissor", "situacao", "linkConsultaManual")}
                                                                for x in d.get("certidoes") or []]}
            except Exception:
                if t == 0:
                    time.sleep(2)
        return c, None
    prazo = time.monotonic() + minutos * 60
    feitos = 0
    ex = ThreadPoolExecutor(max(1, threads))
    futuros = [ex.submit(um, c) for c in alvo]
    try:
        for fut in as_completed(futuros, timeout=max(1, prazo - time.monotonic())):
            c, r = fut.result()
            feitos += 1
            if r:
                cache[c] = r
            if checkpoint and feitos % 250 == 0:
                checkpoint(cache)
                print(f"TCU/CNJ: {feitos}/{len(alvo)} respostas; cache gravado")
    except FuturoTimeout:
        print(f"⚠️ TCU/CNJ: prazo de {minutos} min atingido com {feitos}/{len(alvo)} respostas — segue com o que voltou")
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
        if checkpoint:
            checkpoint(cache)
    return cache


def fornecedores_ms(minimo=10000):
    """CNPJs pagos por prefeituras e câmaras de MS (≥ R$ 10 mil no ano), maiores primeiro."""
    import pf_motor
    tot = {}
    for p in pf_motor.pagamentos():
        tot[p["cnpj"]] = tot.get(p["cnpj"], 0) + p["pago"]
    return [c for c, v in sorted(tot.items(), key=lambda x: -x[1]) if v >= minimo]


def main(a):
    DIR.mkdir(parents=True, exist_ok=True)
    saida = {}
    for nome, f in (("CEPIM", cepim), ("leniência", leniencia)):
        try:
            r = f()
            for k, v in r.items():
                saida.setdefault(k, []).extend(v)
            print(f"✅ {nome}: {len(r)} CNPJs")
        except Exception as e:
            print(f"⚠️ {nome}: {type(e).__name__} — fica para a próxima execução")
    cpath = DIR / "tcu_cache.json"
    cache = json.loads(cpath.read_text()) if cpath.exists() else {}
    maximo = int(a[a.index("--tcu") + 1]) if "--tcu" in a else None
    threads = int(a[a.index("--threads") + 1]) if "--threads" in a else 12
    minutos = float(a[a.index("--minutos") + 1]) if "--minutos" in a else 50
    cache = tcu(fornecedores_ms(), cache, maximo, threads, minutos,
                checkpoint=lambda c: cpath.write_text(json.dumps(c)))
    cpath.write_text(json.dumps(cache))
    n = 0
    for c, r in cache.items():
        for x in r["certidoes"]:
            if x.get("situacao") not in ("NADA_CONSTA", "SISTEMA_INDISPONIVEL", None) and x.get("tipo") in ("Inidôneos", "CNIA"):
                saida.setdefault(c, []).append({"fonte": f"{x['emissor']} — {x['tipo']}", "situacao": x["situacao"],
                                                "detalhe": "certidão consolidada do TCU", "link": x.get("linkConsultaManual")})
                n += 1
    print(f"✅ TCU/CNJ: {len(cache)} CNPJs consultados, {n} com registro em inidôneos (TCU) ou improbidade (CNJ)")
    (DIR / "sancoes_extra.json").write_text(json.dumps(saida, ensure_ascii=False))
    print(f"✅ sanções extras: {len(saida)} CNPJs com algum registro")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
