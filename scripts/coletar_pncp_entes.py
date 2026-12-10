"""Cofre Aberto MS — contratos e licitações das câmaras e prefeituras de MS no PNCP (dados/pncp_entes.json).

Camada básica (pedido do dono em 10/12/2026). Para cada município:
- prefeitura: CNPJ da configuração (config/municipios_diag.json);
- câmara: CNPJ descoberto na busca do PNCP e só aceito com a entidade confirmada pelo nome ("CÂMARA MUNICIPAL DE
  <cidade>") e pela UF MS que o próprio PNCP devolve;
- contratos publicados desde 01/01/2025 (consulta/v1/contratos) e, para as câmaras, as contratações publicadas
  (consulta/v1/contratacoes/publicacao), com o link do documento no PNCP.
Fornecedor pessoa física: só "pessoa física", sem nome e sem CPF. O PNCP oscila (504): novas tentativas com espera.
Uso: python3 scripts/coletar_pncp_entes.py [--so cidade1,cidade2]
"""
import json, re, sys, time, unicodedata
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from datas_cg import hoje  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SAIDA = ROOT / "dados" / "pncp_entes.json"
API = "https://pncp.gov.br/api/consulta/v1"
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (CofreAbertoMS; +https://cofreabertoms.com.br)"
DESDE = "20250101"


def sa(t):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().upper()).strip()


def get(url, params, tent=5):
    for t in range(tent):
        try:
            r = S.get(url, params=params, timeout=(10, 90))
            if r.status_code == 204:
                return {}
            if r.status_code == 200:
                return r.json()
            if r.status_code not in (429, 500, 502, 503, 504):
                return None
        except requests.RequestException:
            pass
        time.sleep(4 * (t + 1))
    return None


def cnpj_camara(cidade):
    """CNPJ da câmara pela busca do PNCP, confirmado pelo nome do órgão e pela UF."""
    alvo = sa(f"CAMARA MUNICIPAL DE {cidade}")
    for tipo in ("contrato", "edital"):
        j = get("https://pncp.gov.br/api/search/", {"q": f"camara municipal de {cidade}", "tipos_documento": tipo, "ordenacao": "-data",
                                                    "pagina": 1, "tam_pagina": 50, "status": "todos"})
        for it in (j or {}).get("items") or []:
            nome, uf = sa(it.get("orgao_nome")), (it.get("uf") or "").upper()
            if uf == "MS" and (nome == alvo or nome.replace("CAMARA MUNICIPAL DE VEREADORES DE", "CAMARA MUNICIPAL DE") == alvo):
                return re.sub(r"\D", "", it.get("orgao_cnpj") or ""), it.get("orgao_nome")
    return None, None


def eh_pj(ni):
    return len(re.sub(r"\D", "", ni or "")) == 14


def contratos(cnpj, ate, limite=None):
    out, pag, total = [], 1, None
    while True:
        j = get(f"{API}/contratos", {"dataInicial": DESDE, "dataFinal": ate, "cnpjOrgao": cnpj, "pagina": pag, "tamanhoPagina": 50})
        if j is None:
            return out, total, "o PNCP não respondeu"
        total = j.get("totalRegistros", total or 0)
        for c in j.get("data") or []:
            ctrl = c.get("numeroControlePNCP") or ""
            m = re.match(r"(\d{14})-2-(\d+)/(\d{4})", ctrl)
            out.append({"numero": c.get("numeroContratoEmpenho"), "objeto": (c.get("objetoContrato") or "")[:300],
                        "fornecedor": (c.get("nomeRazaoSocialFornecedor") or "").strip() if eh_pj(c.get("niFornecedor")) else "pessoa física",
                        "cnpjFornecedor": re.sub(r"\D", "", c.get("niFornecedor") or "") if eh_pj(c.get("niFornecedor")) else None,
                        "valor": c.get("valorGlobal") or c.get("valorInicial"), "assinatura": c.get("dataAssinatura"),
                        "tipo": ((c.get("tipoContrato") or {}).get("nome")),
                        "link": f"https://pncp.gov.br/app/contratos/{m.group(1)}/{m.group(3)}/{int(m.group(2))}" if m else None})
        if pag >= (j.get("totalPaginas") or 1) or (limite and len(out) >= limite):
            return out, total, None
        pag += 1


def contratacoes(cnpj, ate):
    """Licitações e contratações diretas publicadas (todas as modalidades), desde DESDE."""
    out = []
    for mod in range(1, 15):
        pag = 1
        while True:
            j = get(f"{API}/contratacoes/publicacao", {"dataInicial": DESDE, "dataFinal": ate, "codigoModalidadeContratacao": mod,
                                                         "cnpj": cnpj, "pagina": pag, "tamanhoPagina": 50}, tent=3)
            if not j:
                break
            for c in j.get("data") or []:
                ctrl = c.get("numeroControlePNCP") or ""
                m = re.match(r"(\d{14})-1-(\d+)/(\d{4})", ctrl)
                out.append({"numero": c.get("numeroCompra"), "modalidade": c.get("modalidadeNome"), "objeto": (c.get("objetoCompra") or "")[:300],
                            "valorEstimado": c.get("valorTotalEstimado"), "valorHomologado": c.get("valorTotalHomologado"),
                            "publicacao": (c.get("dataPublicacaoPncp") or "")[:10], "situacao": c.get("situacaoCompraNome"),
                            "link": f"https://pncp.gov.br/app/editais/{m.group(1)}/{m.group(3)}/{int(m.group(2))}" if m else None})
            if pag >= (j.get("totalPaginas") or 1):
                break
            pag += 1
    return out


def main(args):
    so = {sa(x) for x in args[args.index("--so") + 1].split(",")} if "--so" in args else set()
    entes = json.load(open(ROOT / "config" / "municipios_diag.json", encoding="utf-8"))["entes"]
    ate = hoje().strftime("%Y%m%d")
    ant = json.load(open(SAIDA, encoding="utf-8")).get("municipios", {}) if SAIDA.exists() else {}
    out = dict(ant)
    for e in entes:
        cidade = e["municipio"]
        if so and sa(cidade) not in so:
            continue
        r = {"cidade": cidade, "ibge": e["ibge"], "consultadoEm": hoje().isoformat()}
        pc, tot, err = contratos(e["cnpj"], ate, limite=300)
        r["prefeitura"] = {"cnpj": e["cnpj"], "totalContratos": tot, "contratos": sorted(pc, key=lambda c: c.get("assinatura") or "", reverse=True)[:30],
                           "valorContratos": round(sum(float(c.get("valor") or 0) for c in pc), 2) if not err and tot == len(pc) else None, "erro": err}
        if sa(cidade) != "CAMPO GRANDE":
            cc, nome = cnpj_camara(cidade)
            if cc:
                ct, totc, errc = contratos(cc, ate)
                r["camara"] = {"cnpj": cc, "nomeNoPncp": nome, "totalContratos": totc, "contratos": ct, "erro": errc,
                               "contratacoes": contratacoes(cc, ate)}
            else:
                r["camara"] = {"cnpj": None, "motivo": "a câmara não foi encontrada no PNCP com o nome confirmado (sem publicação ou outro nome de órgão)"}
        out[e["ibge"]] = r
        print(f"  {cidade}: prefeitura {tot} contratos{' (' + err + ')' if err else ''}; câmara {((r.get('camara') or {}).get('totalContratos'))}", flush=True)
    json.dump({"geradoEm": hoje().isoformat(), "fonte": "Portal Nacional de Contratações Públicas (PNCP), API de consulta", "desde": DESDE,
               "municipios": dict(sorted(out.items()))}, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"✅ PNCP: {len(out)} municípios")


if __name__ == "__main__":
    main(sys.argv[1:])
