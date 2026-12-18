#!/usr/bin/env python3
"""Pente-fino — compras do PNCP das prefeituras e câmaras de MS (modalidade, amparo legal, itens e vencedores).

Para as trilhas de licitação e preço (LIC-02 desconto mínimo, LIC-04 rodízio de vencedores, LIC-05 subcontratação,
LIC-08 licitação de prateleira, PRE-01 sobrepreço por item, PRE-03 emergencial) — prioridade das 79 cidades.
A API do PNCP publica só os VENCEDORES de cada item (resultados); a lista de todos os concorrentes fica na ata da
sessão (PDF, em /arquivos) — ela é registrada aqui (link) para a leitura das atas (LIC-01 e LIC-03).

Fonte: https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao e /api/pncp/v1/orgaos/{cnpj}/compras/...
Cache incremental (retoma de onde parou): DIR/compras.jsonl, DIR/itens.jsonl (um registro por compra).

Uso: pf_pncp_compras.py compras [--desde AAAAMMDD] [--minutos 20] | itens [--max N] [--threads 12] [--minutos 30]
"""
import json, os, re, sys, threading, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError as FuturoTimeout
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import datas_cg  # noqa: E402
DIR = Path(os.environ.get("PF_PNCP_DIR", ROOT / "pente_fino_tmp" / "pncp"))
API_C = "https://pncp.gov.br/api/consulta/v1/contratacoes/publicacao"
API_P = "https://pncp.gov.br/api/pncp/v1/orgaos"
MODALIDADES = {4: "Concorrência eletrônica", 5: "Concorrência presencial", 6: "Pregão eletrônico", 7: "Pregão presencial",
               8: "Dispensa", 9: "Inexigibilidade", 12: "Credenciamento"}
COMPETITIVAS = {4, 5, 6, 7}
_lock = threading.Lock()


def get(url, tent=3):
    for t in range(tent):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cofre-aberto-ms (dados abertos)"}), timeout=45) as r:
                if r.status == 204:
                    return None
                b = r.read()
                return json.loads(b) if b else None
        except urllib.error.HTTPError as e:
            if e.code in (204, 404):
                return None
            if e.code in (429, 500, 502, 503, 504) and t < tent - 1:
                espera = 15 * (t + 1) ** 2
                try:
                    espera = max(espera, min(90, int(e.headers.get("Retry-After") or 0)))
                except (TypeError, ValueError):
                    pass
                time.sleep(espera)
                continue
            raise
        except (OSError, ValueError):
            if t < tent - 1:
                time.sleep(3 * (t + 1))
                continue
            raise


def orgaos():
    p = json.loads((ROOT / "dados" / "pncp_entes.json").read_text(encoding="utf-8"))["municipios"]
    out = []
    for slug, m in p.items():
        for ente in ("prefeitura", "camara"):
            c = (m.get(ente) or {}).get("cnpj")
            if c:
                out.append((slug, m.get("cidade"), ente, re.sub(r"\D", "", c)))
    return out


def _jsonl(nome):
    p = DIR / nome
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def _janelas(desde, ate):
    a, b = int(desde[:4]), int(ate[:4])
    for ano in range(a, b + 1):
        yield (desde if ano == a else f"{ano}0101"), (ate if ano == b else f"{ano}1231")


def compras(desde="20250101", threads=12, minutos=15):
    """Incremental: cada órgão×modalidade retoma da última data lida (sobreposição de 7 dias, sem duplicar)."""
    DIR.mkdir(parents=True, exist_ok=True)
    feitos = {}
    for r in _jsonl("compras_feitos.jsonl"):
        if r.get("ate"):
            k = (r["_orgao"], r["_modalidade"])
            feitos[k] = max(feitos.get(k, ""), r["ate"])
    conhecidos = {r["numeroControlePNCP"] for r in _jsonl("compras.jsonl")}
    hoje_d = datas_cg.hoje(); hoje = hoje_d.strftime("%Y%m%d")
    tarefas = [(o, mod) for o in orgaos() for mod in MODALIDADES]
    print(f"compras do PNCP: {len(tarefas)} consultas incrementais (órgão × modalidade), {len(conhecidos)} já no checkpoint")
    n_novas = [0]; concluidas = [0]

    def uma(t):
        (slug, cidade, ente, cnpj), mod = t
        regs = []
        ate_ant = feitos.get((cnpj, mod))
        ini0 = desde
        if ate_ant:
            ini0 = max(desde, (date.fromisoformat(ate_ant) - timedelta(days=7)).strftime("%Y%m%d"))
        try:
            for ini, fim in _janelas(ini0, hoje):  # a API recusa (422) período acima de 1 ano
                pag = 1
                while True:
                    q = urllib.parse.urlencode({"dataInicial": ini, "dataFinal": fim, "codigoModalidadeContratacao": mod,
                                                "cnpj": cnpj, "pagina": pag, "tamanhoPagina": 50})
                    d = get(f"{API_C}?{q}") or {}
                    for x in d.get("data") or []:
                        reg = {k: x.get(k) for k in ("numeroControlePNCP", "anoCompra", "sequencialCompra", "modalidadeId", "modalidadeNome",
                                                     "amparoLegal", "objetoCompra", "valorTotalEstimado", "valorTotalHomologado",
                                                     "situacaoCompraNome", "dataPublicacaoPncp", "dataAberturaProposta",
                                                     "dataEncerramentoProposta", "srp", "linkSistemaOrigem", "processo")}
                        reg.update({"_slug": slug, "_cidade": cidade, "_ente": ente, "_orgao": cnpj})
                        regs.append(reg)
                    if pag >= (d.get("totalPaginas") or 1):
                        break
                    pag += 1
        except Exception as e:
            print(f"  ⚠️ {cidade} {ente} modalidade {mod}: {type(e).__name__} — tenta de novo na próxima execução")
            return
        with _lock:
            novas = [r for r in regs if r["numeroControlePNCP"] not in conhecidos]
            conhecidos.update(r["numeroControlePNCP"] for r in novas)
            with open(DIR / "compras.jsonl", "a", encoding="utf-8") as fc:
                for r in novas:
                    fc.write(json.dumps(r, ensure_ascii=False) + "\n")
            with open(DIR / "compras_feitos.jsonl", "a", encoding="utf-8") as ff:
                ff.write(json.dumps({"_orgao": cnpj, "_modalidade": mod, "ate": hoje_d.isoformat()}) + "\n")
            n_novas[0] += len(novas); concluidas[0] += 1
    ex = ThreadPoolExecutor(threads)
    futuros = [ex.submit(uma, t) for t in tarefas]
    try:
        for _ in as_completed(futuros, timeout=minutos * 60):
            pass
    except FuturoTimeout:
        print(f"⚠️ compras do PNCP: prazo de {minutos} min atingido — segue com o que foi lido")
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    total = len(_jsonl("compras.jsonl"))
    status = {"compras": total, "novas": n_novas[0], "consultasConcluidas": concluidas[0],
              "consultasTotal": len(tarefas), "incompleto": concluidas[0] < len(tarefas)}
    (DIR / "compras_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=1))
    print(f"✅ compras do PNCP: {n_novas[0]} novas; total no checkpoint {total}; consultas {concluidas[0]}/{len(tarefas)}")


def _itens_da_compra(c):
    base = f"{API_P}/{c['_orgao']}/compras/{c['anoCompra']}/{c['sequencialCompra']}"
    itens, pag = [], 1
    while True:
        lote = get(f"{base}/itens?pagina={pag}&tamanhoPagina=50") or []
        itens += lote
        if len(lote) < 50:
            break
        pag += 1
    out = []
    for it in itens:
        reg = {k: it.get(k) for k in ("numeroItem", "descricao", "quantidade", "unidadeMedida", "valorUnitarioEstimado",
                                      "valorTotal", "materialOuServicoNome", "criterioJulgamentoNome", "catalogoCodigoItem",
                                      "temResultado", "situacaoCompraItemNome")}
        reg["descricao"] = (reg.get("descricao") or "")[:300]
        if it.get("temResultado"):
            res = get(f"{base}/itens/{it['numeroItem']}/resultados") or []
            reg["resultados"] = [{k: r.get(k) for k in ("niFornecedor", "tipoPessoa", "nomeRazaoSocialFornecedor", "porteFornecedorNome",
                                                        "valorUnitarioHomologado", "quantidadeHomologada", "valorTotalHomologado",
                                                        "percentualDesconto", "indicadorSubcontratacao", "ordemClassificacaoSrp",
                                                        "dataResultado", "situacaoCompraItemResultadoNome")}
                                 for r in res if r.get("tipoPessoa") == "PJ"]  # pessoa física: nem documento nem nome
        out.append(reg)
    arqs = get(f"{base}/arquivos") or []
    atas = [{"titulo": a.get("titulo"), "tipo": a.get("tipoDocumentoNome"), "url": a.get("url")} for a in arqs
            if re.search(r"ata|julgamento|sess", f"{a.get('titulo')} {a.get('tipoDocumentoNome')}", re.I)]
    return {"numeroControlePNCP": c["numeroControlePNCP"], "itens": out, "atas": atas}


def itens(maximo=800, threads=12, minutos=20):
    feitos = {r["numeroControlePNCP"] for r in _jsonl("itens.jsonl")}
    todas = [c for c in _jsonl("compras.jsonl") if c.get("modalidadeId") in COMPETITIVAS]
    alvo = [c for c in todas if c["numeroControlePNCP"] not in feitos]
    alvo.sort(key=lambda c: -(c.get("valorTotalHomologado") or c.get("valorTotalEstimado") or 0))
    if maximo:
        alvo = alvo[:maximo]
    print(f"itens/vencedores: {len(alvo)} compras competitivas a ler ({len(feitos)} já no cache)")
    n = [0]

    def um(c):
        try:
            r = _itens_da_compra(c)
        except Exception as e:
            print(f"  ⚠️ {c['numeroControlePNCP']}: {type(e).__name__}")
            return
        with _lock:
            with open(DIR / "itens.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n[0] += 1
            if n[0] % 200 == 0:
                print(f"  {n[0]} compras lidas")
    ex = ThreadPoolExecutor(threads)
    futuros = [ex.submit(um, c) for c in alvo]
    try:
        for _ in as_completed(futuros, timeout=minutos * 60):
            pass
    except FuturoTimeout:
        print(f"⚠️ itens/vencedores: prazo de {minutos} min atingido — segue com o que foi lido")
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    lidos = len(_jsonl("itens.jsonl"))
    status = {"competitivas": len(todas), "lidos": lidos, "nesteLote": n[0],
              "pendentes": max(0, len(todas) - lidos), "incompleto": lidos < len(todas)}
    (DIR / "itens_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=1))
    print(f"✅ itens/vencedores: {n[0]} neste lote; {lidos}/{len(todas)} competitivas lidas")


def main(a):
    if not a:
        print(__doc__)
        return 1
    if a[0] == "compras":
        compras(a[a.index("--desde") + 1] if "--desde" in a else "20250101",
                threads=int(a[a.index("--threads") + 1]) if "--threads" in a else 4,
                minutos=float(a[a.index("--minutos") + 1]) if "--minutos" in a else 15)
    elif a[0] == "itens":
        itens(int(a[a.index("--max") + 1]) if "--max" in a else 800,
              int(a[a.index("--threads") + 1]) if "--threads" in a else 12,
              float(a[a.index("--minutos") + 1]) if "--minutos" in a else 20)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
