#!/usr/bin/env python3
"""Pente-fino — sanções além de CEIS/CNEP (fontes aprovadas pelo dono em 17/12/2026, uso interno até nova aprovação).

- CEIS, CNEP, CEPIM e acordos de leniência (CGU): arquivos completos diários do Portal da Transparência,
  baixados e cruzados localmente (só CNPJ; CPF de sancionado nunca é gravado).
- TCU (licitantes inidôneos) e CNJ (CNIA — condenações por improbidade): certidão consolidada por CNPJ, API pública
  certidoes-apf.apps.tcu.gov.br; consultada só para fornecedor novo (≥ R$ 10 mil pagos) ou com pagamento
  ≥ R$ 250 mil e cache vencido (>30 dias), em lote com teto por execução (checkpoint na fila privada).
- TCE-MS (impedidos): não há lista pública localizada em 18/12/2026 — fica como lacuna registrada.

Saída (fora do Git): DIR/sancoes_extra.json  {cnpj14 ou raiz8: [ {fonte, situacao, detalhe, link} ]}
Uso: pf_sancoes.py [--max-tcu 1200] [--valor-tcu 250000] [--threads 12] [--minutos 12]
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


def _iso(br):
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", br or "")
    return f"{m[3]}-{m[2]}-{m[1]}" if m else None


def ceis_cnep(cadastro):
    """Arquivo completo do CEIS/CNEP; guarda só sanção de CNPJ (CPF nunca sai daqui)."""
    d, z = _baixar_cgu(cadastro)
    out = {}
    for r in _csv(z, ".csv"):
        c = re.sub(r"\D", "", r.get("CPF OU CNPJ DO SANCIONADO") or "")
        if len(c) != 14:
            continue
        out.setdefault(c, []).append({
            "fonte": f"{cadastro.upper()} (CGU)", "situacao": (r.get("CATEGORIA DA SANÇÃO") or "").strip(),
            "inicio": _iso(r.get("DATA INÍCIO SANÇÃO")), "fim": _iso(r.get("DATA FINAL SANÇÃO")),
            "detalhe": f"{(r.get('ÓRGÃO SANCIONADOR') or '').strip()} ({(r.get('UF ÓRGÃO SANCIONADOR') or '').strip()}, "
                       f"{(r.get('ESFERA ÓRGÃO SANCIONADOR') or '').strip()}) — abrangência: "
                       f"{(r.get('ABRANGÊNCIA DA SANÇÃO') or r.get('ABRAGÊNCIA DA SANÇÃO') or '').strip()}; "
                       f"processo {(r.get('NÚMERO DO PROCESSO') or '').strip()}",
            "link": f"https://portaldatransparencia.gov.br/sancoes/{cadastro}", "arquivo": d})
    return out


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


def selecionar_tcu(totais, cache, valor_minimo=250000, maximo=1200, minimo_novo=10000):
    """Novo (sem cache, ≥ R$ 10 mil) ou grande (≥ valor_minimo) com cache vencido; maiores primeiro."""
    hoje = datas_cg.hoje()
    cand = []
    for c, v in totais.items():
        reg = cache.get(c)
        vencido = not reg or (hoje - hoje.fromisoformat(reg["em"])).days >= 30
        if (not reg and v >= minimo_novo) or (vencido and v >= valor_minimo):
            cand.append((c, v, not reg))
    cand.sort(key=lambda x: -x[1])
    return cand[:maximo], cand[maximo:]


def tcu(alvo, cache, threads=12, minutos=12, checkpoint=None):
    hoje = datas_cg.hoje()
    print(f"TCU/CNJ: {len(alvo)} CNPJs a consultar nesta execução (lote incremental)")

    erros = {}

    def um(c):
        for t in range(3):
            try:
                d = json.loads(urllib.request.urlopen(urllib.request.Request(TCU.format(c), headers=UA), timeout=25).read())
                return c, {"em": hoje.isoformat(), "certidoes": [{k: x.get(k) for k in ("tipo", "emissor", "situacao", "linkConsultaManual")}
                                                                for x in d.get("certidoes") or []]}
            except Exception as e:
                chave = f"{type(e).__name__} {getattr(e, 'code', '')}".strip()
                erros[chave] = erros.get(chave, 0) + 1
                if t < 2:
                    time.sleep(5 * (t + 1) ** 2)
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
    if erros:
        print(f"⚠️ TCU/CNJ: erros por tipo {erros} — quem falhou fica pendente p/ próximo lote")
    return cache


def fornecedores_ms():
    """Total pago por CNPJ por prefeituras e câmaras de MS."""
    import pf_motor
    tot = {}
    for p in pf_motor.pagamentos():
        if len(p.get("cnpj") or "") == 14:
            tot[p["cnpj"]] = tot.get(p["cnpj"], 0) + p["pago"]
    return tot


def main(a):
    DIR.mkdir(parents=True, exist_ok=True)
    saida, status = {}, {"arquivos": {}, "incompleto": []}
    fontes = (("CEIS", lambda: ceis_cnep("ceis")), ("CNEP", lambda: ceis_cnep("cnep")),
              ("CEPIM", cepim), ("leniência", leniencia))
    with ThreadPoolExecutor(4) as ex:
        futuros = {ex.submit(f): nome for nome, f in fontes}
        for fut in as_completed(futuros):
            nome = futuros[fut]
            try:
                r = fut.result()
                for k, v in r.items():
                    saida.setdefault(k, []).extend(v)
                status["arquivos"][nome] = len(r)
                print(f"✅ {nome}: arquivo completo cruzado localmente, {len(r)} CNPJs sancionados")
            except Exception as e:
                status["incompleto"].append(nome)
                print(f"⚠️ {nome}: {type(e).__name__} — fica para a próxima execução")
    cpath = DIR / "tcu_cache.json"
    cache = json.loads(cpath.read_text()) if cpath.exists() else {}
    maximo = int(a[a.index("--max-tcu") + 1]) if "--max-tcu" in a else 1200
    valor = float(a[a.index("--valor-tcu") + 1]) if "--valor-tcu" in a else 250000
    threads = int(a[a.index("--threads") + 1]) if "--threads" in a else 12
    minutos = float(a[a.index("--minutos") + 1]) if "--minutos" in a else 12
    totais = fornecedores_ms()
    lote, pendentes = selecionar_tcu(totais, cache, valor, maximo)
    print(f"TCU/CNJ: corte ≥ R$ {valor:,.0f} p/ reconsulta; {len(lote)} no lote, {len(pendentes)} pendentes p/ próximos lotes")
    cache = tcu([c for c, _, _ in lote], cache, threads, minutos,
                checkpoint=lambda c: cpath.write_text(json.dumps(c)))
    cpath.write_text(json.dumps(cache))
    ainda = [c for c, _, _ in lote if c not in cache]
    status["tcu"] = {"valorCorte": valor, "lote": len(lote), "pendentes": len(pendentes) + len(ainda),
                     "cache": len(cache), "fornecedores": len(totais)}
    if pendentes or ainda:
        status["incompleto"].append("TCU/CNJ (lote incremental)")
    n = 0
    for c, r in cache.items():
        for x in r["certidoes"]:
            if x.get("situacao") not in ("NADA_CONSTA", "SISTEMA_INDISPONIVEL", None) and x.get("tipo") in ("Inidôneos", "CNIA"):
                saida.setdefault(c, []).append({"fonte": f"{x['emissor']} — {x['tipo']}", "situacao": x["situacao"],
                                                "detalhe": "certidão consolidada do TCU", "link": x.get("linkConsultaManual")})
                n += 1
    print(f"✅ TCU/CNJ: {len(cache)} CNPJs no cache, {n} com registro em inidôneos (TCU) ou improbidade (CNJ)")
    (DIR / "sancoes_extra.json").write_text(json.dumps(saida, ensure_ascii=False))
    (DIR / "sancoes_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=1))
    print(f"✅ sanções: {len(saida)} CNPJs com algum registro; incompleto: {status['incompleto'] or 'nada'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
