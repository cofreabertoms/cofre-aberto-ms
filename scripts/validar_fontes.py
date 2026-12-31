#!/usr/bin/env python3
"""
Cofre Aberto MS — conferência dos dados do site direto na fonte oficial (independente da coleta)

Cada conferência consulta a fonte oficial de novo, por um caminho próprio, e compara com o que o site publica.
Só a fonte que passa aqui pode ser chamada de "verificada na fonte". Somas internas fechando (tests/) é outra coisa:
é consistência matemática, não prova de que o número é o da fonte.

  governo-ms           portal do Estado (consulta anônima): pago e empenhado do ano
  deputados-estaduais  portal da ALEMS (/ceap/data): total de cada um dos 25 deputados
  senadores            Senado (adm-dadosabertos despesas_ceaps): total de cada senador de MS
  deputados            API da Câmara: total de cada deputado federal de MS (valor líquido com o sinal corrigido)
  arrecadacao          Tesouro/Siconfi RREO Anexo 3: ICMS do Estado, todos os meses da série
  supersalarios        órgão por órgão: TJMS e TRT24 (DadosJusBr), 39 órgãos do Governo (folha filtrada por órgão), TCE-MS
                       servidores (portal do TCE); mais 100 contracheques do Governo sorteados por dia
  shows                PNCP: todas as contratações de show, valor homologado/estimado de cada uma
  alugueis             PNCP: todas as contratações de aluguel, valor homologado/estimado de cada uma
  votacoes             API da Câmara (/votacoes/{id}/votos): todas as votações nominais do ano, o voto de cada deputado de MS
  producao             Câmara (/proposicoes com filtro de tipo) e Senado (/processo): nº de projetos de cada parlamentar de MS
  judiciario           DadosJusBr (contracheques do TJMS enviados ao CNJ): nº de magistrados e soma do subsídio do mês
  entidades            cadastro CNPJ (minhareceita.org, serviço diferente do usado na coleta): todas as entidades —
                       data de abertura, município e situação cadastral

Tolerância: diferença até R$ 1 por item em valores em reais; contagens com tolerância 0. Nenhum conferidor marca
"mudou na fonte" (regras removidas em 19/11/2026): com a trava de 2 h, diferença é dado faltando ou desatualizado no
site e aparece como divergência. O valor "mudou_na_fonte" só existe em registros antigos do histórico.
Grava dados/validacao_fontes.json. Uma fonte fora do ar fica "indisponível" (nunca "confere").
"""

import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora as _agora_cg, agora_local as _agora_local_cg  # noqa: E402,F401 — datas em Campo Grande
import json, os, random, re, sys, time, unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

import re as _re
PASSAGEM = _re.compile(r"SIGEPA|PASSAGE[MN]S? A[EÉ]REA - RPA", _re.I)  # na API da Câmara só estas não vêm com o sinal invertido (o reembolso de passagem vem)

import requests

sys.path.insert(0, str(Path(__file__).parent))
DADOS = Path(__file__).parent.parent / "dados"
SAIDA = DADOS / "validacao_fontes.json"
HISTORICO = DADOS / "icp_verificacoes.jsonl"  # histórico PERMANENTE: uma linha por conferência, só acrescenta (nunca reescreve)
H = {"User-Agent": "Mozilla/5.0 (CofreAbertoMS; +https://cofreabertoms.com.br)", "Accept": "application/json"}
from zoneinfo import ZoneInfo
FUSO = ZoneInfo("America/Campo_Grande")  # todos os horários do ICP no horário de Campo Grande (o robô e as execuções manuais)
AGORA = datetime.now(FUSO).strftime("%Y-%m-%dT%H:%M:%S")


import hashlib as _hl


# campos que a conferência compara com a fonte, por base: se algum deles mudar no site, a conferência anterior deixa de valer
OBRA_CAMPOS = ("valor", "situacao", "cnpj", "fornecedor", "inicio", "fim", "executado", "diasAditados", "diasParalisados")
CAMPOS_CONFERIDOS = {"shows": ("id", "valor"), "alugueis": ("id", "valor"),
                     "obras": ("numero", "processo") + OBRA_CAMPOS,
                     "emendas": ("emenda", "doc", "mes", "valor"),
                     "contratos-cg": ("registro", "inicio", "fim", "tipo", "valor", "situacao", "fornecedor", "objeto"),
                     "prefeitura": ("data", "cnpj", "empenhado", "urlDetalhe"),
                     "entidades": ("cnpj", "abertura", "aberturaFilial", "municipio", "situacao")}


def hash_registro(x, base=None):
    """Hash curto dos campos conferidos do registro (todos, se a base não tiver lista)."""
    campos = CAMPOS_CONFERIDOS.get(base)
    y = {k: x.get(k) for k in campos} if campos else x
    return _hl.sha1(json.dumps(y, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def registros_por_id(base):
    """{id: registro} das bases conferidas registro a registro (o id é o mesmo usado na conferência)."""
    if base == "shows":
        return {str(x.get("id")): x for x in J("shows.json").get("shows") or [] if x.get("id")}
    if base == "alugueis":
        return {str(x.get("id")): x for x in (J("alugueis.json").get("pncp") or {}).get("lista") or [] if x.get("id")}
    if base == "entidades":
        return {str(x.get("cnpj")): x for x in J("entidades.json").get("entidades") or [] if x.get("cnpj")}
    if base == "obras":
        return {id_obra(x): x for x in J("obras.json").get("obras") or []}
    if base == "contratos-cg":
        return {id_contrato_cg(x): x for x in J("prefeitura_contratos.json").get("contratos") or []}
    if base == "prefeitura":
        return {(x.get("urlDetalhe") or "").split("/despesas/detalhe/")[-1]: x
                for x in J("prefeitura.json").get("despesas") or [] if x.get("urlDetalhe")}
    if base == "emendas":
        return {f"{x['emenda']}|{_dig(x.get('doc')) or norm(x.get('favorecido'))}|{x['mes']}": x for x in J("emendas_municipios.json").get("pagamentosMS") or []}
    return None


def id_obra(x):
    """Identificador da obra do Estado: nº do contrato + processo + CNPJ — o mesmo do site, que junta numa linha a obra
    listada por dois órgãos (ex.: AGESUL executa e FUNDERSUL financia)."""
    return "|".join(str(x.get(k) or "") for k in ("numero", "processo", "cnpj"))


def hashes_atuais(base):
    regs = registros_por_id(base)
    return None if regs is None else {i: hash_registro(x, base) for i, x in regs.items()}


def J(n):
    try:
        return json.load(open(DADOS / n, encoding="utf-8"))
    except Exception:
        return {}


PRAZO = {"fim": None, "esgotado": False}  # prazo da conferência inteira (main); vale dentro de cada consulta


def _resta():
    return None if PRAZO["fim"] is None else PRAZO["fim"] - time.monotonic()


def get(url, params=None, tent=3, timeout=90):
    """JSON da fonte ou None. 429 e 5xx: espera 30–60 s (ou Retry-After) antes de tentar de novo; outro erro: 3, 6… s.
    Com o prazo da conferência esgotado, não consulta mais nada (devolve None e marca PRAZO["esgotado"])."""
    for t in range(tent):
        espera = 3 * (t + 1)
        resta = _resta()
        if resta is not None and resta <= 0:
            PRAZO["esgotado"] = True
            return None
        try:
            r = requests.get(url, params=params, headers=H, timeout=timeout if resta is None else max(5, min(timeout, resta)))
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429 or r.status_code >= 500:
                ra = r.headers.get("Retry-After")
                espera = int(ra) if (ra or "").isdigit() else random.uniform(30, 60)
        except (requests.RequestException, ValueError):
            pass
        if t < tent - 1:
            resta = _resta()
            if resta is not None and resta <= espera:
                PRAZO["esgotado"] = True
                return None
            time.sleep(espera)
    return None


def norm(t):
    return re.sub(r"[^A-Z ]", "", "".join(c for c in unicodedata.normalize("NFD", (t or "").upper()) if unicodedata.category(c) != "Mn")).replace("DEP ", "").strip()


def brl(t):
    return float(str(t).replace("R$", "").replace(".", "").replace(",", ".").strip())


METODOLOGIA = "ICP 2.0"
RESPONSAVEL = "validar_fontes.py — conferência automática do robô diário (consulta própria à fonte, independente da coleta)"


def resultado(itens, metodo, fonte_url, nota="", granularidade="registro", unidade="registro", unidades_base=None,
              registros_base=None, registros_por_unidade=None, selecao="todas as unidades publicadas"):
    """itens: [(nome, site, fonte)] ou [(nome, site, fonte, tolerância)] com fonte None = não obtido. Tolerância padrão R$ 1
    (valores em reais); contagens usam tolerância 0 — uma pessoa ou um projeto a mais é diferença.
    Cobertura (metodologia ICP 2.0):
      granularidade  registro (um a um) · unidade (total de cada parlamentar/órgão/mês) · total (um único total da base)
      unidades_base  quantas unidades a base tem (None = desconhecido → cobertura não calculada)
      registros_base quantos registros a base tem; registros_por_unidade: {unidade: nº de registros} para saber quantos
                     registros entram nos totais conferidos"""
    obtidos = [i for i in itens if i[2] is not None]
    cob = {"granularidade": granularidade, "unidade": unidade, "unidadesBase": unidades_base, "registrosBase": registros_base,
           "selecao": selecao, "responsavel": RESPONSAVEL, "metodologia": METODOLOGIA}
    if not obtidos:
        return {"resultado": "indisponivel", "em": AGORA, "metodo": metodo, "fonteUrl": fonte_url, "conferidos": 0, "nota": "a fonte não respondeu", **cob}
    tol = lambda i: i[3] if len(i) > 3 else 1
    div = [{"item": i[0], "site": round(i[1], 2), "fonte": round(i[2], 2), "diferenca": round(i[1] - i[2], 2)} for i in obtidos if abs(i[1] - i[2]) > tol(i)]
    comparados = [{"item": i[0], "site": round(i[1], 2), "fonte": round(i[2], 2), "diferenca": round(i[1] - i[2], 2)} for i in obtidos][:120]
    ids = sorted({str(i[0]) for i in obtidos})  # sem repetição: o mesmo item conferido duas vezes conta uma
    if granularidade == "total":
        abr = registros_base
    elif registros_por_unidade is not None:
        abr = sum(registros_por_unidade.get(i, 0) for i in ids)
    else:
        abr = len(ids)
    return {"resultado": "confere" if not div else "diverge", "em": AGORA, "metodo": metodo, "fonteUrl": fonte_url,
            "conferidos": len(obtidos), "divergentes": div[:20], "comparados": comparados, "naoObtidos": len(itens) - len(obtidos), "nota": nota,
            **cob, "unidadesConferidas": len(ids), "idsConferidos": ids if granularidade == "registro" else ids[:400], "registrosAbrangidos": abr}


def n_por(lista, chave, sub):
    return {str(p.get(chave)): len(p.get(sub) or []) for p in lista}


def v_governo():
    import coletar_governo_ms as g
    s = J("governo_ms.json")
    orgaos = s.get("orgaos") or []
    try:
        d = g.despesas_periodo("despesapordataorgaos", date(int(s["ano"]), 1, 1), date.fromisoformat(s["ultimaAtualizacao"][:10]), 1000)
        fonte = {str(o.get("codigo")): o.get("pago") for o in d.get("despesas") or []}
        f = [(f"{o.get('codigo')} {o['orgao'][:50]}", o["pago"], fonte.get(str(o.get("codigo")))) for o in orgaos]
        f += [("TOTAL pago", s["totais"]["pago"], d["totalPago"]), ("TOTAL empenhado", s["totais"]["empenhado"], d["totalEmpenhado"])]
    except Exception:
        f = [("pago", 0, None)]
    from anonimizar_servidores import n_credores_governo  # pessoas físicas agregadas numa linha (16/12/2026) contam uma a uma
    n_cred = n_credores_governo(J("governo_ms_credores.json")) or None  # todos os credores do ano (governo_ms.json só traz os maiores)
    res = resultado(f, "consulta nova ao portal do Estado (mesmo período da coleta): valor pago de cada órgão e totais do ano", "https://www.transparencia.ms.gov.br/",
                    granularidade="unidade", unidade="órgão (total pago no ano)", unidades_base=len(orgaos) + 2, registros_base=n_cred,
                    registros_por_unidade={"TOTAL pago": n_cred}, selecao="todos os órgãos publicados + totais do ano")
    res["independencia"] = "reconsulta na mesma fonte (portal da Transparência do Estado) — confirma a leitura, não é fonte independente"
    return res


MAX_PAGINAS_OBRAS = 50   # 31/12/2026: teto de páginas (2.000 por página); passou disso = não verificado, nunca "não achada"


def v_obras():
    """Obras do Estado: reconsulta total do endpoint de contratos de obras (ContratosEkronos) e comparação obra a obra,
    campo a campo (valor, situação, empresa, datas, % executado, dias aditados e paralisados). Mesma fonte da coleta."""
    import coletar_governo_ms as g
    ob = J("obras.json")
    obras = ob.get("obras") or []
    ano = int((ob.get("coleta") or ob.get("geradoEm") or str(_hoje_cg().year))[:4])
    fonte, falhou = {}, False
    try:
        for pag in range(1, MAX_PAGINAS_OBRAS + 1):
            j = g.api("/d0371/transpcontrato/v1/ContratosEkronos", {"ano": ano, "pageno": pag, "pagesize": 2000, "exportarcsv": "false"})
            novos = 0
            for x in j.get("data") or []:
                y = {"numero": x.get("numeroContrato"), "processo": x.get("numeroProcesso"), "orgao": x.get("orgao"),
                     "cnpj": _dig(x.get("cnpjCpf")), "fornecedor": re.sub(r"\s+", " ", x.get("nome") or "").strip(),
                     "valor": round(x.get("valorAtualContrato") or 0, 2), "situacao": x.get("situacao"),
                     "inicio": (x.get("inicioObra") or "")[:10] or None, "fim": (x.get("fimObra") or "")[:10] or None,
                     "executado": x.get("percentualExecutado"), "diasAditados": x.get("diasAditados") or 0, "diasParalisados": x.get("diasParalisados") or 0}
                k = id_obra(y)
                if k not in fonte:
                    fonte[k] = []
                    novos += 1
                if y not in fonte[k]:
                    fonte[k].append(y)
            if not novos or not (j.get("pagination") or {}).get("has_next"):
                break
        else:   # 31/12/2026: lista maior que o teto — não lida até o fim; nada vira "obra não achada" (não verificado)
            falhou = True
    except Exception:
        falhou = True
    def igual(c, a, b):
        if c == "valor":
            return abs((a or 0) - (b or 0)) <= 1
        if c in ("executado", "diasAditados", "diasParalisados"):
            try:
                return abs(float(a or 0) - float(b or 0)) < 0.01
            except (TypeError, ValueError):
                return a == b
        if c in ("inicio", "fim"):
            return str(a or "")[:10] == str(b or "")[:10]
        if c == "fornecedor":
            return norm(a) == norm(b)
        return (a or None) == (b or None)
    itens, ruins = [], set()
    for o in obras:
        k = id_obra(o)
        fs = None if falhou else fonte.get(k)
        for c in OBRA_CAMPOS:
            # obra listada por mais de um órgão: o site mostra a primeira linha da fonte; confere com ela
            v = None if (falhou or not fs) else (100.0 if igual(c, o.get(c), fs[0].get(c)) else 0.0)
            itens.append((f"{k} · {c}", 100.0, v))
            if v == 0.0:
                ruins.add(k)
    nao_achadas = 0 if falhou else sum(1 for o in obras if id_obra(o) not in fonte)
    res = resultado(itens, "portal do Estado (contratos de obras, ContratosEkronos): reconsulta de todas as obras do site; item = valor, situação, "
                    "empresa, datas, % executado e dias aditados/paralisados (100 = igual, 0 = diferente)", "https://www.transparencia.ms.gov.br/",
                    granularidade="registro", unidade="obra (contrato)", unidades_base=len(obras), registros_base=len(obras),
                    selecao="todas as obras da base (reconsulta total)")
    if res["resultado"] in ("confere", "diverge"):  # a unidade é a obra, não cada campo
        ids = sorted({str(i[0]).split(" · ")[0] for i in itens if i[2] is not None})
        res.update({"unidadesConferidas": len(ids), "idsConferidos": ids, "registrosAbrangidos": len(ids)})
        com_hashes(res, "obras", set(ids) - ruins)
        res["registrosConferidosUmAUm"] = len(set(ids) - ruins)
        res["registrosPorTotais"] = 0
    if nao_achadas:
        res["naoAchadosNaFonte"] = nao_achadas
        res["nota"] = (res.get("nota") or "") + f" {nao_achadas} obra(s) do site não encontrada(s) na reconsulta."
    res["independencia"] = "reconsulta na mesma fonte (portal do Estado) — confirma a leitura, não é fonte independente"
    return res


def v_publicidade():
    """Publicidade: (1) Estado — reconsulta de todos os pagamentos do ano por credor (despesapordatacredores, mesmo período
    da coleta) e comparação agência a agência (pago e empenhado, pela raiz do CNPJ); (2) Prefeitura — reconsulta no
    SIG-Transparência dos empenhos da categoria de publicidade (valor empenhado de cada um); se o robô não alcançar o SIG,
    essa parte fica "fonte inacessível" (nunca "confere"). As duas são a mesma fonte da coleta."""
    import coletar_governo_ms as g
    pb = J("publicidade.json")
    ags = [a for a in pb.get("agencias") or [] if a.get("estado")]
    cred = J("governo_ms_credores.json")
    ini = date(int(pb.get("ano") or _hoje_cg().year), 1, 1)
    fim = date.fromisoformat((cred.get("ultimaAtualizacao") or (pb.get("estado") or {}).get("coleta") or _hoje_cg().isoformat())[:10])
    itens = []
    try:
        d = g.despesas_periodo("despesapordatacredores", ini, fim, 40000)
        por_raiz = {}
        for c in d.get("despesas") or []:
            r_ = _dig(c.get("cpfCnpj"))[:8]
            x = por_raiz.setdefault(r_, [0.0, 0.0])
            x[0] += c.get("pago") or 0
            x[1] += c.get("empenhado") or 0
        for a in ags:
            f = por_raiz.get(a["raiz"])
            itens.append((f"{a['raiz']} {a['nome'][:40]} · pago", a["estado"], round(f[0], 2) if f else None))
            itens.append((f"{a['raiz']} {a['nome'][:40]} · empenhado", a.get("estadoEmpenhado") or 0, round(f[1], 2) if f else None))
    except Exception:
        itens += [(f"{a['raiz']} {a['nome'][:40]} · pago", a["estado"], None) for a in ags]
    # Prefeitura (SIG): empenho a empenho, valor empenhado
    pags = pb.get("pagamentosPrefeitura") or []
    sig, sig_erro = None, None
    for tentativa in range(2):  # 15/12/2026 (plano ICP, bloco 5): uma falha transitória do SIG não derruba a parte da Prefeitura
        try:
            # 28/12/2026 (erro nosso): o filtro do SIG é o código da natureza (33903988 = Serviços de Publicidade e
            # Propaganda), não "88"; com "88" a exportação vinha vazia e a parte da Prefeitura ficava "fonte inacessível"
            linhas = _sig_exportacao_despesas(ini.year, categoria=SIG_CATEGORIA_PUBLICIDADE)
            sig = {f"{str(x.get('ano') or '').strip()}/{str(x.get('uge') or '').strip()}/{str(x.get('num') or '').strip()}": x for x in linhas}
            sig_erro = None
            break
        except Exception as e:
            sig_erro = type(e).__name__
            if tentativa == 0:
                time.sleep(10)
    for p_ in pags:
        k = (p_.get("urlDetalhe") or "").split("/despesas/detalhe/")[-1]
        x = (sig or {}).get(k)
        v = None
        if x is not None:
            try:
                v = round(_valor_sig(x.get("total_empenhado")), 2)
            except ValueError:
                v = None
        itens.append((f"Prefeitura {k} · empenhado", p_.get("empenhado") or 0, v))
    res = resultado(itens, "portal do Estado (pagamentos do ano por credor) e SIG-Transparência da Prefeitura (empenhos de publicidade): "
                    "pago e empenhado de cada agência no Estado; empenhado de cada empenho na Prefeitura", "https://www.transparencia.ms.gov.br/",
                    granularidade="registro", unidade="agência no Estado / empenho na Prefeitura", unidades_base=len(ags) + len(pags),
                    registros_base=len(ags) + len(pags), selecao="todas as agências pagas pelo Estado e todos os empenhos de publicidade da Prefeitura")
    if res["resultado"] in ("confere", "diverge"):
        ids = sorted({str(i[0]).split(" · ")[0] for i in itens if i[2] is not None})
        ruins = {str(i[0]).split(" · ")[0] for i in itens if i[2] is not None and abs((i[1] or 0) - (i[2] or 0)) > 1}
        res.update({"unidadesConferidas": len(ids), "idsConferidos": ids, "registrosAbrangidos": len(ids),
                    "registrosConferidosUmAUm": len(set(ids) - ruins), "registrosPorTotais": 0})
    if not sig:  # sem resposta, ou resposta sem nenhum empenho: a parte da Prefeitura não foi conferida
        res["fonteInacessivel"] = ["SIG-Transparência da Prefeitura de Campo Grande"]
        res["nota"] = (res.get("nota") or "") + (f" Parte da Prefeitura: fonte inacessível a partir do robô ({sig_erro}) — não conferida." if sig_erro
                                                 else " Parte da Prefeitura: o SIG não devolveu nenhum empenho de publicidade — não conferida.")
    res["independencia"] = "reconsulta na mesma fonte (portal do Estado e SIG da Prefeitura) — confirma a leitura, não é fonte independente"
    return res


CGU_API = "https://api.portaldatransparencia.gov.br/api-de-dados"


def _cgu(caminho, params=None):
    """API da CGU com a chave (PORTAL_TRANSPARENCIA_API_KEY), no máximo 300 req/min (limite_cgu) e 429 com espera."""
    import limite_cgu
    chave = limite_cgu.chave()
    if not chave:
        return None
    for t in range(3):
        resta = _resta()
        if resta is not None and resta <= 0:
            PRAZO["esgotado"] = True
            return None
        limite_cgu.esperar_vez()
        try:
            r = requests.get(f"{CGU_API}/{caminho}", params=params, headers={**H, "chave-api-dados": chave}, timeout=60)
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429:
                time.sleep(limite_cgu.espera_429(r.headers.get("Retry-After")))
                continue
            if r.status_code < 500:
                return None
        except (requests.RequestException, ValueError):
            pass
        time.sleep(5 * (t + 1))
    return None


COMPARTILHADO = "o documento de pagamento é compartilhado entre emendas e a API não informa a parte de cada uma"
# 28/11/2026: a API (emendas/documentos e despesas/documentos) só traz o valor TOTAL da ordem bancária, não a parte que
# coube à emenda (diagnóstico de 28/11: o item da lista tem só código, data, fase, espécie e tipo). Regra de campo não
# informado, num sentido só: documento MAIOR que o pagamento do site e sem a parte da emenda na observação → não verificado;
# site maior que o documento inteiro continua divergência (nenhuma parte de um documento pode passar do documento).
PAGA_OUTRAS = "não verificado — o documento paga outras despesas além desta emenda e a API não informa a parte da emenda"


def valor_brl(v):
    """Valor da CGU: número ou texto "1.234,56"; estorno vem negativo e com espaço depois do sinal ("- 2.664,31")."""
    if not isinstance(v, str):
        return float(v or 0)
    return float(re.sub(r"\s+", "", v).replace(".", "").replace(",", "."))

def parte_da_emenda(obs, emenda):
    """Documento de pagamento que paga mais de uma emenda (21/11/2026): a API traz o valor TOTAL do documento.
    Devolve ("exclusivo", None) se o texto (observação) não cita outra emenda; ("parte", valor) se o texto informa a parte
    desta emenda ("R$ 5.000,00 EMENDA 202528620007"); ("compartilhado", None) se cita outra emenda sem dar a parte desta."""
    t = re.sub(r"\s+", " ", str(obs or "")).upper()
    codigos = set(re.findall(r"(?<!\d)20\d{10}(?!\d)", t))
    outras = codigos - {str(emenda)}
    if not outras and t.count("EMENDA") < 2:
        return "exclusivo", None
    num = r"R\$\s*([\d.]+,\d{2})"
    e = re.escape(str(emenda))
    m = (re.search(num + r"\s*\)?\s*(?:DA\s+|DE\s+)?EMENDA\s+(?:N[º°O]?\.?\s*)?" + e + r"(?!\d)", t)
         or re.search(r"EMENDA\s+(?:N[º°O]?\.?\s*)?" + e + r"(?!\d)[^()$]{0,40}?" + num, t))
    if m:
        return "parte", float(m.group(1).replace(".", "").replace(",", "."))
    return "compartilhado", None


def _ultima_tentativa_emendas(dias=30):
    """Data da última tentativa de conferência de cada emenda (conferida ou com motivo de não verificado) nos últimos
    `dias` dias, lida do histórico dados/icp_verificacoes.jsonl. Emenda ausente = nunca tentada na janela."""
    limite = (_hoje_cg() - timedelta(days=dias)).isoformat()
    ult = {}
    try:
        with open(DADOS / "icp_verificacoes.jsonl", encoding="utf-8") as fh:
            for ln in fh:
                if '"emendas"' not in ln[:300]:
                    continue
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue
                if d.get("base") != "emendas" or str(d.get("em") or "") < limite:
                    continue
                for k in list(d.get("idsConferidos") or []) + list((d.get("motivosRegistros") or {}).keys()):
                    e = str(k).split("|")[0]
                    ult[e] = max(ult.get(e, ""), d["em"])
    except OSError:
        pass
    return ult


AGUARDA_DIAS, AGUARDA_TETO_DIAS = 30, 60


def _emendas_em_aberto(dias=60, linhas=None):
    """Emendas com pagamento ainda em aberto nas conferências de Emendas dos últimos `dias` dias
    (dados/icp_verificacoes.jsonl): entrou como "aguardando a fonte" ou divergência e não foi comparado de novo com
    diferença zero. 30/12/2026: o rodízio mandava a emenda conferida para o fim da fila (~12 dias) e a pendência sumia
    do ICP sem ter sido resolvida (Iguatemi, 29/12/2026); estas voltam todo dia até baterem."""
    limite = (_hoje_cg() - timedelta(days=dias)).isoformat()
    linhas_dadas = linhas is not None
    if linhas is None:
        linhas = []
        try:
            with open(DADOS / "icp_verificacoes.jsonl", encoding="utf-8") as fh:
                for ln in fh:
                    if '"emendas"' not in ln[:300]:
                        continue
                    try:
                        linhas.append(json.loads(ln))
                    except ValueError:
                        continue
        except OSError:
            return set()
    aberto = set()
    for d in sorted((x for x in linhas if x.get("base") == "emendas" and str(x.get("em") or "") >= limite), key=lambda x: str(x.get("em"))):
        # 31/12/2026 (dono): "problema na fonte" também volta todo dia — a paginação curta (erro nosso) fazia parecer
        # problema da CGU o que era pagamento não lido
        for x in (d.get("aguardandoFonte") or []) + (d.get("divergentes") or []) + (d.get("problemasNaFonte") or []):
            if isinstance(x, dict) and x.get("item"):
                aberto.add(x["item"])
        for x in d.get("comparados") or []:
            if isinstance(x, dict) and x.get("item") in aberto and abs(float(x.get("diferenca") or 0)) < 0.01:
                aberto.discard(x["item"])
    try:   # e toda emenda com nota de "problema na fonte" ainda ativa (config/notas_fonte_emendas.json; só na leitura real)
        for n in [] if linhas_dadas else json.load(open(DADOS.parent / "config" / "notas_fonte_emendas.json", encoding="utf-8")).get("notas") or []:
            if n.get("emenda"):
                aberto.add(f"{n['emenda']}|nota")
    except (OSError, ValueError):
        pass
    return {i.split("|", 1)[0] for i in aberto}


def _primeira_vista_emendas(item, historico=None):
    """Data (AAAA-MM-DD) do 1º registro do pagamento nas conferências de Emendas (dados/icp_verificacoes.jsonl), ou None."""
    if historico is None:
        historico = []
        try:
            for ln in open(DADOS / "icp_verificacoes.jsonl", encoding="utf-8"):
                if '"emendas"' in ln and item in ln:
                    historico.append(json.loads(ln))
        except OSError:
            pass
    datas = [str(h.get("em"))[:10] for h in historico if h.get("base") == "emendas" and item in json.dumps(
        [h.get("comparados"), h.get("divergentes"), h.get("aguardandoFonte")], ensure_ascii=False)]
    return min(datas) if datas else None


def aguardando_fonte_emendas(divergentes, hoje=None, historico=None):
    """Regra aprovada pelo dono em 28/12/2026 (seção 3.0): pagamento que está no site (arquivo de download da CGU) e ainda
    AUSENTE na fonte de conferência (API da CGU sem documento: valor 0) fica "não verificado — aguardando a fonte" por 30 dias
    contados do 1º dia em que apareceu na nossa coleta (1º registro nas conferências), com teto de 60 dias após o fim do mês
    do pagamento; depois disso volta a ser divergência. Não conta como conferido nem como divergência e fica visível no ICP.
    Valor diferente (não ausente) continua divergência. Devolve (divergentes que continuam, aguardando a fonte)."""
    from datetime import date as _d, timedelta as _td
    hoje = hoje or _hoje_cg()
    restam, aguardando = [], []
    for d in divergentes or []:
        item = str(d.get("item") or "")
        m = re.search(r"\|(\d{2})/(\d{4})$", item)
        if not m or float(d.get("fonte") or 0) != 0 or float(d.get("site") or 0) <= 0:
            restam.append(d)
            continue
        mes, ano = int(m.group(1)), int(m.group(2))
        fim_mes = (_d(ano + (mes == 12), mes % 12 + 1, 1) - _td(days=1))
        vista = _primeira_vista_emendas(item, historico) or hoje.isoformat()
        prazo = min(_d.fromisoformat(vista) + _td(days=AGUARDA_DIAS), fim_mes + _td(days=AGUARDA_TETO_DIAS))
        if hoje <= prazo:
            br = lambda x: x.strftime("%d/%m/%Y")
            aguardando.append({**d, "vistoEm": vista, "prazo": prazo.isoformat(),
                               "texto": f"pagamento de {m.group(1)}/{ano} no arquivo de download da CGU ainda ausente na API; "
                                        f"visto pela 1ª vez em {br(_d.fromisoformat(vista))}; não verificado até {br(prazo)} "
                                        "(depois vira divergência)"})
        else:
            restam.append(d)
    return restam, aguardando


def aplicar_aguardando_emendas(res, hoje=None, historico=None):
    """Aplica a regra de 28/12/2026 num resultado de conferência de Emendas (cópia; não altera o histórico gravado)."""
    if not res or not res.get("divergentes"):
        return res
    restam, ag = aguardando_fonte_emendas(res.get("divergentes"), hoje, historico)
    if not ag:
        return res
    res = dict(res)
    ids = {a["item"] for a in ag}
    res["aguardandoFonte"] = list(res.get("aguardandoFonte") or []) + ag
    res["divergentes"] = restam
    res["comparados"] = [c for c in res.get("comparados") or [] if c.get("item") not in ids]
    if res.get("idsConferidos"):
        res["idsConferidos"] = [i for i in res["idsConferidos"] if i not in ids]
    if isinstance(res.get("hashes"), dict):
        res["hashes"] = {k: v for k, v in res["hashes"].items() if k not in ids}
    res["conferidos"] = max(0, int(res.get("conferidos") or 0) - len(ids))
    if res.get("resultado") == "diverge" and not restam:
        res["resultado"] = "confere"
    return res


def problemas_na_fonte_emendas(divergentes, notas=None):
    """Regra aprovada pelo dono em 27/12/2026 (extensão da regra de 13/12/2026, seção 3.0): divergência entre duas
    publicações da própria CGU (arquivo de download × API de documentos de pagamento) é PROBLEMA NA FONTE quando o caso
    está em config/notas_fonte_emendas.json COM protocolo de pedido à CGU e continua igual ao registrado (o site traz o
    valor do download anotado e a API o valor anotado: dobro exato ou documento ausente/zero). Fica visível, não conta
    como conferido e não dispara o teto de divergência. Sem protocolo, ou valor diferente do anotado, continua divergência.
    Devolve (divergentes que continuam, problemas na fonte)."""
    if notas is None:
        try:
            notas = json.load(open(DADOS.parent / "config" / "notas_fonte_emendas.json", encoding="utf-8"))["notas"]
        except Exception:
            notas = []
    reg = {f"{n['emenda']}|{n['doc']}|{n['mes']}": n for n in notas if str(n.get("protocolo") or "").strip()}
    restam, problemas = [], []
    for d in divergentes or []:
        n = reg.get(d.get("item"))
        api = float(n.get("valorApi") or 0) if n else None
        ok = (n is not None and abs(float(d.get("site") or 0) - float(n.get("valorDownload") or 0)) <= 1
              and abs(float(d.get("fonte") or 0) - api) <= 1
              and (api == 0 or abs(float(n.get("valorDownload") or 0) - 2 * api) <= 1))
        if ok:
            problemas.append({**d, "protocolo": n["protocolo"], "texto": f"emenda {n['emenda']}, {n['mes']}: {n.get('nota')} — "
                              "duas publicações da CGU não batem (problema na fonte); não conta como conferido"})
        else:
            restam.append(d)
    return restam, problemas


PF_ROTULO_EMENDAS = "Pessoa física (nome não publicado)"   # igual a coletar_emendas_municipios.PF_ROTULO (31/12/2026)
_CHAVE_PF = re.compile(r"(\d{12})\|(\d{6})\|(\d{2}/20\d{2})")


def sem_cpf_emendas(obj):
    """31/12/2026: chave de pagamento de emenda a pessoa física com os 6 dígitos do CPF (conferências antigas do
    histórico) → chave com o rótulo de pessoa física, só para mostrar (o histórico gravado não muda)."""
    t = json.dumps(obj, ensure_ascii=False)
    if not _CHAVE_PF.search(t):
        return obj
    return json.loads(_CHAVE_PF.sub(lambda m: f"{m[1]}|{norm(PF_ROTULO_EMENDAS)}|{m[3]}", t))


MAX_PAGINAS_EMENDA = 200   # teto de páginas de emendas/documentos por emenda (31/12/2026)


def v_emendas(n_emendas=30):
    """Emendas pagas a favorecidos de MS no ano (recorte do site): amostra diária de emendas (semente = data; primeiro
    as que não valem na janela de 30 dias), e, de cada uma, todos os documentos de PAGAMENTO na API da CGU com o detalhe
    (favorecido, UF, valor, data). Compara pagamento a pagamento: emenda + favorecido (CNPJ/CPF) + mês → valor.
    O município do favorecido não vem na API: não é conferido. Máximo de 300 req/min."""
    em = J("emendas_municipios.json")
    pags = em.get("pagamentosMS") or []
    if not pags:
        return resultado([("pagamentos", 0, None)], "API da CGU (documentos das emendas)", "https://portaldatransparencia.gov.br/")
    import limite_cgu
    if not limite_cgu.chave():
        r = resultado([("pagamentos", 0, None)], "API da CGU (documentos das emendas)", "https://portaldatransparencia.gov.br/")
        r["nota"] = "sem a chave da API da CGU — não conferido"
        return r
    t0 = time.monotonic()
    idp = lambda x: f"{x['emenda']}|{_dig(x.get('doc')) or norm(x.get('favorecido'))}|{x['mes']}"
    valem = ja_conferidos_na_janela("emendas")
    emendas = sorted({x["emenda"] for x in pags})
    pendentes = [e for e in emendas if not all(idp(x) in valem for x in pags if x["emenda"] == e)]
    # 16/12/2026 (pedido do dono em 16/12/2026): rodízio em vez de sorteio — primeiro as emendas nunca tentadas nos
    # últimos 30 dias, depois as tentadas há mais tempo. Com 30 por dia e ~353 emendas, todas são tentadas dentro de
    # 30 dias; as chamadas à API continuam no mesmo volume (limite_cgu: no máximo 300/min, a CGU aceita 400).
    ult = _ultima_tentativa_emendas()
    random.seed(_hoje_cg().toordinal())
    pendentes.sort(key=lambda e: (ult.get(e, ""), random.random()))
    escolhidas = pendentes[:min(n_emendas, len(pendentes))]
    # 30/12/2026: emendas com pagamento aguardando a fonte ou em divergência voltam todo dia, além das 30 do rodízio
    escolhidas = [e for e in sorted(_emendas_em_aberto()) if e in emendas and e not in escolhidas] + escolhidas
    escolhidas += [e for e in sorted(set(emendas) - set(pendentes), key=lambda e: min(valem.get(idp(x), "") for x in pags if x["emenda"] == e))][:max(0, n_emendas - len(escolhidas))]
    ano = str(em.get("ano") or _hoje_cg().year)
    itens, chamadas, motivos, dobro = [], 0, {}, []
    com_parte_total = set()
    for e in escolhidas:
        docs, falhou, motivo_falha = [], False, None
        # 31/12/2026 (erro nosso, achado com a resposta da CGU ao pedido 00106.029854/2026-37): a leitura parava na página 39
        # e a emenda 202571060001 tem 735 documentos — o pagamento existia na API e não era lido. Agora lê até a última
        # página; se passar do teto, o pagamento fica "não verificado" com o motivo (nunca vira R$ 0).
        for pag in range(1, MAX_PAGINAS_EMENDA + 1):
            j = _cgu(f"emendas/documentos/{e}", {"pagina": pag})
            chamadas += 1
            if j is None:
                falhou, motivo_falha = True, ("prazo da conferência esgotado" if PRAZO["esgotado"] else
                                              f"a API da CGU não devolveu os documentos da emenda (página {pag})")
                break
            if not j:
                break
            novos = [d for d in j if d.get("codigoDocumento") not in {x.get("codigoDocumento") for x in docs}]
            if not novos:   # 31/12/2026: a API repetiu a página (nenhum documento novo) — fim da lista
                break
            docs += novos
        else:
            falhou, motivo_falha = True, (f"a lista de documentos da emenda na API passa de {MAX_PAGINAS_EMENDA} páginas — "
                                          "não lida até o fim nesta conferência")
        fonte, sem_parte, com_parte = {}, set(), set()
        if not falhou:
            for d in docs:
                if "pagamento" not in str(d.get("fase") or "").lower():
                    continue
                det = _cgu(f"despesas/documentos/{d.get('codigoDocumento')}")
                chamadas += 1
                if det is None:
                    falhou, motivo_falha = True, ("prazo da conferência esgotado" if PRAZO["esgotado"] else
                                                  f"a API da CGU não devolveu o detalhe do documento {d.get('codigoDocumento')}")
                    break
                data = str(det.get("data") or d.get("data") or "")
                mes = f"{data[3:5]}/{data[6:10]}" if re.match(r"\d{2}/\d{2}/\d{4}", data) else None
                if (det.get("ufFavorecido") or "").upper() != "MS" or not mes or not mes.endswith(ano):
                    continue
                v = det.get("valor")
                v = valor_brl(v)
                cod_fav = _dig(det.get('codigoFavorecido'))
                # 31/12/2026: pessoa física (CPF mascarado) casa com a linha somada "Pessoa física (nome não publicado)" do site
                k = (f"{e}|{norm(PF_ROTULO_EMENDAS)}|{mes}" if cod_fav and len(cod_fav) != 14
                     else f"{e}|{cod_fav or norm(det.get('nomeFavorecido'))}|{mes}")
                tipo, parte = parte_da_emenda(det.get("observacao"), e)
                if tipo == "parte":
                    v = parte  # o texto do próprio documento informa a parte desta emenda
                    com_parte.add(k)
                elif tipo == "compartilhado":
                    sem_parte.add(k)  # a API não informa a parte desta emenda: o pagamento do mês não é comparável
                fonte[k] = round(fonte.get(k, 0) + v, 2)
        com_parte_total.update(com_parte)
        for x in [x for x in pags if x["emenda"] == e]:
            k = idp(x)
            v = None if falhou or k in sem_parte else fonte.get(k, 0.0 if fonte else None)
            paga_outras = v is not None and v > x["valor"] + 1 and k not in com_parte and abs(x["valor"] - 2 * v) > 1
            if paga_outras:
                v = None
            itens.append((k, x["valor"], v))
            if paga_outras:
                motivos[k] = PAGA_OUTRAS
            elif v is None:
                motivos[k] = (COMPARTILHADO if k in sem_parte else
                              motivo_falha or "nenhum pagamento a favorecido de MS no ano entre os documentos da emenda na API")
            elif v > 0 and abs(x["valor"] - 2 * v) <= 1:
                dobro.append({"item": k, "download": round(x["valor"], 2), "api": round(v, 2)})
                motivos[k] = "o arquivo de download da CGU traz exatamente o dobro do documento de pagamento na API da CGU"
            elif abs(v - x["valor"]) > 1:
                motivos[k] = ("pagamento não encontrado na API (emenda + favorecido + mês)" if v == 0 else
                              "valor diferente na API — pode ser pagamento lançado em outro mês na API (data do documento × mês de referência do download)")
    res = resultado(itens, "API da CGU (documentos de pagamento de cada emenda, com favorecido, UF, valor e data): pagamento a pagamento "
                    "(emenda + favorecido + mês)", "https://portaldatransparencia.gov.br/emendas", granularidade="registro",
                    unidade="pagamento (emenda + favorecido + mês)", unidades_base=len(pags), registros_base=len(pags),
                    selecao=f"rodízio diário de {n_emendas} emendas: primeiro as que não valem na janela de 30 dias, das nunca tentadas para as tentadas há mais tempo")
    res = com_hashes(res, "emendas", {str(i[0]) for i in itens if i[2] is not None and abs(i[1] - i[2]) <= 1})
    res["registrosConferidosUmAUm"] = len(res.get("hashes") or {})
    res["registrosPorTotais"] = 0
    res["chamadasApi"], res["duracaoSeg"] = chamadas, round(time.monotonic() - t0)
    res["emendasConferidas"] = len(escolhidas)
    print(f"  ⏱ emendas: {len(escolhidas)} emendas, {len(itens)} pagamentos, {chamadas} chamadas à API da CGU, {res['duracaoSeg']} s")
    res["motivosRegistros"] = motivos  # divergência ou não obtido, com o motivo (mostrados no ICP)
    # itens cuja observação do documento não informa a parte da emenda: permite reavaliar sem chamar a API de novo
    res["semParteNaObservacao"] = sorted(str(i[0]) for i in itens if str(i[0]) not in com_parte_total)
    # valor do download = 2× o da API: o dono decide se faz pedido à CGU (as já anotadas ficam em config/notas_fonte_emendas.json)
    try:
        conhecidas = {f"{n['emenda']}|{n['doc']}|{n['mes']}" for n in json.load(open(DADOS.parent / "config" / "notas_fonte_emendas.json", encoding="utf-8"))["notas"]}
    except Exception:
        conhecidas = set()
    res["dobroDownload"] = [{**d, "jaAnotada": d["item"] in conhecidas} for d in dobro]
    restam, problemas = problemas_na_fonte_emendas(res.get("divergentes"))
    if problemas:  # 27/12/2026: CGU download × API com nota e protocolo = problema na fonte (visível, não conta)
        ids = {p_["item"] for p_ in problemas}
        res["problemasNaFonte"] = problemas
        res["divergentes"] = restam
        res["comparados"] = [c for c in res.get("comparados") or [] if c.get("item") not in ids]
        res["conferidos"] = max(0, int(res.get("conferidos") or 0) - len(ids))
        res["registrosConferidosUmAUm"] = len(res.get("hashes") or {})
        res["resultado"] = "diverge" if restam else "confere"
        res["nota"] = (res.get("nota") or "") + (f" {len(problemas)} pagamento(s) com problema na fonte (download × API da CGU, com nota e "
                                                  "pedido à CGU protocolado): visíveis, não contam como conferidos.")
    # 28/12/2026 (aprovado pelo dono em 28/12/2026): pagamento ausente na API = aguardando a fonte (30 dias, teto 60 após o mês)
    res.update(aplicar_aguardando_emendas(res))
    if res.get("aguardandoFonte"):
        res["registrosConferidosUmAUm"] = len(res.get("hashes") or {})
        res["nota"] = (res.get("nota") or "") + (f" {len(res['aguardandoFonte'])} pagamento(s) ainda ausente(s) na API da CGU: "
                                                  "não verificado, aguardando a fonte (vira divergência depois do prazo).")
    for d in dobro:
        if d["item"] not in conhecidas:
            print(f"  ⚠️ emendas: {d['item']}: download R$ {d['download']:.2f} = 2× o documento na API (R$ {d['api']:.2f}) — avisar o dono (pedido à CGU)")
    res["nota"] = (res.get("nota") or "") + f" {chamadas} chamadas à API da CGU em {round(time.monotonic() - t0)} s. Município do favorecido não conferido (a API não traz)."
    res["independencia"] = ("API da CGU: outro serviço do mesmo órgão (a coleta usa o arquivo de download do Portal da Transparência) — "
                            "confirma os pagamentos, não é fonte independente da CGU")
    print(f"  emendas: {len(escolhidas)} emendas, {chamadas} chamadas à API da CGU em {round(time.monotonic() - t0)} s")
    return res


def id_contrato_cg(x):
    return f"{x.get('registro')}|{x.get('inicio')}|{x.get('fim')}|{x.get('tipo')}"


def v_contratos_cg():
    """Contratos da Prefeitura de CG: reconsulta no SIG-Transparência de TODOS os contratos do ano (uma consulta devolve
    a lista inteira) e comparação contrato a contrato (registro do fornecedor + início + fim + tipo): valor, situação,
    fornecedor e objeto. Mesma fonte da coleta. SIG fora do alcance do robô = fonte inacessível (nunca "confere")."""
    import coletar_contratos_cg as cc
    d = J("prefeitura_contratos.json")
    cts = d.get("contratos") or []
    ano = int(d.get("ano") or _hoje_cg().year)
    fim = _hoje_cg() if ano == _hoje_cg().year else date(ano, 12, 31)
    try:
        brutos = cc.consulta("/contratos/consulta", {"orderColumn": "contratos.data_inicio", "orderDirection": "DESC",
                                                      "periodo-inicio": f"{ano}-01-01", "periodo-fim": fim.isoformat(), "tipo": "", "orgao": "",
                                                      "fornecedor": "", "cpf_cnpj": "", "objeto_contrato": "", "registro_cadastral": ""})
    except Exception as e:
        r = resultado([(id_contrato_cg(c), 100.0, None) for c in cts], "SIG-Transparência (contratos)", "https://sig-transparencia.campogrande.ms.gov.br/")
        r["fonteInacessivel"] = ["SIG-Transparência da Prefeitura de Campo Grande"]
        r["nota"] = f"fonte inacessível a partir do robô ({type(e).__name__})"
        return r
    fonte = {}
    for x in brutos:
        y = {"tipo": cc.limpa(x.get("descr_tipo")), "objeto": cc.limpa(x.get("objeto"))[:400], "fornecedor": cc.limpa(x.get("fornecedor")),
             "inicio": cc.iso(x.get("data_inicio")), "fim": cc.iso(x.get("data_fim")), "valor": cc.num(x.get("total_contrato")) or 0,
             "situacao": cc.limpa(x.get("descr_situacao")), "registro": x.get("registro_cadastral")}
        fonte.setdefault(id_contrato_cg(y), []).append(y)
    itens, ruins = [], set()
    for c in cts:
        k = id_contrato_cg(c)
        fs = fonte.get(k) or []
        f = next((y for y in fs if abs((y["valor"] or 0) - (c["valor"] or 0)) <= 1), fs[0] if fs else None)
        for campo in ("valor", "situacao", "fornecedor", "objeto"):
            if f is None:
                v = None
            elif campo == "valor":
                v = 100.0 if abs((f["valor"] or 0) - (c["valor"] or 0)) <= 1 else 0.0
            else:
                v = 100.0 if norm(f.get(campo)) == norm(c.get(campo)) else 0.0
            itens.append((f"{k} · {campo}", 100.0, v))
            if v == 0.0:
                ruins.add(k)
    res = resultado(itens, "SIG-Transparência da Prefeitura (consulta de contratos do ano): contrato a contrato — valor, situação, fornecedor e objeto "
                    "(100 = igual, 0 = diferente)", "https://sig-transparencia.campogrande.ms.gov.br/contratos/consulta", granularidade="registro",
                    unidade="contrato", unidades_base=len(cts), registros_base=len(cts), selecao="todos os contratos do ano (reconsulta total: uma consulta)")
    if res["resultado"] in ("confere", "diverge"):
        ids = sorted({str(i[0]).split(" · ")[0] for i in itens if i[2] is not None})
        res.update({"unidadesConferidas": len(ids), "idsConferidos": ids, "registrosAbrangidos": len(ids)})
        com_hashes(res, "contratos-cg", set(ids) - ruins)
        res["registrosConferidosUmAUm"], res["registrosPorTotais"] = len(set(ids) - ruins), 0
    nao = sum(1 for c in cts if id_contrato_cg(c) not in fonte)
    if nao:
        res["naoAchadosNaFonte"] = nao
    res["independencia"] = "reconsulta na mesma fonte (SIG-Transparência da Prefeitura) — confirma a leitura, não é fonte independente"
    # 16/12/2026 (decisão do dono de 16/12/2026, item 2): PNCP × SIG, fonte independente, INDICADOR À PARTE —
    # não entra em conferidos nem na nota; as diferenças aparecem como sinal de atenção na página e no ICP.
    try:
        import conferencia_pncp_cg as pcg
        ind = pcg.conferir(contratos=d)
        if ind["comparados"]:
            res["indicadorPncp"] = {"texto": pcg.texto(ind), "comparados": ind["comparados"], "contagem": ind["contagem"],
                                    "consultadoEm": ind["consultadoEm"],
                                    "sinaisAtencao": [{k: x[k] for k in ("assinatura", "fornecedor", "valorPncp", "valorSite", "rotulo")}
                                                      for x in ind["sinaisAtencao"]][:30]}
    except Exception as e:  # o indicador nunca derruba a conferência oficial
        res["indicadorPncp"] = {"texto": f"PNCP × portal não verificado nesta execução ({type(e).__name__})", "comparados": 0}
    return res


DIVULGA = "https://divulgacandcontas.tse.jus.br/divulga/rest/v1"
CARGO_TSE = {"Governador": 3, "Senador": 5, "Deputado Federal": 6, "Deputado Estadual": 7}


def v_eleicoes():
    """Eleitos de MS em 2026 no DivulgaCand do TSE (sistema de divulgação de candidaturas — serviço diferente dos arquivos
    de dados abertos que a coleta usa), eleito a eleito, campo a campo: nome completo, partido, cargo, situação e total de
    bens declarados. Votos não entram: o site não publica votos."""
    el = J("eleicoes.json").get("eleitos2026") or []
    ano = 2026
    hd = {"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)", "Accept": "*/*"}  # o DivulgaCand recusa o cabeçalho padrão

    import urllib.request, urllib.error
    STATUS = []

    def get(url):  # urllib: o DivulgaCand recusa as requisições do requests (o teste de alcance usou urllib e respondeu)
        for t in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=hd), timeout=60) as r:
                    STATUS.append(r.status)
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                STATUS.append(e.code)
                if e.code != 429 and e.code < 500:
                    return None
            except (OSError, ValueError) as e:
                STATUS.append(type(e).__name__)
            time.sleep(30 + 15 * t)
        return None
    eleicoes = get(f"{DIVULGA}/eleicao/ordinarias") or []
    e26 = [e for e in eleicoes if isinstance(e, dict) and str(e.get("ano")) == str(ano)]
    fonte = {}
    if e26:
        for cargo, cod in CARGO_TSE.items():
            j = get(f"{DIVULGA}/candidatura/listar/{ano}/MS/{e26[0]['id']}/{cod}/candidatos")
            if j is None:
                fonte[cargo] = None
                continue
            fonte[cargo] = j.get("candidatos") or []
    sig = lambda x: (x.get("sigla") or x.get("siglaPartido")) if isinstance(x, dict) else x
    nomec = lambda x: (x.get("nome") if isinstance(x, dict) else x)
    itens = []
    for e in el:
        lst = fonte.get(e.get("cargo"))
        cands = [] if lst is None else [c for c in lst if norm(c.get("nomeCompleto")) == norm(e.get("nomeCompleto"))
                                         or norm(c.get("nomeUrna")) == norm(e.get("nome"))]
        c = cands[0] if len(cands) == 1 else None
        k = e.get("chave") or f"{e.get('cargo')}|{e.get('nome')}"
        pat = next((p_.get("patrimonio") for p_ in e.get("patrimonio") or [] if p_.get("ano") == ano), None)
        campos = (("nome completo", norm(e.get("nomeCompleto")), norm((c or {}).get("nomeCompleto"))),
                  ("partido", str(e.get("partido") or "").upper(), str(sig((c or {}).get("partido")) or "").upper()),
                  ("cargo", norm(e.get("cargo")), norm(nomec((c or {}).get("cargo")))),
                  ("situação", norm(e.get("situacao")), norm((c or {}).get("descricaoTotalizacao"))))
        for nome_c, a, b in campos:
            itens.append((f"{k} · {nome_c}", 100.0, None if c is None else (100.0 if a == b else 0.0)))
        if pat is not None:
            tb = (c or {}).get("totalDeBens")
            if c is not None and tb is None and c.get("id") and e26:  # a lista não traz os bens: detalhe da candidatura
                det = get(f"{DIVULGA}/candidatura/buscar/{ano}/MS/{e26[0]['id']}/candidato/{c['id']}") or {}
                tb = det.get("totalDeBens")
            itens.append((f"{k} · bens declarados", round(pat, 2), None if tb is None else round(float(tb), 2)))
    res = resultado(itens, "DivulgaCand do TSE: cada eleito de MS em 2026 — nome completo, partido, cargo, situação e total de bens (100 = igual, 0 = diferente)",
                    "https://divulgacandcontas.tse.jus.br/", granularidade="registro", unidade="eleito (candidatura)", unidades_base=len(el),
                    registros_base=len(el), selecao="todos os eleitos de MS em 2026 (reconsulta total)")
    if res["resultado"] in ("confere", "diverge"):
        ids = sorted({str(i[0]).split(" · ")[0] for i in itens if i[2] is not None})
        ruins = {str(i[0]).split(" · ")[0] for i in itens if i[2] is not None and abs((i[1] or 0) - (i[2] or 0)) > 1}
        res.update({"unidadesConferidas": len(ids), "idsConferidos": ids, "registrosAbrangidos": len(ids),
                    "registrosConferidosUmAUm": len(set(ids) - ruins), "registrosPorTotais": 0})
    nao = sum(1 for e in el if (e.get("chave") or "") not in {str(i[0]).split(" · ")[0] for i in itens if i[2] is not None})
    if nao:
        res["naoAchadosNaFonte"] = nao
    res["diagnostico"] = {"status": STATUS[:10], "eleicoes2026": [e.get("id") for e in e26], "candidatosPorCargo": {k: (None if v is None else len(v)) for k, v in fonte.items()},
                          "exemploNaoCasado": next(({"site": e.get("nomeCompleto"), "cargo": e.get("cargo")} for e in el
                                                    if fonte.get(e.get("cargo")) and not any(norm(c.get("nomeCompleto")) == norm(e.get("nomeCompleto"))
                                                                                             for c in fonte[e.get("cargo")])), None),
                          "exemploFonte": ({k: v for k, v in (next(iter(fonte.get("Governador") or []), {}) or {}).items()
                                            if k in ("nomeCompleto", "nomeUrna", "partido", "cargo", "descricaoTotalizacao", "totalDeBens")})}
    res["independencia"] = ("DivulgaCand do TSE: outro serviço do mesmo órgão (a coleta usa os arquivos de dados abertos do TSE) — "
                            "confirma os dados da candidatura, não é fonte independente do TSE")
    return res


def v_alems():
    de = J("deputados_estaduais_ms.json")
    rows = []
    for p in (1, 2):
        d = get("https://transparencia2.al.ms.gov.br/ceap/data", {"ano": de.get("ano"), "page": p, "perPage": 50})
        if not d:
            break
        rows += d.get("rows") or []
        if len(d.get("rows") or []) < 50:
            break
    of = {norm(x["deputado"]): brl(x["total"]) for x in rows}
    tokens = {norm(x["deputado"]): x.get("detalheToken") for x in rows}
    itens, por_notas = [], {}
    for v in de.get("vereadores") or []:
        k = norm(v["nome"])
        o = of.get(k)
        chave = k
        if o is None:
            cand = [x for x in of if k.split()[-1] in x]
            if len(cand) == 1:
                chave, o = cand[0], of.get(cand[0])
        itens.append((v["nome"], v["verbaIndenizatoria"].get(f"gastoPago{de.get('ano')}") or 0, o))
        # 14/12/2026 (Bloco 2): cada nota relida em /ceap/notas e casada uma a uma
        # (CNPJ + documento + data + valor), mesmo dedupe de 3 ordenações do coletor.
        token = tokens.get(chave)
        if not token or not (v.get("despesas") or []):
            continue
        vistas, fonte = set(), []
        for ordem in ("documento", "valor", "emissao"):
            pagina = 1
            while True:
                d2 = get("https://transparencia2.al.ms.gov.br/ceap/notas",
                         {"ano": de.get("ano"), "token": token, "sort": ordem, "dir": "asc",
                          "page": pagina, "perPage": 50})
                if not d2:
                    break
                for n in d2.get("rows") or []:
                    ck = tuple(str(n.get(x) or "") for x in ("documento", "comprovante", "valor", "emissao",
                                                             "lancamento", "fornecedor", "cpfCnpj", "mes", "categoria"))
                    if ck in vistas:
                        continue
                    vistas.add(ck)
                    em = str(n.get("emissao") or "")
                    fonte.append({"cnpj": n.get("cpfCnpj"), "doc": n.get("documento"),
                                  "data": f"{em[6:10]}-{em[3:5]}-{em[:2]}" if len(em) == 10 else em,
                                  "valor": brl(n.get("valor"))})
                if not d2.get("hasMore"):
                    break
                pagina += 1
            if o is None or abs(round(sum(x["valor"] for x in fonte), 2) - o) < 0.01:
                break
        if fonte:
            n_ok, dv, na, amb = casar_em_etapas(
                v.get("despesas") or [], fonte,
                lambda x: (_dig(x.get("cnpj")), str(x.get("nf") or "").strip(), str(x.get("data"))[:10]),
                lambda x: (_dig(x.get("cnpj")), str(x.get("doc") or "").strip(), str(x.get("data"))[:10]),
                lambda x: x.get("valor"), lambda x: x.get("valor"),
                ((lambda x: True, lambda x: (_dig(x.get("cnpj")), round(x.get("valor") or 0, 2), str(x.get("data"))[:10]),
                  lambda x: True, lambda x: (_dig(x.get("cnpj")), round(x.get("valor") or 0, 2), str(x.get("data"))[:10])),
                 (lambda x: True, lambda x: (_dig(x.get("cnpj")), str(x.get("nf") or "").strip(), round(x.get("valor") or 0, 2)),
                  lambda x: True, lambda x: (_dig(x.get("cnpj")), str(x.get("doc") or "").strip(), round(x.get("valor") or 0, 2)))))
            por_notas[v["nome"]] = (v.get("despesas") or [], n_ok, dv, na, amb)
    vs = de.get("vereadores") or []
    res = resultado(itens, "portal da ALEMS (/ceap/data e /ceap/notas): total do ano de cada deputado e cada nota",
                    "https://transparencia2.al.ms.gov.br/ceap",
                    granularidade="unidade", unidade="deputado estadual (total da CEAP no ano)", unidades_base=len(vs),
                    registros_base=sum(len(v.get("despesas") or []) for v in vs), registros_por_unidade=n_por(vs, "nome", "despesas"))
    if por_notas and res["resultado"] != "indisponivel":
        _um_a_um(res, "deputados-estaduais", por_notas, ("cnpj", "nf", "data", "valor"))
    return res


def _dig(t):
    return re.sub(r"\D", "", str(t or ""))


def casar(site, fonte, chave_s, chave_f, valor_s, valor_f):
    """Compara registro a registro, usando só o que a fonte já devolveu. Agrupa pela chave (documento, CNPJ, data…);
    numa chave presente nos dois lados, compara o conjunto de valores (ordenado): igual (R$ 1) → todos os registros dela
    contam como comparados um a um; diferente → divergência. Chave só no site = não achado na fonte (não conta, não diverge).
    Devolve (n_casados, divergencias[(chave, valores_site, valores_fonte)], n_nao_achados)."""
    import collections
    gs, gf = collections.defaultdict(list), collections.defaultdict(list)
    for x in site:
        gs[chave_s(x)].append(round(abs(valor_s(x) or 0), 2))
    for x in fonte:
        gf[chave_f(x)].append(round(abs(valor_f(x) or 0), 2))
    ok, div, nao = 0, [], 0
    for k, vs in gs.items():
        if k not in gf:
            nao += len(vs)
            continue
        a, b = sorted(vs), sorted(gf[k])
        if len(a) == len(b) and all(abs(x - y) <= 1 for x, y in zip(a, b)):
            ok += len(vs)
        else:
            div.append((k, a, b))
    return ok, div, nao


def casar_em_etapas(site, fonte, chave_s, chave_f, valor_s, valor_f, etapas=()):
    """Como casar(), e depois tenta de novo, em etapas, o que ficou sem par. Cada etapa = (filtro_site, chave_site,
    filtro_fonte, chave_fonte), com o valor dentro da chave, e usa só registros da fonte ainda livres. Numa etapa, a
    chave conta como conferida só se casar exatamente 1 registro do site com 1 da fonte; mais de um par possível →
    ambígua (não conta, não diverge). Chave primária None (documento ou data ausente) não agrupa: o registro vai
    direto para as etapas de resgate. Devolve (n_casados, divergencias, n_nao_achados, n_ambiguas)."""
    import collections
    gs, gf = collections.defaultdict(list), collections.defaultdict(list)
    pend, livres0 = [], []
    for x in site:
        k = chave_s(x)
        (pend if k is None else gs[k]).append(x)
    for x in fonte:
        k = chave_f(x)
        (livres0 if k is None else gf[k]).append(x)
    ok, div, amb = 0, [], 0
    for k, xs in gs.items():
        if k not in gf:
            pend += xs
            continue
        a, b = sorted(round(abs(valor_s(x) or 0), 2) for x in xs), sorted(round(abs(valor_f(x) or 0), 2) for x in gf[k])
        if len(a) == len(b) and all(abs(x - y) <= 1 for x, y in zip(a, b)):
            ok += len(xs)
        else:
            div.append((k, a, b))
    livres = livres0 + [x for k, xs in gf.items() if k not in gs for x in xs]
    for f_s, k_s, f_f, k_f in etapas:
        cs, cf = collections.defaultdict(list), collections.defaultdict(list)
        resto = []
        for x in pend:
            (cs[k_s(x)] if f_s(x) else resto).append(x)
        for i, x in enumerate(livres):
            if f_f(x):
                cf[k_f(x)].append(i)
        usados = set()
        for k, xs in cs.items():
            if not cf.get(k):
                resto += xs
            elif len(xs) == 1 and len(cf[k]) == 1:
                ok += 1
                usados.add(cf[k][0])
            else:
                amb += len(xs)
        pend, livres = resto, [x for i, x in enumerate(livres) if i not in usados]
    return ok, div, len(pend), amb


def _janela_unidades(base, digests_hoje, digest_atual):
    """Unidades (parlamentares) cujos registros foram todos comparados um a um num dia dos últimos 30 e não mudaram desde
    então (hash da unidade igual): {unidade: n}. As de hoje entram direto."""
    vale = {u: d["n"] for u, d in digests_hoje.items()}
    limite = (datetime.fromisoformat(AGORA) - __import__("datetime").timedelta(days=30)).isoformat()
    try:
        for l in open(HISTORICO, encoding="utf-8"):
            h = json.loads(l)
            if h.get("base") == base and h.get("em", "") >= limite and h.get("resultado") in ("confere", "mudou_na_fonte"):
                for u, d in (h.get("digestsUmAUm") or {}).items():
                    if u not in vale and d.get("hash") == digest_atual.get(u):
                        vale[u] = d["n"]
    except FileNotFoundError:
        pass
    return vale


def _hash_lista(xs, campos):
    return _hl.sha1(json.dumps(sorted(json.dumps([x.get(c) for c in campos], ensure_ascii=False) for x in xs)).encode()).hexdigest()[:16]


def _um_a_um(res, base, por_unidade, campos):
    """Grava no resultado os registros comparados um a um (com janela de 30 dias por hash da unidade) e mostra as
    divergências registro a registro. por_unidade: {unidade: (registros do site, n_casados, divergencias, n_nao_achados[, n_ambiguas])}."""
    digests, digest_atual, divs, nao, ambiguas = {}, {}, [], 0, 0
    for u, (regs, n_ok, dv, na, *amb) in por_unidade.items():
        ambiguas += sum(amb)
        digest_atual[u] = _hash_lista(regs, campos)
        if regs and n_ok == len(regs):
            digests[u] = {"n": n_ok, "hash": digest_atual[u]}
        divs += [{"item": f"{u} · {k}", "site": sum(a), "fonte": sum(b), "diferenca": round(sum(a) - sum(b), 2), "registro": True} for k, a, b in dv]
        nao += na
    vale = _janela_unidades(base, digests, digest_atual)
    casados_hoje = sum(x[1] for x in por_unidade.values())
    n = sum(vale.values()) + sum(x[1] for u, x in por_unidade.items() if u not in vale)
    res["registrosPorTotais"] = res.get("registrosAbrangidos")
    res["registrosConferidosUmAUm"] = min(n, res.get("registrosBase") or n)
    res["digestsUmAUm"] = digests
    res["naoAchadosNaFonte"] = nao
    if ambiguas:
        res["ambiguasNaFonte"] = ambiguas  # chave casou com mais de uma nota: não conta como conferida
    res["casadosHoje"] = casados_hoje
    if divs:
        res["divergentesRegistros"] = divs[:50]
        if res["resultado"] in ("confere", "mudou_na_fonte"):
            res["resultado"] = "diverge"
            res["divergentes"] = (res.get("divergentes") or []) + divs[:20]
    return res


def v_senado():
    s = J("senadores_ms.json")
    d = get(f"https://adm.senado.gov.br/adm-dadosabertos/api/v1/senadores/despesas_ceaps/{s.get('ano') or _hoje_cg().year}", timeout=180)
    itens = []
    for p in s.get("senadores") or []:
        f = round(sum(float(x.get("valorReembolsado") or 0) for x in d if str(x.get("codSenador")) == str(p["id"])), 2) if d else None
        itens.append((p["nome"], p.get("cotaGastaAno") or 0, f))
    ps = s.get("senadores") or []
    res = resultado(itens, "dados abertos do Senado (despesas_ceaps): soma do ano de cada senador de MS e cada reembolso", "https://adm.senado.gov.br/adm-dadosabertos/",
                    granularidade="unidade", unidade="senador (total da CEAPS no ano)", unidades_base=len(ps),
                    registros_base=sum(len(p.get("notasCeaps") or []) for p in ps), registros_por_unidade=n_por(ps, "nome", "notasCeaps"))
    if d and res["resultado"] != "indisponivel":  # cada reembolso, com a lista que já veio
        por = {}
        for p in ps:
            fonte = [x for x in d if str(x.get("codSenador")) == str(p["id"])]
            ok, dv, na = casar(p.get("notasCeaps") or [], fonte, lambda x: (_dig(x.get("cnpjCpf")), str(x.get("doc") or "").strip(), str(x.get("data"))[:10]),
                               lambda x: (_dig(x.get("cpfCnpj")), str(x.get("documento") or "").strip(), str(x.get("data"))[:10]),
                               lambda x: x.get("valor"), lambda x: x.get("valorReembolsado"))
            por[p["nome"]] = (p.get("notasCeaps") or [], ok, dv, na)
        _um_a_um(res, "senadores", por, ("cnpjCpf", "doc", "data", "valor"))
    ag = [{"item": p["nome"], **p["aguardandoFonte"]} for p in ps if p.get("aguardandoFonte")]
    if ag:  # valor que o Senado já soma no total mas ainda sem nota na lista: não conta como conferido, não derruba a base
        res["aguardandoFonte"] = ag
    return res


def _valor_chave(v):
    return round(abs(float(v or 0)), 2)


def _doc_valido(doc):
    return str(doc or "").strip().lower() not in ("", "s/n", "sn", "0", "none", "null", "-")


def _data_valida(data):
    return bool(re.match(r"\d{4}-\d{2}-\d{2}", str(data or "")))


def chave_primaria_site(x):
    """Chave completa da nota no site; sem nº de documento ou sem data, None (não agrupa — vai para o resgate).
    Agrupar pelo vazio juntava lançamentos mensais distintos (ex.: complementação de auxílio-moradia sem documento)
    numa chave só e gerava divergência falsa."""
    if not _doc_valido(x.get("doc")) or not _data_valida(x.get("data")):
        return None
    return (_dig(x.get("cnpjCpfFornecedor")), str(x.get("doc")).strip(), str(x.get("data"))[:10])


def chave_primaria_fonte(x):
    if not _doc_valido(x.get("numDocumento")) or not _data_valida(x.get("dataDocumento")):
        return None
    return (_dig(x.get("cnpjCpfFornecedor")), str(x.get("numDocumento")).strip(), str(x.get("dataDocumento"))[:10])


# notas da CEAP que não casam pela chave completa (CNPJ/CPF + nº + data), dentro do mesmo deputado:
ETAPAS_CAMARA = (
    # a API não informa a data da nota → nº da nota + valor + CNPJ/CPF
    (lambda x: "*" not in str(x.get("cnpjCpfFornecedor") or ""),
     lambda x: (_dig(x.get("cnpjCpfFornecedor")), str(x.get("doc") or "").strip(), _valor_chave(x.get("valor"))),
     lambda x: not x.get("dataDocumento"),
     lambda x: (_dig(x.get("cnpjCpfFornecedor")), str(x.get("numDocumento") or "").strip(), _valor_chave(x.get("valorLiquido")))),
    # o site não informa a data da nota → nº da nota + valor + CNPJ/CPF (a data da fonte não é ignorada quando o
    # site tem data: nesse caso a chave primária já comparou e data diferente não vira par no resgate)
    (lambda x: not _data_valida(x.get("data")) and _doc_valido(x.get("doc")) and "*" not in str(x.get("cnpjCpfFornecedor") or ""),
     lambda x: (_dig(x.get("cnpjCpfFornecedor")), str(x.get("doc") or "").strip(), _valor_chave(x.get("valor"))),
     lambda x: _doc_valido(x.get("numDocumento")),
     lambda x: (_dig(x.get("cnpjCpfFornecedor")), str(x.get("numDocumento") or "").strip(), _valor_chave(x.get("valorLiquido")))),
    # CPF mascarado no site (***.123.456-**) → 6 dígitos visíveis + nº da nota + valor (com ou sem data na API)
    (lambda x: "*" in str(x.get("cnpjCpfFornecedor") or "") and len(_dig(x.get("cnpjCpfFornecedor"))) == 6,
     lambda x: (_dig(x.get("cnpjCpfFornecedor")), str(x.get("doc") or "").strip(), _valor_chave(x.get("valor"))),
     lambda x: len(_dig(x.get("cnpjCpfFornecedor"))) == 11,
     lambda x: (_dig(x.get("cnpjCpfFornecedor"))[3:9], str(x.get("numDocumento") or "").strip(), _valor_chave(x.get("valorLiquido")))),
    # 25/12/2026 (dono): pessoa física sem nenhum dígito no site (***.***.***-**) → "pessoa física" + nº da nota + valor;
    # mais de um par possível continua ambíguo (não conferido), nunca divergência
    (lambda x: "*" in str(x.get("cnpjCpfFornecedor") or "") and not _dig(x.get("cnpjCpfFornecedor")),
     lambda x: ("PF", str(x.get("doc") or "").strip(), _valor_chave(x.get("valor"))),
     lambda x: len(_dig(x.get("cnpjCpfFornecedor"))) == 11,
     lambda x: ("PF", str(x.get("numDocumento") or "").strip(), _valor_chave(x.get("valorLiquido")))),
    # sem nº de documento dos dois lados, mas com data → CNPJ/CPF + data + valor
    (lambda x: not _doc_valido(x.get("doc")) and _data_valida(x.get("data")) and "*" not in str(x.get("cnpjCpfFornecedor") or ""),
     lambda x: (_dig(x.get("cnpjCpfFornecedor")), str(x.get("data"))[:10], _valor_chave(x.get("valor"))),
     lambda x: not _doc_valido(x.get("numDocumento")) and _data_valida(x.get("dataDocumento")),
     lambda x: (_dig(x.get("cnpjCpfFornecedor")), str(x.get("dataDocumento"))[:10], _valor_chave(x.get("valorLiquido")))),
    # sem documento ou sem data (ex.: complementação de auxílio-moradia mensal) → CNPJ/CPF + valor;
    # vários lançamentos iguais = vários pares possíveis → ambíguo, não conferido, nunca divergência
    (lambda x: (not _doc_valido(x.get("doc")) or not _data_valida(x.get("data"))) and "*" not in str(x.get("cnpjCpfFornecedor") or ""),
     lambda x: (_dig(x.get("cnpjCpfFornecedor")), _valor_chave(x.get("valor"))),
     lambda x: not _doc_valido(x.get("numDocumento")) or not _data_valida(x.get("dataDocumento")),
     lambda x: (_dig(x.get("cnpjCpfFornecedor")), _valor_chave(x.get("valorLiquido")))),
    # idem com CPF mascarado no site → 6 dígitos visíveis + valor
    (lambda x: (not _doc_valido(x.get("doc")) or not _data_valida(x.get("data")))
     and "*" in str(x.get("cnpjCpfFornecedor") or "") and len(_dig(x.get("cnpjCpfFornecedor"))) == 6,
     lambda x: (_dig(x.get("cnpjCpfFornecedor")), _valor_chave(x.get("valor"))),
     lambda x: (not _doc_valido(x.get("numDocumento")) or not _data_valida(x.get("dataDocumento")))
     and len(_dig(x.get("cnpjCpfFornecedor"))) == 11,
     lambda x: (_dig(x.get("cnpjCpfFornecedor"))[3:9], _valor_chave(x.get("valorLiquido")))),
    # idem com pessoa física sem nenhum dígito no site → "pessoa física" + valor (25/12/2026)
    (lambda x: (not _doc_valido(x.get("doc")) or not _data_valida(x.get("data")))
     and "*" in str(x.get("cnpjCpfFornecedor") or "") and not _dig(x.get("cnpjCpfFornecedor")),
     lambda x: ("PF", _valor_chave(x.get("valor"))),
     lambda x: (not _doc_valido(x.get("numDocumento")) or not _data_valida(x.get("dataDocumento")))
     and len(_dig(x.get("cnpjCpfFornecedor"))) == 11,
     lambda x: ("PF", _valor_chave(x.get("valorLiquido")))),
)


def problemas_na_fonte(todos, inv):
    """Notas que a própria fonte repete: mesmo nº, valor, CNPJ/CPF e data (no mesmo deputado), com códigos de documento
    diferentes — só nas despesas comuns e com nº preenchido. A data entra porque notas legítimas se repetem todo mês com
    o mesmo nº e valor (ex.: recibo de aluguel do escritório); nas passagens do SIGEPA, o mesmo bilhete tem várias linhas.
    Devolve (fonte sem essas notas, [{doc, valor, cnpj, codigos}], valor das cópias extras)."""
    grupos = {}
    for x in todos:
        if PASSAGEM.search(x.get("tipoDespesa") or ""):
            continue
        v = round((-1 if inv else 1) * float(x.get("valorLiquido") or 0), 2)
        doc = str(x.get("numDocumento") or "").strip()
        if not doc or doc.lower() in ("s/n", "sn", "0"):
            continue
        grupos.setdefault((_dig(x.get("cnpjCpfFornecedor")), doc, v, str(x.get("dataDocumento") or "")[:10]), []).append(x)
    probs, fora, extra = [], set(), 0.0
    for (cnpj, doc, v, dia), xs in grupos.items():
        cods = sorted({str(x.get("codDocumento")) for x in xs})
        if len(xs) > 1 and len(cods) == len(xs) and v and dia:
            probs.append({"doc": doc, "valor": v, "cnpj": cnpj, "data": dia, "codigos": cods})
            fora |= {id(x) for x in xs}
            extra += v * (len(xs) - 1)
    return [x for x in todos if id(x) not in fora], probs, round(extra, 2)


TENTATIVAS_CAMARA = 3  # 1 leitura + 2 novas tentativas antes de marcar "leitura incompleta"


def ler_camara_deputado(p, ano, ult, ler=None, espera=None):
    """Despesas do deputado na API da Câmara, mês a mês. Devolve (itens, ok, motivo).
    Regra de 03/12/2026 (aprovada pelo dono): só é "leitura incompleta" (não verificado, com o motivo) quando
      - falta página, ou houve erro HTTP ou tempo esgotado (get devolve None); ou
      - a API devolve zero itens ou R$ 0,00 para quem tem gastos no arquivo anual da Câmara no mesmo período.
    Antes de marcar, lê de novo até completar TENTATIVAS_CAMARA leituras. Número diferente mas plausível NÃO é leitura
    incompleta: continua sendo comparado e, se diferir, é divergência."""
    ler = ler or (lambda mes, pag: get(f"https://dadosabertos.camara.leg.br/api/v2/deputados/{p['id']}/despesas",
                                       {"ano": ano, "mes": mes, "itens": 100, "pagina": pag, "ordenarPor": "dataDocumento", "ordem": "ASC"}))
    espera = espera or time.sleep
    no_arquivo = sum(abs(x.get("valor") or 0) for x in p.get("despesas") or []
                     if not x.get("origem") and (x.get("mes") or int(str(x.get("data") or "0000-00")[5:7] or 0)) <= ult)
    motivo = None
    for t in range(TENTATIVAS_CAMARA):
        if t:
            espera(10 * t)
        todos, motivo = [], None
        for mes in range(1, ult + 1):
            pag = 1
            while True:
                r = ler(mes, pag)
                if r is None:
                    motivo = (f"tempo da conferência esgotado (mês {mes}, página {pag})" if PRAZO.get("esgotado")
                              else f"página {pag} do mês {mes} não veio (erro HTTP ou tempo esgotado)")
                    break
                todos += r.get("dados") or []
                if not any(l.get("rel") == "next" for l in r.get("links") or []):
                    break
                pag += 1
            if motivo:
                break
        if not motivo and no_arquivo > 0 and (not todos or not any(float(x.get("valorLiquido") or 0) for x in todos)):
            br = f"{no_arquivo:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            motivo = (f"a API devolveu {'zero itens' if not todos else 'R$ 0,00'} e o arquivo anual da Câmara tem "
                      f"R$ {br} de gastos no mesmo período")
        if not motivo:
            return todos, True, None
        if PRAZO.get("esgotado"):
            break
    return [], False, f"{motivo}; {t + 1} leitura(s)"


TENTATIVAS_TIPO_ZERADO = 3  # 1 leitura de todos + 2 novas leituras antes de marcar o tipo zerado como leitura incompleta


def _tipo(x):
    return " ".join(str(x or "").upper().strip().rstrip(".").split())


def tipos_zerados(deps, leituras, ult):
    """Regra de 09/12/2026 (aprovada pelo dono): tipo de despesa que o site tem (versão publicada, a da véspera) em pelo
    menos 2 deputados e que a API devolve com ZERO itens para TODOS os deputados lidos → leitura incompleta da API (não
    divergência). Devolve {tipo: nº de itens no site}. Número diferente mas plausível não entra aqui (continua divergência)."""
    lidos = [p for p in deps if (leituras.get(p["nome"]) or (None, False))[1]]
    if not lidos:
        return {}
    no_site, deps_tipo = {}, {}
    for p in lidos:
        for x in p.get("despesas") or []:
            if (x.get("mes") or int(str(x.get("data") or "0000-00")[5:7] or 0)) > ult:
                continue
            t = _tipo(x.get("categoria"))
            if t:
                no_site[t] = no_site.get(t, 0) + 1
                deps_tipo.setdefault(t, set()).add(p["nome"])
    na_api = {_tipo(x.get("tipoDespesa")) for p in lidos for x in leituras[p["nome"]][0]}
    return {t: n for t, n in sorted(no_site.items()) if len(deps_tipo[t]) >= 2 and t not in na_api}


def v_camara(ler_dep=None, espera=None):
    d = J("deputados_federais_ms.json")
    itens, por_notas, problemas = [], {}, []
    incompletas = []
    espera = espera or time.sleep
    deps = d.get("deputados") or []
    # mês a mês, ordenado pela data: no ano inteiro a paginação repete, pula ou perde notas (com ou sem ordenação)
    ult = 12 if int(d.get("ano") or 0) < _hoje_cg().year else _hoje_cg().month
    ler_dep = ler_dep or (lambda p: ler_camara_deputado(p, d.get("ano"), ult))
    leituras = {p["nome"]: ler_dep(p) for p in deps}
    zerados = tipos_zerados(deps, leituras, ult)
    for t in range(1, TENTATIVAS_TIPO_ZERADO):  # regra de 09/12/2026: tenta de novo (2 vezes) antes de marcar
        if not zerados or PRAZO.get("esgotado"):
            break
        print(f"    tipo(s) de despesa com zero itens na API para todos os deputados: {', '.join(zerados)} — nova leitura ({t + 1}/{TENTATIVAS_TIPO_ZERADO})")
        espera(60 * t)
        leituras = {p["nome"]: ler_dep(p) for p in deps}
        zerados = tipos_zerados(deps, leituras, ult)
    motivo_tipo = None
    if zerados:
        motivo_tipo = ("a API da Câmara não devolveu nenhum item de " + "; ".join(f"{t.lower()} (o site tem {n} na versão publicada)"
                                                                                  for t, n in zerados.items())
                       + f" para nenhum dos deputados; {TENTATIVAS_TIPO_ZERADO} leituras")
    for p in deps:
        todos, ok, motivo = leituras[p["nome"]]
        if ok and motivo_tipo:  # regra de 09/12/2026: tipo inteiro zerado para todos = leitura incompleta (não verificado)
            ok, motivo = False, motivo_tipo
        if not ok:  # regra de 03/12/2026: leitura incompleta = não verificado, com o motivo (não é divergência)
            incompletas.append({"deputado": p["nome"], "motivo": motivo})
            itens.append((p["nome"], p.get("cotaGastaAno") or 0, None))
            continue
        # a inversão do sinal é detectada sobre todas as despesas do deputado (uma página só de passagens engana)
        comuns = [x for x in todos if not PASSAGEM.search(x.get("tipoDespesa") or "") and float(x.get("valorDocumento") or 0) > 0]
        inv = bool(comuns) and sum(1 for x in comuns if float(x.get("valorLiquido") or 0) < 0) > len(comuns) / 2
        tot = sum((float(x.get("valorLiquido") or 0) if PASSAGEM.search(x.get("tipoDespesa") or "") else (-1 if inv else 1) * float(x.get("valorLiquido") or 0)) for x in todos)
        # problema na fonte (a mesma nota repetida com outro código): fora da comparação um a um; do total da fonte sai
        # só a cópia que o site não tem (quando o próprio arquivo da Câmara traz as duas, o site soma as duas, como a fonte)
        fonte_ok, probs, _extra = problemas_na_fonte(todos, inv) if ok else (todos, [], 0.0)
        chave_site = lambda x: (_dig(x.get("cnpjCpfFornecedor")), str(x.get("doc") or "").strip(), round(x.get("valor") or 0, 2), str(x.get("data") or "")[:10])
        no_site = {}
        for x in p.get("despesas") or []:
            no_site[chave_site(x)] = no_site.get(chave_site(x), 0) + 1
        extra = 0.0
        for c in probs:
            c["copiasNoSite"] = no_site.get((c["cnpj"], c["doc"], c["valor"], c["data"]), 0)
            extra += c["valor"] * max(0, len(c["codigos"]) - c["copiasNoSite"])
        itens.append((p["nome"], p.get("cotaGastaAno") or 0, round(tot - extra, 2)))
        if ok:  # cada nota, com a lista que já veio
            chaves_prob = {(c["cnpj"], c["doc"], c["valor"], c["data"]) for c in probs}
            site_ok = [x for x in p.get("despesas") or [] if chave_site(x) not in chaves_prob]
            problemas += [{**c, "deputado": p["nome"]} for c in probs]
            n_ok, dv, na, amb = casar_em_etapas(
                site_ok, fonte_ok, chave_primaria_site, chave_primaria_fonte,
                lambda x: x.get("valor"), lambda x: x.get("valorLiquido"), ETAPAS_CAMARA)
            por_notas[p["nome"]] = (p.get("despesas") or [], n_ok, dv, na, amb)
    ps = d.get("deputados") or []
    res = resultado(itens, "API da Câmara: soma do valor líquido do ano de cada deputado federal de MS e cada nota", "https://dadosabertos.camara.leg.br/",
                    granularidade="unidade", unidade="deputado federal (total da CEAP no ano)", unidades_base=len(ps),
                    registros_base=sum(len(p.get("despesas") or []) for p in ps), registros_por_unidade=n_por(ps, "nome", "despesas"))
    if por_notas and res["resultado"] != "indisponivel":
        _um_a_um(res, "deputados", por_notas, ("cnpjCpfFornecedor", "doc", "data", "valor"))
    res["leiturasIncompletas"] = incompletas  # mostradas no ICP (e contadas nos últimos 14 dias)
    if zerados:
        res["tiposZerados"] = zerados
    if motivo_tipo and len(incompletas) == len(deps):  # a nota vira o motivo visível da tentativa (ultimaTentativaMotivo)
        res["nota"] = f"leitura incompleta da API da Câmara (nenhum deputado verificado): {motivo_tipo}"
    elif incompletas:
        res["nota"] = (res.get("nota") or "") + (f" {len(incompletas)} deputado(s) não verificado(s) nesta conferência: leitura incompleta da "
                                                  "API da Câmara (" + "; ".join(f"{x['deputado']}: {x['motivo']}" for x in incompletas) + ").")
    if problemas:  # não contam como conferidas e não derrubam a base
        res["problemasNaFonte"] = problemas
        res["nota"] = (res.get("nota") or "") + f" {len(problemas)} nota(s) com problema na fonte (a Câmara repete a mesma nota com outro código): não conferidas."
    return res


def v_siconfi():
    """ICMS do Estado mês a mês no Siconfi (RREO Anexo 3). Cada RREO traz os 12 meses até o bimestre; para cobrir a série
    inteira do site, consulta o bimestre mais recente e o 6º bimestre de cada ano anterior que a série tem."""
    r = J("receitas.json")
    e = (r.get("entes") or {}).get("estado") or {}
    ult, meses = e.get("ultimoMes"), e.get("meses") or {}
    if not ult:
        return resultado([("ICMS", 0, None)], "Siconfi RREO Anexo 3", "https://siconfi.tesouro.gov.br/")
    ano, mes = int(ult[:4]), int(ult[5:7])
    periodos = [(ano, (mes + 1) // 2, mes)] + [(a, 6, 12) for a in sorted({int(k[:4]) for k in meses}) if a < ano]
    fonte = {}
    for a, bim, mfim in periodos:
        d = get("https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rreo", {"an_exercicio": a, "nr_periodo": bim, "co_tipo_demonstrativo": "RREO",
                                                                             "no_anexo": "RREO-Anexo 03", "id_ente": 50}, timeout=180)
        if not d:
            continue
        icms = {x["coluna"]: x["valor"] for x in d.get("items") or [] if x["conta"].strip().upper() == "ICMS"}
        for k in range(12):
            col = "<MR>" if k == 0 else f"<MR-{k}>"
            y, m_ = a, mfim - k
            while m_ <= 0:
                m_ += 12
                y -= 1
            if col in icms:
                fonte.setdefault(f"{y}-{m_:02d}", icms[col])  # o RREO mais recente vence (vem primeiro)
    itens = [(f"ICMS {k}", meses[k].get("icms"), fonte.get(k)) for k in sorted(meses) if meses[k].get("icms") is not None]
    nm = len(meses)
    res = resultado(itens or [("ICMS", 0, None)], f"Siconfi RREO Anexo 3 ({', '.join(f'{a}/{b}º bim' for a, b, _ in periodos)}): ICMS mês a mês",
                     "https://siconfi.tesouro.gov.br/", granularidade="unidade", unidade="mês do ICMS do Estado", unidades_base=nm, registros_base=nm,
                     selecao="todos os meses da série do site (RREO do bimestre mais recente + 6º bimestre dos anos anteriores); "
                             "demais impostos e Campo Grande não conferidos")
    if res["resultado"] != "indisponivel":  # cada mês é um registro da base, comparado um a um
        div = {x["item"] for x in res.get("divergentes") or []}
        res["registrosConferidosUmAUm"] = sum(1 for i in itens if i[2] is not None and i[0] not in div)
        res["registrosPorTotais"] = 0
    return res


FOLHA_GOV = "https://gw.sgi.ms.gov.br/d0125/transpfolhadepagamento/v1/servidores"
TCE_PESSOAS = "https://sip-barramento.tce.ms.gov.br/barramento/api/Transparencia/GestaoPessoas"


# órgãos que a API não aceita como filtro (404), mas que vêm dentro do filtro do órgão-pai (verificado em 19/11/2026:
# as quantidades batem com a folha completa)
ORGAO_PAI = {"PMMS": "SEJUSP", "DGPC": "SEJUSP", "CBMMS": "SEJUSP", "GOVERNADORIA": "SEGOV"}


def _folha_filtro(filtro, mes):
    """Consulta nova à folha do Estado com o filtro de órgão (a coleta lê a folha inteira de uma vez): todos os registros
    devolvidos (o filtro do órgão-pai traz também os órgãos dele), "sem_filtro" (404) ou None."""
    import coletar_governo_ms as g
    mm, aa = mes.split("/")
    out, pag = [], 1
    while True:
        try:  # rede caiu nesta consulta: o órgão fica "não obtido" (nunca derruba a conferência inteira)
            r = g.requisitar(FOLHA_GOV, {"anoexercicio": int(aa), "mescompetencia": int(mm), "tipoFolha": 1, "orgao": filtro,
                                         "pageno": pag, "pagesize": 20000, "exportarcsv": "false"}, 600)
            j = r.json()
        except Exception:
            return None
        if (j.get("status") or {}).get("code") == 404 or r.status_code == 404:
            return "sem_filtro"
        if r.status_code != 200 or (j.get("status") or {}).get("code") != 200:
            return None
        out += j.get("data") or []
        if len(j.get("data") or []) < 20000:
            return out
        pag += 1


def _amostra_governo(folha, n=100):
    """Amostra estratificada por órgão (semente = data) de contracheques do Governo, cada um consultado de novo pelo nome
    dentro do órgão: remuneração fixa, eventuais e valor após deduções da mesma matrícula. Devolve (itens, hashes)."""
    import coletar_governo_ms as g
    from concurrent.futures import ThreadPoolExecutor
    gov = [p for p in folha if p.get("orgaoId") == "governo" and p.get("matricula")]
    if not gov:
        return [], {}
    random.seed(_hoje_cg().toordinal())
    por = {}
    for p in sorted(gov, key=lambda p: (p.get("orgaoSigla") or "", p["matricula"])):
        por.setdefault(p.get("orgaoSigla"), []).append(p)
    cota = {o: n * len(v) / len(gov) for o, v in por.items()}
    alvo = {o: int(c) for o, c in cota.items()}
    for o in sorted(cota, key=lambda o: -(cota[o] - alvo[o]))[: n - sum(alvo.values())]:
        alvo[o] += 1
    escolhidos = [x for o in sorted(por) for x in random.sample(por[o], alvo[o])]

    def consulta(p):
        try:
            return _consulta(p)
        except Exception:  # rede: o contracheque fica "não obtido"
            return p, None

    def _consulta(p):
        mm, aa = p["mes"].split("/")
        prm = {"anoexercicio": int(aa), "mescompetencia": int(mm), "tipoFolha": 1, "nome": p["nome"].upper(), "pageno": 1, "pagesize": 50,
               "exportarcsv": "false"}
        if p["orgaoSigla"] not in ORGAO_PAI:  # PMMS, DGPC, CBMMS e Governadoria: a API não aceita o órgão como filtro → só o nome
            prm["orgao"] = p["orgaoSigla"]
        r = g.requisitar(FOLHA_GOV, prm, 120)
        try:
            d = [x for x in r.json().get("data") or [] if str(x.get("matricula")) == str(p["matricula"])]
        except ValueError:
            d = None
        return p, (d[0] if d else None) if d is not None else None
    itens, hashes = [], {}
    with ThreadPoolExecutor(4) as ex:  # no máximo 4 consultas ao mesmo tempo no gateway do Estado
        for p, x in ex.map(consulta, escolhidos):
            k = f"{p['orgaoSigla']}:{p['matricula']}"
            fonte = None if x is None else round((x.get("remuneracaoFixa") or 0) + (x.get("remuneracoesEventuais") or 0), 2)
            itens.append((f"contracheque {k}: bruto", p["bruto"], fonte))
            itens.append((f"contracheque {k}: líquido", p["liquido"], None if x is None else round(x.get("remuneracaoAposDeducoes") or 0, 2)))
            if x is not None and abs(fonte - p["bruto"]) <= 1 and abs((x.get("remuneracaoAposDeducoes") or 0) - p["liquido"]) <= 1:
                hashes[k] = hash_registro({"m": p["matricula"], "b": p["bruto"], "l": p["liquido"]})
    return itens, hashes


def _hash_orgao(f_gov, sigla):
    """Hash de todos os contracheques do órgão na folha (matrícula, bruto, líquido), em ordem: muda se qualquer um mudar."""
    linhas = sorted((m, round(p["bruto"], 2), round(p["liquido"], 2)) for (sg, m), p in f_gov.items() if sg == sigla)
    return _hl.sha1(json.dumps(linhas).encode()).hexdigest()[:16]


def _contracheques_conferidos(hoje, f_gov=None, digests_hoje=None):
    """Contracheques comparados um a um que ainda valem: os de hoje; os das amostras dos últimos 30 dias cujo hash é igual
    ao do contracheque na folha atual; e os órgãos inteiros comparados nos últimos 30 dias cujo hash de órgão não mudou."""
    f_gov = f_gov or {}
    validos = set(hoje)
    atual = {f"{sg}:{m}": hash_registro({"m": m, "b": p["bruto"], "l": p["liquido"]}) for (sg, m), p in f_gov.items()}
    limite = (datetime.fromisoformat(AGORA) - __import__("datetime").timedelta(days=30)).isoformat()
    try:
        for l in open(HISTORICO, encoding="utf-8"):
            h = json.loads(l)
            if h.get("base") != "supersalarios" or h.get("em", "") < limite or h.get("resultado") not in ("confere", "mudou_na_fonte"):
                continue
            validos |= {k for k, x in ((h.get("amostraContracheques") or {}).get("hashes") or {}).items() if atual.get(k) == x}
            for org, dg in (h.get("digestsUmAUm") or {}).items():
                sg = org.replace("Governo MS — ", "")
                if (digests_hoje or {}).get(org) is None and dg.get("hash") == _hash_orgao(f_gov, sg):
                    validos |= {f"{s_}:{m}" for (s_, m) in f_gov if s_ == sg}
    except FileNotFoundError:
        pass
    return {k for k in validos if k in atual or k.startswith("TCE:")}


def rgf_executivo(ss):
    """Segundo nível, FONTE INDEPENDENTE (Tesouro Nacional — Siconfi, RGF Anexo 1 do Poder Executivo de MS): a média mensal
    dos últimos 12 meses do RGF mais recente contra a folha do mês no site, para ativos (vencimentos, vantagens e outras
    despesas variáveis) e para aposentados e pensionistas (aposentadorias, reserva e reformas + pensões). Agregado,
    tolerância de 10%, diferença em % visível. Não conta registro conferido. O RGF anual inclui 13º e férias: a média
    mensal tende a ficar acima de um mês comum."""
    org = {o["orgao"]: o for o in ss.get("orgaos") or []}
    at, ina = org.get("Governo do Estado — ativos"), org.get("Governo do Estado — aposentados e pensionistas")
    if not at or not ina:
        return None
    ano = int(at["mes"].split("/")[1])
    d, per = None, None
    for a_, q in ((ano, 3), (ano, 2), (ano, 1), (ano - 1, 3)):
        d = get("https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rgf", {"an_exercicio": a_, "in_periodicidade": "Q", "nr_periodo": q,
                "co_tipo_demonstrativo": "RGF", "no_anexo": "RGF-Anexo 01", "co_esfera": "E", "co_poder": "E", "id_ente": 50}, timeout=120)
        if d and d.get("items"):
            per = f"{q}º quadrimestre de {a_}"
            break
    if not per:
        return {"resultado": "indisponivel", "em": AGORA, "fonte": "Tesouro Nacional — Siconfi, RGF Anexo 1 (Poder Executivo de MS)"}
    tot = {x["conta"].strip(): x["valor"] for x in d["items"] if x["coluna"].startswith("TOTAL (ÚLTIMOS 12 MESES)")}
    venc = tot.get("Vencimentos, Vantagens e Outras Despesas Variáveis")
    inat = (tot.get("Aposentadorias, Reserva e Reformas") or 0) + (tot.get("Pensões") or 0)
    linhas = []
    for rot, site, rgf in (("ativos", (at.get("totalBase") or 0) + (at.get("totalOutras") or 0), venc),
                           ("aposentados e pensionistas", (ina.get("totalBase") or 0) + (ina.get("totalOutras") or 0), inat)):
        if not rgf:
            continue
        media = rgf / 12
        dif = 100 * (site - media) / media
        linhas.append({"grupo": rot, "site": round(site, 2), "rgfMediaMensal": round(media, 2), "diferencaPct": round(dif, 1),
                       "resultado": "confere" if abs(dif) <= 10 else "diverge"})
    return {"resultado": "confere" if linhas and all(l["resultado"] == "confere" for l in linhas) else "diverge" if linhas else "indisponivel",
            "em": AGORA, "periodo": per, "mesFolha": at["mes"], "tolerancia": 10, "linhas": linhas, "agregado": True,
            "fonte": "Tesouro Nacional — Siconfi, RGF Anexo 1 (Poder Executivo de MS)", "fonteUrl": "https://siconfi.tesouro.gov.br/",
            "nota": "fonte independente, só no agregado do Poder Executivo; não conta contracheque conferido"}


def v_tjms():
    """Supersalários na fonte, órgão por órgão, no mês publicado:
      TJMS e TRT24  DadosJusBr (contracheques enviados ao CNJ): nº de magistrados e soma do salário-base
      Governo       39 órgãos — consulta nova à folha do Estado filtrada por órgão: nº de pessoas e total bruto
      TCE-MS        servidores — consulta nova ao portal do TCE: nº de pessoas, salário-base e outras verbas
    mais uma amostra estratificada diária de 100 contracheques do Governo (semente = data), um a um.
    Não conferidos: TCE-MS conselheiros e procuradores (só PDF) e Câmara de CG (60 maiores)."""
    from concurrent.futures import ThreadPoolExecutor
    ss = J("supersalarios.json")
    org = (ss.get("orgaos") or []) + (ss.get("orgaosGoverno") or [])
    unidades = [o for o in org if not o["orgao"].startswith("Governo do Estado")]  # as 2 linhas de resumo não são órgãos
    itens, por = [], {}
    for oid, pref in (("tjms", "TJMS"), ("trt24", "TRT24")):
        o = next((x for x in ss.get("orgaos") or [] if x.get("orgao", "").startswith(pref)), None)
        if not o:
            continue
        if "Anexo I" in (o.get("fonte") or ""):
            # folha do próprio TJMS (pedido do dono, 28/12/2026): o portal não abre fora do Brasil e o arquivo foi baixado à mão,
            # então não há releitura automática → não verificado (fonte None), nunca conferido com o próprio arquivo
            itens += [(f"{pref}: magistrados (folha do próprio TJMS, não relida fora do Brasil)", o["pessoas"], None),
                      (f"{pref}: salário-base total (folha do próprio TJMS, não relida fora do Brasil)", o["totalBase"], None)]
            por[o["orgao"]] = (o.get("pessoas") or 0, False)
            continue
        m, a = o["mes"].split("/")
        d = get(f"https://api.dadosjusbr.org/v2/dados/{oid}/{int(a)}/{int(m)}")
        s = ((d or {}).get("sumarios") or {}).get("membros_ativos") or {}
        itens += [(f"{pref}: magistrados", o["pessoas"], s.get("quantidade"), 0),
                  (f"{pref}: salário-base total", o["totalBase"], (s.get("remuneracao_base") or {}).get("total"))]
        por[o["orgao"]] = (o.get("pessoas") or 0, s.get("quantidade") is not None)
    gov = ss.get("orgaosGoverno") or []
    # folha completa da coleta (fora do Git): cada matrícula que a fonte devolver é comparada um a um
    folha = []
    try:
        import gzip
        arq = Path(__file__).parent.parent / "folha_completa" / "folha_supersalarios.jsonl.gz"
        if arq.exists():
            folha = [json.loads(l) for l in gzip.open(arq, "rt", encoding="utf-8") if l.strip()]
    except Exception as e:
        print(f"  ⚠️ folha completa: {type(e).__name__}: {e}")
    f_gov = {(p.get("orgaoSigla"), str(p.get("matricula"))): p for p in folha if p.get("orgaoId") == "governo" and p.get("matricula")}
    f_tce = {str(p.get("matricula")): p for p in folha if p.get("orgaoId") == "tce" and "servidores" in (p.get("orgao") or "") and p.get("matricula")}
    casados, digests, so_na_fonte = set(), {}, 0

    def compara(chave, p, campos, rotulo):
        """campos: [(nome, valor no site, valor na fonte)]; bate tudo (R$ 1) → comparado um a um; senão vira divergência."""
        ruins = [(c, a, b) for c, a, b in campos if abs((a or 0) - (b or 0)) > 1]
        if not ruins:
            casados.add(chave)
        for c, a, b in ruins:
            itens.append((f"contracheque {rotulo}: {c}", round(a or 0, 2), round(b or 0, 2)))

    # uma consulta por filtro: o órgão-pai (SEJUSP, SEGOV) traz também os órgãos dele
    filtros = sorted({ORGAO_PAI.get(o["sigla"], o["sigla"]) for o in gov})
    mes_gov = gov[0]["mes"] if gov else None
    with ThreadPoolExecutor(4) as ex:  # no máximo 4 consultas ao mesmo tempo no gateway do Estado
        respostas = dict(zip(filtros, ex.map(lambda f: _folha_filtro(f, mes_gov), filtros)))
    if True:
        sem_filtro = []
        for o in gov:
            r_ = respostas.get(ORGAO_PAI.get(o["sigla"], o["sigla"]))
            lst = r_ if not isinstance(r_, list) else [x for x in r_ if (x.get("orgao") or "").strip() == o["sigla"]]
            if lst == "sem_filtro":
                sem_filtro.append(o["sigla"])
                lst = None
            fonte_n = None if lst is None else len(lst)
            fonte_b = None if lst is None else round(sum((x.get("remuneracaoFixa") or 0) + (x.get("remuneracoesEventuais") or 0) for x in lst), 2)
            if lst and f_gov:
                antes = len(casados)
                for x in lst:
                    k = (o["sigla"], str(x.get("matricula")))
                    p_ = f_gov.get(k)
                    if not p_:
                        so_na_fonte += 1
                        continue
                    compara(f"{k[0]}:{k[1]}", p_, [("bruto", p_["bruto"], (x.get("remuneracaoFixa") or 0) + (x.get("remuneracoesEventuais") or 0)),
                                                  ("eventuais", p_.get("outras"), x.get("remuneracoesEventuais")),
                                                  ("líquido", p_["liquido"], x.get("remuneracaoAposDeducoes"))], f"{k[0]}:{k[1]}")
                if len(casados) - antes == o["pessoas"]:  # órgão inteiro bateu: guarda o resumo (hash) para a janela de 30 dias
                    digests[o["orgao"]] = {"n": o["pessoas"], "hash": _hash_orgao(f_gov, o["sigla"])}
            itens += [(f"{o['orgao']}: pessoas", o["pessoas"], fonte_n, 0),
                      (f"{o['orgao']}: total bruto", round((o.get("totalBase") or 0) + (o.get("totalOutras") or 0), 2), fonte_b)]
            por[o["orgao"]] = (o.get("pessoas") or 0, lst is not None)
    t = next((x for x in ss.get("orgaos") or [] if x.get("orgao") == "TCE-MS — servidores"), None)
    if t:
        m, a = t["mes"].split("/")

        def lista(ep):
            out, pg = [], 0
            while True:
                r = get(f"{TCE_PESSOAS}/{ep}", {"ano": int(a), "mes": int(m), "pageNumber": pg, "pageSize": 500}, timeout=120)
                if r is None:
                    return None
                out += r.get("items") or []
                pg += 1
                if pg >= (r.get("totalPages") or 0):
                    return out
        rem, op = lista("Remuneracao"), lista("OutroPagamento")
        mats = {x.get("matricula") for x in rem or []}
        itens += [("TCE-MS servidores: pessoas", t["pessoas"], None if rem is None else len(rem), 0),
                  ("TCE-MS servidores: salário-base total", t["totalBase"], None if rem is None else round(sum(x.get("totalVencimentosRemuneracao") or 0 for x in rem), 2)),
                  ("TCE-MS servidores: outras verbas", t["totalOutras"], None if rem is None or op is None else
                   round(sum(x.get("totalVencimentoOutrosPagamentos") or 0 for x in op if x.get("matricula") in mats), 2))]
        por[t["orgao"]] = (t.get("pessoas") or 0, rem is not None)
        if rem and f_tce:
            outros = {x.get("matricula"): x for x in op or []}
            for x in rem:
                p_ = f_tce.get(str(x.get("matricula")))
                if not p_:
                    so_na_fonte += 1
                    continue
                o_ = outros.get(x.get("matricula")) or {}
                compara(f"TCE:{x.get('matricula')}", p_, [("salário-base", p_["base"], x.get("totalVencimentosRemuneracao")),
                                                        ("outras verbas", p_["outras"], o_.get("totalVencimentoOutrosPagamentos") if op is not None else p_["outras"]),
                                                        ("líquido", p_["liquido"], (x.get("totalCalculadoRemuneracao") or 0) + (o_.get("totalCalculadoOutrosPagamentos") or 0))],
                        f"TCE:{x.get('matricula')}")
    # amostra diária de contracheques (folha completa da coleta, quando disponível)
    hashes = {}
    try:
        if folha:
            am, hashes = _amostra_governo(folha)
            itens += am
    except Exception as e:
        print(f"  ⚠️ amostra de contracheques: {type(e).__name__}: {e}")
    if not itens:
        return resultado([("supersalários", 0, None)], "DadosJusBr, folha do Estado e portal do TCE-MS", "https://www.transparencia.ms.gov.br/")
    res = resultado(itens, "órgão por órgão no mês publicado: TJMS e TRT24 no DadosJusBr; os 39 órgãos do Governo numa consulta nova à folha do "
                    "Estado filtrada por órgão (pessoas e total bruto); TCE-MS (servidores) numa consulta nova ao portal do TCE; mais 100 "
                    "contracheques do Governo sorteados por dia (semente = data), um a um", "https://www.transparencia.ms.gov.br/",
                    granularidade="unidade", unidade="órgão no mês publicado (pessoas e totais da folha)", unidades_base=len(unidades),
                    registros_base=ss.get("totalPessoas"), selecao="todos os órgãos da folha (PMMS, DGPC e CBMMS pelo filtro do órgão-pai SEJUSP; "
                    "Governadoria pelo SEGOV), menos TCE-MS conselheiros e procuradores (contracheque só em PDF) e Câmara de CG (60 maiores); "
                    "amostra diária de 100 contracheques do Governo (os 4 órgãos sem filtro próprio buscados pelo nome)")
    if sem_filtro:
        res["nota"] = ((res.get("nota") or "") + f" Não conferidos: {', '.join(sem_filtro)} — a API do Estado não aceita esses órgãos como "
                       "filtro da folha (resposta 404), e somar a folha inteira seria repetir o caminho da coleta.").strip()
        res["semFiltro"] = sem_filtro
    if res["resultado"] in ("confere", "diverge", "mudou_na_fonte"):
        # unidades = órgãos cujo total foi conferido; registros = SÓ os contracheques comparados um a um (amostras diárias
        # dos últimos 30 dias cujo contracheque não mudou desde então — mesmo hash). Total que bate não conta registro.
        ok = [k for k, (_, obtido) in por.items() if obtido]
        um_a_um = _contracheques_conferidos(set(hashes) | casados, f_gov, digests)
        res.update({"unidadesConferidas": len(ok), "idsConferidos": ok, "registrosAbrangidos": len(um_a_um),
                    "totaisDeOrgaoConferidos": {"orgaos": len(ok), "contrachequesNessesOrgaos": sum(por[k][0] for k in ok)},
                    "registrosConferidosUmAUm": len(um_a_um), "registrosPorTotais": sum(por[k][0] for k in ok), "digestsUmAUm": digests,
                    "soNaFonte": so_na_fonte})
        res["amostraContracheques"] = {"sorteados": sum(1 for i in itens if str(i[0]).startswith("contracheque") and i[0].endswith("bruto")),
                                       "conferidos": len(hashes), "hashes": hashes}
    res["independencia"] = ("mesma fonte da coleta (folha do Estado, portal do TCE-MS e DadosJusBr), por outra consulta: confirma a leitura, "
                            "não é fonte independente")
    try:
        res["fonteIndependente"] = rgf_executivo(ss)
    except Exception as e:
        res["fonteIndependente"] = {"resultado": "indisponivel", "em": AGORA, "nota": f"erro: {type(e).__name__}"}
    return res


def com_hashes(res, base, ids_ok):
    """Grava o hash, no momento da conferência, de cada registro que bateu com a fonte (janela de 30 dias com hash)."""
    regs = registros_por_id(base) or {}
    res["hashes"] = {i: hash_registro(regs[i], base) for i in sorted(ids_ok) if i in regs}
    return res


def ja_conferidos_na_janela(base, dias=30):
    """{id: data} dos registros que bateram com a fonte numa conferência dos últimos `dias` e não mudaram desde então
    (hash igual), com a data da conferência mais recente."""
    atuais = hashes_atuais(base) or {}
    limite = (datetime.fromisoformat(AGORA) - __import__("datetime").timedelta(days=dias)).isoformat()
    valem = {}  # id → data da conferência mais recente que ainda vale
    try:
        for l in open(HISTORICO, encoding="utf-8"):
            h = json.loads(l)
            if h.get("base") == base and h.get("em", "") >= limite:
                for i, x in (h.get("hashes") or {}).items():
                    if atuais.get(i) == x and h["em"] > valem.get(i, ""):
                        valem[i] = h["em"]
    except FileNotFoundError:
        pass
    return valem


def v_pncp(arquivo, chave_lista, rotulo, base, n=8):
    """PNCP: valor homologado (ou estimado) de cada contratação na consulta pública. n = tamanho da amostra sorteada
    (semente = data); n=None = todas as contratações da base."""
    from concurrent.futures import ThreadPoolExecutor
    d = J(arquivo)
    lst = d.get(chave_lista) if chave_lista else None
    if lst is None:
        lst = (d.get("pncp") or {}).get("lista") or []
    random.seed(_hoje_cg().toordinal())
    if n is None:
        escolhidos = lst
    else:  # amostra diária (semente = data): primeiro o que ainda não vale na janela de 30 dias (novo, alterado ou nunca sorteado)
        valem = ja_conferidos_na_janela(base)
        faltam = [x for x in lst if str(x.get("id")) not in valem]
        resto = [x for x in lst if str(x.get("id")) in valem]
        escolhidos = random.sample(faltam, min(n, len(faltam)))
        resto.sort(key=lambda x: (valem[str(x.get("id"))], random.random()))  # depois, renova as conferências mais antigas
        escolhidos += resto[:max(0, n - len(escolhidos))]

    def consulta(x):
        try:
            cnpj, ano, seq = x["link"].split("/editais/")[1].split("/")[:3]
        except Exception:
            return None
        c = get(f"https://pncp.gov.br/api/consulta/v1/orgaos/{cnpj}/compras/{ano}/{seq}", tent=3, timeout=60)
        f = (c.get("valorTotalHomologado") or c.get("valorTotalEstimado")) if c else None
        return (x.get("id") or x["link"].split("/editais/")[1], x["valor"], f)  # identificador PNCP: não repete a mesma contratação
    with ThreadPoolExecutor(2) as ex:  # no máximo 2 consultas ao mesmo tempo no PNCP (responde 429; o Retry-After é respeitado em get())
        itens = [i for i in ex.map(consulta, escolhidos) if i]
    todas = n is None
    res = resultado(itens, f"PNCP: {'todas as ' + str(len(itens)) if todas else str(len(itens))} {rotulo}{'' if todas else ' sorteadas'}, valor de cada uma na consulta pública",
                    "https://pncp.gov.br/", granularidade="registro", unidade="contratação (nº de controle PNCP)", unidades_base=len(lst), registros_base=len(lst),
                    selecao="todas as contratações da base (reconsulta total)" if todas else
                    f"amostra de {n} por dia (semente = data), sorteada primeiro entre as que ainda não valem na janela de 30 dias")
    res = com_hashes(res, base, {str(i[0]) for i in itens if i[2] is not None and abs(i[1] - i[2]) <= 1})
    res["independencia"] = "reconsulta na mesma fonte (PNCP) — confirma a leitura, não é fonte independente"
    return res


CAM = "https://dadosabertos.camara.leg.br/api/v2"


def v_votacoes():
    """Voto de cada deputado federal de MS em todas as votações nominais do ano. Cada voto é um item: 100 = igual ao site,
    0 = diferente (a tolerância da comparação é 1; 100 × 0 nunca passa como igual). A cobertura conta por votação."""
    d = J("votacoes.json")
    q = d.get("quadroCamara") or {}
    deps, vots = q.get("deputados") or {}, [v for v in q.get("votacoes") or [] if v.get("id")]
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        respostas = list(ex.map(lambda v: (v, get(f"{CAM}/votacoes/{v['id']}/votos")), vots))
    itens = []
    for v, r in respostas:
        fonte = None if r is None else {str(x["deputado_"]["id"]): x.get("tipoVoto") for x in r.get("dados") or []}
        for did, nome in deps.items():
            site = (v.get("votos") or {}).get(did) or "—"
            f = None if fonte is None else (fonte.get(did) or "—")
            itens.append((f"{v['id']} · {nome} ({site})", 100.0, None if f is None else (100.0 if f == site else 0.0)))
    res = resultado(itens, "API da Câmara (/votacoes/{id}/votos): todas as votações nominais do ano; item = voto de um deputado de MS "
                    "(100 = igual ao site, 0 = diferente)", "https://dadosabertos.camara.leg.br/",
                    granularidade="unidade", unidade="votação nominal da Câmara (o voto de cada deputado de MS)", unidades_base=len(vots),
                    registros_base=len(vots), selecao="todas as votações nominais da Câmara publicadas no site; todos os deputados de MS em cada uma")
    if res["resultado"] in ("confere", "diverge"):  # unidade e registro = votação (a base conta votações, não votos) com todos os votos obtidos
        ok = [v["id"] for v, r in respostas if r is not None]
        res.update({"unidadesConferidas": len(ok), "idsConferidos": ok[:400], "registrosAbrangidos": len(ok),
                    # cada votação conta como comparada um a um só se TODOS os votos de MS bateram com a fonte
                    "registrosConferidosUmAUm": len(ok) - len({str(x["item"]).split(" · ")[0] for x in res.get("divergentes") or []}),
                    "registrosPorTotais": 0})
    return res


def v_producao():
    """Nº de projetos (PL, PLP, PEC, PDL) de cada parlamentar de MS desde o início da legislatura. Deputados: a API da Câmara
    filtra o tipo (a coleta lista tudo e filtra depois). Senadores: processos do autor no Senado, contados só os projetos."""
    d = J("producao_legislativa.json")
    ps = d.get("parlamentares") or []
    ini = d.get("inicio") or "2023-02-01"
    itens, por = [], {}
    for p in ps:
        n, ok, lista = 0, True, []
        if p.get("grupo") == "federal":
            pag = 1
            while True:
                r = get(f"{CAM}/proposicoes", {"idDeputadoAutor": p["id"], "dataApresentacaoInicio": ini,
                                              "siglaTipo": "PL,PLP,PEC,PDL", "itens": 100, "pagina": pag})
                if r is None:
                    ok = False
                    break
                n += len(r.get("dados") or [])
                lista += [f"{x.get('siglaTipo')} {x.get('numero')}/{x.get('ano')}" for x in r.get("dados") or []]
                if not any(l.get("rel") == "next" for l in r.get("links") or []):
                    break
                pag += 1
        elif p.get("grupo") == "senador":
            r = get("https://legis.senado.leg.br/dadosabertos/processo", {"codigoParlamentarAutor": p["id"], "dataInicioApresentacao": ini}, timeout=120)
            if r is None:
                ok = False
            else:
                lista = [x["identificacao"].strip() for x in r if (x.get("identificacao") or "").split()[:1] and x["identificacao"].split()[0] in ("PL", "PLP", "PEC", "PDL")]
                n = len(lista)
        else:
            continue
        itens.append((p["nome"], p.get("projetos") or 0, float(n) if ok else None, 0))
        if ok:  # cada projeto (pela sigla), com a lista que já veio
            n_ok, dv, na = casar(p.get("todos") or [], [{"s": x} for x in lista], lambda x: str(x.get("sigla")).strip(), lambda x: x["s"],
                                 lambda x: 1, lambda x: 1)
            por[p["nome"]] = (p.get("todos") or [], n_ok, dv, na)
    res = resultado(itens, "Câmara (/proposicoes, filtro de tipo na API) e Senado (/processo do autor): nº de projetos de cada parlamentar de MS "
                    "desde 01/02/2023", "https://dadosabertos.camara.leg.br/", granularidade="unidade",
                    unidade="parlamentar (nº de projetos na legislatura)", unidades_base=len(ps),
                    registros_base=sum(p.get("projetos") or 0 for p in ps), registros_por_unidade={p["nome"]: p.get("projetos") or 0 for p in ps},
                    selecao="todos os deputados federais e senadores de MS")
    if por and res["resultado"] != "indisponivel":
        _um_a_um(res, "producao", por, ("sigla",))
    return res


def v_judiciario():
    t = J("tjms_magistrados.json")
    ms = t.get("magistrados") or []
    try:
        m, a = (t.get("mesReferencia") or "").split("/")
    except ValueError:
        return resultado([("TJMS", 0, None)], "DadosJusBr", "https://dadosjusbr.org/")
    d = get(f"https://api.dadosjusbr.org/v2/dados/tjms/{int(a)}/{int(m)}")
    s = ((d or {}).get("sumarios") or {}).get("membros_ativos") or {}
    q, base = s.get("quantidade"), (s.get("remuneracao_base") or {}).get("total")
    # 15/12/2026 (plano ICP, bloco 4): mais campos do sumário do DadosJusBr (descontos, líquido+diárias e
    # diárias). TRT24: o DadosJusBr não tinha o mês publicado no site (10/2026) na conferência de 15/12;
    # TRE-MS: sem órgão no DadosJusBr — os dois ficam não conferidos, com o motivo, sem comparar mês trocado.
    desc = (s.get("descontos") or {}).get("total")
    rem = (s.get("remuneracoes") or {}).get("total")
    dia = ((s.get("resumo_rubricas") or {}).get("diarias"))
    soma = lambda k: round(sum(x.get(k) or 0 for x in ms), 2)
    itens = [("magistrados ativos", float(sum(1 for x in ms if x.get("situacao") == "ATIVO")), None if q is None else float(q), 0),
             ("soma do subsídio", soma("subsidio"), None if base is None else round(base, 2)),
             ("soma dos descontos", soma("totalDescontos"), None if desc is None else round(desc, 2)),
             ("soma do líquido + diárias", round(soma("remuneracaoLiquida") + soma("diarias"), 2),
              None if rem is None else round(rem, 2)),
             ("soma das diárias", soma("diarias"), None if dia is None else round(dia, 2))]
    return resultado(itens, f"DadosJusBr (contracheques do TJMS enviados ao CNJ, {t.get('mesReferencia')}): nº de magistrados "
                            "ativos, soma do subsídio, dos descontos, do líquido+diárias e das diárias. TRT24 e TRE-MS "
                            "não conferidos: o DadosJusBr não publica o mês/órgão do site (não verificado)",
                     "https://dadosjusbr.org/", granularidade="total", unidade="folha do mês (quantidade e somas)", unidades_base=5,
                     registros_base=len(ms), selecao="o mês publicado no site (TJMS; TRT24 e TRE-MS não conferidos, motivo no método)")


RECONSULTAR = DADOS / "cnpj_reconsultar.json"


def reconsultar_cnpj(cnpjs):
    """CNPJs que divergiram da Receita na conferência: a próxima coleta (coletar_cnpj.py) consulta de novo antes de
    qualquer outro, sem esperar os 90 dias do cache — o site passa a mostrar a situação cadastral atual."""
    if not cnpjs:
        return
    try:
        atuais = set(json.load(open(RECONSULTAR, encoding="utf-8")).get("cnpjs") or [])
    except Exception:
        atuais = set()
    RECONSULTAR.write_text(json.dumps({"motivo": "divergiram do cadastro da Receita na conferência na fonte", "em": AGORA,
                                       "cnpjs": sorted(atuais | set(cnpjs))}, ensure_ascii=False, indent=1), encoding="utf-8")


def v_entidades():
    """Todas as entidades no cadastro CNPJ (minhareceita.org — a coleta usa a BrasilAPI primeiro): abertura, município e situação."""
    from concurrent.futures import ThreadPoolExecutor
    import unicodedata as _u
    nz = lambda t: "".join(c for c in _u.normalize("NFD", (t or "").upper()) if _u.category(c) != "Mn").strip()
    es = J("entidades.json").get("entidades") or []
    with ThreadPoolExecutor(3) as ex:
        respostas = list(ex.map(lambda e: (e, get(f"https://minhareceita.org/{e['cnpj']}", tent=2, timeout=40)), es))
    itens, lacunas = [], []
    for e, r in respostas:
        if not e.get("abertura") and not e.get("situacao"):  # o site não tem o cadastro da entidade: não há o que comparar
            lacunas.append(e["cnpj"])
            itens.append((f"{e['cnpj']} · cadastro", 100.0, None))
            continue
        # filial: o site mostra em "abertura" a data da matriz (desde quando a entidade existe) e guarda a da filial à parte
        ab = e.get("aberturaFilial") if str(e.get("cnpj"))[8:12] != "0001" and e.get("aberturaFilial") else e.get("abertura")
        for campo, site, fonte in (("abertura", ab, (r or {}).get("data_inicio_atividade")),
                                   ("município", e.get("municipio"), (r or {}).get("municipio")),
                                   ("situação", e.get("situacao"), (r or {}).get("descricao_situacao_cadastral"))):
            f = None if r is None else (100.0 if nz(str(site or "")) == nz(str(fonte or "")) else 0.0)
            itens.append((f"{e['cnpj']} · {campo}", 100.0, f))
    res = resultado(itens, "cadastro CNPJ (minhareceita.org): todas as entidades; item = abertura, município ou situação cadastral "
                    "(100 = igual ao site, 0 = diferente)", "https://minhareceita.org/", granularidade="registro",
                    unidade="entidade (abertura, município e situação cadastral)", unidades_base=len(es), registros_base=len(es),
                    selecao="todas as entidades da base (reconsulta total)")
    if res["resultado"] in ("confere", "diverge", "mudou_na_fonte"):  # a unidade é a entidade (o CNPJ), não cada campo
        cnpjs = sorted({str(i[0]).split(" · ")[0] for i in itens if i[2] is not None})
        res.update({"unidadesConferidas": len(cnpjs), "idsConferidos": cnpjs, "registrosAbrangidos": len(cnpjs)})
        # vale como conferida só a entidade com os 3 campos iguais à fonte
        ruins = {str(i[0]).split(" · ")[0] for i in itens if i[2] is not None and i[2] != 100.0}
        com_hashes(res, "entidades", set(cnpjs) - ruins)
        reconsultar_cnpj(ruins)
    if lacunas:  # não conferidas: lacuna do site (a coleta do cadastro não alcança a entidade), mostrada como pendência
        res["lacunas"] = lacunas
        res["nota"] = (res.get("nota") or "") + f" {len(lacunas)} entidade(s) sem dados cadastrais no site (a coleta do cadastro não as alcança): não conferidas."
    return res


def relatorio_fora_da_janela(so, motivo):
    """Conferência fora da janela da coleta: roda, mas grava só um relatório (não toca o histórico, o validacao_fontes.json
    nem a nota)."""
    RELATORIOS.mkdir(parents=True, exist_ok=True)
    print(f"ℹ️ fora da janela da coleta ({motivo}): só relatório, sem entrar no histórico nem na nota do ICP")
    rel = {"em": AGORA, "motivo": motivo, "aviso": "relatório de conferência fora da janela da coleta — não entra no ICP", "bases": {}}
    t0, prazo = time.monotonic(), int(os.environ.get("CONFERENCIA_PRAZO_MIN", "28")) * 60
    for fonte, fn in CONFERENCIAS:
        if (so and fonte not in so) or time.monotonic() - t0 > prazo:
            continue
        try:
            r = fn()
        except Exception as e:
            r = {"resultado": "indisponivel", "em": AGORA, "nota": erro_conferencia(e)}
        r.pop("hashes", None)
        rel["bases"][fonte] = {k: r.get(k) for k in ("resultado", "metodo", "fonteUrl", "conferidos", "divergentes", "unidadesConferidas", "unidadesBase",
                                                     "registrosConferidosUmAUm", "registrosPorTotais", "registrosBase", "nota", "fonteIndependente")}
        print(f"  {fonte:20} {r['resultado']:15} {r.get('conferidos', 0)} itens (relatório)")
    arq = RELATORIOS / f"conferencia_{AGORA.replace(':', '')}.json"
    arq.write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ relatório {arq.relative_to(DADOS.parent)} (não entra no ICP)")
    return 0


def erro_conferencia(e):
    """Motivo legível de uma exceção na conferência: tipo, mensagem e onde (arquivo:linha)."""
    import traceback
    tb = traceback.extract_tb(e.__traceback__)
    onde = f" ({Path(tb[-1].filename).name}:{tb[-1].lineno})" if tb else ""
    return f"erro na conferência: {type(e).__name__}: {str(e)[:160]}{onde}"


def registrar(fonte, r, out):
    """Grava a conferência: mantém a última bem-sucedida quando a fonte não responde hoje; conferência feita agora vai para
    o histórico permanente (só acrescenta), com os hashes dos registros conferidos quando houver."""
    if r["resultado"] == "indisponivel" and r.get("leiturasIncompletas"):
        # 09/12/2026: leitura incompleta de todos (ex.: tipo de despesa zerado na API) também vai para o histórico, com o
        # motivo — entra na contagem de leituras incompletas dos últimos 14 dias e não vale como conferência
        with open(HISTORICO, "a", encoding="utf-8") as h:
            h.write(json.dumps({"em": AGORA, "base": fonte, "resultado": "indisponivel", "nota": r.get("nota", ""),
                                "coletaRunId": os.environ.get("GITHUB_RUN_ID"), "leiturasIncompletas": r["leiturasIncompletas"],
                                **({"tiposZerados": r["tiposZerados"]} if r.get("tiposZerados") else {})}, ensure_ascii=False) + "\n")
    if r["resultado"] == "indisponivel" and (out.get(fonte) or {}).get("resultado") in ("confere", "mudou_na_fonte", "diverge"):
        # o motivo da tentativa fica gravado (antes sumia: Emendas ficou "indisponível" de 21 a 24/11 sem dizer por quê)
        r = {**out[fonte], "ultimaTentativa": AGORA, "ultimaTentativaResultado": "indisponivel",
             "ultimaTentativaMotivo": (r.get("nota") or "").strip() or None}
    if r.get("em") == AGORA:
        r["coletaRunId"] = os.environ.get("GITHUB_RUN_ID")
        with open(HISTORICO, "a", encoding="utf-8") as h:
            h.write(json.dumps({"em": AGORA, "base": fonte, "resultado": r["resultado"], "metodo": r.get("metodo"), "fonteUrl": r.get("fonteUrl"),
                                "conferidos": r.get("conferidos", 0), "comparados": r.get("comparados") or [], "divergentes": r.get("divergentes") or [],
                                **{k: r.get(k) for k in ("granularidade", "unidade", "unidadesBase", "unidadesConferidas", "idsConferidos", "registrosBase",
                                                         "registrosAbrangidos", "selecao", "responsavel", "metodologia")},
                                "nota": r.get("nota", ""), "coletaRunId": r.get("coletaRunId"), **({"hashes": r["hashes"]} if r.get("hashes") else {}),
                                **({"lacunas": r["lacunas"]} if r.get("lacunas") else {}),
                                **({"amostraContracheques": r["amostraContracheques"]} if r.get("amostraContracheques") else {}),
                                **{k: r[k] for k in ("independencia", "totaisDeOrgaoConferidos", "registrosConferidosUmAUm", "registrosPorTotais", "semFiltro",
                                                     "digestsUmAUm", "soNaFonte", "naoAchadosNaFonte", "divergentesRegistros", "fonteIndependente",
                                                     "fonteInacessivel", "ambiguasNaFonte", "problemasNaFonte", "motivosRegistros", "aguardandoFonte",
                                                     "leiturasIncompletas", "indicadorTotais", "indicadorPncp") if r.get(k) is not None}},
                               ensure_ascii=False) + "\n")
    out[fonte] = r
    return r


def v_camada_basica():
    """14/12/2026 (Bloco 2): relê a MSC orçamentária de dezembro do ano fechado no SICONFI, por caminho próprio,
    e compara o total liquidado da prefeitura e da câmara de cada um dos 79 municípios com a camada básica."""
    import concurrent.futures
    d = J("camada_basica.json")
    muns = list((d.get("municipios") or {}).values())
    ano = _hoje_cg().year - 1
    def um(m):
        ib = str(m.get("ibge") or "")
        if not ib.startswith("50"):
            return m, None
        itens, off = [], 0
        try:
            while True:
                j = get("https://apidatalake.tesouro.gov.br/ords/siconfi/tt/msc_orcamentaria",
                        {"id_ente": ib, "an_referencia": ano, "me_referencia": 12, "co_tipo_matriz": "MSCC",
                         "classe_conta": 6, "id_tv": "ending_balance", "offset": off}, tent=2, timeout=120)
                if j is None:
                    return m, None
                itens += j.get("items") or []
                if not j.get("hasMore"):
                    break
                off += len(j.get("items") or [])
        except Exception:
            return m, None
        tot = {}
        for i in itens:
            if str(i.get("conta_contabil"))[:7] in ("6221303", "6221304") and i.get("natureza_conta") == "C":
                tot[str(i.get("poder_orgao"))] = tot.get(str(i.get("poder_orgao")), 0.0) + float(i.get("valor") or 0)
        return m, tot
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        leituras = list(ex.map(um, muns))
    itens = []
    for m, tot in leituras:
        sic = ((m.get("siconfi") or {}).get(f"ano{ano}") or {})
        for rotulo, poder, chave in (("prefeitura", "10131", "prefeitura"), ("câmara", "20231", "camara")):
            site = ((sic.get(chave) or {}).get("total"))
            if site is None:
                continue
            itens.append((f"{m.get('cidade')} · {rotulo} {ano}", site, round(tot[poder], 2) if tot and poder in tot else None))
    return resultado(itens, f"SICONFI MSC orçamentária dez/{ano} relida: total liquidado da prefeitura e da câmara de cada município",
                     "https://apidatalake.tesouro.gov.br/ords/siconfi/tt/msc_orcamentaria",
                     granularidade="unidade", unidade=f"município-órgão (total liquidado {ano})",
                     unidades_base=len(itens), registros_base=len(itens))


def v_pncp_portal(ente):
    """14/12/2026 (Bloco 2, regra aprovada em 13/12/2026 na seção 3.0): coleta de contratos das prefeituras
    completa (79/79; câmaras 77/77 confirmadas, Glória de Dourados não verificado) → a conferência PNCP ×
    portal entra na nota como nível 2 parcial, com o teto de cobertura 70 + 30 × fração conferida.
    Só contrato que "confere" conta como registro conferido; parcial/acima/sem empenho/ambíguo não contam;
    divergência provada é problema na fonte (visível, não conta, não dispara teto de divergência)."""
    import conferencia_pncp as cpncp
    v = cpncp.indicadores()[ente]
    pasta = DADOS / ("prefeituras" if ente == "prefeitura" else "camaras")
    registros = 0
    for f in sorted(pasta.glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        registros += len(((d.get("despesas") or {}).get("lista") or []) if ente == "prefeitura"
                         else ((d.get("despesasInstitucionais") or {}).get("despesas") or []))
    cats = v["categorias"]
    itens = [(cidade, ind["confere"], ind["confere"]) for cidade, ind in
             ((i["cidade"], i) for i in v["porCidade"].values()) if ind["universo"]]
    res = resultado(itens, "PNCP × portal, registro por registro (critérios da seção 3.0, sem tolerância): "
                           f"{v['confere']} de {v['universo']} contratos conferíveis conferem; "
                           f"{cats.get('empenhado_parcial') or 0} empenhado parcial, {cats.get('empenhado_acima') or 0} acima, "
                           f"{cats.get('contrato_sem_empenho') or 0} sem empenho, {cats.get('ambiguo') or 0} ambíguos",
                    "https://pncp.gov.br/", granularidade="unidade", unidade="contrato do PNCP conferível",
                    unidades_base=v["universo"], registros_base=registros,
                    selecao="todos os contratos conferíveis (assinados no ano dos empenhos, fornecedor com CNPJ, valor > 0, portal atual)")
    # cobertura pelos registros: só o que confere um a um; o resto do universo não vira registro conferido
    res["unidadesConferidas"] = v["universo"]
    res["registrosConferidosUmAUm"] = v["confere"]
    res["registrosPorTotais"] = 0
    res["registrosAbrangidos"] = v["confere"]
    if v["divergenciasProvadas"]:
        res["problemasNaFonte"] = v["divergenciasProvadas"]
        res["nota"] = (f"{len(v['divergenciasProvadas'])} divergência(s) provada(s) entre PNCP e portal do próprio "
                       "município (problema na fonte, sinal de atenção): não contam como conferidas.")
    return res


def v_stf():
    """15/12/2026 (plano ICP, bloco 2): STF sai do teto de teste interno. Reconsulta, por caminho próprio:
    (1) contracheques do último mês publicado no DadosJusBr, ministro a ministro (base, outras verbas,
    descontos e líquido); (2) despesa com pessoal do último quadrimestre no RGF do SICONFI (bruta e DTP).
    Mesmas fontes da coleta — confirma a leitura, não é fonte independente. Diárias/contratos do portal do
    STF não entram na base (portal recusa acesso de fora do Brasil) e ficam fora da conferência."""
    d = J("stf.json")
    ult = ((d.get("remuneracao") or {}).get("ultimoMes") or {})
    mes, ministros = ult.get("mes") or "", ult.get("ministros") or []
    itens = []
    fonte = None
    if mes and ministros:
        try:
            import coletar_stf as cs
            ano, m = (int(x) for x in mes.split("-"))
            fonte = cs.mes_stf(ano, m)
        except Exception:
            fonte = None
    por_nome = {norm(p.get("nome")): p for p in (fonte or {}).get("ministros") or []}
    for p in ministros:
        f = por_nome.get(norm(p.get("nome")))
        for campo in ("base", "outras", "descontos", "liquido"):
            itens.append((f"{p.get('nome')} · {campo} {mes}", round(p.get(campo) or 0, 2),
                          round(f[campo], 2) if f else None))
    pessoal = d.get("pessoal") or {}
    serie = pessoal.get("serie") or []
    if serie:
        s = serie[-1]
        ano, q = int(s["ano"]), int(s["quadrimestre"])
        rows, off = [], 0
        while True:
            j = get("https://apidatalake.tesouro.gov.br/ords/siconfi/tt/rgf",
                    {"an_exercicio": ano, "in_periodicidade": "Q", "nr_periodo": q,
                     "co_tipo_demonstrativo": "RGF", "no_anexo": "RGF-Anexo 01", "co_esfera": "U",
                     "co_poder": "J", "id_ente": 1, "offset": off}, tent=2, timeout=120)
            if j is None:
                break
            rows += j.get("items") or []
            if not j.get("hasMore"):
                break
            off += len(j.get("items") or [])
        contas = {"DespesaComPessoalBruta": "bruta", "DespesaComPessoalTotal": "dtp"}
        achado = {}
        for x in rows:
            if x.get("instituicao") != "Supremo Tribunal Federal" or x.get("cod_conta") not in contas:
                continue
            col = str(x.get("coluna") or "").upper()
            if col.startswith("TOTAL (ÚLTIMOS 12 MESES)") or (x["cod_conta"] == "DespesaComPessoalTotal" and col == "VALOR"):
                achado[contas[x["cod_conta"]]] = round(float(x.get("valor") or 0), 2)
        for campo in ("bruta", "dtp"):
            if s.get(campo) is not None:
                itens.append((f"pessoal STF · {campo} {s.get('periodo')}", round(s[campo], 2), achado.get(campo)))
    res = resultado(itens, f"DadosJusBr (contracheques do STF, {mes}, ministro a ministro: base, outras verbas, "
                           "descontos e líquido) e SICONFI RGF-Anexo 01 (despesa com pessoal do último quadrimestre)",
                    "https://dadosjusbr.org/", granularidade="unidade", unidade="ministro-mês e quadrimestre de pessoal",
                    unidades_base=len(ministros) + (1 if serie else 0), registros_base=len(ministros) + (1 if serie else 0),
                    selecao="último mês de contracheque publicado e último quadrimestre do RGF")
    res["independencia"] = "reconsulta nas mesmas fontes da coleta (DadosJusBr e SICONFI) — confirma a leitura, não é fonte independente"
    return res


SIG_CATEGORIA_PUBLICIDADE = "33903988"  # valor do campo "categoria" no formulário do SIG (conferido em 28/12/2026)


def _valor_sig(v):
    """Valor do SIG-Transparência: número, "3799664.31" (ponto decimal, como vem no download=json) ou "3.799.664,31".
    28/12/2026 (erro nosso): o ponto decimal era apagado como se fosse milhar e o valor da fonte saía 100 vezes maior."""
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or 0).replace("R$", "").replace(" ", "").strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    return float(s or 0)


def _sig_exportacao_despesas(ano, categoria=""):
    """Exportação JSON da consulta de despesas do SIG (caminho próprio do conferidor, como em v_publicidade)."""
    sess = requests.Session()
    sess.headers.update({"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)"})
    base = "https://sig-transparencia.campogrande.ms.gov.br/despesas/consulta"
    r = sess.get(base, timeout=40)
    r.raise_for_status()
    m = re.search(r'name="_token" value="([^"]+)"', r.text)
    if not m:
        raise RuntimeError("token do formulário não encontrado")
    fim = _hoje_cg() if ano == _hoje_cg().year else date(ano, 12, 31)
    r = sess.post(base, timeout=240, data={"_token": m.group(1), "page": "1", "orderColumn": "dataempenho",
                                           "orderDirection": "DESC", "download": "json",
                                           "periodo-inicio": f"{ano}-01-01", "periodo-fim": fim.isoformat(),
                                           "orgao": "", "fornecedor": "", "cpf_cnpj": "", "categoria": categoria})
    r.raise_for_status()
    linhas = r.json()
    if not isinstance(linhas, list) or not linhas:
        raise RuntimeError("exportação vazia")
    return linhas


def _num_sig(v):
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v or "0").replace("R$", "").strip()
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t or 0)
    except ValueError:
        return 0.0


def id_empenho_cg(x):
    return (x.get("urlDetalhe") or "").split("/despesas/detalhe/")[-1]


def v_prefeitura_cg():
    """15/12/2026 (plano ICP, bloco 2): Prefeitura CG sai do teto de teste interno. Reexporta as despesas do
    ano no SIG-Transparência e compara empenho a empenho (ano/UGE/número): valor empenhado, CNPJ do
    fornecedor e data do empenho. O valor PAGO não é conferido aqui: a exportação do SIG congelou os pagos
    em 02/10/2026 e o site lê o pago na página de cada empenho — comparar com a exportação congelada
    marcaria divergência onde a fonte é que parou (não verificado, motivo declarado). Mesma fonte da coleta."""
    d = J("prefeitura.json")
    desps = d.get("despesas") or []
    ano = int(d.get("ano") or _hoje_cg().year)
    linhas, erro_sig = None, None
    for tentativa in range(2):  # falha transitória do SIG não derruba a conferência (bloco 5)
        try:
            linhas = _sig_exportacao_despesas(ano)
            break
        except Exception as e:
            erro_sig = e
            if tentativa == 0:
                time.sleep(10)
    if linhas is None:
        e = erro_sig
        r = resultado([(id_empenho_cg(x), 100.0, None) for x in desps[:1]], "SIG-Transparência (despesas)",
                      "https://sig-transparencia.campogrande.ms.gov.br/despesas/consulta")
        r["fonteInacessivel"] = ["SIG-Transparência da Prefeitura de Campo Grande"]
        r["nota"] = f"fonte inacessível a partir do robô ({type(e).__name__})"
        return r
    fonte = {}
    for x in linhas:
        k = f"{str(x.get('ano') or '').strip()}/{str(x.get('uge') or '').strip()}/{str(x.get('num') or '').strip()}"
        fonte.setdefault(k, []).append(x)
    itens, ruins, nao, sem_cnpj = [], set(), 0, set()
    for x in desps:
        k = id_empenho_cg(x)
        fs = fonte.get(k) or []
        if not fs:
            nao += 1
            itens.append((f"{k} · empenhado", 100.0, None))
            continue
        f = next((y for y in fs if abs(_num_sig(y.get("total_empenhado")) - (x.get("empenhado") or 0)) <= 1), fs[0])
        # 16/12/2026: CNPJ ausente no site (decisão do dono) ou vazio na exportação do SIG fica
        # "não verificado", nunca "igual" nem divergência. Erro nosso corrigido em 16/12/2026: a
        # exportação traz o CNPJ em "cnpjfornecedor" (não em "cpf_cnpj"); ler o campo antigo
        # comparava todo CNPJ com vazio.
        cnpj_fonte = _dig(f.get("cnpjfornecedor") or f.get("cpf_cnpj"))
        if not _dig(x.get("cnpj")) or not cnpj_fonte:
            itens.append((f"{k} · cnpj", 100.0, None))
            sem_cnpj.add(k)  # o registro não conta como conferido um a um: um campo ficou não verificado
        checks = {"empenhado": abs(_num_sig(f.get("total_empenhado")) - (x.get("empenhado") or 0)) <= 1,
                  **({"cnpj": cnpj_fonte == _dig(x.get("cnpj"))}
                     if _dig(x.get("cnpj")) and cnpj_fonte else {}),
                  "data": str(f.get("dataempenho") or "")[:10] in (x.get("data") or "",)
                          or (lambda t: f"{t[6:]}-{t[3:5]}-{t[:2]}" if len(t) == 10 and t[2] == "/" else t)(
                              str(f.get("dataempenho") or "")[:10]) == (x.get("data") or "")}
        for campo, ok in checks.items():
            itens.append((f"{k} · {campo}", 100.0, None if ok is None else 100.0 if ok else 0.0))
            if ok is False:
                ruins.add(k)
    res = resultado(itens, "SIG-Transparência da Prefeitura (reexportação das despesas do ano): empenho a empenho — "
                           "valor empenhado, CNPJ do fornecedor e data (100 = igual, 0 = diferente). Valor pago não "
                           "conferido: a exportação congelou os pagos em 02/10/2026 (não verificado)",
                    "https://sig-transparencia.campogrande.ms.gov.br/despesas/consulta", granularidade="registro",
                    unidade="empenho", unidades_base=len(desps), registros_base=len(desps),
                    selecao="todos os empenhos publicados (reexportação total: uma consulta)")
    if res["resultado"] in ("confere", "diverge"):
        ids = sorted({str(i[0]).split(" · ")[0] for i in itens if i[2] is not None} - sem_cnpj)
        res.update({"unidadesConferidas": len(ids), "idsConferidos": ids, "registrosAbrangidos": len(ids)})
        com_hashes(res, "prefeitura", set(ids) - ruins)
        res["registrosConferidosUmAUm"], res["registrosPorTotais"] = len(set(ids) - ruins), 0
    if sem_cnpj:
        res["naoVerificadoCnpj"] = len(sem_cnpj)
        res.setdefault("motivosRegistros", {}).update({k: "CNPJ não publicado no site (a fonte traz número que começa com 000: pode ser CPF completado com zeros, que o site nunca publica) ou vazio na fonte — não verificado" for k in sorted(sem_cnpj)[:50]})
    if nao:
        res["naoAchadosNaFonte"] = nao
    res["independencia"] = "reconsulta na mesma fonte (SIG-Transparência da Prefeitura) — confirma a leitura, não é fonte independente"
    return res


def v_camara_cg():
    """15/12/2026 (plano ICP, bloco 2): Câmara CG — a folha dos gabinetes é reconsultada no Fiorilli da Câmara
    (VersaoJson/Pessoal) e comparada gabinete a gabinete (nº de servidores e gasto mensal). As notas da
    verba indenizatória NÃO entram: a fonte publica PDF digitalizado e a leitura é OCR do próprio robô —
    reconferir seria reler o mesmo OCR, não conferência independente (não verificado, motivo declarado;
    a divergência declarado × lido segue visível nas páginas). Mesma fonte da coleta."""
    import coletar_verba_camara_cg as cv
    d = J("camara_municipal.json")
    vers = d.get("vereadores") or []
    try:
        registros, mes, ano = cv.baixar_folha_servidores()
    except Exception:
        registros = None
    if not registros:
        r = resultado([(v.get("nome"), 100.0, None) for v in vers[:1]], "Fiorilli da Câmara CG (folha)",
                      cv.BASE_URL)
        r["fonteInacessivel"] = ["portal Fiorilli da Câmara de Campo Grande"]
        r["nota"] = "fonte inacessível a partir do robô"
        return r
    chaves = list(registros[0].keys())
    campo_lot = next((c for c in chaves if any(x in c.upper() for x in ("LOTA", "SETOR", "LOCAL", "DIVISAO", "DEPARTAMENTO", "SECRETARIA", "UNIDADE", "ORGAO", "CENTRO"))), None)
    campo_val = next((c for c in chaves if "PROVENTO" in c.upper()), None) or next((c for c in chaves if "BRUTO" in c.upper()), None)
    norm_lot = lambda t: re.sub(r"[^A-Z0-9 ]", "", cv._sem_acento(t)).strip()
    por_lotacao = {norm_lot(v["nome"]): v["nome"] for v in vers}
    gab = {}
    for reg in registros:
        if cv._sem_acento(reg.get("CARGO")).startswith("VEREADOR"):
            continue
        nome = por_lotacao.get(norm_lot(reg.get(campo_lot)))
        if not nome:
            continue
        g = gab.setdefault(nome, {"n": 0, "total": 0.0})
        g["n"] += 1
        g["total"] += cv._valor_fiorilli(reg.get(campo_val))
    itens = []
    for v in vers:
        g = gab.get(v["nome"])
        gab_site = v.get("gabinete") or {}
        itens.append((f"{v['nome']} · servidores", float(gab_site.get("numFuncionarios") or 0),
                      float(g["n"]) if g else None, 0))
        itens.append((f"{v['nome']} · gasto mensal", round(gab_site.get("gastoPessoalMensal") or 0, 2),
                      round(g["total"], 2) if g else None))
    tot = resultado(itens, "totais por gabinete", cv.BASE_URL, granularidade="unidade", unidade="gabinete",
                    unidades_base=len(vers), registros_base=len(vers))
    # 16/12/2026 (decisão do dono de 16/12/2026): a comparação é de totais por gabinete (nº de servidores e gasto do
    # mês), não pessoa a pessoa — total que bate é indicador à parte e não conta como conferido (CLAUDE.md, regras do ICP)
    div_gab = sorted({d["item"].split(" · ")[0] for d in tot.get("divergentes") or []})
    obt_gab = sorted({c["item"].split(" · ")[0] for c in tot.get("comparados") or []})
    metodo = (f"Fiorilli da Câmara CG (folha {mes:02d}/{ano} reconsultada): só totais por gabinete — indicador à parte, "
              "não conta como conferido. Notas da verba (PDF/OCR) não conferidas: a fonte não publica dado estruturado")
    res = {"resultado": "nao_verificado", "em": AGORA, "metodo": metodo, "fonteUrl": cv.BASE_URL, "conferidos": 0,
           "nota": "comparação só por totais de gabinete (indicador à parte); folha pessoa a pessoa não comparada",
           "granularidade": "unidade", "unidade": "gabinete", "unidadesBase": len(vers), "registrosBase": len(vers),
           "selecao": "todos os gabinetes (folha do mês de referência)", "responsavel": RESPONSAVEL, "metodologia": METODOLOGIA,
           "indicadorTotais": {"unidade": "gabinete", "mes": f"{mes:02d}/{ano}", "comparados": len(obt_gab),
                               "iguais": len(obt_gab) - len(div_gab), "diferentes": len(div_gab), "exemplos": div_gab[:5]}}
    res["independencia"] = "reconsulta na mesma fonte (Fiorilli da Câmara CG) — confirma a leitura, não é fonte independente"
    return res


CONFERENCIAS = (("governo-ms", lambda: v_governo()), ("deputados-estaduais", lambda: v_alems()), ("senadores", lambda: v_senado()),
                ("deputados", lambda: v_camara()), ("arrecadacao", lambda: v_siconfi()), ("supersalarios", lambda: v_tjms()),
                ("shows", lambda: v_pncp("shows.json", "shows", "contratações de show", "shows", n=150)),  # 1.053 no PNCP não cabem num dia: amostra + janela de 30 dias
                ("votacoes", lambda: v_votacoes()), ("producao", lambda: v_producao()), ("judiciario", lambda: v_judiciario()),
                ("entidades", lambda: v_entidades()), ("camada-basica", lambda: v_camada_basica()), ("prefeituras-ms", lambda: v_pncp_portal("prefeitura")), ("camaras-ms", lambda: v_pncp_portal("camara")), ("obras", lambda: v_obras()), ("publicidade", lambda: v_publicidade()), ("eleicoes", lambda: v_eleicoes()), ("emendas", lambda: v_emendas()), ("contratos-cg", lambda: v_contratos_cg()),
                # por último: o PNCP limita as consultas (429) e as esperas podem consumir o prazo do passo
                ("stf", lambda: v_stf()), ("prefeitura", lambda: v_prefeitura_cg()), ("camara", lambda: v_camara_cg()),
                ("alugueis", lambda: v_pncp("alugueis.json", None, "contratações de aluguel", "alugueis", n=50)))  # 208 inteiras levam ~9 min: amostra + janela de 30 dias


JANELA_COLETA_H = 2  # a conferência só entra no ICP se rodar na mesma coleta e até 2 h depois do início dela
RELATORIOS = DADOS / "verificacao" / "relatorios"


def janela_coleta(agora_utc=None):
    """(vale, motivo). Vale só dentro do robô (agendado ou disparado pela aba Actions — o que importa é ser a mesma
    coleta, não quem disparou): mesmo ID de coleta (GITHUB_RUN_ID do workflow "Atualizar dados
    diariamente", o mesmo cujos artefatos trouxeram os dados) e até JANELA_COLETA_H horas depois do início da coleta
    (COLETA_INICIO, desde 24/12/2026 o início real da coleta — o 1º job que começou a rodar, via scripts/inicio_coleta.py —
    e não o disparo, para atraso de fila do GitHub não invalidar a conferência; regra aprovada pelo dono em 24/12/2026).
    Motivo (19/11/2026): uma conferência manual do Governo MS rodou ~11 h depois da coleta, a fonte já
    tinha pagamentos lançados depois, e a divergência entrou no ICP sem indicar erro nos dados."""
    from datetime import timezone
    run, wf, ini = os.environ.get("GITHUB_RUN_ID"), os.environ.get("GITHUB_WORKFLOW") or "", os.environ.get("COLETA_INICIO")
    if not run:
        return False, "fora do robô diário (sem ID de coleta)"
    if "Atualizar dados" not in wf:
        return False, f"workflow \"{wf}\" não é o da coleta"
    if not ini:
        return False, f"coleta {run} sem horário de início registrado"
    try:
        t_ini = datetime.fromisoformat(ini.replace("Z", "+00:00"))
    except ValueError:
        return False, f"horário de início ilegível ({ini})"
    agora_utc = agora_utc or datetime.now(timezone.utc)
    h = (agora_utc - t_ini).total_seconds() / 3600
    if h > JANELA_COLETA_H or h < 0:
        return False, f"{h:.1f} h depois do início da coleta {run} (limite {JANELA_COLETA_H} h)"
    return True, f"coleta {run}, {h:.1f} h depois do início"


# Teto de tempo de cada base dentro da conferência (25/11/2026): ao estourar, a base para e fica "tempo esgotado",
# sem tirar tempo das outras. Os tetos vêm do tempo típico de cada base (coletas de 24 e 25/11) com folga; o que uma
# base não usa fica para as seguintes, mas nenhuma passa do próprio teto. Bases fora da lista: TETO_PADRAO_SEG.
TETO_BASE_SEG = {"shows": 840, "alugueis": 300, "emendas": 300, "supersalarios": 180, "entidades": 150, "deputados": 150,
                 "prefeitura": 300, "stf": 180, "camara": 180,
                 "votacoes": 90, "obras": 90,
                 # 26/12/2026: a /processo do Senado ficou mais lenta (19 s em 23/12, 65 s nas 4 coletas seguintes) e a
                 # conferência da produção estourava os 60 s do teto padrão — erro operacional, regra não muda
                 "producao": 150}
TETO_PADRAO_SEG = 60
# 05/12/2026: Shows e Aluguéis (PNCP) saíram do passo principal — 3 coletas seguidas (02 a 04/12) estouraram os 840 s e
# 300 s com o PNCP mais lento, e a conferência parcial é descartada. Rodam no job próprio "conferir_pncp", depois da
# publicação, com estes tetos (CONFERENCIA_TETOS no workflow), a mesma amostra e as mesmas regras.
TETO_JOB_PNCP_SEG = {"shows": 1500, "alugueis": 600}
AVISO_SEM_CONFERENCIA = 3  # coletas seguidas sem conferência de uma base → aviso na vistoria


# Conferências que comparam dados DESTA coleta guardados fora do site (a folha cifrada de Supersalários): se a base foi
# mantida na versão anterior ou a publicação inteira foi bloqueada, não há como comparar a versão que está no site.
CONFERE_DADOS_DA_COLETA = {"supersalarios"}
NAO_APLICADA = "versão: conferência não aplicada (a base foi mantida na versão anterior e esta conferência compara os dados da coleta)"


def segundos_ate_fim_da_janela(agora_utc=None):
    """Segundos que faltam para fechar a janela de JANELA_COLETA_H h da coleta (COLETA_INICIO); None se não houver
    início registrado. 05/12/2026: a conferência para no fim da janela (antes, a janela só era vista no começo)."""
    from datetime import timezone
    ini = os.environ.get("COLETA_INICIO")
    if not ini:
        return None
    try:
        t_ini = datetime.fromisoformat(ini.replace("Z", "+00:00"))
    except ValueError:
        return None
    return JANELA_COLETA_H * 3600 - ((agora_utc or datetime.now(timezone.utc)) - t_ini).total_seconds()


def tetos_do_ambiente():
    """CONFERENCIA_TETOS="shows=1500,alugueis=600": teto de cada base pedida no job próprio."""
    out = {}
    for par in (os.environ.get("CONFERENCIA_TETOS") or "").split(","):
        if "=" in par:
            b, v = par.split("=", 1)
            out[b.strip()] = int(v)
    return out


def bases_mantidas_nesta_coleta():
    """Bases que NÃO vão ao ar com os dados desta coleta (dados/icp_publicacao.json da mesma execução): {base} ou
    {"*"} se a publicação inteira foi bloqueada."""
    p = J("icp_publicacao.json") or {}
    if not os.environ.get("GITHUB_RUN_ID") or str(p.get("runId")) != os.environ["GITHUB_RUN_ID"]:
        return set()
    if p.get("resultado") == "bloqueado":
        return {"*"}
    return set((p.get("basesMantidas") or {}).keys()) | (set(p.get("basesAfetadas") or []) if p.get("resultado") == "publicado_parcial" else set())


def ordem_conferencia(conferencias, ant):
    """Ordem desta coleta: primeiro a base conferida há mais tempo (a que nunca foi conferida vem antes de todas),
    para que nenhuma fique sempre por último quando o tempo acaba. Empate: a ordem da lista."""
    pos = {f: i for i, (f, _) in enumerate(conferencias)}
    return sorted(conferencias, key=lambda c: (str((ant.get(c[0]) or {}).get("em") or ""), pos[c[0]]))


def marcar_sem_conferencia(r, motivo):
    """Conferência não feita nesta coleta: fica a anterior, com o motivo e a contagem de coletas seguidas sem conferência."""
    n = int(r.get("coletasSemConferencia") or 0) + 1
    return {**r, "ultimaTentativa": AGORA, "ultimaTentativaResultado": motivo, "coletasSemConferencia": n}


def reavaliar_emendas():
    """28/11/2026: reavalia, SEM chamar a API, a última conferência gravada de Emendas com a regra do documento que paga
    outras despesas além da emenda. Divergência com documento da API maior que o site e sem a parte da emenda na
    observação (gravado em semParteNaObservacao, ou com evidência em config/emendas_reavaliacao.json) passa a
    "não verificado". Site maior que o documento continua divergência. Grava a conferência reavaliada no histórico
    (só acrescenta, com "reavaliacao") e uma anotação pública ligada à conferência original."""
    vale, motivo = janela_coleta()
    if not vale:
        print(f"ℹ️ reavaliação de Emendas não feita: fora da janela da coleta ({motivo})")
        return 0
    ant = J("validacao_fontes.json")
    out = dict(ant.get("fontes") or {})
    r = out.get("emendas") or {}
    if r.get("resultado") != "diverge" or r.get("reavaliadaEm"):
        print("ℹ️ reavaliação de Emendas: nada a reavaliar (última conferência sem divergência ou já reavaliada)")
        return 0
    try:
        evid = {x["item"]: x for x in json.load(open(DADOS.parent / "config" / "emendas_reavaliacao.json", encoding="utf-8"))["itens"]
                if x.get("conferenciaEm") == r.get("em")}
    except Exception:
        evid = {}
    sem_parte = set(r.get("semParteNaObservacao") or []) | set(evid)
    passam = [d for d in r.get("divergentes") or [] if d["item"] in sem_parte and (d.get("fonte") or 0) > (d.get("site") or 0) + 1]
    if not passam:
        print("ℹ️ reavaliação de Emendas: nenhuma divergência se enquadra na regra")
        return 0
    ids = {d["item"] for d in passam}
    novo = {**r, "divergentes": [d for d in r["divergentes"] if d["item"] not in ids],
            "comparados": [c for c in r.get("comparados") or [] if c.get("item") not in ids],
            "conferidos": max(0, int(r.get("conferidos") or 0) - len(ids)),
            "motivosRegistros": {**(r.get("motivosRegistros") or {}), **{i: PAGA_OUTRAS for i in ids}},
            "reavaliadaEm": AGORA, "reavaliacao": {"de": r.get("em"), "itens": sorted(ids), "regra": "documento que paga outras despesas além da emenda (28/11/2026)",
                                                    "semNovaChamadaApi": True}}
    novo["resultado"] = "diverge" if novo["divergentes"] else "confere"
    novo["nota"] = (f"Reavaliação em {AGORA[:10]} da conferência de {str(r.get('em'))[:16]} (sem nova chamada à API): {len(ids)} pagamento(s) "
                    f"passam a não verificado — o documento paga outras despesas além desta emenda e a API não informa a parte da emenda. "
                    + (r.get("nota") or ""))
    with open(HISTORICO, "a", encoding="utf-8") as h:
        h.write(json.dumps({"em": AGORA, "base": "emendas", "resultado": novo["resultado"], "reavaliacao": novo["reavaliacao"],
                            "metodo": r.get("metodo"), "fonteUrl": r.get("fonteUrl"), "conferidos": novo["conferidos"],
                            "comparados": novo["comparados"], "divergentes": novo["divergentes"], "nota": novo["nota"],
                            "coletaRunId": os.environ.get("GITHUB_RUN_ID"), "motivosRegistros": novo["motivosRegistros"],
                            **{k: r.get(k) for k in ("granularidade", "unidade", "unidadesBase", "selecao", "metodologia")}},
                           ensure_ascii=False) + "\n")
    out["emendas"] = novo
    SAIDA.write_text(json.dumps({"geradoEm": AGORA, "fontes": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    arq = DADOS / "icp_anotacoes.json"
    an = json.load(open(arq, encoding="utf-8")) if arq.exists() else {"anotacoes": []}
    if not any(a.get("base") == "emendas" and a.get("em") == r.get("em") for a in an.get("anotacoes") or []):
        an.setdefault("anotacoes", []).append({"base": "emendas", "em": r.get("em"), "registradaEm": AGORA[:10],
            "nota": f"Reavaliada em {AGORA[:10]} com a regra de 28/11/2026, sem nova chamada à API: {len(ids)} das "
                    f"{len(r.get('divergentes') or [])} divergências passam a não verificado (o documento da API paga outras despesas além da "
                    f"emenda e não informa a parte dela)."})
        arq.write_text(json.dumps(an, ensure_ascii=False, indent=1), encoding="utf-8")
    for d in passam:
        print(f"  🔁 reavaliação (sem API): {d['item']} · site {d['site']} · documento {d['fonte']} → não verificado")
    print(f"🔁 REAVALIAÇÃO da conferência de Emendas de {str(r.get('em'))[:16]} (sem nova chamada à API): {len(ids)} de "
          f"{len(r.get('divergentes') or [])} divergências → não verificado; resultado: {novo['resultado']}")
    return 0


def main():
    """Uso: python3 scripts/validar_fontes.py [base ...]   (sem argumento: todas)
    python3 scripts/validar_fontes.py --reavaliar-emendas   (reavalia a última conferência de Emendas, sem API)
    Fora da janela da coleta (rodada manual, por exemplo), só gera um relatório em dados/verificacao/relatorios/ — não
    entra no histórico nem na nota."""
    so = set(sys.argv[1:])
    # 28/11/2026: Emendas roda no job próprio "conferir_emendas" (não cabia nos 300 s do passo principal):
    # CONFERENCIA_PULAR lista as bases que o passo principal não confere; CONFERENCIA_TETO_SEG troca o teto das bases pedidas
    pular = {b for b in os.environ.get("CONFERENCIA_PULAR", "").split(",") if b}
    teto_env = int(os.environ.get("CONFERENCIA_TETO_SEG") or 0)
    tetos_env = tetos_do_ambiente()
    vale, motivo = janela_coleta()
    if not vale:
        return relatorio_fora_da_janela(so, motivo)
    ant = J("validacao_fontes.json")
    out = dict(ant.get("fontes") or {})
    t0, prazo = time.monotonic(), int(os.environ.get("CONFERENCIA_PRAZO_MIN", "28")) * 60  # o passo do workflow tem 35 min
    PRAZO["fim"] = t0 + prazo  # vale também dentro de cada base (19/11/2026: Shows ficou 31 min esperando o PNCP)
    restante = segundos_ate_fim_da_janela()
    if restante is not None and restante < prazo:  # nada é conferido depois de fechar a janela de 2 h da coleta
        prazo = max(0, int(restante))
        print(f"  prazo da conferência limitado ao fim da janela de {JANELA_COLETA_H} h da coleta: {prazo} s")
    fim_total = t0 + prazo
    ordem = ordem_conferencia(CONFERENCIAS, out)
    print("  ordem desta coleta (a conferida há mais tempo primeiro): " + ", ".join(f for f, _ in ordem))
    mantidas = bases_mantidas_nesta_coleta()
    if mantidas:
        print(f"  bases que não vão ao ar com os dados desta coleta: {', '.join(sorted(mantidas))} — a conferência compara a versão mantida")
    for fonte, fn in ordem:
        if (so and fonte not in so) or fonte in pular:
            if fonte in pular:
                print(f"  {fonte:20} conferida no job próprio desta coleta")
            continue
        if fonte in CONFERE_DADOS_DA_COLETA and (fonte in mantidas or "*" in mantidas):
            if out.get(fonte):
                out[fonte] = {**out[fonte], "ultimaTentativa": AGORA, "ultimaTentativaResultado": NAO_APLICADA}
            print(f"  {fonte:20} {NAO_APLICADA} — nenhum resultado gravado")
            continue
        teto = (tetos_env.get(fonte) if (so and fonte in tetos_env) else teto_env if (teto_env and so)
                else TETO_BASE_SEG.get(fonte, TETO_PADRAO_SEG))
        agora = time.monotonic()
        if fim_total - agora < min(teto, TETO_PADRAO_SEG) / 2:  # sem tempo nem para começar: fica a conferência anterior
            if out.get(fonte):
                out[fonte] = marcar_sem_conferencia(out[fonte], "não conferida nesta coleta (tempo esgotado)")
            print(f"  {fonte:20} não conferida nesta coleta (tempo da conferência esgotado) — fica a conferência anterior")
            continue
        PRAZO["fim"] = min(fim_total, agora + teto)  # teto próprio da base: não tira tempo das outras
        PRAZO["esgotado"] = False
        try:
            r = fn()
        except Exception as e:
            r = {"resultado": "indisponivel", "em": AGORA, "nota": erro_conferencia(e)}
        gasto = round(time.monotonic() - agora)
        if PRAZO["esgotado"]:  # a base não foi conferida por inteiro no prazo: não grava resultado parcial
            pelo = f"teto da base, {teto} s" if agora + teto <= fim_total else f"fim do prazo da conferência, {round(fim_total - agora)} s"
            if out.get(fonte):
                out[fonte] = {**marcar_sem_conferencia(out[fonte], f"não conferida nesta coleta (tempo esgotado: {pelo})"),
                              "duracaoUltimaTentativaSeg": gasto}
            print(f"  {fonte:20} não conferida nesta coleta (tempo esgotado: {pelo}) — fica a conferência anterior")
            continue
        r = registrar(fonte, r, out)
        r["duracaoSeg"] = r.get("duracaoSeg") or gasto
        if r.get("ultimaTentativa") == AGORA and r.get("ultimaTentativaResultado") == "indisponivel":
            out[fonte] = r = {**r, "coletasSemConferencia": int(r.get("coletasSemConferencia") or 0) + 1}
        else:
            r.pop("coletasSemConferencia", None)
        if r.get("ultimaTentativa") == AGORA and r.get("ultimaTentativaResultado") == "indisponivel":
            print(f"  {fonte:20} indisponível nesta coleta — {r.get('ultimaTentativaMotivo') or 'sem motivo'}; fica a conferência de {str(r.get('em'))[:16]}")
        else:
            print(f"  {fonte:20} {r['resultado']:15} {r.get('conferidos', 0)} itens  {r.get('nota', '')}")
    for f, r in out.items():
        if int(r.get("coletasSemConferencia") or 0) >= AVISO_SEM_CONFERENCIA:
            print(f"  ⚠️ {f}: {r['coletasSemConferencia']} coletas seguidas sem conferência (última conferência em {str(r.get('em'))[:16]})")
    SAIDA.write_text(json.dumps({"geradoEm": AGORA, "fontes": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ validacao_fontes.json — {sum(1 for r in out.values() if r['resultado'] in ('confere', 'mudou_na_fonte'))} fontes conferidas, "
          f"{sum(1 for r in out.values() if r['resultado'] == 'diverge')} com divergência, {sum(1 for r in out.values() if r['resultado'] == 'indisponivel')} indisponíveis")


if __name__ == "__main__":
    sys.exit((reavaliar_emendas() if "--reavaliar-emendas" in sys.argv else main()) or 0)
