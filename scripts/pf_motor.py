#!/usr/bin/env python3
"""Pente-fino — motor de trilhas (Fases 2 e 5), prioridade: prefeituras, câmaras e vereadores das 79 cidades de MS.

Lê os pagamentos já coletados (dados/prefeituras/*.json, dados/camaras/*.json), a base mensal da Receita
(scripts/pf_receita.py, SQLite fora do Git) e os eleitos/doadores de 2024 (scripts/pf_eleitos.py) e roda as trilhas de
config/pente_fino_trilhas.json que já estão implementadas. Cada sinal leva prova (valores e campos da fonte) e link da
fonte oficial. A saída NÃO vai para o site: vai para a fila interna (repositório privado pente-fino-fila), onde o dono
decide publicar, pedir LAI ou descartar.

Pontuação (config "pontuacao"): pontos = peso × força × 6, somados por caso e limitados a 100; alto ≥ 60, médio ≥ 30.
Força 1 = confirmado; 0,5 = não confirmado (ex.: sócio só por nome) ou parcial.

Uso: pf_motor.py --receita BASE.sqlite --fila DIR_DA_FILA [--tse DIR_TSE] [--pncp DIR_PNCP] [--sancoes DIR_SANCOES]
"""
import hashlib, json, re, sqlite3, statistics, sys, unicodedata
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import datas_cg  # noqa: E402
DADOS = ROOT / "dados"
CFG = json.loads((ROOT / "config" / "pente_fino_trilhas.json").read_text(encoding="utf-8"))
PESO = {t["codigo"]: t["peso"] for t in CFG["trilhas"]}
NOME_TRILHA = {t["codigo"]: t["nome"] for t in CFG["trilhas"]}
FATOR = 6
# regras de publicação do dono (17/12/2026), também em config/pente_fino_trilhas.json → regrasPublicacao
FRASE_DOACAO = next(t["fraseObrigatoria"] for t in CFG["trilhas"] if t["codigo"] == "POL-03")
CONFERIR_DOC = {t["codigo"]: t["antesDePublicar"] for t in CFG["trilhas"] if t.get("antesDePublicar")}
HOJE = datas_cg.hoje()
SITUACAO = {"01": "NULA", "02": "ATIVA", "03": "SUSPENSA", "04": "INAPTA", "08": "BAIXADA"}
def link_receita(cnpj):
    d = re.sub(r"\D", "", cnpj or "")
    return f"https://solucoes.receita.fazenda.gov.br/Servicos/cnpjreva/Cnpjreva_Solicitacao.asp?cnpj={d}" if len(d) == 14 else None


def fonte_receita(cnpj, mes=None):
    return {"nome": f"Receita Federal — consulta do CNPJ ({mes})" if mes else "Receita Federal — consulta do CNPJ",
            "url": link_receita(cnpj),
            "detalhe": "Abre preenchida com o CNPJ; o comprovante abre após a verificação “Sou humano” da Receita."}


def fonte_tse(eleito, rotulo="TSE DivulgaCandContas"):
    sq = str(eleito.get("id") or "").split(":")[-1]
    ue, eleicao = eleito.get("codigoUE"), str(eleito.get("codigoEleicao") or "")
    nome = f"{rotulo} — {eleito.get('urna') or eleito.get('nome')}"
    if sq.isdigit() and ue and eleicao in ("619", "620"):
        return {"nome": nome,
                "url": f"https://divulgacandcontas.tse.jus.br/divulga/#/candidato/CENTROOESTE/MS/2045202024/{sq}/2024/{ue}",
                "detalhe": "Abre direto na página da candidatura de 2024; receitas e prestação de contas ficam nessa página."}
    return {"nome": nome, "detalhe": "Link direto não verificado para esta eleição; não usar a página inicial genérica do TSE como prova."}


def fonte_portal(orgao, url, cnpj=None):
    u, detalhe = url or "", "Filtre pelo CNPJ do caso; o portal não oferece link direto ao credor/empenho."
    m = re.search(r"qualitysistemas\.com\.br/portal/transparencia_publica/([^/?#]+)", u)
    if m:
        u = f"https://web.qualitysistemas.com.br/despesas/{m.group(1)}/?ano=2026&tp=5&abrir=1&undGestora=-1"
        detalhe = "Abre na consulta de despesas de 2026. " + detalhe
    elif "elotech.com.br/portaltransparencia/" in u and "/empenhos/" not in u:
        u = u.rstrip("/") + "/empenhos/cf"
        detalhe = "Abre na lista de empenhos. " + detalhe
    elif "/transparencia" in u and "AcessoIndividual=" not in u:
        u = u.rstrip("/") + "/?AcessoIndividual=lnkDespesasPor_NotaEmpenho"
        detalhe = "Abre no módulo de despesas por nota de empenho; informe exercício 2026. " + detalhe
    return {"nome": f"Portal de transparência — {orgao}", "url": u or None, "detalhe": detalhe}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", s)).strip()


def _d(s):
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except ValueError:
        try:
            return datetime.strptime(str(s)[:8], "%Y%m%d").date()
        except ValueError:
            return None


CPF_SOLTO = re.compile(r"(?<![\d/.-])\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?![\d/.-])")


def sem_numero_cpf(texto):
    """Retira número solto com formato de CPF de qualquer texto que vai para a fila.

    A trava de entrega recusa esse formato em casos, dossiês, grafo, estatística e
    pontuação. A limpeza fica na origem, para todos os arquivos, sem afrouxar a trava.
    """
    return CPF_SOLTO.sub("[número retirado]", texto or "")


def sem_cpf(nome):
    """Nome de MEI pode trazer o CPF do dono no fim ou no meio: nunca sai do motor."""
    return re.sub(r"\s+", " ", CPF_SOLTO.sub("", nome or "")).strip()


def gravar_fila(caminho, texto):
    """Única escrita da fila privada: nenhum arquivo sai sem a limpeza de CPF."""
    caminho.write_text(sem_numero_cpf(texto), encoding="utf-8")


def brl(v):
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ---------------- carga ----------------
def ibge_slug():
    """Código IBGE → nome curto da cidade (o mesmo dos arquivos dados/prefeituras/<slug>.json)."""
    m = {}
    for pasta in ("prefeituras", "camaras"):
        for f in (DADOS / pasta).glob("*.json"):
            try:
                i = str(json.loads(f.read_text(encoding="utf-8")).get("ibge") or "")
            except ValueError:
                continue
            if i:
                m[i] = f.stem
    return m


def cnpj_placeholder(doc):
    return doc[8:12] == "0000" or len(set(doc)) <= 2 or doc.startswith("01010101")

def credor_publico(nome):
    n = norm(nome)
    return any(x in n for x in ("INSS", "PASEP", "FOLHA DE PAG", "MINISTERIO DA FAZENDA", "RECEITA FEDERAL", "TESOURO NACIONAL"))

def pagamentos():
    """Empenhos/pagamentos com CNPJ das prefeituras e câmaras do interior e de CG."""
    out = []
    for ente, pasta in (("prefeitura", "prefeituras"), ("camara", "camaras")):
        for f in sorted((DADOS / pasta).glob("*.json")):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            lst = ((d.get("despesas") or {}).get("lista") if ente == "prefeitura" else
                   (d.get("despesasInstitucionais") or {}).get("despesas")) or []
            portal = d.get("portalOficial") or d.get("portalTransparencia") or d.get("fonte") or ""
            for x in lst:
                doc = re.sub(r"\D", "", str(x.get("documento") or x.get("cnpj") or ""))
                if len(doc) != 14 or cnpj_placeholder(doc) or credor_publico(x.get("fornecedor") or ""):
                    continue  # placeholder/encargo: problema na fonte, nunca sinal contra terceiro (18/12/2026)
                pago = x.get("pago")
                pago = float(pago) if isinstance(pago, (int, float)) else float(x.get("valor") or 0)
                out.append({"ente": ente, "slug": f.stem, "cidade": d.get("cidade") or f.stem, "cnpj": doc, "raiz": doc[:8],
                            "fornecedor": sem_cpf(x.get("fornecedor") or ""), "pago": pago,
                            "empenhado": float(x.get("empenhado") or 0) if isinstance(x.get("empenhado"), (int, float)) else 0.0,
                            "data": x.get("data") or "", "empenho": str(x.get("empenho") or ""),
                            "descricao": (x.get("descricao") or "")[:160], "portal": portal if isinstance(portal, str) else ""})
    return out


class Receita:
    def __init__(self, caminho):
        self.db = sqlite3.connect(f"file:{caminho}?mode=ro", uri=True)
        self.db.row_factory = sqlite3.Row
        self.cod = defaultdict(dict)
        for r in self.db.execute("SELECT tabela, codigo, descricao FROM codigo"):
            self.cod[r["tabela"]][r["codigo"]] = r["descricao"]
        self.mes = (self.db.execute("SELECT valor FROM meta WHERE chave='mes'").fetchone() or [""])[0]

    def empresa(self, raiz):
        return self.db.execute("SELECT * FROM empresa WHERE basico=?", (raiz,)).fetchone()

    def matriz(self, raiz):
        r = self.db.execute("SELECT * FROM estab WHERE basico=? ORDER BY matriz='1' DESC, uf='MS' DESC LIMIT 1", (raiz,)).fetchone()
        return r

    def estab(self, cnpj):
        return self.db.execute("SELECT * FROM estab WHERE basico=? AND ordem=? AND dv=?", (cnpj[:8], cnpj[8:12], cnpj[12:])).fetchone()

    def socios(self, raiz):
        return self.db.execute("SELECT * FROM socio WHERE basico=?", (raiz,)).fetchall()

    def simples(self, raiz):
        return self.db.execute("SELECT * FROM simples WHERE basico=?", (raiz,)).fetchone()

    def municipio(self, cod):
        return (self.cod["municipio"].get(cod) or cod or "").title()


# ---------------- sinais ----------------
class Sinais:
    def __init__(self):
        self.casos = {}

    def add(self, chave, base, trilha, forca, texto, prova, fontes):
        c = self.casos.setdefault(chave, {**base, "sinais": []})
        if any(s["trilha"] == trilha and s["texto"] == texto for s in c["sinais"]):
            return
        c["sinais"].append({"trilha": trilha, "nome": NOME_TRILHA[trilha], "forca": forca,
                            "pontos": round(PESO[trilha] * forca * FATOR, 1), "texto": texto, "prova": prova, "fontes": fontes})


FOLHA_RE = re.compile(r"FOLHA|DECIMO TERCEIRO|13.? SALARIO|SALARI|PREVID|\bINSS\b|\bPASEP\b|SUBSIDIO", re.I)


def _porte(pop):
    return None if not pop else 0 if pop < 10000 else 1 if pop < 20000 else 2 if pop < 50000 else 3 if pop < 100000 else 4


def exe04_avaliar(pg, hoje, populacao=None):
    """EXE-04: concentração de dezembro (e do trimestre final em ano de fim de mandato municipal)
    contra pares do mesmo ente e porte. Folha/13º/previdência fora da conta. Só ano fechado
    (a partir de 10/01 do ano seguinte); sem 10+ meses ou sem 8+ pares, fica não verificado.
    Retorna (sinais, resumo) — sinal: dict com ente/slug/cidade/portal/razao/medianaPares/forca/texto/prova."""
    ano = hoje.year - 1 if hoje >= date(hoje.year, 1, 10) else hoje.year - 2
    por_mes, excluidos = defaultdict(lambda: defaultdict(float)), 0
    for p in pg:
        dt = _d(p.get("data"))
        if not dt or dt.year != ano:
            continue
        if FOLHA_RE.search(norm(f"{p.get('descricao') or ''} {p.get('fornecedor') or ''}")):
            excluidos += 1
            continue
        por_mes[(p["ente"], p["slug"], p["cidade"], p.get("portal") or "")][dt.month] += p.get("empenhado") or p.get("pago") or 0
    def razoes(meses_base, meses_alvo):
        out = {}
        for k, m in por_mes.items():
            media = sum(m.get(i, 0) for i in meses_base) / len(meses_base)
            if len(m) >= 10 and media > 0:
                out[k] = (sum(m.get(i, 0) for i in meses_alvo) / len(meses_alvo)) / media
        return out
    sinais, resumo = [], {"ano": ano, "orgaosAvaliados": 0, "folhaExcluida": excluidos}
    periodos = [("dezembro", list(range(1, 12)), [12])]
    if ano % 4 == 0:  # 2024, 2028...: fim do mandato municipal
        periodos.append(("trimestre final do mandato", list(range(1, 10)), [10, 11, 12]))
    for rotulo, base_meses, alvo_meses in periodos:
        rz = razoes(base_meses, alvo_meses)
        if rotulo == "dezembro":
            resumo["orgaosAvaliados"] = len(rz)
        grupos = defaultdict(list)
        for (ente, slug, cidade, portal), r in rz.items():
            grupos[(ente, _porte((populacao or {}).get(norm(cidade))))].append(r)
            grupos[(ente, None)].append(r)
        for (ente, slug, cidade, portal), r in sorted(rz.items()):
            porte = _porte((populacao or {}).get(norm(cidade)))
            pares = grupos[(ente, porte)] if porte is not None and len(grupos[(ente, porte)]) >= 8 else grupos[(ente, None)]
            if len(pares) < 8:
                continue  # pares insuficientes: não verificado, sem sinal
            med = statistics.median(pares)
            if r >= max(2.0, 2 * med):
                orgao = f"{'Prefeitura' if ente == 'prefeitura' else 'Câmara'} de {cidade}"
                sinais.append({"ente": ente, "slug": slug, "cidade": cidade, "portal": portal, "orgao": orgao,
                               "razao": round(r, 2), "medianaPares": round(med, 2), "pares": len(pares),
                               "forca": 1.0 if r >= 3 * max(med, 1) else 0.6,
                               "valorPeriodo": round(sum(por_mes[(ente, slug, cidade, portal)].get(i, 0) for i in alvo_meses), 2),
                               "texto": f"O {rotulo} de {ano} concentrou {r:.1f} vezes a média mensal dos meses anteriores "
                                        f"(mediana dos pares do mesmo porte: {med:.1f}; folha e 13º fora da conta) — "
                                        "convênio recebido no fim do ano é explicação possível",
                               "prova": {"ano": ano, "periodo": rotulo, "razao": round(r, 2),
                                         "medianaPares": round(med, 2), "paresComparados": len(pares)}})
    return sinais, resumo


def cot02_avaliar(notas, limites):
    """COT-02: soma mensal e acumulada no ano por parlamentar contra o limite oficial da casa
    (config/pente_fino_limites_cota.json). Limite não verificado = nenhum sinal, só o motivo.
    Mês acima do limite com acumulado dentro do teto do ano NÃO é sinal (saldo acumula no
    exercício nas casas); sinal só quando o acumulado passa de limite × meses decorridos.
    Retorna (sinais, resumo)."""
    por_mes = defaultdict(lambda: {"total": 0.0, "notas": 0, "url": ""})
    for n in notas:
        mes = str(n.get("data") or "")[:7]
        if len(mes) != 7 or not isinstance(n.get("valor"), (int, float)):
            continue
        a = por_mes[(n["casa"], n["parlamentar"], mes)]
        a["total"] += n["valor"]; a["notas"] += 1; a["url"] = a["url"] or n.get("url") or ""
    sinais, resumo = [], {"semLimiteVerificado": {}, "mesAcimaAcumuladoDentro": 0, "avaliados": 0}
    acumulado = defaultdict(float)
    for (casa, parl, mes), a in sorted(por_mes.items()):
        cfg = (limites.get("casas") or {}).get(casa) or {}
        limite = cfg.get("limiteMensal")
        if not isinstance(limite, (int, float)) or limite <= 0:
            resumo["semLimiteVerificado"][casa] = resumo["semLimiteVerificado"].get(casa, 0) + 1
            continue
        resumo["avaliados"] += 1
        ano, m = int(mes[:4]), int(mes[5:7])
        acumulado[(casa, parl, ano)] += a["total"]
        teto_acumulado = limite * m
        if acumulado[(casa, parl, ano)] > teto_acumulado:
            sinais.append({"casa": casa, "parlamentar": parl, "mes": mes, "url": a["url"], "forca": 0.8,
                           "texto": f"Acumulado de {ano} até {mes} de {brl(acumulado[(casa, parl, ano)])} acima do teto acumulado "
                                    f"da casa ({brl(limite)}/mês × {m} meses = {brl(teto_acumulado)}; ato: {cfg.get('ato') or 'não verificado'}) — "
                                    "conferir ressarcimento de meses anteriores lançado no mês",
                           "prova": {"mes": mes, "somaMes": round(a["total"], 2), "notasMes": a["notas"],
                                     "acumuladoAno": round(acumulado[(casa, parl, ano)], 2),
                                     "limiteMensal": limite, "tetoAcumulado": round(teto_acumulado, 2),
                                     "ato": cfg.get("ato"), "fonteLimite": cfg.get("fonte")}})
        elif a["total"] > limite:
            resumo["mesAcimaAcumuladoDentro"] += 1
    return sinais, resumo


def rodar(rec, tse_dir=None, sancoes_dir=None):
    pg = pagamentos()
    por_forn = defaultdict(lambda: {"pago": 0.0, "n": 0, "datas": [], "itens": []})
    total_raiz, por_raiz_ente = defaultdict(float), defaultdict(lambda: defaultdict(float))
    for p in pg:
        k = (p["ente"], p["slug"], p["raiz"])
        a = por_forn[k]
        a["pago"] += p["pago"]
        a["n"] += 1
        a["cidade"], a["fornecedor"], a["cnpj"], a["portal"] = p["cidade"], p["fornecedor"], p["cnpj"], p["portal"]
        if _d(p["data"]):
            a["datas"].append(_d(p["data"]))
        a["itens"].append(p)
        total_raiz[p["raiz"]] += p["pago"]
        por_raiz_ente[p["raiz"]][(p["ente"], p["slug"])] += p["pago"]

    eleitos = {}
    if tse_dir is not None:
        sys.path.insert(0, str(ROOT / "scripts"))
        import pf_eleitos
        eleitos = {e["id"]: e for e in pf_eleitos.eleitos()}

    # sanções: CEIS/CNEP (dados/sancoes.json, empresas pagas em MS) + CEPIM, leniência, TCU e CNJ (pf_sancoes.py)
    sanc = defaultdict(list)
    try:
        for x in json.loads((DADOS / "sancoes.json").read_text(encoding="utf-8")).get("empresas") or []:
            sanc[re.sub(r"\D", "", x.get("cnpj") or "")].append(
                {"fonte": f"{x.get('cadastro')} (CGU)", "situacao": x.get("categoria"), "inicio": x.get("inicio"), "fim": x.get("fim"),
                 "detalhe": f"{x.get('orgao')} ({x.get('uf') or ''}, {x.get('esfera') or ''}) — abrangência: {x.get('abrangencia')}",
                 "link": f"https://portaldatransparencia.gov.br/sancoes/{(x.get('cadastro') or 'ceis').lower()}"})
    except (OSError, ValueError):
        pass
    sx = Path(sancoes_dir or "") / "sancoes_extra.json"
    if sancoes_dir and sx.exists():
        for c, v in json.loads(sx.read_text(encoding="utf-8")).items():
            vistos = {(x.get("fonte"), x.get("situacao"), x.get("inicio"), x.get("fim")) for x in sanc[c]}
            sanc[c].extend(x for x in v if (x.get("fonte"), x.get("situacao"), x.get("inicio"), x.get("fim")) not in vistos)

    S = Sinais()
    stats = defaultdict(int)
    for (ente, slug, raiz), a in por_forn.items():
        if a["pago"] <= 0:
            continue
        emp, mat, soc, sim = rec.empresa(raiz), rec.matriz(raiz), rec.socios(raiz), rec.simples(raiz)
        if not (emp or mat):
            stats["semReceita"] += 1
            continue
        razao = sem_cpf((emp["razao"] if emp else a["fornecedor"]) or a["fornecedor"])
        orgao = f"{'Prefeitura' if ente == 'prefeitura' else 'Câmara'} de {a['cidade']}"
        base = {"tipo": "fornecedor×órgão", "ente": ente, "slug": slug, "cidade": a["cidade"], "orgao": orgao,
                "cnpj": a["cnpj"], "raiz": raiz, "empresa": razao, "pago": round(a["pago"], 2), "empenhos": a["n"],
                "primeiro": min(a["datas"]).isoformat() if a["datas"] else None,
                "ultimo": max(a["datas"]).isoformat() if a["datas"] else None, "portal": a["portal"]}
        chave = f"{ente}|{slug}|{raiz}"
        f_portal = fonte_portal(orgao, a["portal"], a["cnpj"])
        f_receita = fonte_receita(a["cnpj"], rec.mes)

        # POL-01 sócio agente político / POL-03 doador. Em associação, fundação ou cooperativa (natureza 3xx e 2143)
        # o "sócio" da Receita é dirigente, sem participação no lucro: o sinal vale metade e o texto diz isso.
        nat = (emp["natureza"] if emp else "") or ""
        sem_fins = nat.startswith("3") or nat == "2143"
        fator_nat = 0.5 if sem_fins else 1.0
        nota_nat = f" (dirigente de {rec.cod['natureza'].get(nat, 'entidade sem fins lucrativos').lower()}, não sócio com lucro)" if sem_fins else ""
        for s in soc:
            for k in filter(None, (s["tse"] or "").split("|")):
                if k.startswith("eleito2024:"):
                    partes = k.split(":")  # eleito2024:tse2024:<sq>:cpf|nome
                    eid, conf = ":".join(partes[1:3]), partes[3]
                    e = eleitos.get(eid)
                    if not e:
                        continue
                    mesma = norm(e["cidade"]) == norm(a["cidade"])
                    forca = (1.0 if conf == "cpf" else 0.5) * (1.0 if mesma else 0.6) * fator_nat
                    S.add(chave, base, "POL-01", forca,
                          f"Sócio da empresa ({s['nome'].title()}){nota_nat} é {e['cargo'].lower()} eleito(a) em 2024 em {e['cidade']}"
                          + ("" if mesma else f" — a empresa recebe de {orgao}")
                          + ("" if conf == "cpf" else " — NÃO confirmado por CPF (nome igual e faixa etária compatível; conferir homônimo)"),
                          {"socio": s["nome"].title(), "qualificacao": rec.cod["qualificacao"].get(s["qualificacao"], s["qualificacao"]),
                           "entradaNaSociedade": s["entrada"], "eleito": {x: e[x] for x in ("nome", "urna", "cargo", "cidade", "partido")},
                           "confirmacao": "nome + 6 dígitos do CPF (em memória)" if conf == "cpf" else "nome + faixa etária",
                           "pagoPeloOrgao": round(a["pago"], 2)},
                          [f_receita, fonte_tse(e), f_portal])
                    stats["POL-01"] += 1
                elif k.startswith("candidatos:"):
                    S.add(chave, base, "POL-01", 1.0,
                          f"Sócio da empresa ({s['nome'].title()}) é agente político estadual/federal de MS ({k.split(':', 1)[1].split('|')[-1]})",
                          {"socio": s["nome"].title(), "chaveTSE": k.split(":", 1)[1], "pagoPeloOrgao": round(a["pago"], 2),
                           "confirmacao": "nome + 6 dígitos do CPF (em memória)"}, [f_receita, {"nome": "TSE — agente político estadual/federal", "detalhe": "Link direto não verificado neste cruzamento; não usar a página inicial genérica do TSE como prova."}, f_portal])
                    stats["POL-01"] += 1
                elif k.startswith("doador2024:"):
                    eid = k.split(":", 1)[1]
                    e = eleitos.get(eid)
                    if not e or norm(e["cidade"]) != norm(a["cidade"]):
                        continue
                    S.add(chave, base, "POL-03", fator_nat,
                          f"Sócio da empresa ({s['nome'].title()}){nota_nat} doou à campanha de 2024 de {e['urna']} ({e['cargo'].lower()} eleito(a) em {e['cidade']}); a empresa recebe de {orgao}. "
                          + FRASE_DOACAO,
                          {"socio": s["nome"].title(), "eleito": {x: e[x] for x in ("nome", "urna", "cargo", "cidade", "partido")},
                           "confirmacao": "nome + 6 dígitos do CPF (em memória)", "pagoPeloOrgao": round(a["pago"], 2)},
                          [f_receita, fonte_tse(e, "TSE DivulgaCandContas — prestação de contas"), f_portal])
                    stats["POL-03"] += 1

        # EMP-01 empresa sancionada recebendo (pagamento dentro da vigência da sanção, quando a fonte dá as datas)
        for x in sanc.get(a["cnpj"], []) + sanc.get(raiz, []):
            ini, fim = _d(x.get("inicio")), _d(x.get("fim"))
            dentro = [p for p in a["itens"] if _d(p["data"]) and (not ini or _d(p["data"]) >= ini) and (not fim or _d(p["data"]) <= fim)]
            if not dentro or sum(p["pago"] for p in dentro) < 1000:
                continue
            restrita = "órgão sancionador" in (x.get("detalhe") or "").lower() or "CEPIM" in x["fonte"] or "leniência" in x["fonte"]
            S.add(chave, base, "EMP-01", 0.5 if restrita else 1.0,
                  f"{x['fonte']}: {x.get('situacao')} — {brl(sum(p['pago'] for p in dentro))} pagos por {orgao} durante a vigência"
                  + (" (sanção com efeito restrito ao órgão que puniu ou de outro tipo: conferir se alcança este órgão)" if restrita else ""),
                  {k: x.get(k) for k in ("fonte", "situacao", "inicio", "fim", "detalhe")} | {"pagamentosNaVigencia": len(dentro)},
                  [{"nome": x["fonte"], "url": x.get("link")}, f_portal])
            stats["EMP-01"] += 1

        # EMP-02 situação cadastral do CNPJ que recebeu (filial ativa de matriz baixada não é sinal)
        est = rec.estab(a["cnpj"])  # exato, sem fallback para matriz da raiz (erro nosso 18/12/2026)
        if est and est["situacao"] and est["situacao"] != "02":
            ds = _d(est["dataSituacao"])
            depois = [p for p in a["itens"] if ds and _d(p["data"]) and _d(p["data"]) > ds]
            if depois and sum(p["pago"] for p in depois) >= 5000:
                S.add(chave, base, "EMP-02", 1.0,
                      f"CNPJ {SITUACAO.get(est['situacao'], est['situacao'])} na Receita desde {ds.strftime('%d/%m/%Y')} e recebeu {brl(sum(p['pago'] for p in depois))} depois disso",
                      {"situacao": SITUACAO.get(est["situacao"], est["situacao"]), "desde": ds.isoformat(),
                       "motivo": rec.cod["motivo"].get(est["motivo"], est["motivo"]), "pagamentosDepois": len(depois)},
                      [f_receita, f_portal])
                stats["EMP-02"] += 1

        # EMP-03 aberta pouco antes do primeiro pagamento
        ab = _d(mat["inicio"]) if mat else None
        if ab and a["datas"]:
            dias = (min(a["datas"]) - ab).days
            if 0 <= dias <= 180 and a["pago"] >= 20000:
                S.add(chave, base, "EMP-03", 1.0 if dias <= 90 else 0.7,
                      f"Empresa aberta em {ab.strftime('%d/%m/%Y')}, {dias} dias antes do primeiro pagamento de {orgao} no ano; recebeu {brl(a['pago'])}",
                      {"abertura": ab.isoformat(), "primeiroPagamento": min(a["datas"]).isoformat(), "dias": dias}, [f_receita, f_portal])
                stats["EMP-03"] += 1

        # EMP-05 MEI / ME acima do limite (soma de tudo que recebe de órgãos de MS nas nossas bases)
        if sim and sim["mei"] == "S" and not sim["exclusaoMei"].strip("0") and total_raiz[raiz] > 81000 * 1.2:
            S.add(chave, base, "EMP-05", min(1.0, total_raiz[raiz] / (81000 * 3)),
                  f"MEI recebeu {brl(total_raiz[raiz])} de órgãos de MS em 2026 (limite anual do MEI: R$ 81.000,00)",
                  {"mei": True, "opcaoMei": sim["dataMei"], "recebidoMS": round(total_raiz[raiz], 2)}, [f_receita, f_portal])
            stats["EMP-05"] += 1
        elif emp and emp["porte"] == "01" and total_raiz[raiz] > 360000 * 1.2:
            S.add(chave, base, "EMP-05", 0.5,
                  f"Microempresa recebeu {brl(total_raiz[raiz])} de órgãos de MS em 2026 (limite anual da ME: R$ 360.000,00)",
                  {"porte": "ME", "recebidoMS": round(total_raiz[raiz], 2)}, [f_receita, f_portal])
            stats["EMP-05"] += 1

        # EMP-06 capital social muito menor
        try:
            cap = float((emp["capital"] if emp else "0").replace(",", "."))
        except ValueError:
            cap = 0.0
        if cap > 0 and a["pago"] >= 100000 and a["pago"] >= 50 * cap:
            S.add(chave, base, "EMP-06", 1.0 if a["pago"] >= 200 * cap else 0.6,
                  f"Capital social de {brl(cap)} e {brl(a['pago'])} recebidos de {orgao} em 2026 ({a['pago'] / cap:,.0f} vezes o capital)".replace(",", "."),
                  {"capitalSocial": cap, "pago": round(a["pago"], 2)}, [f_receita, f_portal])
            stats["EMP-06"] += 1

        # POL-04 fornecedor de um órgão só
        tot = total_raiz[raiz]
        if tot >= 100000 and a["pago"] / tot >= 0.9 and len(por_raiz_ente[raiz]) >= 1 and (emp and emp["porte"] in ("01", "03")):
            S.add(chave, base, "POL-04", 1.0,
                  f"{a['pago'] / tot:.0%} do que a empresa recebe de órgãos de MS nas bases do site vem de {orgao}",
                  {"pagoPeloOrgao": round(a["pago"], 2), "totalMS": round(tot, 2)}, [f_portal])
            stats["POL-04"] += 1

    # EMP-07 / EMP-08 contato compartilhado entre fornecedores do mesmo órgão
    por_ente = defaultdict(list)
    for (ente, slug, raiz), a in por_forn.items():
        if a["pago"] > 0:
            por_ente[(ente, slug)].append((raiz, a))
    tel_freq = defaultdict(int)
    for r in rec.db.execute("SELECT ddd1, tel1, COUNT(DISTINCT basico) n FROM estab WHERE tel1<>'' AND uf='MS' GROUP BY ddd1, tel1 HAVING n>1"):
        tel_freq[(r["ddd1"], r["tel1"])] = r["n"]
    email_freq = defaultdict(int)
    for r in rec.db.execute("SELECT lower(trim(email)) e, COUNT(DISTINCT basico) n FROM estab WHERE email LIKE '%@%' AND uf='MS' GROUP BY e HAVING n>1"):
        email_freq[r["e"]] = r["n"]
    for (ente, slug), lst in por_ente.items():
        grupos = defaultdict(set)
        info = {}
        for raiz, a in lst:
            m = rec.matriz(raiz)
            if not m:
                continue
            info[raiz] = (a, m)
            if m["tel1"]:
                grupos[("telefone", f"({m['ddd1']}) {m['tel1']}")].add(raiz)
            if m["email"] and "@" in m["email"]:
                grupos[("e-mail", m["email"].lower().strip())].add(raiz)
            end = norm(" ".join([m["logradouro"], m["numero"], m["complemento"], m["cep"]]))
            if m["logradouro"] and m["numero"] not in ("", "SN", "S/N", "0"):
                grupos[("endereço", end)].add(raiz)
        for (tipo, valor), raizes in grupos.items():
            if len(raizes) < 2:
                continue
            trilha = "EMP-07" if tipo == "endereço" else "EMP-08"
            muitos = (tipo == "telefone" and tel_freq.get(tuple(valor.strip("(").split(") ")), 0) > 5) or \
                     (tipo == "e-mail" and email_freq.get(valor, 0) > 5)
            nomes = [info[r][0]["fornecedor"] or r for r in sorted(raizes)]
            for r in raizes:
                a, m = info[r]
                e_r = rec.empresa(r)
                nat_r = (e_r["natureza"] if e_r else "") or ""
                fator_r = 0.5 if (nat_r.startswith("3") or nat_r == "2143") else 1.0  # associação/fundação: sede partilhada é comum
                orgao = f"{'Prefeitura' if ente == 'prefeitura' else 'Câmara'} de {a['cidade']}"
                base = {"tipo": "fornecedor×órgão", "ente": ente, "slug": slug, "cidade": a["cidade"], "orgao": orgao,
                        "cnpj": a["cnpj"], "raiz": r, "empresa": sem_cpf((rec.empresa(r) or {"razao": a["fornecedor"]})["razao"]),
                        "pago": round(a["pago"], 2), "empenhos": a["n"], "portal": a["portal"],
                        "primeiro": min(a["datas"]).isoformat() if a["datas"] else None,
                        "ultimo": max(a["datas"]).isoformat() if a["datas"] else None}
                S.add(f"{ente}|{slug}|{r}", base, trilha, (0.3 if muitos else 1.0) * fator_r,
                      f"Mesmo {tipo} de outro(s) {len(raizes) - 1} fornecedor(es) de {orgao}: " + ", ".join(n for n in nomes if n != (a['fornecedor'] or r))[:300]
                      + (f" — {tipo} usado por mais de 5 empresas em MS (provável escritório de contabilidade)" if muitos else ""),
                      {"tipo": tipo, "valor": valor if tipo != "endereço" else "(endereço no cadastro da Receita)",
                       "empresas": sorted(raizes)}, [fonte_receita(a["cnpj"], rec.mes), fonte_portal(orgao, a["portal"], a["cnpj"])])
                stats[trilha] += 1

    # PRE-03 emergencial repetido/prorrogado: 2+ contratos emergenciais no PNCP do mesmo órgão ao mesmo fornecedor
    try:
        pn = json.loads((DADOS / "pncp_entes.json").read_text(encoding="utf-8")).get("municipios") or {}
    except (OSError, ValueError):
        pn = {}
    i2s = ibge_slug()
    for ibge, m in pn.items():
        slug = i2s.get(str(ibge), str(ibge))
        for ente in ("prefeitura", "camara"):
            grupos = defaultdict(list)
            for c in ((m.get(ente) or {}).get("contratos") or []):
                if re.search(r"EMERG", (c.get("objeto") or "").upper()) and len(re.sub(r"\D", "", c.get("cnpjFornecedor") or "")) == 14:
                    grupos[c["cnpjFornecedor"][:8]].append(c)
            for raiz, cs in grupos.items():
                datas = sorted(_d(c.get("assinatura")) for c in cs if _d(c.get("assinatura")))
                if len(cs) < 2 or not datas:
                    continue
                vao = (datas[-1] - datas[0]).days
                orgao = f"{'Prefeitura' if ente == 'prefeitura' else 'Câmara'} de {m.get('cidade')}"
                emp = rec.empresa(raiz)
                tot = sum(float(c.get("valor") or 0) for c in cs)
                a = por_forn.get((ente, slug, raiz)) or {}
                S.add(f"{ente}|{slug}|{raiz}",
                      {"tipo": "fornecedor×órgão", "ente": ente, "slug": slug, "cidade": m.get("cidade"), "orgao": orgao,
                       "cnpj": cs[0]["cnpjFornecedor"], "raiz": raiz, "empresa": sem_cpf(emp["razao"] if emp else cs[0].get("fornecedor")),
                       "pago": round(a.get("pago", 0.0), 2), "empenhos": a.get("n", 0), "portal": a.get("portal", ""),
                       "primeiro": min(a["datas"]).isoformat() if a.get("datas") else None,
                       "ultimo": max(a["datas"]).isoformat() if a.get("datas") else None},
                      "PRE-03", 1.0 if vao >= 365 or len(cs) >= 3 else 0.6,
                      f"{len(cs)} contratos emergenciais com o mesmo fornecedor no PNCP entre {datas[0].strftime('%d/%m/%Y')} e {datas[-1].strftime('%d/%m/%Y')} ({vao} dias), somando {brl(tot)}",
                      {"contratos": [{"numero": c.get("numero"), "assinatura": c.get("assinatura"), "valor": c.get("valor"),
                                      "objeto": (c.get("objeto") or "")[:140], "link": c.get("link")} for c in cs]},
                      [{"nome": f"PNCP — contratos de {orgao}", "url": cs[0].get("link")}])
                stats["PRE-03"] += 1

    # EXE-04 concentração no fim do ano/mandato (função pura exe04_avaliar; pares do mesmo porte)
    pop_exe = {}
    try:
        for m in (json.loads((DADOS / "camaras_limites.json").read_text(encoding="utf-8")).get("camaras") or []):
            if isinstance(m, dict):
                pop_exe[norm(m.get("cidade"))] = (m.get("populacao") or {}).get("censo2022") or 0
    except (OSError, ValueError):
        pass
    exe_sinais, exe_resumo = exe04_avaliar(pg, HOJE, pop_exe)
    stats[f"EXE-04 orgaosAvaliados{exe_resumo['ano']}"] = exe_resumo["orgaosAvaliados"]
    for x in exe_sinais:
        S.add(f"orgao|{x['ente']}|{x['slug']}",
              {"tipo": "órgão", "ente": x["ente"], "slug": x["slug"], "cidade": x["cidade"], "orgao": x["orgao"],
               "pago": x["valorPeriodo"], "portal": x["portal"]},
              "EXE-04", x["forca"], x["texto"], x["prova"], [fonte_portal(x["orgao"], x["portal"])])
        stats["EXE-04"] += 1

    # CAM-02 diárias de vereador fora do padrão (pares do mesmo porte)
    pop = {}
    try:
        for m in (json.loads((DADOS / "camaras_limites.json").read_text(encoding="utf-8")).get("camaras") or []):
            if isinstance(m, dict):
                pop[norm(m.get("cidade"))] = (m.get("populacao") or {}).get("censo2022") or 0
    except (OSError, ValueError):
        pass
    porte = lambda p: 0 if p < 10000 else 1 if p < 20000 else 2 if p < 50000 else 3 if p < 100000 else 4
    vers = []
    for f in sorted((DADOS / "camaras").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for v in d.get("vereadores") or []:
            if isinstance(v.get("totalDiarias2026"), (int, float)):
                vers.append((f.stem, d.get("cidade") or f.stem, d.get("portalOficial") or d.get("portalTransparencia") or "", v,
                             porte(pop.get(norm(d.get("cidade") or f.stem), 0))))
    por_porte = defaultdict(list)
    for x in vers:
        por_porte[x[4]].append(x[3]["totalDiarias2026"])
    for slug, cidade, portal, v, pt in vers:
        med = statistics.median(por_porte[pt]) if por_porte[pt] else 0
        tot = v["totalDiarias2026"]
        if tot >= 10000 and med >= 0 and tot >= 3 * max(med, 1000):
            orgao = f"Câmara de {cidade}"
            S.add(f"vereador|{slug}|{norm(v['nome'])}",
                  {"tipo": "vereador", "ente": "camara", "slug": slug, "cidade": cidade, "orgao": orgao, "vereador": v["nome"].title(),
                   "pago": round(tot, 2), "empenhos": v.get("numDiarias2026"), "portal": portal if isinstance(portal, str) else ""},
                  "CAM-02", 1.0 if tot >= 5 * max(med, 1000) else 0.6,
                  f"Vereador(a) {v['nome'].title()} recebeu {brl(tot)} em {v.get('numDiarias2026')} diárias em 2026; a mediana dos vereadores de câmaras do mesmo porte é {brl(med)}",
                  {"totalDiarias": tot, "numDiarias": v.get("numDiarias2026"), "medianaPares": round(med, 2),
                   "paresComparados": len(por_porte[pt]), "faixaPopulacao": ["<10 mil", "10–20 mil", "20–50 mil", "50–100 mil", "100 mil+"][pt]},
                  [fonte_portal(orgao, portal if isinstance(portal, str) else "")])
            stats["CAM-02"] += 1
    return S, stats


def _jsonl(p):
    p = Path(p)
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def rodar_pncp(S, stats, rec, pncp_dir):
    """Trilhas com as compras do PNCP (scripts/pf_pncp_compras.py): LIC-02, LIC-05, LIC-08, PRE-01, PRE-03."""
    i2s = ibge_slug()
    compras = {}
    for c in _jsonl(Path(pncp_dir) / "compras.jsonl"):
        c["_slug"] = i2s.get(str(c.get("_slug")), c.get("_slug"))  # o PNCP guarda a cidade pelo código IBGE
        compras[c["numeroControlePNCP"]] = c
    itens = {r["numeroControlePNCP"]: r for r in _jsonl(Path(pncp_dir) / "itens.jsonl")}
    if not compras:
        stats["PNCP (sem compras coletadas)"] = 0
        return

    def url_compra(c):
        return f"https://pncp.gov.br/app/editais/{c['_orgao']}/{c['anoCompra']}/{c['sequencialCompra']}"

    def base_forn(c, cnpj, nome, valor):
        orgao = f"{'Prefeitura' if c['_ente'] == 'prefeitura' else 'Câmara'} de {c['_cidade']}"
        emp = rec.empresa(cnpj[:8])
        return orgao, {"tipo": "fornecedor×órgão", "ente": c["_ente"], "slug": c["_slug"], "cidade": c["_cidade"], "orgao": orgao,
                       "cnpj": cnpj, "raiz": cnpj[:8], "empresa": sem_cpf(emp["razao"] if emp else nome), "pago": round(valor or 0, 2),
                       "empenhos": None, "portal": url_compra(c), "primeiro": None, "ultimo": None}

    # PRE-03 pelo amparo legal: dispensa por emergência (Lei 14.133, art. 75, VIII), 2+ com o mesmo objeto/órgão
    emerg = defaultdict(list)
    for c in compras.values():
        al = json.dumps(c.get("amparoLegal") or {}, ensure_ascii=False)
        if c.get("modalidadeId") == 8 and re.search(r"75, VIII|emerg", al, re.I):
            emerg[(c["_ente"], c["_slug"])].append(c)
    for (ente, slug), cs in emerg.items():
        if len(cs) >= 3:
            c0 = cs[0]
            orgao = f"{'Prefeitura' if ente == 'prefeitura' else 'Câmara'} de {c0['_cidade']}"
            S.add(f"orgao|{ente}|{slug}", {"tipo": "órgão", "ente": ente, "slug": slug, "cidade": c0["_cidade"], "orgao": orgao,
                                           "pago": round(sum(c.get("valorTotalHomologado") or c.get("valorTotalEstimado") or 0 for c in cs), 2),
                                           "portal": url_compra(c0)},
                  "PRE-03", 1.0 if len(cs) >= 6 else 0.6,
                  f"{len(cs)} dispensas por emergência (art. 75, VIII da Lei 14.133) publicadas no PNCP desde 2025",
                  {"compras": [{"numero": c["numeroControlePNCP"], "objeto": (c.get("objetoCompra") or "")[:140],
                                "valor": c.get("valorTotalHomologado") or c.get("valorTotalEstimado"), "publicacao": c.get("dataPublicacaoPncp"),
                                "link": url_compra(c)} for c in cs[:20]]},
                  [{"nome": f"PNCP — contratações de {orgao}", "url": url_compra(c0)}])
            stats["PRE-03"] += 1

    # vencedores por item (só PJ)
    precos = defaultdict(list)   # (descrição normalizada, unidade) -> [(preço, compra, item, cnpj)]
    venc_por_obj = defaultdict(lambda: defaultdict(set))
    for nc, r in itens.items():
        c = compras.get(nc)
        if not c:
            continue
        for it in r.get("itens") or []:
            for v in it.get("resultados") or []:
                cnpj = re.sub(r"\D", "", v.get("niFornecedor") or "")
                if len(cnpj) != 14:
                    continue
                # LIC-02 desconto mínimo em item competitivo de valor relevante
                desc = v.get("percentualDesconto")
                total = v.get("valorTotalHomologado") or 0
                if isinstance(desc, (int, float)) and 0 <= desc < 0.02 and total >= 50000:
                    orgao, b = base_forn(c, cnpj, v.get("nomeRazaoSocialFornecedor"), total)
                    S.add(f"{c['_ente']}|{c['_slug']}|{cnpj[:8]}", b, "LIC-02", 0.6,
                          f"Item '{(it.get('descricao') or '')[:80]}' homologado com desconto de {desc:.1%} sobre o estimado ({brl(total)})",
                          {"compra": nc, "item": it.get("numeroItem"), "estimadoUnit": it.get("valorUnitarioEstimado"),
                           "homologadoUnit": v.get("valorUnitarioHomologado"), "desconto": desc}, [{"nome": "PNCP — resultado do item", "url": url_compra(c)}])
                    stats["LIC-02"] += 1
                # LIC-05 subcontratação declarada
                if v.get("indicadorSubcontratacao") and total >= 50000:
                    orgao, b = base_forn(c, cnpj, v.get("nomeRazaoSocialFornecedor"), total)
                    S.add(f"{c['_ente']}|{c['_slug']}|{cnpj[:8]}", b, "LIC-05", 0.3,
                          f"Vencedor declarou subcontratação no item '{(it.get('descricao') or '')[:80]}' ({brl(total)}) — conferir quem foi subcontratado",
                          {"compra": nc, "item": it.get("numeroItem")}, [{"nome": "PNCP — resultado do item", "url": url_compra(c)}])
                    stats["LIC-05"] += 1
                pu = v.get("valorUnitarioHomologado")
                if isinstance(pu, (int, float)) and pu > 0 and it.get("descricao"):
                    chave = (norm(it["descricao"])[:120], norm(it.get("unidadeMedida") or ""))
                    precos[chave].append((pu, c, it, cnpj, v))
            obj = norm(c.get("objetoCompra") or "")[:90]
            for it in r.get("itens") or []:
                for v in it.get("resultados") or []:
                    cnpj = re.sub(r"\D", "", v.get("niFornecedor") or "")
                    if len(cnpj) == 14 and obj:
                        venc_por_obj[(obj, cnpj[:8])][c["_slug"]].add(nc)

    # PRE-01 sobrepreço: preço unitário ≥ 1,5 × mediana do mesmo item/unidade em 5+ compras de MS
    for (desc, un), lst in precos.items():
        if len({x[1]["numeroControlePNCP"] for x in lst}) < 5:
            continue
        med = statistics.median(x[0] for x in lst)
        for pu, c, it, cnpj, v in lst:
            qtd = v.get("quantidadeHomologada") or it.get("quantidade") or 0
            excesso = (pu - med) * (qtd or 0)
            if pu >= 1.5 * med and excesso >= 5000:
                orgao, b = base_forn(c, cnpj, v.get("nomeRazaoSocialFornecedor"), v.get("valorTotalHomologado"))
                S.add(f"{c['_ente']}|{c['_slug']}|{cnpj[:8]}", b, "PRE-01", 1.0 if pu >= 2 * med else 0.6,
                      f"'{(it.get('descricao') or '')[:80]}' a {brl(pu)} por {it.get('unidadeMedida') or 'unidade'}, {pu / med:.1f} vezes a mediana de {len(lst)} compras de MS no PNCP ({brl(med)}); diferença estimada {brl(excesso)}",
                      {"compra": c["numeroControlePNCP"], "item": it.get("numeroItem"), "precoUnitario": pu, "medianaMS": round(med, 2),
                       "comprasComparadas": len(lst), "quantidade": qtd}, [{"nome": "PNCP — resultado do item", "url": url_compra(c)}])
                stats["PRE-01"] += 1

    # LIC-01 concorrente único (atas do piloto, scripts/pf_atas.py): a ata registra um só licitante,
    # ou vários inscritos e um só com lance (força menor). Cobertura da leitura entra no resumo:
    # ata sem texto/sem ata é "não verificado", nunca ausência de sinal.
    venc = defaultdict(set)
    for nc, r in itens.items():
        for it in r.get("itens") or []:
            for v in it.get("resultados") or []:
                cn = re.sub(r"\D", "", v.get("niFornecedor") or "")
                if len(cn) == 14:
                    venc[nc].add((cn, v.get("nomeRazaoSocialFornecedor")))
    atas = _jsonl(Path(pncp_dir) / "atas.jsonl")
    stats["LIC-01 atasLidas"] = len(atas)
    stats["LIC-01 atasSemAta"] = sum(1 for a in atas if a.get("semAta"))
    stats["LIC-01 atasSemTexto"] = sum(1 for a in atas if a.get("semTexto"))
    stats["LIC-01 atasComLicitantes"] = sum(1 for a in atas if a.get("licitantes") is not None)
    stats["LIC-01 atasComCnpj"] = sum(1 for a in atas if len({x[:8] for x in a.get("cnpjsCitados") or []}) >= 2)
    for a in atas:
        c = compras.get(a["numeroControlePNCP"])
        if not c:
            continue
        unico = a.get("licitantes") == 1
        lance_unico = not unico and a.get("licitantesComLance") == 1 and (a.get("licitantes") or 0) > 1
        if not (unico or lance_unico):
            continue
        valor = c.get("valorTotalHomologado") or c.get("valorTotalEstimado") or 0
        if valor < 20000:
            continue
        link = next((x["url"] for x in a.get("atas") or []), url_compra(c))
        alvos = venc.get(a["numeroControlePNCP"]) or {(None, None)}
        for cn, nome in alvos:
            if cn:
                orgao, b = base_forn(c, cn, nome, valor)
                chave = f"{c['_ente']}|{c['_slug']}|{cn[:8]}"
            else:
                orgao = f"{'Prefeitura' if c['_ente'] == 'prefeitura' else 'Câmara'} de {c['_cidade']}"
                b = {"tipo": "órgão", "ente": c["_ente"], "slug": c["_slug"], "cidade": c["_cidade"], "orgao": orgao,
                     "pago": 0.0, "portal": url_compra(c)}
                chave = f"orgao|{c['_ente']}|{c['_slug']}"
            if unico:
                texto = f"{c.get('modalidadeNome')} com um só licitante na ata da sessão ({brl(valor)}): '{(c.get('objetoCompra') or '')[:90]}'"
                forca = 1.0 if valor >= 200000 else 0.6
            else:
                texto = (f"{c.get('modalidadeNome')} com {a['licitantes']} licitantes na ata e um só com lance ({brl(valor)}): "
                         f"'{(c.get('objetoCompra') or '')[:90]}' — conferir habilitação/desistências na ata")
                forca = 0.5
            S.add(chave, b, "LIC-01", forca, texto,
                  {"compra": c["numeroControlePNCP"], "licitantes": a.get("licitantes"),
                   "licitantesComLance": a.get("licitantesComLance"), "valor": valor},
                  [{"nome": "PNCP — ata da sessão", "url": link}])
            stats["LIC-01"] += 1

    # LIC-03 concorrentes ligados + LIC-04 rodízio de vencedores: só onde a ata traz CNPJ dos
    # participantes (a ata do Compras.gov.br anonimiza: "Licitante 01" — aí identidade é
    # "não verificado" e nenhum sinal nasce). Ligação pela Receita: sócio (nome), endereço,
    # telefone ou e-mail em comum entre raízes distintas citadas na mesma ata.
    def _campo(row, nome):
        try:
            return (row[nome] if row is not None else "") or ""
        except (KeyError, IndexError, TypeError):
            return ""
    grupos_rodizio = defaultdict(list)
    for a in atas:
        c = compras.get(a["numeroControlePNCP"])
        if not c:
            continue
        raizes = sorted({re.sub(r"\D", "", x)[:8] for x in a.get("cnpjsCitados") or []
                         if len(re.sub(r"\D", "", x)) == 14} - {(c.get("_orgao") or "")[:8]})
        if len(raizes) < 2:
            continue
        valor = c.get("valorTotalHomologado") or c.get("valorTotalEstimado") or 0
        link = next((x["url"] for x in a.get("atas") or []), url_compra(c))
        if 2 <= len(raizes) <= 5:
            grupos_rodizio[(c["_ente"], c["_slug"], tuple(raizes))].append(c)
        if valor < 20000:
            continue
        ligacoes = defaultdict(set)  # (tipo, valor) -> raízes
        for raiz in raizes:
            for s_ in rec.socios(raiz) or []:
                nome = norm(_campo(s_, "nome"))
                if len(nome.split()) >= 2:
                    ligacoes[("sócio", nome)].add(raiz)
            m = rec.matriz(raiz)
            end = norm(" ".join(_campo(m, k) for k in ("logradouro", "numero", "complemento", "cep")))
            if _campo(m, "logradouro") and _campo(m, "numero") not in ("", "SN", "S/N", "0"):
                ligacoes[("endereço", end)].add(raiz)
            if _campo(m, "tel1"):
                ligacoes[("telefone", f"{_campo(m, 'ddd1')}{_campo(m, 'tel1')}")].add(raiz)
            if "@" in _campo(m, "email"):
                ligacoes[("e-mail", _campo(m, "email").lower().strip())].add(raiz)
        forca_tipo = {"sócio": 0.8, "endereço": 0.6, "telefone": 0.4, "e-mail": 0.4}
        pares_vistos = set()
        for (tipo, valor_lig), rs in sorted(ligacoes.items()):
            if len(rs) < 2:
                continue
            par = tuple(sorted(rs))
            if (tipo, par) in pares_vistos:
                continue
            pares_vistos.add((tipo, par))
            vencedores = {cn[:8]: (cn, nome) for cn, nome in venc.get(c["numeroControlePNCP"]) or []}
            alvo = next((vencedores[r] for r in par if r in vencedores), None)
            if alvo:
                orgao, b = base_forn(c, alvo[0], alvo[1], valor)
                chave = f"{c['_ente']}|{c['_slug']}|{alvo[0][:8]}"
            else:
                orgao = f"{'Prefeitura' if c['_ente'] == 'prefeitura' else 'Câmara'} de {c['_cidade']}"
                b = {"tipo": "órgão", "ente": c["_ente"], "slug": c["_slug"], "cidade": c["_cidade"], "orgao": orgao,
                     "pago": 0.0, "portal": url_compra(c)}
                chave = f"orgao|{c['_ente']}|{c['_slug']}"
            # nome do sócio só na fila privada (prova); telefone/e-mail/endereço nunca no texto
            detalhe = f" ({valor_lig.title()})" if tipo == "sócio" else ""
            S.add(chave, b, "LIC-03", forca_tipo[tipo],
                  f"Concorrentes da mesma licitação com {tipo} em comum{detalhe} na Receita: raízes {', '.join(par)} "
                  f"({brl(valor)}): '{(c.get('objetoCompra') or '')[:90]}' — conferir grupo econômico declarado, consórcio ou escritório de contabilidade",
                  {"compra": c["numeroControlePNCP"], "tipoLigacao": tipo, "raizes": list(par),
                   "socio": valor_lig.title() if tipo == "sócio" else None, "valor": valor},
                  [{"nome": "PNCP — ata da sessão", "url": link},
                   {"nome": "Receita Federal — cadastro das empresas", "detalhe": "Conferir cada raiz citada na consulta do CNPJ; ligação por nome de sócio exige conferência de homônimo."}])
            stats["LIC-03"] += 1
    for (ente, slug, raizes), cs in grupos_rodizio.items():
        if len(cs) < 4:
            continue
        vitorias = defaultdict(int)
        compras_grupo = []
        for c in cs:
            vs = {cn[:8] for cn, _ in venc.get(c["numeroControlePNCP"]) or []} & set(raizes)
            if len(vs) == 1:
                vitorias[next(iter(vs))] += 1
                compras_grupo.append(c)
        total = sum(vitorias.values())
        if total < 4 or len(vitorias) < 2 or max(vitorias.values()) / total > 0.75:
            continue
        c0 = compras_grupo[0]
        orgao = f"{'Prefeitura' if ente == 'prefeitura' else 'Câmara'} de {c0['_cidade']}"
        for raiz, n in sorted(vitorias.items()):
            cn = next((x for c in compras_grupo for x, _ in venc.get(c["numeroControlePNCP"]) or [] if x[:8] == raiz), raiz + "000100")
            _, b = base_forn(c0, cn, "", 0)
            S.add(f"{ente}|{slug}|{raiz}", b, "LIC-04", 0.8 if total >= 6 and len(vitorias) >= 3 else 0.6,
                  f"O mesmo grupo de {len(raizes)} empresas disputou {total} licitações de {orgao} com vencedores se alternando "
                  f"({', '.join(f'{r}: {v}' for r, v in sorted(vitorias.items()))}) — mercado com poucas empresas habilitadas é explicação possível",
                  {"raizes": list(raizes), "vitoriasPorRaiz": dict(sorted(vitorias.items())),
                   "compras": [c["numeroControlePNCP"] for c in compras_grupo]},
                  [{"nome": f"PNCP — contratações de {orgao}", "url": url_compra(c0)}])
            stats["LIC-04"] += 1

    # LIC-08 licitação de prateleira: mesmo objeto (texto) e mesmo vencedor em 3+ cidades
    for (obj, raiz), cidades in venc_por_obj.items():
        if len(cidades) >= 3:
            for slug, ncs in cidades.items():
                c = compras[next(iter(ncs))]
                orgao, b = base_forn(c, raiz + "000100", "", 0)
                b["cnpj"] = None
                S.add(f"{c['_ente']}|{slug}|{raiz}", b, "LIC-08", 0.6,
                      f"O mesmo objeto ('{obj[:80].title()}') foi vencido pela mesma empresa em {len(cidades)} cidades de MS",
                      {"cidades": sorted(cidades), "compras": sorted(ncs)}, [{"nome": "PNCP — contratação", "url": url_compra(c)}])
                stats["LIC-08"] += 1


# ---------------- cota parlamentar e verbas (COT-01, 03, 04, 05 — regras adaptadas da Rosie/Serenata de Amor,
# Open Knowledge Brasil, licença MIT; aprovado pelo dono em 17/12/2026) ----------------
VIZINHOS = {"AC": "AM RO", "AL": "BA PE SE", "AM": "AC MT PA RO RR", "AP": "PA", "BA": "AL ES GO MG PE PI SE TO",
            "CE": "PB PE PI RN", "DF": "GO MG", "ES": "BA MG RJ", "GO": "BA DF MG MS MT TO", "MA": "PA PI TO",
            "MG": "BA DF ES GO MS RJ SP", "MS": "GO MG MT PR SP", "MT": "AM GO MS PA RO TO", "PA": "AM AP MA MT RR TO",
            "PB": "CE PE RN", "PE": "AL BA CE PB PI", "PI": "BA CE MA PE TO", "PR": "MS SC SP", "RJ": "ES MG SP",
            "RN": "CE PB", "RO": "AC AM MT", "RR": "AM PA", "RS": "SC", "SC": "PR RS", "SE": "AL BA",
            "SP": "MG MS PR RJ", "TO": "BA GO MA MT PA PI"}
PRESENCIAL = re.compile(r"combust|aliment|refei|hosped|restaur|locomo", re.I)


def _cnpj_ok(c):
    if len(c) != 14 or len(set(c)) == 1:
        return False
    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    def dv(b, p):
        x = sum(int(i) * j for i, j in zip(b, p)) % 11
        return "0" if x < 2 else str(11 - x)
    return c[12] == dv(c[:12], p1) and c[13] == dv(c[:13], [6] + p1)


def notas_cota():
    """Notas de CEAP (deputados federais e senadores de MS), verba da ALEMS e verba indenizatória da Câmara de CG."""
    out = []
    def j(n):
        try:
            return json.loads((DADOS / n).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    nomes_fed = {str(d.get("id")): d.get("nome") for d in (j("deputados_federais_ms.json").get("deputados") or [])}
    for pid, lst in (j("ceap_federal/MS.json").get("parlamentares") or {}).items():
        for n in lst:
            out.append(("Câmara dos Deputados — CEAP", f"Dep. federal {nomes_fed.get(str(pid), pid)}", n.get("data"), n.get("categoria"),
                        n.get("fornecedor"), n.get("cnpjCpfFornecedor"), n.get("valor"), n.get("urlNotaFiscal") or "https://www.camara.leg.br/cota-parlamentar/"))
    sen = j("senadores_ms.json")
    nomes_sen = {str(x.get("id") or x.get("codigo")): x.get("nome") for x in (sen.get("senadores") or sen.get("parlamentares") or []) if isinstance(x, dict)}
    for pid, lst in (j("ceaps_senado/MS.json").get("parlamentares") or {}).items():
        for n in lst:
            out.append(("Senado — CEAPS", f"Senador(a) {nomes_sen.get(str(pid), pid)}", n.get("data"), n.get("categoria"), n.get("fornecedor"),
                        n.get("cnpjCpf"), n.get("valor"), "https://www12.senado.leg.br/transparencia/sen/"))
    for casa, arq, rot in (("ALEMS — verba indenizatória", "deputados_estaduais_ms.json", "Dep. estadual"),
                           ("Câmara de Campo Grande — verba indenizatória", "camara_municipal.json", "Vereador(a)")):
        for v in (j(arq).get("vereadores") or []):
            for n in v.get("despesas") or []:
                out.append((casa, f"{rot} {v.get('nome')}", n.get("data"), n.get("categoria") or n.get("descricao"), n.get("fornecedor"),
                            n.get("cnpj"), n.get("valor"), n.get("urlPdf") or ""))
    return [dict(zip(("casa", "parlamentar", "data", "categoria", "fornecedor", "doc", "valor", "url"), x)) for x in out
            if isinstance(x[6], (int, float)) and x[6] > 0]


def rodar_cota(S, stats, rec):
    notas = notas_cota()
    if not notas:
        return
    # COT-02: limite oficial por casa em config/pente_fino_limites_cota.json; sem limite
    # conferido na fonte oficial, nenhum sinal (não verificado com motivo no resumo).
    try:
        limites = json.loads((ROOT / "config" / "pente_fino_limites_cota.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        limites = {}
    cot_sinais, cot_resumo = cot02_avaliar(notas, limites)
    for casa, n in cot_resumo["semLimiteVerificado"].items():
        stats[f"COT-02 sem limite verificado: {casa}"] = n
    stats["COT-02 mesAcimaAcumuladoDentro"] = cot_resumo["mesAcimaAcumuladoDentro"]
    for x in cot_sinais:
        S.add(f"parl|{x['casa']}|{x['parlamentar']}",
              {"tipo": "parlamentar", "ente": "casa", "slug": norm(x["casa"]).lower().replace(" ", "-")[:40],
               "cidade": "", "orgao": x["casa"], "vereador": x["parlamentar"], "pago": 0.0, "empenhos": None,
               "portal": x["url"]},
              "COT-02", x["forca"], x["texto"], x["prova"],
              [{"nome": f"{x['casa']} — notas e limite", "url": x["prova"].get("fonteLimite") or x["url"]}])
        stats["COT-02"] += 1
    info = {}
    for n in notas:
        c = re.sub(r"\D", "", n["doc"] or "")
        n["cnpj"] = c if len(c) == 14 else None
        if n["cnpj"] and n["cnpj"] not in info:
            e = rec.estab(n["cnpj"])
            emp = rec.empresa(n["cnpj"][:8])
            info[n["cnpj"]] = (e, emp)
    refeicoes = defaultdict(list)
    for n in notas:
        e, emp = info.get(n["cnpj"], (None, None)) if n["cnpj"] else (None, None)
        if e and (e["cnae"] or "").startswith("561"):
            refeicoes[n["casa"]].append(n)
    base = lambda n: {"tipo": "parlamentar", "ente": "casa", "slug": norm(n["casa"]).lower().replace(" ", "-")[:40], "cidade": "",
                      "orgao": n["casa"], "vereador": n["parlamentar"], "pago": 0.0, "empenhos": None, "portal": n["url"]}
    # COT-01 refeição muito acima do padrão da mesma casa (fornecedor com CNAE de restaurante, 5611)
    for casa, lst in refeicoes.items():
        if len(lst) < 20:
            continue
        med = statistics.median(x["valor"] for x in lst)
        for n in lst:
            if n["valor"] >= max(300, 4 * med):
                S.add(f"parl|{casa}|{n['parlamentar']}", base(n), "COT-01", 1.0 if n["valor"] >= 8 * med else 0.6,
                      f"Nota de restaurante de {brl(n['valor'])} em {n['data']} ({n['fornecedor']}), {n['valor'] / med:.0f} vezes a mediana das refeições da casa ({brl(med)})",
                      {"valor": n["valor"], "data": n["data"], "fornecedor": n["fornecedor"], "medianaCasa": round(med, 2), "notasComparadas": len(lst)},
                      [{"nome": f"{casa} — nota", "url": n["url"]}])
                stats["COT-01"] += 1
    # COT-03 deslocamento impossível: no mesmo dia, notas presenciais em UFs que não fazem divisa
    por_dia = defaultdict(list)
    for n in notas:
        e = info.get(n["cnpj"], (None, None))[0] if n["cnpj"] else None
        if e and PRESENCIAL.search(n["categoria"] or "") and n["data"]:
            por_dia[(n["casa"], n["parlamentar"], n["data"][:10])].append((e["uf"], n))
    for (casa, parl, dia), lst in por_dia.items():
        ufs = {u for u, _ in lst if u}
        if casa.startswith(("Câmara dos Deputados", "Senado")):
            ufs.discard("DF")  # mandato federal: Brasília e MS no mesmo dia é a viagem normal de trabalho
        longe = [(a, b) for a in ufs for b in ufs if a < b and b not in VIZINHOS.get(a, "").split()]
        if longe:
            n0 = lst[0][1]
            S.add(f"parl|{casa}|{parl}", base(n0), "COT-03", 0.6,
                  f"Em {dia}, notas de combustível/alimentação/hospedagem em {', '.join(sorted(ufs))} (estados sem divisa) — conferir se houve viagem aérea ou nota de outra pessoa",
                  {"dia": dia, "notas": [{"uf": u, "fornecedor": n["fornecedor"], "valor": n["valor"], "categoria": n["categoria"]} for u, n in lst]},
                  [{"nome": f"{casa} — notas", "url": n0["url"]}])
            stats["COT-03"] += 1
    # COT-04 CNPJ de campanha eleitoral (natureza jurídica 409-0) e COT-05 CNPJ inválido ou não ativo na data
    for n in notas:
        doc = re.sub(r"\D", "", n["doc"] or "")
        # Câmara de CG: o CNPJ vem da leitura por OCR dos PDFs; dígito errado ali é erro de leitura, não sinal
        if len(doc) == 14 and not _cnpj_ok(doc) and n["data"] and not n["casa"].startswith("Câmara de Campo Grande") \
                and not re.search(r"CELULAR FUNCIONAL|TELEFONIA FUNCIONAL", n["fornecedor"] or "", re.I):
            S.add(f"parl|{n['casa']}|{n['parlamentar']}", base(n), "COT-05", 1.0,
                  f"CNPJ com dígito verificador inválido na nota de {brl(n['valor'])} de {n['data']} ({n['fornecedor']})",
                  {"valor": n["valor"], "data": n["data"]}, [{"nome": f"{n['casa']} — nota", "url": n["url"]}])
            stats["COT-05"] += 1
            continue
        if not n["cnpj"]:
            continue
        e, emp = info[n["cnpj"]]
        if emp and emp["natureza"] == "4090":
            S.add(f"parl|{n['casa']}|{n['parlamentar']}", base(n), "COT-04", 1.0,
                  f"Nota de {brl(n['valor'])} de {n['data']} emitida por CNPJ de campanha eleitoral ({sem_cpf(emp['razao'])})",
                  {"valor": n["valor"], "data": n["data"], "natureza": "Candidato a cargo político eletivo"},
                  [{"nome": f"{n['casa']} — nota", "url": n["url"]}, fonte_receita(doc)])
            stats["COT-04"] += 1
        if e and e["situacao"] and e["situacao"] != "02" and _d(e["dataSituacao"]) and _d(n["data"]) and _d(n["data"]) > _d(e["dataSituacao"]):
            S.add(f"parl|{n['casa']}|{n['parlamentar']}", base(n), "COT-05", 1.0,
                  f"Nota de {brl(n['valor'])} de {n['data']} de CNPJ {SITUACAO.get(e['situacao'], e['situacao'])} na Receita desde {_d(e['dataSituacao']).strftime('%d/%m/%Y')} ({n['fornecedor']})",
                  {"valor": n["valor"], "data": n["data"], "situacao": SITUACAO.get(e["situacao"]), "desde": e["dataSituacao"]},
                  [{"nome": f"{n['casa']} — nota", "url": n["url"]}, fonte_receita(doc)])
            stats["COT-05"] += 1


def pontuar(S):
    casos = []
    for chave, c in S.casos.items():
        # cada trilha conta uma vez por caso (o sinal mais forte dela); as outras ocorrências ficam como prova
        por_trilha = {}
        for s in c["sinais"]:
            por_trilha[s["trilha"]] = max(por_trilha.get(s["trilha"], 0), s["pontos"])
        pts = min(100, round(sum(por_trilha.values())))
        nivel = "alto" if pts >= CFG["pontuacao"]["niveis"]["alto"] else "medio" if pts >= CFG["pontuacao"]["niveis"]["medio"] else "baixo"
        cid = hashlib.sha1(chave.encode()).hexdigest()[:10]
        antes = sorted({CONFERIR_DOC[s["trilha"]] for s in c["sinais"] if s["trilha"] in CONFERIR_DOC})
        casos.append({"id": cid, "chave": chave, "pontuacao": pts, "nivel": nivel, **c,
                      "situacao": "em análise (interno)", "decisao": None, "antesDePublicar": antes})
    casos.sort(key=lambda c: (-c["pontuacao"], -c.get("pago", 0)))
    return casos


def pontuar_agregados(casos, decisoes=None):
    """Fase 5 (fila privada): pontuação por órgão, cidade e vereador/parlamentar a partir dos
    casos já pontuados. Saturação 100 × (1 − 0,5^(soma/60)): muitos casos baixos não viram
    'alto' sozinhos e um caso alto não satura o órgão. É ordenação interna de revisão,
    não ranking público. Taxa de acerto por trilha sai das decisões do dono, se houver."""
    def agrega(chave_fn):
        grupos = defaultdict(list)
        for c in casos:
            k = chave_fn(c)
            if k:
                grupos[k].append(c)
        out = []
        for k, cs in grupos.items():
            soma = sum(c["pontuacao"] for c in cs)
            out.append({"chave": k, "pontuacao": round(100 * (1 - 0.5 ** (soma / 60))),
                        "casos": len(cs), "altos": sum(1 for c in cs if c["nivel"] == "alto"),
                        "medios": sum(1 for c in cs if c["nivel"] == "medio"),
                        "pagoEnvolvido": round(sum(c.get("pago") or 0 for c in cs), 2),
                        "trilhas": sorted({s["trilha"] for c in cs for s in c["sinais"]})})
        return sorted(out, key=lambda x: (-x["pontuacao"], -x["pagoEnvolvido"]))
    taxa = {}
    if decisoes:
        por_trilha = defaultdict(lambda: {"confirmados": 0, "descartados": 0})
        for d in decisoes if isinstance(decisoes, list) else decisoes.values():
            if not isinstance(d, dict):
                continue
            desfecho = str(d.get("desfecho") or d.get("decisao") or "").lower()
            for t in d.get("trilhas") or []:
                if "confirm" in desfecho or "public" in desfecho:
                    por_trilha[t]["confirmados"] += 1
                elif "descart" in desfecho or "arquiv" in desfecho:
                    por_trilha[t]["descartados"] += 1
        for t, v in sorted(por_trilha.items()):
            total = v["confirmados"] + v["descartados"]
            taxa[t] = {**v, "taxaAcerto": round(v["confirmados"] / total, 2) if total else None}
    return {"resumo": {"casos": len(casos),
                       "taxaAcerto": taxa or "não verificado: nenhuma decisão do dono registrada ainda",
                       "observacao": "ordenação interna de revisão da fila privada; não é ranking público"},
            "orgaos": agrega(lambda c: c.get("orgao")),
            "cidades": agrega(lambda c: c.get("cidade") or None),
            "vereadoresParlamentares": agrega(lambda c: c.get("vereador") or None)}


def dossie(c):
    L = [f"# Caso {c['id']} — {c.get('empresa') or c.get('vereador')} · {c['orgao']}", "",
         f"**Pontuação:** {c['pontuacao']} ({c['nivel']}) · **Situação:** {c['situacao']}", "",
         "> Sinais de alerta aponta onde olhar, não acusa ninguém. Cada sinal tem a prova e o link da fonte oficial.", ""]
    if c.get("cnpj"):
        L += [f"- Empresa: {c['empresa']} (CNPJ {c['cnpj'][:2]}.{c['cnpj'][2:5]}.{c['cnpj'][5:8]}/{c['cnpj'][8:12]}-{c['cnpj'][12:]})",
              f"- Recebido de {c['orgao']} em 2026: {brl(c['pago'])} em {c['empenhos']} empenho(s), de {c.get('primeiro')} a {c.get('ultimo')}"]
    L += ["", "## Sinais"]
    for s in sorted(c["sinais"], key=lambda s: -s["pontos"]):
        L += [f"### {s['trilha']} — {s['nome']} (+{s['pontos']})", s["texto"], "", "Prova: `" + json.dumps(s["prova"], ensure_ascii=False) + "`",
              "Fontes: " + "; ".join(f"[{f['nome']}]({f['url']})" if f.get("url") else f["nome"] for f in s["fontes"]), ""]
    if c.get("antesDePublicar"):
        L += ["## Antes de publicar"] + [f"- [ ] {x}" for x in c["antesDePublicar"]] + [""]
    L += ["## Decisão do dono", "- [ ] publicar  - [ ] pedir LAI  - [ ] descartar (motivo: )", ""]
    return "\n".join(L)


def incompleto_env(valor):
    """PF_INCOMPLETO vem como 'receita:success,sancoes:failure': só entra quem não passou."""
    out = []
    for x in (valor or "").split(","):
        nome, _, resultado = x.partition(":")
        if nome and resultado not in ("success", "skipped"):
            out.append(nome)
    return out


def main(a):
    rec = Receita(a[a.index("--receita") + 1])
    fila = Path(a[a.index("--fila") + 1])
    tse = a[a.index("--tse") + 1] if "--tse" in a else ""
    S, stats = rodar(rec, tse, a[a.index("--sancoes") + 1] if "--sancoes" in a else None)
    rodar_cota(S, stats, rec)
    if "--pncp" in a:
        rodar_pncp(S, stats, rec, a[a.index("--pncp") + 1])
    casos = pontuar(S)
    (fila / "dossies").mkdir(parents=True, exist_ok=True)
    # Fase 5: pontuação agregada órgão/cidade/vereador + taxa de acerto (fila privada)
    decisoes = None
    for caminho_dec in (fila / "decisoes.json", fila.parent / "decisoes" / "decisoes.json"):
        if caminho_dec.exists():
            try:
                decisoes = json.loads(caminho_dec.read_text(encoding="utf-8"))
            except ValueError:
                decisoes = None
            break
    agregados = pontuar_agregados(casos, decisoes)
    gravar_fila(fila / "pontuacao_agregada.json", json.dumps(agregados, ensure_ascii=False, indent=1))
    # Fase 4: estatística com simulação de falso sinal (relatório interno, sem sinal novo)
    estat_resumo = {"incompleto": True, "motivo": "não executado"}
    try:
        import pf_estatistica
        estat = pf_estatistica.relatorio(pagamentos())
        gravar_fila(fila / "estatistica.json", json.dumps(estat, ensure_ascii=False, indent=1))
        estat_resumo = estat["resumo"]
    except Exception as e:
        estat_resumo = {"incompleto": True, "motivo": f"{type(e).__name__}: {e}"}
    # Fase 3: grafo empresa–sócio–endereço–político, só na fila privada (sem sinal novo)
    grafo_resumo = {"incompleto": True, "motivo": "não executado"}
    try:
        import pf_grafo
        eleitos_g = {}
        if tse:
            import pf_eleitos
            eleitos_g = {e["id"]: e for e in pf_eleitos.eleitos()}
        grafo = pf_grafo.montar(rec, pagamentos(), eleitos_g)
        gravar_fila(fila / "grafo.json", json.dumps(grafo, ensure_ascii=False, indent=1))
        grafo_resumo = grafo["resumo"]
    except Exception as e:  # grafo é apoio à revisão: falha não derruba a entrega dos casos
        grafo_resumo = {"incompleto": True, "motivo": f"{type(e).__name__}: {e}"}
    for c in casos:
        gravar_fila(fila / "dossies" / f"{c['id']}.md", dossie(c))
    niveis = defaultdict(int)
    for c in casos:
        niveis[c["nivel"]] += 1
    import os
    cobertura = {}
    for nome, caminho in (("sancoes", Path(a[a.index("--sancoes") + 1]) / "sancoes_status.json" if "--sancoes" in a else None),
                          ("pncpCompras", Path(a[a.index("--pncp") + 1]) / "compras_status.json" if "--pncp" in a else None),
                          ("pncpItens", Path(a[a.index("--pncp") + 1]) / "itens_status.json" if "--pncp" in a else None),
                          ("pncpAtas", Path(a[a.index("--pncp") + 1]) / "atas_status.json" if "--pncp" in a else None)):
        if caminho and caminho.exists():
            try:
                cobertura[nome] = json.loads(caminho.read_text(encoding="utf-8"))
            except ValueError:
                cobertura[nome] = {"incompleto": True, "motivo": "status ilegível"}
    incompleto = incompleto_env(os.environ.get("PF_INCOMPLETO", ""))
    for nome, st in cobertura.items():
        inc = st.get("incompleto")
        if isinstance(inc, list):
            incompleto.extend(inc)
        elif inc:
            incompleto.append(nome)
    resumo = {"geradoEm": datas_cg.agora().isoformat(timespec="seconds"), "baseReceita": rec.mes, "casos": len(casos),
              "niveis": dict(niveis), "sinaisPorTrilha": dict(sorted(stats.items())),
              "cobertura": cobertura, "grafo": grafo_resumo, "estatistica": estat_resumo,
              "pontuacaoAgregada": agregados["resumo"], "incompleto": sorted(set(incompleto))}
    gravar_fila(fila / "casos.json", json.dumps({"resumo": resumo, "casos": casos}, ensure_ascii=False, indent=1))
    print(json.dumps(resumo, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
