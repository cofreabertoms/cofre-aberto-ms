"""Cofre Aberto MS — contratos e licitações das câmaras e prefeituras de MS no PNCP (dados/pncp_entes.json).

Camada básica (pedido do dono em 10/12/2026). Para cada município:
- prefeitura: CNPJ da configuração (config/municipios_diag.json);
- câmara: CNPJ descoberto na busca do PNCP e só aceito com a entidade confirmada pelo nome ("CÂMARA MUNICIPAL DE
  <cidade>") e pela UF MS que o próprio PNCP devolve;
- contratos publicados desde 01/01/2025 (consulta/v1/contratos) e, para as câmaras, as contratações publicadas
  (consulta/v1/contratacoes/publicacao), com o link do documento no PNCP.
13/12/2026 (decisão do dono, item 1): sem corte de 30 contratos por prefeitura — grava TODOS os contratos que o
PNCP declara desde 01/01/2025 (11.470 nas 79 prefeituras na leitura de 13/12), paginando de 500 em 500 (a API aceita
e responde uma página dessas em ~20 s; com 50 por página seriam ~230 páginas só das prefeituras). O rodízio com
limite de tempo continua: cidade que não couber fica para a próxima execução, com o dado anterior preservado e a
coleta marcada como incompleta (coletaCompleta=false) — nunca como lista completa. Se a consulta de uma cidade
falhar no meio, o bloco anterior daquela cidade é mantido e o erro fica registrado.
Fornecedor pessoa física: só "pessoa física", sem nome e sem CPF. O PNCP oscila (504): novas tentativas com espera.
Uso: python3 scripts/coletar_pncp_entes.py [--so cidade1,cidade2] [--minutos N]
     [--sem-contratacoes] [--paralelo N]
14/12/2026 (Bloco 2): get() passa pelo limite adaptativo do PNCP (pausa global pós-429,
scripts/pncp_limite.py, o mesmo de shows/aluguéis); --sem-contratacoes fecha o rodízio de
contratos preservando as contratações já guardadas (as 14 consultas de licitações da câmara
são o gargalo); --paralelo N consulta N cidades ao mesmo tempo (o limite do PNCP continua
segurando quantas consultas saem de fato). Sem as opções, o comportamento diário não muda.
"""
import json, re, sys, threading, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from datas_cg import hoje  # noqa: E402
import mascarar_cpf  # noqa: E402
import pncp_limite  # noqa: E402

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
            r = pncp_limite.requisitar(url, params=params, timeout=(10, 90),
                                       headers={"User-Agent": S.headers["User-Agent"]})
            if r.status_code == 204:
                return {}
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:
                # pausa global já registrada no limite; espera o Retry-After antes de repetir
                pncp_limite.esperar(pncp_limite.espera_429(r))
                continue
            if r.status_code not in (500, 502, 503, 504):
                return None
        except requests.RequestException:
            pass
        time.sleep(4 * (t + 1))
    return None


def _candidato_camara(orgao, cidade):
    """Candidato a câmara da cidade no cadastro de órgãos do PNCP: nome com CAMARA e os termos da cidade
    (vale "CAMARA MUNICIPAL DE X - MS", "X CAMARA MUNICIPAL", "CAMARA MUNICIPAL DE VEREADORES DE X",
    "CAMARA DE VEREADORES DE CEL SAPUCAIA" etc.), esfera municipal. Poder L é o esperado; poder diferente
    não descarta sozinho (Santa Rita do Pardo vem poder E no PNCP e Legislativo na Receita) — quem confirma
    é a Receita, um a um. Associação de servidores e afins ficam fora."""
    nome = sa(orgao.get("razaoSocial"))
    if orgao.get("esferaId") != "M" or "CAMARA" not in nome or "ASSOCIACAO" in nome or "SINDICATO" in nome:
        return False
    termos = [t for t in re.findall(r"[A-Z0-9]+", sa(cidade)) if t not in ("DE", "DO", "DA", "DAS", "DOS")]
    if all(t in nome for t in termos):
        return True
    # abreviação conhecida: Coronel Sapucaia aparece como "CEL SAPUCAIA"
    return sa(cidade) == "CORONEL SAPUCAIA" and "SAPUCAIA" in nome


def confirmar_receita(cnpj, cidade):
    """Confirmação um a um no cadastro de CNPJ da Receita Federal (espelho público BrasilAPI/minhareceita,
    o mesmo usado em coletar_cnpj.py): razão social de câmara, município e UF certos, situação ativa e
    natureza jurídica de órgão do Poder Legislativo Municipal. Devolve (ok, motivo)."""
    for url in (f"https://brasilapi.com.br/api/cnpj/v1/{cnpj}", f"https://minhareceita.org/{cnpj}"):
        try:
            r = S.get(url, timeout=(10, 30))
            if r.status_code != 200:
                continue
            j = r.json()
        except Exception:
            continue
        if sa(j.get("municipio")) != sa(cidade) or (j.get("uf") or "") != "MS":
            return False, f"a Receita situa o CNPJ em {j.get('municipio')}/{j.get('uf')}, não em {cidade}/MS"
        if "CAMARA" not in sa(j.get("razao_social")):
            return False, "a razão social na Receita não é de câmara municipal"
        if sa(j.get("descricao_situacao_cadastral") or j.get("situacao_cadastral")) != "ATIVA":
            return False, f"situação cadastral na Receita: {j.get('descricao_situacao_cadastral') or j.get('situacao_cadastral')}"
        if "LEGISLATIVO MUNICIPAL" not in sa(j.get("natureza_juridica")):
            return False, f"a natureza jurídica na Receita é '{j.get('natureza_juridica')}', não órgão do Poder Legislativo Municipal (problema na fonte)"
        return True, "confirmado na Receita (município, UF, situação ativa e natureza de Poder Legislativo Municipal)"
    return False, "a consulta ao cadastro da Receita não respondeu"


_CACHE_CNPJ = None


def cnpj_camara_confirmado(cidade):
    """CNPJ já confirmado um a um e guardado em config/camaras_cnpj_pncp.json (com fonte e data), ou None."""
    global _CACHE_CNPJ
    if _CACHE_CNPJ is None:
        try:
            _CACHE_CNPJ = json.load(open(ROOT / "config" / "camaras_cnpj_pncp.json", encoding="utf-8")).get("camaras") or {}
        except Exception:
            _CACHE_CNPJ = {}
    reg = _CACHE_CNPJ.get(cidade) or {}
    return (reg.get("cnpj"), reg.get("nomeNoPncp")) if reg.get("cnpj") else None


def cnpj_camara(cidade, ibge):
    """CNPJ da câmara, confirmado um a um (13/12/2026, item 4 aprovado pelo dono — busca ampliada).
    Antes só aceitava razão social exata "CÂMARA MUNICIPAL DE <cidade>", poder L e unidade com o IBGE do
    município: 45 câmaras ficavam sem PNCP, a maioria porque o órgão não tem unidade cadastrada no PNCP ou
    publica com outro nome. Agora: (1) CNPJ já confirmado guardado na config; (2) busca no cadastro de
    órgãos do PNCP por vários termos (com e sem acento — a busca com acento não devolve várias câmaras);
    (3) cada candidato é confirmado na Receita (confirmar_receita) ou por unidade do órgão com o IBGE do
    município. Só grava CNPJ confirmado; o resto continua "não verificado", com o motivo."""
    conf = cnpj_camara_confirmado(cidade)
    if conf:
        return conf[0], conf[1], None
    sem_acento = sa(cidade).lower()
    termos = [f"camara municipal de {cidade}", f"camara municipal de {sem_acento}", sem_acento,
              f"{sem_acento} camara", f"vereadores de {sem_acento}", f"camara de vereadores de {sem_acento}",
              sem_acento.split()[-1]]  # Coronel Sapucaia publica como "CAMARA DE VEREADORES DE CEL SAPUCAIA"
    candidatos, vistos = [], set()
    for termo in termos:
        lst = get("https://pncp.gov.br/api/pncp/v1/orgaos/", {"razaoSocial": termo}, tent=3) or []
        for o in lst if isinstance(lst, list) else []:
            cnpj = re.sub(r"\D", "", o.get("cnpj") or "")
            if cnpj and cnpj not in vistos and _candidato_camara(o, cidade):
                vistos.add(cnpj)
                candidatos.append(o)
    # não para no primeiro termo com candidato: "camara municipal de brasilandia" devolve Brasilândia de
    # Minas/Sul/Tocantins e a de MS só aparece buscando só a cidade ("BRASILANDIA CAMARA MUNICIPAL")
    motivos = []
    confirmados = []
    for o in candidatos:
        cnpj = re.sub(r"\D", "", o.get("cnpj") or "")
        un = get(f"https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/unidades", {}, tent=2) or []
        if any(str((u.get("municipio") or {}).get("codigoIbge") or u.get("codigoIbge") or "") == str(ibge)
               for u in (un if isinstance(un, list) else [])):
            confirmados.append((cnpj, o.get("razaoSocial")))
            continue
        ok, motivo = confirmar_receita(cnpj, cidade)
        if ok:
            confirmados.append((cnpj, o.get("razaoSocial")))
        else:
            motivos.append(f"{o.get('razaoSocial')}: {motivo}")
    if len(confirmados) == 1:
        return confirmados[0][0], confirmados[0][1], None
    if len(confirmados) > 1:
        return None, None, ("mais de um CNPJ confirmado para a câmara no PNCP/Receita "
                            f"({', '.join(c for c, _ in confirmados)}) — não verificado até esclarecer qual é o vigente")
    return None, None, ("a câmara não foi confirmada no PNCP/Receita com a busca ampliada"
                        + (f" ({'; '.join(motivos[:2])})" if motivos else " (sem candidato no cadastro de órgãos do PNCP)"))


def eh_pj(ni, nome=None):
    """CNPJ de 14 dígitos que não seja CPF completado com zeros ("000" + CPF também passa como CNPJ)."""
    return len(re.sub(r"\D", "", ni or "")) == 14 and not mascarar_cpf.cpf_do_valor(ni or "", nome)


def sem_cpf(t):
    """MEI leva o CPF do dono no nome, e o objeto às vezes cita CPF: os dígitos nunca vão para o arquivo."""
    return re.sub(r"\s{2,}", " ", re.sub(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)", "", t or "")).strip(" -")


PAGINA = 500  # 13/12/2026: maior página que a API de consulta aceita (testado ao vivo); menos pedidos, mesmo dado


def contratos(cnpj, ate, limite=None):
    """Contratos desde DESDE, em janelas de um ano (a API recusa período maior que 365 dias). Sem limite (o padrão,
    usado nas prefeituras e câmaras desde 13/12/2026) lê TODOS; o limite só continua para as estatais
    (coletar_pncp_estatais.py), que é outra base e declara quantos leu."""
    out, total = [], 0
    for ini, fim in ((DESDE, "20251231"), ("20260101", ate)):
        o, t, err = _contratos(cnpj, ini, fim, limite)
        if err:
            return out + o, None, err
        out += o
        total += t or 0
    return out, total, None


def _contratos(cnpj, ini, fim, limite=None):
    out, pag, total = [], 1, None
    while True:
        j = get(f"{API}/contratos", {"dataInicial": ini, "dataFinal": fim, "cnpjOrgao": cnpj, "pagina": pag, "tamanhoPagina": PAGINA})
        if j is None:
            return out, total, "o PNCP não respondeu"
        total = j.get("totalRegistros", total or 0)
        for c in j.get("data") or []:
            ctrl = c.get("numeroControlePNCP") or ""
            m = re.match(r"(\d{14})-2-(\d+)/(\d{4})", ctrl)
            out.append({"numero": c.get("numeroContratoEmpenho"), "objeto": sem_cpf(c.get("objetoContrato"))[:300],
                        "fornecedor": sem_cpf(c.get("nomeRazaoSocialFornecedor")) if eh_pj(c.get("niFornecedor"), c.get("nomeRazaoSocialFornecedor")) else "pessoa física",
                        "cnpjFornecedor": re.sub(r"\D", "", c.get("niFornecedor") or "") if eh_pj(c.get("niFornecedor"), c.get("nomeRazaoSocialFornecedor")) else None,
                        "valor": c.get("valorGlobal") or c.get("valorInicial"), "assinatura": c.get("dataAssinatura"),
                        "tipo": ((c.get("tipoContrato") or {}).get("nome")),
                        "link": f"https://pncp.gov.br/app/contratos/{m.group(1)}/{m.group(3)}/{int(m.group(2))}" if m else None})
        if pag >= (j.get("totalPaginas") or 1) or (limite and len(out) >= limite):
            return out, total, None
        pag += 1


def contratacoes(cnpj, ate):
    """Licitações e contratações diretas publicadas (todas as modalidades), desde DESDE. Devolve (lista, erro):
    erro quando alguma consulta não respondeu — nesse caso quem chama preserva a lista anterior, porque lista
    vazia por falha de leitura não é "a câmara não publicou nada" (13/12/2026: Dourados perdeu 84 contratações
    assim na primeira leitura completa; restauradas do arquivo anterior). Página de 50: é o tamanho comprovado
    neste endpoint; o de 500 vale para /contratos."""
    out, erro = [], None
    # modalidades usadas por câmaras: concorrência eletrônica (4) e presencial (5), pregão eletrônico (6) e presencial (7),
    # dispensa (8), inexigibilidade (9) e credenciamento (12)
    for mod, (ini, fim) in [(m_, w_) for m_ in (4, 5, 6, 7, 8, 9, 12) for w_ in ((DESDE, "20251231"), ("20260101", ate))]:
        pag = 1
        while True:
            j = get(f"{API}/contratacoes/publicacao", {"dataInicial": ini, "dataFinal": fim, "codigoModalidadeContratacao": mod,
                                                         "cnpj": cnpj, "pagina": pag, "tamanhoPagina": 50}, tent=3)
            if j is None:
                erro = "o PNCP não respondeu na consulta de contratações"
                break
            if not j:
                break
            for c in j.get("data") or []:
                ctrl = c.get("numeroControlePNCP") or ""
                m = re.match(r"(\d{14})-1-(\d+)/(\d{4})", ctrl)
                out.append({"numero": c.get("numeroCompra"), "modalidade": c.get("modalidadeNome"), "objeto": sem_cpf(c.get("objetoCompra"))[:300],
                            "valorEstimado": c.get("valorTotalEstimado"), "valorHomologado": c.get("valorTotalHomologado"),
                            "publicacao": (c.get("dataPublicacaoPncp") or "")[:10], "situacao": c.get("situacaoCompraNome"),
                            "link": f"https://pncp.gov.br/app/editais/{m.group(1)}/{m.group(3)}/{int(m.group(2))}" if m else None})
            if pag >= (j.get("totalPaginas") or 1):
                break
            pag += 1
    return out, erro


def bloco_contratos(cnpj, lista, total, err, anterior=None):
    """Bloco gravado de contratos de um ente. Coleta completa só sem erro e com todos os contratos que o PNCP
    declarou (gravados >= total); com erro, mantém a lista anterior (dado válido preservado) e registra o erro —
    a lista parcial da tentativa não substitui a anterior nem passa por completa."""
    if err and anterior and anterior.get("contratos") is not None:
        return {**anterior, "cnpj": cnpj, "erro": err, "coletaCompleta": False,
                "contratosGravados": len(anterior.get("contratos") or [])}
    ordenada = sorted(lista, key=lambda c: c.get("assinatura") or "", reverse=True)
    return {"cnpj": cnpj, "totalContratos": total, "contratos": ordenada, "erro": err,
            "contratosGravados": len(ordenada),
            "coletaCompleta": bool(not err and total is not None and len(ordenada) >= total)}


def main(args):
    so = {sa(x) for x in args[args.index("--so") + 1].split(",")} if "--so" in args else set()
    entes = json.load(open(ROOT / "config" / "municipios_diag.json", encoding="utf-8"))["entes"]
    ate = hoje().strftime("%Y%m%d")
    ant = json.load(open(SAIDA, encoding="utf-8")).get("municipios", {}) if SAIDA.exists() else {}
    out = dict(ant)
    # 11/12/2026: rodízio com limite de tempo — o PNCP é lento (2 cidades levaram 40 min). Lê primeiro quem nunca foi
    # consultado e depois quem foi consultado há mais tempo, até esgotar --minutos; o resto fica para a próxima execução.
    minutos = float(args[args.index("--minutos") + 1]) if "--minutos" in args else None
    sem_contratacoes = "--sem-contratacoes" in args
    paralelo = int(args[args.index("--paralelo") + 1]) if "--paralelo" in args else 1
    inicio = time.time()
    entes = sorted(entes, key=lambda e: (ant.get(e["ibge"]) or {}).get("consultadoEm") or "")
    trava = threading.Lock()

    def gravar():
        json.dump({"geradoEm": hoje().isoformat(), "fonte": "Portal Nacional de Contratações Públicas (PNCP), API de consulta", "desde": DESDE,
                   "municipios": dict(sorted(out.items()))}, open(SAIDA, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    def uma_cidade(e):
        cidade = e["municipio"]
        if so and sa(cidade) not in so:
            return
        if minutos and (time.time() - inicio) / 60 > minutos:
            print(f"⏸ tempo esgotado ({minutos:g} min): {cidade} fica para a próxima execução", flush=True)
            return
        r = {"cidade": cidade, "ibge": e["ibge"], "consultadoEm": hoje().isoformat()}
        anterior = ant.get(e["ibge"]) or {}
        pc, tot, err = contratos(e["cnpj"], ate)
        r["prefeitura"] = bloco_contratos(e["cnpj"], pc, tot, err, anterior.get("prefeitura"))
        if sa(cidade) != "CAMPO GRANDE":
            # CNPJ já confirmado numa coleta anterior (gravado no próprio arquivo) não precisa
            # da busca ampliada de novo — ela é o gargalo do rodízio
            ant_cam = anterior.get("camara") or {}
            if ant_cam.get("cnpj"):
                cc, nome, motivo_cc = ant_cam["cnpj"], ant_cam.get("nomeNoPncp"), None
            else:
                cc, nome, motivo_cc = cnpj_camara(cidade, e["ibge"])
            if cc:
                ct, totc, errc = contratos(cc, ate)
                if sem_contratacoes:
                    # rodízio só de contratos: contratações guardadas são preservadas como estão
                    lic = (anterior.get("camara") or {}).get("contratacoes") or []
                    err_lic = (anterior.get("camara") or {}).get("erroContratacoes")
                else:
                    lic, err_lic = contratacoes(cc, ate) if not errc else ([], errc)
                    if err_lic:  # falha de leitura não apaga a lista anterior
                        lic = (anterior.get("camara") or {}).get("contratacoes") or []
                r["camara"] = {**bloco_contratos(cc, ct, totc, errc, anterior.get("camara")), "nomeNoPncp": nome,
                               "contratacoes": lic, "erroContratacoes": err_lic}
            else:
                r["camara"] = {"cnpj": None, "motivo": motivo_cc or "a câmara não foi encontrada no PNCP com o nome confirmado"}
        with trava:
            out[e["ibge"]] = r
            gravar()  # salva a cada cidade
        print(f"  {cidade}: prefeitura {tot} contratos{' (' + err + ')' if err else ''}; câmara {((r.get('camara') or {}).get('totalContratos'))}", flush=True)

    if paralelo > 1:
        with ThreadPoolExecutor(max_workers=paralelo) as ex:
            list(ex.map(uma_cidade, entes))
    else:
        for e in entes:
            uma_cidade(e)
    gravar()
    print(f"✅ PNCP: {len(out)} municípios")
    print(pncp_limite.resumo())
    if "--log" in args:
        txt = json.dumps({k: out[k] for k in out if not so or sa(out[k]["cidade"]) in so}, ensure_ascii=False)
        for i in range(0, len(txt), 3000):  # em pedaços: o log do Actions descarta linha muito longa
            print("PNCPJ|" + txt[i:i + 3000])
        print("PNCP_JSON_FIM")


if __name__ == "__main__":
    main(sys.argv[1:])
