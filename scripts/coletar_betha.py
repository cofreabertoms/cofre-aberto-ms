#!/usr/bin/env python3
"""
Cofre Aberto MS — coleta Betha Cloud de prefeituras e câmaras do interior (expansão do interior, 14/12/2026).

Grava no MESMO esquema das coletas Fiorilli (dados/prefeituras/<cidade>.json e dados/camaras/<cidade>.json),
para as páginas, a conferência com o SICONFI e o ICP valerem sem regra nova:
  - prefeitura: empenhos do ano da entidade principal (nome confirmado nos registros), um a um, com natureza
    (6 dígitos); fundos e demais entidades do Executivo só em totais por natureza/mês (conferência SICONFI),
    previdência própria separada; folha só em totais por mês/órgão (prefeito e vice com nome e valores);
    diárias por cargo (nome só de prefeito e vice); contratos do ano sem o fiscal; notas fiscais recebidas
    quando o portal publica, com link do documento e sem vínculo inventado com empenho;
  - câmara: empenhos do ano com natureza, diárias e despesas de cada vereador (favorecido = vereador),
    subsídio da folha, folha agregada por cargo (sem nome de servidor), contratos do ano e, onde houver,
    CEAP como empenhos de indenização por vereador (não são notas individuais).

Como a natureza entra: a listagem de empenhos da Betha não traz a natureza, mas o filtro
"mascaraElemento" traz (natureza de 6 dígitos + subelemento). A coleta busca os empenhos por natureza
(uma consulta por natureza, com todas as máscaras dela) e confere a contagem contra o total do ano da
entidade: empenho sem máscara não some — entra sem natureza, com aviso, e a conferência com o SICONFI
mostra a diferença.

Travas e dados pessoais:
  - entidade confirmada pelo nome e pelo IBGE em /api/portal antes de qualquer leitura, e pelo nome da
    entidade nos próprios registros (nomeEntidade); sem confirmação, nada é gravado;
  - CPF nunca é gravado: nome de fornecedor/emitente com CPF é limpo na coleta, documento de pessoa
    física sai mascarado e a consulta de folha que traz CPF é lida só em totais (totalizadores);
  - nome de servidor comum nunca é gravado: folha só em totais, diárias somadas por cargo; nome só de
    prefeito, vice e vereadores em exercício (TSE 2024 + folha/diárias, scripts/vereadores_tse.py);
  - o token anônimo nunca vai para log nem arquivo (scripts/betha_transparencia.py).

Uso: python3 scripts/coletar_betha.py prefeitura|camara "Cidade" [...]
     python3 scripts/coletar_betha.py --todas-prefeituras | --todas-camaras
"""

import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import agora_local as _agora_local_cg  # noqa: E402 — datas em Campo Grande
import json, os, re, sys, unicodedata
from collections import Counter, defaultdict
from regra_cnpj import e_empresa, documento_publico, cnpj_fmt  # noqa: E402 — regra única CNPJ × CPF (25/12/2026)
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from betha_transparencia import Betha, PORTAL  # noqa: E402
import vereadores_tse as vtse  # noqa: E402
import primeiro_escalao as pe  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
CONFIG = RAIZ / "config" / "betha_portais.json"
ANO = int(os.environ.get("ANO_REF") or _agora_local_cg().year)
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro",
         "outubro", "novembro", "dezembro"]
MIN_SERVIDORES_PREF = 100  # mesma trava da coleta Fiorilli: folha de prefeitura menor que isso está incompleta

# nomes do elemento de despesa (mesma tabela das páginas de prefeitura) para a categoria da câmara
ELEMENTO = {"00": "Sem elemento", "01": "Aposentadorias e reformas", "03": "Pensões",
            "04": "Contratação por tempo determinado", "05": "Outros benefícios previdenciários",
            "06": "Benefício mensal ao deficiente e ao idoso", "07": "Contribuição a entidades fechadas de previdência",
            "08": "Outros benefícios assistenciais do servidor", "11": "Vencimentos e vantagens fixas",
            "13": "Obrigações patronais", "14": "Diárias", "16": "Outras despesas variáveis de pessoal",
            "18": "Auxílio financeiro a estudantes", "21": "Juros sobre a dívida por contrato",
            "22": "Outros encargos sobre a dívida por contrato", "30": "Material de consumo",
            "31": "Premiações", "32": "Material de distribuição gratuita", "33": "Passagens e locomoção",
            "34": "Outras despesas de pessoal (terceirização)", "35": "Serviços de consultoria",
            "36": "Serviços de terceiros — pessoa física", "37": "Locação de mão de obra",
            "39": "Serviços de terceiros — pessoa jurídica", "40": "Serviços de tecnologia da informação",
            "41": "Contribuições", "43": "Subvenções sociais", "46": "Auxílio-alimentação",
            "47": "Obrigações tributárias e contributivas", "48": "Outros auxílios financeiros a pessoas físicas",
            "49": "Auxílio-transporte", "51": "Obras e instalações", "52": "Equipamentos e material permanente",
            "61": "Aquisição de imóveis", "70": "Rateio pela participação em consórcio público",
            "71": "Principal da dívida contratual", "91": "Sentenças judiciais",
            "92": "Despesas de exercícios anteriores", "93": "Indenizações e restituições",
            "94": "Indenizações trabalhistas", "95": "Indenização pela execução de trabalhos de campo",
            "96": "Ressarcimento de despesas de pessoal requisitado", "97": "Aporte para déficit atuarial do RPPS"}
# elementos de pessoal/indenização: o histórico do empenho costuma trazer nome de servidor — não é gravado
ELEMENTOS_SEM_DESCRICAO = {"01", "03", "04", "05", "08", "11", "13", "14", "16", "18", "34", "36", "46",
                           "48", "49", "93", "94", "95", "96"}

CPF_TXT = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")
PREF_RE = re.compile(r"^\s*(VICE[ -]?)?PREFEIT[OA]( MUNICIPAL)?\s*$", re.I)
RPPS_RE = re.compile(r"PREV(?!EN)|APOSENT|PENS(AO|OES)|\bRPPS\b")
NAO_PREFEITURA = r"\b(FUNDO|FUND|FUNDEB|FUNDACAO|PREVID\w*|INSTITUTO|INST|CAMARA|AUTARQ\w*|SAAE|CONSORCIO|HOSPITAL|SECRETARIA|AGENCIA|EMPRESA|SERVICO|RPPS|ASSOCIACAO)\b"


def log(m):
    print(m, flush=True)


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ",
                  unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper())).strip()


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-",
                  unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()).strip("-")


def _cidade_no_nome(nome_norm, cidade):
    return all(p in nome_norm.split() for p in norm(cidade).split() if len(p) > 2)


def entidade_e_prefeitura(nome, cidade):
    """Mesma regra da coleta Fiorilli (scripts/coletar_prefeituras_ms.py): prefeitura/município da cidade,
    nunca fundo, fundação, previdência, instituto, câmara, autarquia etc."""
    n = norm(nome)
    if re.search(NAO_PREFEITURA, n) or not re.search(r"\b(PREFEITURA|PREF|MUNICIPIO|PM)\b", n):
        return False
    return _cidade_no_nome(n, cidade)


def entidade_e_camara(nome, cidade):
    n = norm(nome)
    # "CM <cidade> - CONSOLIDADO" (Novo Horizonte do Sul, 15/12/2026) também é a câmara
    return ("CAMARA" in n.split() or n.startswith("CM ")) and _cidade_no_nome(n, cidade)


def e_rpps(nome):
    return bool(RPPS_RE.search(norm(nome)))


def limpa_nome(t):
    """Nome de fornecedor/emitente/contratado sem CPF (MEI traz o CPF na razão social ou colado no fim)."""
    t = CPF_TXT.sub("", t or "")
    t = re.sub(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}", "", t)  # CNPJ no nome sai (documento vai em campo próprio)
    t = re.sub(r"\d{11,}", "", t)  # CPF/CNPJ colado no nome, mesmo grudado em letra
    return re.sub(r"\s+", " ", t).strip(" -–—·,") or None


def limpa_texto(t, limite=300):
    t = CPF_TXT.sub("•••", t or "")
    t = re.sub(r"\d{11,}", "•••", t)  # sequência longa de dígitos (CPF ou número de ofício) não é publicada
    return re.sub(r"\s+", " ", t).strip()[:limite] or None


def documento(doc, nome=None):
    """CNPJ formatado; pessoa física "***.***.***-**" (nenhum dígito); número inválido ou parcial não é publicado.
    25/12/2026 (aprovado pelo dono em 25/12/2026): regra única de scripts/regra_cnpj.py, a mesma de todos os coletores
    (Betha, Elotech, Ágili, Megasoft e Quality usam esta função)."""
    return documento_publico(doc, nome)


def nome_credor(r):
    """Credor vem como objeto {nomeCredor} na execução/CEAP e como texto nas diárias."""
    c = r.get("credor")
    return c.get("nomeCredor") if isinstance(c, dict) else c


def documento_credor(r):
    """CNPJ do credor SE a consulta trouxer (16/12/2026): a listagem Betha conhecida só
    traz nomeCredor, e sem CNPJ a ligação contrato×empenho fica não verificada. Se um
    campo de documento aparecer no objeto credor ou no registro, captura só CNPJ
    (14 dígitos, sem zeros de CPF completado); CPF nunca é gravado."""
    fontes = []
    c = r.get("credor")
    if isinstance(c, dict):
        fontes += [v for k, v in c.items() if re.search(r"cnpj|documento|cpf", k, re.I)]
    fontes += [r.get(k) for k in ("cnpjCredor", "documentoCredor", "cnpjCpfCredor", "cpfCnpjCredor")]
    for doc in fontes:  # 25/12/2026: regra única de scripts/regra_cnpj.py (só CNPJ de empresa; CPF nunca)
        d = re.sub(r"\D", "", str(doc or ""))
        if len(d) == 14 and e_empresa(d, nome_credor(r)):
            return cnpj_fmt(d)
    return None


def valor(x):
    return round(float(x), 2) if isinstance(x, (int, float)) else None


def data10(x):
    m = re.match(r"(\d{4}-\d{2}-\d{2})", str(x or ""))
    return m.group(1) if m else None


def portais(tipo=None, cidade=None):
    cfg = json.load(open(CONFIG, encoding="utf-8"))["portais"]
    return [p for p in cfg if (not tipo or p["tipo"] == tipo)
            and (not cidade or norm(p["cidade"]) == norm(cidade))]


def consultas(b):
    """Consultas do portal pelo título (os ids mudam de portal para portal)."""
    out = []
    for g in b.menu():
        for c in g.get("consultas") or []:
            if c.get("tipo") == "CONSULTA_PADRAO":
                out.append(c)
    return out


def achar(cs, *padroes, excluir=r"educa"):
    """Primeira consulta cujo título casa com um dos padrões (na ordem), fora as de Educação."""
    for pad in padroes:
        for c in cs:
            t = " ".join((c.get("titulo") or "").split()).rstrip(".")  # ponto final/espaço duplo nos títulos
            if re.search(pad, t, re.I) and not (excluir and re.search(excluir, t, re.I)):
                return c["id"], t
    return None, None


def abrir(cfg):
    """Trava de entidade: nome e IBGE do /api/portal têm de ser os do cadastro confirmado."""
    b = Betha(cfg["hash"])
    p = b.portal() or {}
    if str(p.get("codigoIbge")) != str(cfg["ibge"]):
        raise ValueError(f"entidade não confirmada: o portal é de IBGE {p.get('codigoIbge')}, "
                         f"esperado {cfg['ibge']} — nada lido")
    nome = p.get("nome") or ""
    ok = entidade_e_prefeitura(nome, cfg["cidade"]) if cfg["tipo"] == "prefeitura" \
        else entidade_e_camara(nome, cfg["cidade"])
    if not ok and not (cfg.get("nomeGenerico") and "TRANSPARENCIA" in norm(nome)):
        # nome genérico no portal (Mundo Novo câmara): vale o IBGE conferido acima e a
        # entidade é confirmada pelo nome nos registros antes de gravar
        raise ValueError(f"entidade não confirmada pelo nome no portal: {nome!r} — nada lido")
    return b, nome


def escolher_principal(b, cid_exec, principais, avisos):
    """Grafias da entidade principal nos registros. A mesma entidade pode aparecer em duas grafias
    (Rio Brilhante câmara: só uma com empenho no ano; Mundo Novo prefeitura: as duas com empenho
    no ano). Coleta as grafias com empenho no ano, somadas, com aviso visível; nenhuma com empenho
    no ano = entidade não confirmada, aborta sem gravar."""
    if len(principais) == 1:
        return principais
    com_ano = [e for e in principais
               if b.total_filtro(cid_exec, {"anoExercicio": [ANO], "nomeEntidade": [e]}) > 0]
    if not com_ano:
        raise ValueError(f"entidade principal não confirmada nos registros ({len(principais)} candidatas, "
                         f"nenhuma com empenhos em {ANO}) — nada gravado")
    avisos.append("o portal traz a entidade em mais de uma grafia; coletadas as grafias com empenhos em "
                  f"{ANO}, somadas: " + "; ".join(com_ano))
    return com_ano


def empenhos_por_natureza(b, cid, entidades, avisos, rotulo):
    """Empenhos do ano das entidades, com a natureza de cada um (busca por máscara do elemento).
    Devolve [(registro, natureza6|None)]; empenho sem máscara entra sem natureza, com aviso."""
    base = {"anoExercicio": [ANO]}
    if entidades:
        base["nomeEntidade"] = entidades
    total = b.total_filtro(cid, base)
    mascaras = [m for m in b.valores_filtro(cid, "mascaraElemento") if m and re.fullmatch(r"\d{14}", str(m))]
    por_nat = defaultdict(list)
    for m in mascaras:
        por_nat[str(m)[:6]].append(str(m))
    out = []
    for nat in sorted(por_nat):
        regs, _ = b.registros_filtro(cid, {**base, "mascaraElemento": por_nat[nat]})
        out += [(r, nat) for r in regs]
    if len(out) < total:  # empenho sem máscara do elemento na fonte: não some, entra sem natureza
        regs, _ = b.registros_filtro(cid, base)
        chave = lambda r: (str(r.get("numeroEmpenho")), data10(r.get("dataEmpenho")),
                           norm(nome_credor(r)), valor(r.get("valorEmpenho")))
        vistos = Counter(chave(r) for r, _ in out)
        faltam = []
        for r in regs:
            k = chave(r)
            if vistos[k]:
                vistos[k] -= 1
            else:
                faltam.append(r)
        if faltam:
            avisos.append(f"{rotulo}: {len(faltam)} empenho(s) de {ANO} sem natureza de despesa na fonte "
                          f"(entram sem natureza; a conferência com o SICONFI mostra a diferença)")
            out += [(r, None) for r in faltam]
    elif len(out) > total:
        avisos.append(f"{rotulo}: a busca por natureza devolveu {len(out)} registros para {total} empenhos "
                      f"do ano (problema na fonte, duplicidade) — os registros ficam como a fonte publica")
    return out, total


def item_prefeitura(r, nat):
    el = nat[4:6] if nat else None
    return {"data": data10(r.get("dataEmpenho")), "empenho": str(r.get("numeroEmpenho") or "") or None,
            "natureza": nat, "fornecedor": limpa_nome(nome_credor(r)),
            "documento": documento_credor(r),  # CNPJ se a consulta trouxer; sem ele, ligação não verificada
            "empenhado": valor(r.get("valorEmpenho")), "liquidado": valor(r.get("valorLiquidadoEmpenho")),
            "pago": valor(r.get("valorPagoEmpenho")),
            "descricao": None if el in ELEMENTOS_SEM_DESCRICAO else limpa_texto(r.get("historicoEmpenho"))}


def por_natureza_mes(itens):
    s = defaultdict(lambda: defaultdict(float))
    for x in itens:
        if x.get("natureza") and x.get("data") and x.get("empenhado") is not None:
            s[x["natureza"]][x["data"][5:7]] = round(s[x["natureza"]][x["data"][5:7]] + x["empenhado"], 2)
    return {n: dict(sorted(ms.items())) for n, ms in sorted(s.items())}


def contratos(b, cid, entidade, avisos):
    """Contratos assinados no ano, sem o fiscal (servidor comum) e sem sócios pessoa física."""
    if not cid:
        return None
    try:
        regs, total = b.registros_filtro(cid, {"ano": [ANO], "nomeEntidade": entidade if isinstance(entidade, list) else [entidade]})
    except Exception as e:
        avisos.append(f"contratos: a consulta não respondeu ({type(e).__name__})")
        return None
    lista = [{"numero": str(r.get("numero") or "") or None, "contratado": limpa_nome(r.get("nomeContratado")),
              "documento": documento(r.get("cnpjCpfContratado"), r.get("nomeContratado")), "objeto": limpa_texto(r.get("objeto")),
              "valorFinal": valor(r.get("valorFinal")), "assinatura": data10(r.get("dataAssinatura")),
              "vigenciaInicial": data10(r.get("dataVigenciaInicial")),
              "vigenciaFinal": data10(r.get("dataVigenciaFinal")),
              "situacao": (r.get("situacao") or "").strip() or None,
              "tipo": (r.get("tipo") or "").strip() or None} for r in regs]
    lista.sort(key=lambda x: x.get("assinatura") or "", reverse=True)
    return {"ano": ANO, "quantidade": len(lista), "totalFonte": total, "lista": lista}


def valor_diaria(r):
    """Valor líquido da diária: valorAtualizado já desconta a anulação (valorPagamento é o bruto
    antes de anular); sem atualizado na fonte, cai para o pagamento."""
    v = valor(r.get("valorAtualizado"))
    return v if v is not None else valor(r.get("valorPagamento"))


def diarias_ano(b, cid, entidade):
    if not cid:
        return []
    filtro = {"dataEmpenho": [{"minRange": f"{ANO}-01-01", "maxRange": f"{ANO}-12-31"}],
              "nomeEntidade": entidade if isinstance(entidade, list) else [entidade]}
    regs, _ = b.registros_filtro(cid, filtro)
    return regs


def anterior(tipo, cidade):
    p = DADOS / ("prefeituras" if tipo == "prefeitura" else "camaras") / f"{slug(cidade)}.json"
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def gravar(tipo, cidade, dados):
    pasta = DADOS / ("prefeituras" if tipo == "prefeitura" else "camaras")
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"{slug(cidade)}.json").write_text(
        json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")


# ─────────────────────────────────────────── prefeitura ───────────────────────────────────────────

def quadro_ativo(b, cs, avisos):
    """Quadro ativo com remuneração contratual (consulta "Servidores Públicos Ativos"), só em
    totais por vínculo e situação. Não é a folha do mês: remuneração contratual não inclui
    descontos nem o pago no mês. Nenhum nome de servidor é gravado (decisão do dono de
    16/12/2026, item 3: publicar rotulado exatamente como quadro ativo/remuneração contratual)."""
    cid, _ = achar(cs, r"^servidores públicos ativos$")
    if not cid:
        return None
    try:
        regs, total = b.registros_filtro(cid, {})
    except Exception as e:
        avisos.append(f"quadro ativo: a consulta não respondeu ({type(e).__name__})")
        return None
    if not regs:
        return None
    por_vinculo, por_situacao = {}, {}
    for r in regs:
        v = valor(r.get("valorRemuneracaoContratual")) or 0
        for destino, chave in ((por_vinculo, (r.get("vinculoEmpregaticio") or "vínculo não informado").strip()),
                               (por_situacao, (r.get("situacao") or "situação não informada").strip())):
            d = destino.setdefault(chave, {"servidores": 0, "remuneracaoContratual": 0.0})
            d["servidores"] += 1
            d["remuneracaoContratual"] = round(d["remuneracaoContratual"] + v, 2)
    return {"servidores": len(regs), "totalFonte": total,
            "remuneracaoContratual": round(sum(valor(r.get("valorRemuneracaoContratual")) or 0
                                               for r in regs), 2),
            "porVinculo": dict(sorted(por_vinculo.items(),
                                      key=lambda kv: -kv[1]["remuneracaoContratual"])),
            "porSituacao": dict(sorted(por_situacao.items(),
                                       key=lambda kv: -kv[1]["remuneracaoContratual"]))}


def folha_prefeitura(b, cs, entidade, ant, avisos, nao_verificado):
    """Folha só em totais: totalizadores por competência (bruto, líquido, descontos) e, no mês mais
    recente publicado, totais por órgão e prefeito/vice. Nenhum nome de servidor é gravado; a consulta
    que traz CPF só é lida pelos totalizadores."""
    cid, _ = achar(cs, r"^servidores e remunerações - detalhamento$", r"servidores e remunera", r"servidores / remunerações",
                   r"^folha de pagamento$")
    if not cid:
        # 16/12/2026 (Nova Andradina, correção de erro nosso): a folha mensal existe como
        # consulta AGRUPADOR "Folha de Pagamento." — consultas() só lista CONSULTA_PADRAO e a
        # folha ficava "não verificado" sem ser. O quadro ativo entra rotulado à parte.
        for g in b.menu():
            for c in g.get("consultas") or []:
                titulo = " ".join((c.get("titulo") or "").split()).rstrip(".")
                if c.get("tipo") == "AGRUPADOR" and re.match(r"^folha de pagamento$", titulo, re.I):
                    cid = c["id"]
    qa = quadro_ativo(b, cs, avisos)
    if not cid:
        hoje = _agora_local_cg().strftime("%d/%m/%Y")
        nao_verificado["folha"] = (f"não verificado: em {hoje} o portal de transparência estava no ar, "
                                   "mas não tem consulta de servidores e remunerações nem folha de "
                                   "pagamento mensal no menu"
                                   + ("; o quadro ativo com a remuneração contratual está publicado "
                                      "à parte e não é a folha do mês" if qa else ""))
        folha = {"porMes": {}, "mesesSemPublicacao": [], "prefeitoVice": {}, "primeiroEscalao": {}}
        if qa:
            folha["quadroAtivo"] = qa
        return folha
    # competência vem "AAAA-MM" na maioria e "MM/AAAA" no agrupador (Nova Andradina)
    try:
        comps = [str(x) for x in b.valores_filtro(cid, "competencia")]
    except Exception:
        comps = []
    comp_de = (lambda mes: f"{mes:02d}/{ANO}") if any(
        re.fullmatch(rf"\d{{2}}/{ANO}", c) for c in comps) else (lambda mes: f"{ANO}-{mes:02d}")
    agora = _agora_local_cg()
    por_mes, sem, incompletos = {}, [], []
    ant_mes = ((ant.get("folha") or {}).get("porMes") or {})
    for mes in range(1, agora.month + 1):
        comp = comp_de(mes)
        try:
            n = b.total_filtro(cid, {"competencia": [comp], "nomeEntidade": entidade if isinstance(entidade, list) else [entidade]})
            if not n:  # algumas instalações não filtram a folha por entidade
                n = b.total_filtro(cid, {"competencia": [comp]})
                filtro = {"competencia": [comp]}
            else:
                filtro = {"competencia": [comp], "nomeEntidade": entidade if isinstance(entidade, list) else [entidade]}
        except Exception as e:
            sem.append(f"{mes:02d}")
            avisos.append(f"folha de {MESES[mes - 1]}: a consulta não respondeu ({type(e).__name__})")
            continue
        if not n:
            sem.append(f"{mes:02d}")
            continue
        if n < MIN_SERVIDORES_PREF:
            incompletos.append(f"{mes:02d}")
            continue
        tot = {x.get("campo"): x.get("valor") for x in b.totalizadores(cid, filtro)}
        bruto, liquido = valor(tot.get("valorRemuneracaoBruta")), valor(tot.get("valorRemuneracaoLiquida"))
        descontos = valor(tot.get("valorDescontos"))
        if descontos is None and bruto is not None and liquido is not None:
            descontos = round(bruto - liquido, 2)
        reg = {"servidores": n, "proventos": bruto, "descontos": descontos, "liquido": liquido}
        if (ant_mes.get(f"{mes:02d}") or {}).get("porOrgao"):
            reg["porOrgao"] = ant_mes[f"{mes:02d}"]["porOrgao"]
        por_mes[f"{mes:02d}"] = reg
    if incompletos:
        nao_verificado["folha"] = ("não verificado: a folha publicada no portal tem menos de "
                                   f"{MIN_SERVIDORES_PREF} pessoas em {', '.join(MESES[int(m) - 1] for m in incompletos)} "
                                   f"de {ANO} (publicação incompleta); esses meses ficam fora dos totais")
    primeiro_escalao = dict((ant.get("folha") or {}).get("primeiroEscalao") or (ant.get("folha") or {}).get("prefeitoVice") or {})
    if por_mes:
        ult = max(por_mes)
        comp = comp_de(int(ult))
        try:  # totais por órgão do mês mais recente (só somas; nome de servidor não é gravado)
            regs, _ = b.registros_filtro(cid, {"competencia": [comp], "nomeEntidade": entidade if isinstance(entidade, list) else [entidade]},
                                         lote=5, limite=5)
            if regs and not any(r.get("orgao") or r.get("organograma") for r in regs):
                # agrupador sem órgão no registro (e com CPF): totais por órgão só pelos
                # filtros/totalizadores da própria consulta, sem ler registro a registro
                orgs = {}
                for org in b.valores_filtro(cid, "orgao"):
                    if not org:
                        continue
                    f = {"competencia": [comp], "orgao": [org]}
                    n_org = b.total_filtro(cid, f)
                    if not n_org:
                        continue
                    tot = {x.get("campo"): x.get("valor") for x in b.totalizadores(cid, f)}
                    orgs[str(org).strip()] = {"servidores": n_org,
                                              "liquido": valor(tot.get("valorRemuneracaoLiquida")) or 0.0}
                if orgs:
                    por_mes[ult]["porOrgao"] = dict(sorted(orgs.items(),
                                                           key=lambda kv: -kv[1]["liquido"]))
            else:
                regs, _ = b.registros_filtro(cid, {"competencia": [comp], "nomeEntidade": entidade if isinstance(entidade, list) else [entidade]})
                if not regs:
                    regs, _ = b.registros_filtro(cid, {"competencia": [comp]})
                orgs = defaultdict(lambda: {"servidores": 0, "liquido": 0.0})
                for r in regs:
                    o = orgs[(r.get("orgao") or r.get("organograma") or "órgão não informado").strip()]
                    o["servidores"] += 1
                    o["liquido"] = round(o["liquido"] + (r.get("valorRemuneracaoLiquida") or 0), 2)
                por_mes[ult]["porOrgao"] = dict(sorted(orgs.items(), key=lambda kv: -kv[1]["liquido"]))
        except Exception as e:
            avisos.append(f"folha por órgão de {MESES[int(ult) - 1]}: a consulta não respondeu ({type(e).__name__})")
        try:  # prefeito e vice: agentes políticos, com nome e valores do mês
            cargos = [c for c in b.valores_filtro(cid, "cargoAtual") if c and pe.eh_primeiro_escalao(str(c))]
            pv = []
            for cargo in cargos:
                f = {"competencia": [comp], "cargoAtual": [cargo], "nomeEntidade": entidade if isinstance(entidade, list) else [entidade]}
                regs, _ = b.registros_filtro(cid, f)
                if not regs:
                    f = {"competencia": [comp], "cargoAtual": [cargo]}
                    regs, _ = b.registros_filtro(cid, f)
                    ents = entidade if isinstance(entidade, list) else [entidade]
                    regs = [r for r in regs if not r.get("nomeEntidade") or r.get("nomeEntidade") in ents]
                tot = {x.get("campo"): x.get("valor") for x in b.totalizadores(cid, f)}
                bruto = valor(tot.get("valorRemuneracaoBruta"))
                liquido = valor(tot.get("valorRemuneracaoLiquida"))
                for r in regs:
                    nome = limpa_nome(r.get("nomeServidor"))
                    if nome:
                        bruto_r = valor(r.get("valorRemuneracaoBruta")) if valor(r.get("valorRemuneracaoBruta")) is not None else (bruto if len(regs) == 1 else None)
                        liq_r = valor(r.get("valorRemuneracaoLiquida"))
                        pv.append(pe.item(nome, str(cargo), bruto_r,
                                          round(bruto_r - liq_r, 2) if bruto_r is not None and liq_r is not None else None,
                                          liq_r, r.get("orgao") or r.get("organograma"), r))
            if pv:
                primeiro_escalao[ult] = pe.ordenar(pv)
        except Exception as e:
            avisos.append(f"primeiro escalão na folha: a consulta não respondeu ({type(e).__name__})")
    folha = {"porMes": por_mes, "mesesSemPublicacao": sem, "primeiroEscalao": primeiro_escalao, "prefeitoVice": pe.prefeito_vice(primeiro_escalao)}
    if qa:
        folha["quadroAtivo"] = qa
    return folha


def notas_recebidas(b, cs, avisos, nao_verificado):
    """Notas fiscais recebidas publicadas pelo portal, com link do documento. O portal não vincula a
    nota ao empenho/liquidação nesta consulta: nenhum vínculo é inventado."""
    cid, _ = achar(cs, r"^notas fiscais recebidas$")
    if not cid:
        return None
    try:
        regs, total = b.registros_filtro(
            cid, {}, sort_by="dataEmissao", sort_dir="desc",
            parar=lambda r: (data10(r.get("dataEmissao")) or "9999") < f"{ANO}-01-01")
    except Exception as e:
        avisos.append(f"notas fiscais recebidas: a consulta não respondeu ({type(e).__name__})")
        return None
    lista = [{"data": data10(r.get("dataEmissao")), "numero": str(r.get("numero") or "") or None,
              "emitente": limpa_nome(r.get("nomeEmitente")), "documento": documento(r.get("cpfCnpjEmitente"), r.get("nomeEmitente")),
              "valor": valor(r.get("valorTotal")), "status": (r.get("status") or "").strip() or None,
              "link": r.get("link") if str(r.get("link") or "").startswith("https://") else None}
             for r in regs if (data10(r.get("dataEmissao")) or "")[:4] == str(ANO)]
    lista.sort(key=lambda x: x.get("data") or "", reverse=True)
    if lista:
        ultima = lista[0]["data"]
        nao_verificado["notasFiscais"] = (
            "não verificado: o portal publica as notas fiscais recebidas, mas não vincula cada nota ao "
            "empenho ou à liquidação nesta consulta, e a cobertura não é conferida; "
            f"a nota mais recente publicada é de {ultima[8:10]}/{ultima[5:7]}/{ultima[:4]}")
    return {"ano": ANO, "quantidade": len(lista), "total": round(sum(x["valor"] or 0 for x in lista), 2),
            "totalHistoricoFonte": total, "lista": lista}


def coletar_prefeitura(cfg):
    cidade = cfg["cidade"]
    log(f"Coletando Prefeitura de {cidade} (Betha Cloud)…")
    b, nome_portal = abrir(cfg)
    cs = consultas(b)
    cid_exec, _ = achar(cs, r"^execução detalhada d[ae]s? despesas$", r"^despesas pagas$")
    if not cid_exec:
        raise ValueError("o portal não tem a consulta de execução detalhada de despesas — nada gravado")
    entidades = [e for e in b.valores_filtro(cid_exec, "nomeEntidade") if e]
    principais = [e for e in entidades if entidade_e_prefeitura(e, cidade)]
    avisos, nao_verificado = [], {}
    principal = escolher_principal(b, cid_exec, principais, avisos)
    rpps = [e for e in entidades if e not in principal and e_rpps(e)]
    outras = [e for e in entidades if e not in principal and e not in rpps]

    regs, _ = empenhos_por_natureza(b, cid_exec, principal, avisos, "prefeitura")
    lista = [item_prefeitura(r, nat) for r, nat in regs]
    lista.sort(key=lambda x: (x.get("data") or "", x.get("empenho") or ""), reverse=True)
    if not lista:
        raise ValueError(f"nenhum empenho de {ANO} com o nome da prefeitura — nada gravado")
    despesas = {"totalEmpenhado": round(sum(x["empenhado"] or 0 for x in lista), 2),
                "totalLiquidado": round(sum(x["liquidado"] or 0 for x in lista), 2),
                "totalPago": round(sum(x["pago"] or 0 for x in lista), 2),
                "empenhos": len(lista), "empenhadoPorNaturezaMes": por_natureza_mes(lista), "lista": lista}

    outras_ent = {}
    for rot, grupo in (("outras", outras), ("rpps", rpps)):
        if not grupo:
            continue
        regs_g, _ = empenhos_por_natureza(b, cid_exec, grupo, avisos, rot)
        itens_g = [item_prefeitura(r, nat) for r, nat in regs_g]
        nome_g = grupo[0] if len(grupo) == 1 else (
            "Previdência própria do município (entidades do portal)" if rot == "rpps"
            else "Fundos e demais entidades do Executivo (entidades do portal)")
        outras_ent[rot] = {"nome": nome_g, "entidades": grupo, "empenhos": len(itens_g),
                           "empenhadoPorNaturezaMes": por_natureza_mes(itens_g)}

    cid_diar, _ = achar(cs, r"^despesas de diárias e viagens$", r"diárias e viagens")
    diar = []
    try:
        for r in diarias_ano(b, cid_diar, principal):
            cargo = (r.get("cargoCredor") or "").strip() or None
            diar.append({"data": data10(r.get("dataEmpenho")),
                         "favorecido": limpa_nome(nome_credor(r))
                         if cargo and PREF_RE.match(cargo) else None,
                         "cargo": cargo, "valor": valor_diaria(r)})
    except Exception as e:
        avisos.append(f"diárias: a consulta não respondeu ({type(e).__name__})")
    diar.sort(key=lambda x: x.get("data") or "", reverse=True)
    if not diar:
        nao_verificado["diarias"] = (f"não verificado: a consulta de diárias do portal não devolveu "
                                     f"diárias de {ANO} da prefeitura nesta coleta")

    ant = anterior("prefeitura", cidade)
    folha = folha_prefeitura(b, cs, principal, ant, avisos, nao_verificado)
    cid_contr, _ = achar(cs, r"^contratos$", r"^relação dos contratos$")
    contr = contratos(b, cid_contr, principal, avisos)
    notas = notas_recebidas(b, cs, avisos, nao_verificado)
    agora = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    dados = {"cidade": cidade, "ibge": str(cfg["ibge"]), "ultimaAtualizacao": agora,
             "sistema": "Betha Cloud",
             "fonte": f"Portal de transparência da prefeitura (Betha Cloud) — {agora[:10]}",
             "portalOficial": PORTAL + cfg["hash"], "codigoEntidade": principal[0],
             "entidadeNosRegistros": principal, "despesas": despesas,
             "diarias": {"total": round(sum(x["valor"] or 0 for x in diar), 2),
                         "quantidade": len(diar), "lista": diar},
             "folha": folha, "outrasEntidadesExecutivo": outras_ent,
             "naoVerificado": nao_verificado, "avisos": avisos}
    if contr:
        dados["contratos"] = contr
    if notas:
        dados["notasFiscaisRecebidas"] = notas
    gravar("prefeitura", cidade, dados)
    log(f"  {cidade}: {len(lista)} empenhos, {len(diar)} diárias, folha {len(folha['porMes'])} meses, "
        f"{(contr or {}).get('quantidade', 0)} contratos, {(notas or {}).get('quantidade', 0)} notas recebidas")
    return dados

# ─────────────────────────────────────────── câmara ───────────────────────────────────────────

def coletar_camara(cfg):
    cidade = cfg["cidade"]
    log(f"Coletando Câmara Municipal de {cidade} (Betha Cloud)…")
    b, nome_portal = abrir(cfg)
    cs = consultas(b)
    cid_exec, _ = achar(cs, r"^execução detalhada d[ae]s? despesas$", r"^despesas pagas$")
    if not cid_exec:
        raise ValueError("o portal não tem a consulta de execução detalhada de despesas — nada gravado")
    entidades = [e for e in b.valores_filtro(cid_exec, "nomeEntidade") if e]
    principais = [e for e in entidades if entidade_e_camara(e, cidade)]
    avisos, nao_verificado = [], {}
    if not entidades:
        # 15/12/2026: Novo Horizonte do Sul — registros sem nome da entidade, mas o
        # portal confirma nome+IBGE na abertura; coleta sem filtro de entidade.
        principal = [nome_portal]
        avisos.append("os registros do portal não trazem o nome da entidade; a entidade foi "
                      "confirmada pelo nome e IBGE do portal na abertura da coleta")
        regs, _ = empenhos_por_natureza(b, cid_exec, None, avisos, "câmara")
    else:
        principal = escolher_principal(b, cid_exec, principais, avisos)
        regs = None
    if len(entidades) > 1:
        avisos.append("outras entidades no mesmo portal, fora desta coleta: "
                      + ", ".join(e for e in entidades if e not in principal))

    if regs is None:
        regs, _ = empenhos_por_natureza(b, cid_exec, principal, avisos, "câmara")
    despesas = []
    for r, nat in regs:
        el = nat[4:6] if nat else None
        pago, empenhado = valor(r.get("valorPagoEmpenho")), valor(r.get("valorEmpenho"))
        despesas.append({"data": data10(r.get("dataEmpenho")),
                         "fornecedor": limpa_nome(nome_credor(r)),
                         "cnpj": documento_credor(r), "categoria": ELEMENTO.get(el, f"Elemento {el}" if el else "Outros"),
                         "valor": pago if pago else empenhado,
                         "descricao": None if el in ELEMENTOS_SEM_DESCRICAO
                         else limpa_texto(r.get("historicoEmpenho")),
                         "empenho": str(r.get("numeroEmpenho") or "") or None, "elemento": el,
                         "natureza": nat, "pago": pago, "empenhado": empenhado})
    despesas.sort(key=lambda x: -(x.get("valor") or 0))
    if not despesas:
        raise ValueError(f"nenhum empenho de {ANO} com o nome da câmara — nada gravado")
    por_categoria = defaultdict(float)
    for x in despesas:
        por_categoria[x["categoria"]] = round(por_categoria[x["categoria"]] + (x["valor"] or 0), 2)
    inst = {"totalGeral": round(sum(x["valor"] or 0 for x in despesas), 2), "totalNotas": len(despesas),
            "entidadeNosRegistros": principal,
            "porCategoria": dict(sorted(por_categoria.items(), key=lambda kv: -kv[1])),
            "despesas": despesas}

    # vereadores: folha (subsídio) + diárias como vereador; depois a trava do TSE 2024
    vereadores = {}

    def _ver(nome):
        return vereadores.setdefault(norm(nome), {"nome": limpa_nome(nome) or nome, "cargo": "Vereador(a)"})

    cid_serv, _ = achar(cs, r"servidores públicos e remunerações", r"servidores e remunera", r"servidores / remunerações",
                        r"^servidores públicos$")
    folha = None
    if cid_serv:
        agora = _agora_local_cg()
        for recuo in range(4):
            mes = agora.month - recuo
            if mes < 1:
                break
            comp = f"{ANO}-{mes:02d}"
            try:
                regs_f, _ = b.registros_filtro(cid_serv, {"competencia": [comp],
                                                          "nomeEntidade": principal})
                if not regs_f:
                    regs_f, _ = b.registros_filtro(cid_serv, {"competencia": [comp]})
            except Exception as e:
                avisos.append(f"folha da câmara: a consulta não respondeu ({type(e).__name__})")
                break
            if not regs_f:
                continue
            por_cargo = defaultdict(lambda: {"servidores": 0, "proventos": 0.0})
            for r in regs_f:
                cargo = (r.get("cargoAtual") or r.get("organograma") or "cargo não informado").strip().upper()
                c = por_cargo[cargo]
                c["servidores"] += 1
                c["proventos"] = round(c["proventos"] + (r.get("valorRemuneracaoBruta") or 0), 2)
                if cargo.startswith("VEREADOR"):
                    v = _ver(r.get("nomeServidor"))
                    v["subsidioMensal"] = valor(r.get("valorRemuneracaoBruta"))
                    v["descontos"] = round((r.get("valorRemuneracaoBruta") or 0)
                                           - (r.get("valorRemuneracaoLiquida") or 0), 2)
                    v["referenciaFolha"] = f"{MESES[mes - 1]}/{ANO}"
            proventos = round(sum(c["proventos"] for c in por_cargo.values()), 2)
            if not proventos:
                # registros sem remuneração individual (Rio Brilhante): o total vem dos totalizadores
                # da consulta; subsídio individual fica "não verificado" (a fonte não publica por pessoa)
                try:
                    for tot in b.totalizadores(cid_serv, {"competencia": [comp]}):
                        if tot.get("campo") == "valorRemuneracaoBruta":
                            proventos = round(tot.get("valor") or 0, 2)
                except Exception:
                    pass
                if proventos:
                    nao_verificado["subsidio"] = ("não verificado: a folha da câmara publica só o total "
                                                  "da remuneração, sem cargo nem valor por pessoa")
            folha = {"competencia": comp, "servidores": len(regs_f),
                     "proventos": proventos,
                     "porCargo": dict(sorted(por_cargo.items(), key=lambda kv: -kv[1]["proventos"]))}
            break
    if not folha:
        nao_verificado["subsidio"] = ("não verificado: a folha de pagamento da câmara não devolveu "
                                      "servidores nas competências recentes do portal")

    cid_diar, _ = achar(cs, r"^despesas de diárias e viagens$", r"diárias e viagens")
    diarias_outros = {"pessoas": 0, "diarias": 0, "total": 0.0}
    nomes_outros = set()
    try:
        for r in diarias_ano(b, cid_diar, principal):
            cargo = (r.get("cargoCredor") or "").strip().upper()
            nome = limpa_nome(nome_credor(r))
            val = valor_diaria(r) or 0
            if cargo.startswith("VEREADOR") and nome:
                v = _ver(nome)
                v.setdefault("diarias", []).append(
                    {"data": data10(r.get("dataEmpenho")), "valor": val,
                     "descricao": limpa_texto(r.get("descricaoViagem"), 220)})
                v[f"totalDiarias{ANO}"] = round(v.get(f"totalDiarias{ANO}", 0) + val, 2)
                v[f"numDiarias{ANO}"] = v.get(f"numDiarias{ANO}", 0) + 1
            else:  # servidor/assessor: só somado, sem nome
                diarias_outros["diarias"] += 1
                diarias_outros["total"] = round(diarias_outros["total"] + val, 2)
                if nome:
                    nomes_outros.add(norm(nome))
    except Exception as e:
        avisos.append(f"diárias: a consulta não respondeu ({type(e).__name__})")
    diarias_outros["pessoas"] = len(nomes_outros)

    # CEAP/verba: empenhos de indenização por vereador (não são notas individuais). Lida antes da trava
    # do TSE: eleito/suplente fora da folha do mês, mas com CEAP paga no ano, tem evidência de exercício.
    cid_ceap, titulo_ceap = achar(cs, r"ceap|cota para exercício da atividade parlamentar|cotas? atividade parlamentar|verbas? indenizatórias?")
    regs_ceap = []
    if cid_ceap:
        try:
            regs_ceap, _ = b.registros_filtro(cid_ceap, {"anoExercicio": [ANO],
                                                         "nomeEntidade": principal})
            if not regs_ceap:
                regs_ceap, _ = b.registros_filtro(cid_ceap, {"anoExercicio": [ANO]})
            for r in regs_ceap:
                nome = limpa_nome(nome_credor(r))
                if nome and vtse.situacao_tse(nome, cidade):
                    _ver(nome)["ceap"] = True
        except Exception as e:
            avisos.append(f"CEAP: a consulta não respondeu ({type(e).__name__})")

    ficam, outros = vtse.separar(vereadores.values(), cidade, ANO)
    if outros is None:
        avisos.append("município sem lista do TSE 2024 — vereadores não conferidos")
        outros = {"pessoas": 0, "diarias": 0, "total": 0.0, "nomes": [], "juntados": []}
    else:
        # 25/12/2026 (erro nosso, privacidade 2b aprovada pelo dono em 25/12/2026): o log do Actions é público —
        # nome de quem não é vereador confirmado não vai para o log, só a contagem.
        _nomes_fora = outros.pop("nomes")
        if _nomes_fora:
            log(f"  ℹ️ {cidade}: {len(_nomes_fora)} pessoa(s) não confirmada(s) pelo TSE 2024 nem com mandato encerrado registrado — não entram como vereador (nomes fora do log)")
        outros.pop("juntados", None)
    # diárias de quem não é vereador confirmado somam com as de servidores (sem nome)
    diarias_nao_ver = {"pessoas": diarias_outros["pessoas"] + outros.get("pessoas", 0),
                       "diarias": diarias_outros["diarias"] + outros.get("diarias", 0),
                       "total": round(diarias_outros["total"] + outros.get("total", 0), 2)}
    for v in ficam:
        if v.get("diarias"):
            v["diarias"].sort(key=lambda x: x.get("data") or "", reverse=True)
    lista_ver = sorted(ficam, key=lambda v: v["nome"])

    ceap = None
    if regs_ceap:
        # credor da CEAP às vezes vem com nome mais curto que o da folha: casa pelo candidato do TSE
        nomes_ver = {norm(v["nome"]): v["nome"] for v in lista_ver}
        for v in lista_ver:
            _sit, _cand = vtse.candidato_tse(v["nome"], cidade)
            if _cand:
                nomes_ver[norm(_cand["nome"])] = v["nome"]
        por_ver, outros_ceap = {}, {"credores": set(), "empenhos": 0, "totalPago": 0.0}
        for r in regs_ceap:
            nome = limpa_nome(nome_credor(r))
            pago = valor(r.get("valorPagoEmpenho")) or 0
            _sit, _cand = vtse.candidato_tse(nome, cidade) if nome else (None, None)
            alvo = nomes_ver.get(norm(nome)) or (nomes_ver.get(norm(_cand["nome"])) if _cand else None)
            if alvo:
                d = por_ver.setdefault(alvo, {"empenhos": 0, "totalPago": 0.0})
                d["empenhos"] += 1
                d["totalPago"] = round(d["totalPago"] + pago, 2)
            else:  # credor não confirmado como vereador: só somado, sem nome
                outros_ceap["credores"].add(norm(nome))
                outros_ceap["empenhos"] += 1
                outros_ceap["totalPago"] = round(outros_ceap["totalPago"] + pago, 2)
        ceap = {"titulo": titulo_ceap, "ano": ANO, "quantidade": len(regs_ceap),
                "totalPago": round(sum(valor(r.get("valorPagoEmpenho")) or 0 for r in regs_ceap), 2),
                "totalEmpenhado": round(sum(valor(r.get("valorEmpenho")) or 0 for r in regs_ceap), 2),
                "porVereador": dict(sorted(por_ver.items(), key=lambda kv: -kv[1]["totalPago"])),
                "outrosCredores": {"credores": len(outros_ceap["credores"]),
                                   "empenhos": outros_ceap["empenhos"],
                                   "totalPago": outros_ceap["totalPago"]}}
        nao_verificado["notasFiscais"] = (
            "não verificado: o portal publica os empenhos de indenização da CEAP por vereador, mas não "
            "as notas fiscais nem a prestação de contas de cada um nesta consulta; quem quiser as notas "
            "pode pedir à câmara pela Lei de Acesso à Informação (e-SIC)")
    if not ceap:
        import camaras_verba as cvb
        dados_tmp = {"vereadores": lista_ver, "despesasInstitucionais": inst}
        if cvb.verba_por_vereador(dados_tmp):
            nao_verificado["notasFiscais"] = "não verificado: " + cvb.TEXTO_NOTAS
        else:
            nao_verificado["verbaIndenizatoria"] = cvb.TEXTO_SEM
            nao_verificado["notasFiscais"] = "não verificado: " + cvb.TEXTO_NOTAS_SEM_VERBA

    if not lista_ver and (anterior("camara", cidade).get("vereadores") or []):
        # 14/12/2026 (Porto Murtinho): empenhos no Betha, folha/subsídio só no portal anterior
        # (Quality) — mantém os vereadores já coletados, sem apagar o subsídio publicado.
        lista_ver = anterior("camara", cidade)["vereadores"]
        nao_verificado.pop("subsidio", None)
        avisos.append("folha sem vereadores neste portal: lista e subsídio mantidos da coleta anterior")
    if not lista_ver:
        nao_verificado["subsidio"] = ("não verificado: a folha publicada no portal não traz vereadores "
                                      "separados nesta coleta, então o subsídio de cada vereador não "
                                      "aparece; as despesas da câmara como instituição estão coletadas")
    cid_contr, _ = achar(cs, r"^contratos$", r"^relação dos contratos$")
    contr = contratos(b, cid_contr, principal, avisos)
    ant = anterior("camara", cidade)
    agora = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    dados = {"cidade": cidade, "ibge": str(cfg["ibge"]), "ultimaAtualizacao": agora,
             "sistema": "Betha Cloud" + (" + SAPL/Interlegis (legislativo)"
                                         if ant.get("legislativo") or "SAPL" in (ant.get("sistema") or "") else ""),
             "fonte": f"Portal de transparência da câmara (Betha Cloud) — {agora[:10]}",
             "portalOficial": ant.get("portalOficial") or PORTAL + cfg["hash"],
             "portalTransparencia": PORTAL + cfg["hash"],
             "temDadosFinanceiros": True,
             "totalVereadores": len([v for v in lista_ver if not v.get("exVereador")]),
             "vereadores": lista_ver, "despesasInstitucionais": inst,
             "naoVerificado": nao_verificado, "avisos": avisos}
    if folha:
        dados["folhaCamara"] = folha
    if ceap:
        dados["ceap"] = ceap
    if contr:
        dados["contratos"] = contr
    if diarias_nao_ver["diarias"]:
        dados["diariasNaoVereadores"] = diarias_nao_ver
    if ant.get("legislativo"):  # legislativo do SAPL fica (a coleta SAPL preserva o financeiro daqui)
        dados["legislativo"] = ant["legislativo"]
    # partido/foto/perfil do cadastro legislativo (SAPL), casados pelo nome civil ou parlamentar
    cad = {norm(v.get("nomeCompleto") or v.get("nome")): v for v in ant.get("vereadores") or []}
    cad.update({norm(v.get("nome")): v for v in ant.get("vereadores") or []})
    for v in lista_ver:
        c = cad.get(norm(v["nome"]))
        if c:
            for k in ("partido", "foto", "urlPerfil", "email", "telefone", "nomeCompleto"):
                if c.get(k) and not v.get(k):
                    v[k] = c[k]
    gravar("camara", cidade, dados)
    log(f"  {cidade}: {len(lista_ver)} vereadores, {len(despesas)} empenhos, "
        f"CEAP {(ceap or {}).get('quantidade', 0)} empenhos, {(contr or {}).get('quantidade', 0)} contratos")
    return dados


def coletar(tipo, cidade):
    cfgs = portais(tipo, cidade)
    if not cfgs:
        raise ValueError(f"portal Betha não confirmado para {tipo} de {cidade}")
    return coletar_prefeitura(cfgs[0]) if tipo == "prefeitura" else coletar_camara(cfgs[0])


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--todas-prefeituras"] or args == ["--todas-camaras"]:
        tipo = "prefeitura" if "prefeituras" in args[0] else "camara"
        falhas = 0
        for cfg in portais(tipo):
            try:
                coletar(tipo, cfg["cidade"])
            except Exception as e:
                falhas += 1
                log(f"  ⚠️ {cfg['cidade']}: {type(e).__name__}: {str(e)[:200]} — dado anterior mantido")
        sys.exit(1 if falhas and falhas == len(portais(tipo)) else 0)
    if len(args) >= 2 and args[0] in ("prefeitura", "camara"):
        for cidade in args[1:]:
            coletar(args[0], cidade)
    else:
        print(__doc__)
        sys.exit(2)
