#!/usr/bin/env python3
"""Pente-fino — piloto de NEPOTISMO CRUZADO (Súmula Vinculante 13), pedido do dono em 28/12/2026.

SÓ FILA PRIVADA: nada daqui vai ao site. O log público mostra só contagens; nomes ficam só na saída
(pente_fino_tmp/nepotismo/), que o workflow entrega no repositório privado pente-fino-fila. Nada afirma parentesco;
homônimo = "não verificado".

Regra de sobrenome: a mesma da regra mais rígida de 26/12/2026 (scripts/gerar_paginas_notas_camara_cg.py):
  * sobrenome RARO = até 0,1% dos servidores da Prefeitura de CG (amostra de Campo Grande), ou
  * sobrenome COMPOSTO igual (os dois últimos) com pelo menos um que não seja muito comum;
  * muito comum (50 mais frequentes do Brasil ou 0,5%+ da amostra) e partículas (de, da, do, dos, das, e) não valem;
  * Júnior/Filho/Neto/Sobrinho não são sobrenome: o sobrenome comparado é o anterior a eles (Fulano Pereira Neto →
    Pereira); o nome completo com o agnome é usado para reconhecer a MESMA pessoa (ela não é parente de si mesma).
Sinal só com RECIPROCIDADE: comissionado no órgão A com sobrenome de agente político do órgão B E comissionado no
órgão B com sobrenome de agente político do órgão A, ativos no mesmo período (folhas de out–nov/2026; datas de
nomeação dos diários quando houver). O caso simples (só um sentido) é só contado, sem alerta.

Uso: python3 scripts/pf_nepotismo.py [--sem-estado]   (sem a folha do Estado, que só é lida no Actions)
"""
import json
import math, os, re, sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gerar_paginas_notas_camara_cg as regra  # noqa: E402  mesma regra de sobrenome de 26/12/2026
import pf_socios_cruzados as psc  # noqa: E402  método 2 (30/12/2026)
from datas_cg import hoje  # noqa: E402  dia de Campo Grande

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
SAIDA = ROOT / "pente_fino_tmp" / "nepotismo"
ROTULO = {"camara_cg": "Câmara Municipal de Campo Grande", "prefeitura_cg": "Prefeitura de Campo Grande",
          "alems": "Assembleia Legislativa (ALEMS)", "governo_ms": "Governo de MS", "tce_ms": "TCE-MS",
          "mpms": "Ministério Público de MS (MPMS)", "tjms": "Tribunal de Justiça de MS (TJMS)", "defensoria": "Defensoria Pública de MS", "sanesul": "Sanesul",
          "pref_tres_lagoas": "Prefeitura de Três Lagoas", "cam_tres_lagoas": "Câmara de Três Lagoas",
          "pref_corumba": "Prefeitura de Corumbá", "cam_corumba": "Câmara de Corumbá",
          "pref_ponta_pora": "Prefeitura de Ponta Porã", "cam_ponta_pora": "Câmara de Ponta Porã",
          "pref_dourados": "Prefeitura de Dourados", "cam_dourados": "Câmara de Dourados"}
CPF = re.compile(r"\d{3}\.?\d{3}\.?\d{3}-?\d{2}")
# 30/12/2026 (dono): autarquias/fundações da folha do Governo de MS viram órgãos próprios no cruzamento — os pedidos
# (Detran, Agesul, PGE, Agraer, UEMS) sempre; as demais desta lista só com 50+ comissionados. Sigla = campo "orgao" da folha.
ESTADO_PEDIDOS = {"DETRAN", "AGESUL", "PGE", "AGRAER", "UEMS"}
ESTADO_INDIRETA = {"DETRAN": "Detran-MS", "AGESUL": "Agesul", "PGE": "Procuradoria-Geral do Estado (PGE)", "AGRAER": "Agraer",
                   "UEMS": "UEMS", "IMASUL": "Imasul", "AGEMS": "Agems", "AGEPREV": "Ageprev", "FCMS": "Fundação de Cultura (FCMS)",
                   "AGEHAB": "Agehab", "FUNTRAB": "Funtrab", "FUNDESPORTE": "Fundesporte", "IAGRO": "Iagro", "FERTEL": "Fertel",
                   "FUNDTUR": "Fundtur", "AEM-MS": "AEM-MS", "FUNDECT": "Fundect", "FUNSAU": "Funsau", "ESCOLAGOV": "Escola de Governo",
                   "JUCEMS": "Jucems", "AGEPEN": "Agepen", "AGIOSUL": "Agiosul", "FADEB/MS": "Fadeb-MS"}
ESTADO_MIN_COMISS = 50
ROTULO.update({"est_" + k: v for k, v in ESTADO_INDIRETA.items()})
# presidente/diretor-presidente e diretores: a folha só traz o símbolo do cargo, não o nome da função; o topo é
# CCA-DP (diretor-presidente), CCA-SEC (titular, ex.: reitor) e os níveis de administração superior e direção geral
# superior (CCA-00 a CCA-07)
TOPO_ESTADO = re.compile(r"CCA\s*-\s*(DP|SEC|0[0-7])\b")


def _j(p, padrao=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _data(s):
    s = str(s or "")
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s) or None
    if m:
        return date(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", s)
    return date(int(m[3]), int(m[2]), int(m[1])) if m else None


# ------------------------------------------------------------------ chaves de sobrenome
def chaves(nome):
    """{('raro', S) | ('composto', S1, S2)} pela regra de 26/12/2026 (amostra de Campo Grande)."""
    return {k for k in chaves_brutas(nome) if valida(k, None, None)}


# 30/12/2026 (dono): a frequência do sobrenome é LOCAL ao órgão — municipal = folha completa da própria prefeitura;
# estadual = folha completa do Governo de MS (ativos: efetivos + comissionados). No par, o sobrenome só é raro se for
# raro nas DUAS amostras (e o composto precisa de um mesmo sobrenome não comum nas duas).
AMOSTRAS = {}           # nome da amostra → ({sobrenome: nº de pessoas}, total)
AMOSTRA_ROTULO = {"estado": "folha do Governo de MS", "cg": "folha da Prefeitura de Campo Grande"}
_VALIDA = {}


def chaves_brutas(nome):
    sob = regra._sobrenomes(nome)
    out = set()
    if sob:
        out.add(("raro", sob[-1]))
    if len(sob) >= 2:
        out.add(("composto",) + tuple(sob[-2:]))
    return out


def amostra_de(org):
    """Amostra de frequência do órgão: municipal = a da prefeitura da cidade; o resto = estadual."""
    if org in ("camara_cg", "prefeitura_cg"):
        return "cg" if "cg" in AMOSTRAS else None
    if org.startswith(("pref_", "cam_")):
        c = org.split("_", 1)[1]
        return c if c in AMOSTRAS else None
    return "estado" if "estado" in AMOSTRAS else None


def classe_em(amostra, sobrenome):
    if amostra is None:
        return regra._classe(sobrenome)       # sem amostra local: a de Campo Grande (regra de 26/12/2026)
    if sobrenome in regra.SOBRENOMES_COMUNS:
        return "comum"
    freq, total = AMOSTRAS[amostra]
    if not total:
        return "medio"
    f = freq.get(sobrenome, 0) / total
    return "comum" if f >= regra.LIMITE_COMUM else ("raro" if f <= regra.LIMITE_RARO else "medio")


def valida(k, sa, sb):
    """A chave vale no par só se a regra passa nas duas amostras."""
    ch = (k, sa, sb)
    if ch not in _VALIDA:
        if k[0] == "raro":
            r = classe_em(sa, k[1]) == "raro" and classe_em(sb, k[1]) == "raro"
        else:
            r = any(classe_em(sa, x) != "comum" and classe_em(sb, x) != "comum" for x in k[1:])
        _VALIDA[ch] = r
    return _VALIDA[ch]


def freq_amostras(k, sa, sb):
    partes = []
    for am in dict.fromkeys((sa, sb)):
        freq, total = AMOSTRAS.get(am) or regra._frequencias()
        rot = AMOSTRA_ROTULO.get(am, f"folha da prefeitura ({am})" if am else "folha da Prefeitura de Campo Grande")
        partes.append(rot + ": " + ", ".join(f"{x} {freq.get(x, 0)} de {total}" for x in k[1:]))
    return "; ".join(partes)


def montar_amostras(folha_estado=None, municipais=None):
    """Monta AMOSTRAS a partir das folhas completas (só contagem de sobrenomes; nenhum nome é guardado)."""
    AMOSTRAS.clear()
    _VALIDA.clear()

    def conta(nomes):
        freq, total = Counter(), 0
        for n in nomes:
            if not n:
                continue
            total += 1
            freq.update(set(regra._sobrenomes(n)))
        return dict(freq), total
    f, t = regra._frequencias()
    if t:
        AMOSTRAS["cg"] = (f, t)
    if folha_estado:
        AMOSTRAS["estado"] = conta(x.get("nome") for x in folha_estado
                                   if not str(x.get("situacao") or "").upper().startswith(("INATIV", "PENSION")))
    for org, dado in (municipais or {}).items():
        if org.startswith("pref_") and dado:
            c = org.split("_", 1)[1]
            AMOSTRAS[c] = conta(x.get("NOME") for x in dado[0] if not str(x.get("DATADESLIGAMENTO") or "").strip())
            AMOSTRA_ROTULO[c] = f"folha da {ROTULO.get(org, org)}"
    return {AMOSTRA_ROTULO.get(k, k): v[1] for k, v in AMOSTRAS.items()}


# ------------------------------------------------------------------ bases
def nomeacoes_diarios():
    """{nome completo normalizado: data da nomeação mais recente} de DIOGRANDE, DOEMS e Diário da ALEMS."""
    datas = {}
    g = (_j(DADOS / "diogrande.json", {}) or {}).get("atos") or []
    for a in g:
        if a.get("tipo") == "nomeacao":
            for p in a.get("pessoas") or []:
                datas.setdefault(regra._nome_completo(p.get("nome")), []).append((_data(p.get("data") or a.get("data")), "DIOGRANDE"))
    for f, rot in (("doems.json", "DOEMS"), ("diario_alems.json", "Diário da ALEMS")):
        for a in (_j(DADOS / f, {}) or {}).get("atos") or []:
            if a.get("tipo") == "nomeacao" and a.get("nome"):
                datas.setdefault(regra._nome_completo(a["nome"]), []).append((_data(a.get("data")), rot))
    return {k: max(v, key=lambda x: x[0] or date.min) for k, v in datas.items()}


TCE_API = "https://sip-barramento.tce.ms.gov.br/barramento/api/Transparencia/GestaoPessoas/RelacaoServidor/"
TCE_VINCULO = {"membros": 2, "comissionados": 5, "efetivos": 3, "cedidos": 6, "cedidosMilitares": 9}  # /Vinculo do portal do TCE-MS
# função comissionada de verdade no TCE-MS (o campo repete o cargo de carreira quando não há função): símbolos de função
# comissionada (TCFC), direção superior (TCDS), assessoramento (TCAS-2xx / MCAS-2xx do MP de Contas) e assistência (TCAD-3xx)
TCE_FUNCAO = re.compile(r"TC\s*-?\s*FC|TC\s*-?\s*DS|[TM]C\s*-?\s*AS\s*-?\s*2\d\d|TC\s*-?\s*AD\s*-?\s*3\d\d", re.I)

# REGRA DE VÍNCULO (aprovada pelo dono em 28/12/2026): só livre nomeação/indicação — comissionados sem vínculo efetivo e
# efetivos/cedidos ocupando cargo em comissão ou função de confiança/gratificada (conta só a função, com a data da
# designação quando houver). FORA: efetivos sem função, estagiários, terceirizados, cedidos sem função, aposentados e
# pensionistas.
FORA_VINCULO = re.compile(r"APOSENT|PENSION|ESTAGI|TERCEIRIZ|INATIV", re.I)
CEDIDO = re.compile(r"\bCEDID", re.I)


# ------------------------------------------------------------------ etapa 2: prefeituras e câmaras do interior (dono, 30/12/2026)
# Folha Fiorilli (/VersaoJson/Pessoal, Listagem=Servidores), o mesmo formato da Câmara de CG; códigos de entidade das
# câmaras como em scripts/coletar_dados.py (FIORILLI_CAMARAS). Agentes = prefeito e vice (prefeituras) e vereadores
# (câmaras) eleitos em 2024 (TSE) + vínculo "AGENTE POLITICO" da própria folha.
MUNICIPAIS = [
    ("pref_tres_lagoas", "Três Lagoas", "prefeito", "http://pmtreslagoas.rcmsuporte.com.br:8079/transparencia", "1"),
    ("cam_tres_lagoas", "Três Lagoas", "vereador", "http://pmtreslagoas.rcmsuporte.com.br:8079/transparenciacm", "18"),
    ("pref_corumba", "Corumbá", "prefeito", "http://swb.corumba.ms.gov.br:8079/transparencia", "1"),
    ("cam_corumba", "Corumbá", "vereador", "http://swb.corumba.ms.gov.br:8079/transparenciacm", "46"),
    ("pref_ponta_pora", "Ponta Porã", "prefeito", "https://contabilidade.pontapora.ms.gov.br/transparencia", "1"),
    ("cam_ponta_pora", "Ponta Porã", "vereador", "https://contabilidade.pontapora.ms.gov.br/transparenciacm", "15"),
    # Dourados (Betha, endereços achados pelo dono em 30/12/2026): lidos em folhas_betha_dourados()
    ("pref_dourados", "Dourados", "prefeito", None, None),
    ("cam_dourados", "Dourados", "vereador", None, None),
]
BETHA_DOURADOS = {"pref_dourados": ("yJ9y3J_D09niojsx99D7Dw==", 104332, {"competencia": ["2026-11"]}),
                  "cam_dourados": ("a5NyG03gA5IdLN7_UB9meA==", 86838, {})}
ATIVO_BETHA = re.compile(r"ATIV|TRABALH|NORMAL|LICEN", re.I)   # dono, 30/12/2026: em licença também entra


BASE_INSTAVEL = set()   # 30/12/2026 (dono): órgão cuja lista muda entre leituras → pares "base instável — não verificado"
BETHA_LEITURAS = {}


def _chave_betha(r):
    return (str(r.get("nomeServidor") or "").strip().upper(), str(r.get("matricula") or ""), str(r.get("cargoAtual") or "").strip().upper(),
            str(r.get("dataAdmissao") or "")[:10])


def leitura_estavel(b, consulta, filtro, vezes=3, pausa=None):
    """Lê a consulta `vezes` vezes com paginação completa; só é estável se as leituras trazem o mesmo conjunto de
    registros e cada uma lê tudo o que a API diz ter (totalHits). Devolve (registros da 1ª leitura, resumo só com contagens)."""
    import time
    pausa = float(os.environ.get("BETHA_PAUSA", "10")) if pausa is None else pausa
    conjuntos, primeira, leituras = [], None, []
    ordem = None
    for i in range(vezes):
        if i:
            time.sleep(pausa)
        regs = None
        # 30/12/2026: sem ordem fixa, a paginação da API repete e pula registros (total certo, lista diferente);
        # tenta ordem fixa por nome com páginas grandes e só cai para a leitura antiga se a API recusar
        for o in ([ordem] if ordem else [("nomeServidor", "ASC", 2000), ("nomeServidor.keyword", "ASC", 2000), ("null", "null", 2000), ("null", "null", 500)]):
            try:
                regs, total = b.registros_filtro(consulta, filtro, lote=o[2], sort_by=o[0], sort_dir=o[1])
                ordem = o
                break
            except Exception:  # noqa: BLE001
                continue
        if regs is None:
            raise RuntimeError("consulta Betha recusada em todas as ordens")
        ch = {_chave_betha(r) for r in regs}
        leituras.append({"totalHits": total, "lidos": len(regs), "distintos": len(ch),
                         "diferentesDa1a": len(ch ^ conjuntos[0]) if conjuntos else 0})
        conjuntos.append(ch)
        primeira = primeira if primeira is not None else regs
    # registros repetidos (mesma pessoa em mais de uma folha do mês) não invalidam: vale o conjunto de pessoas
    estavel = all(c == conjuntos[0] for c in conjuntos) and all(x["lidos"] == x["totalHits"] for x in leituras)
    return primeira, {"leituras": leituras, "estavel": estavel, "ordem": f"{ordem[0]} {ordem[1]}, páginas de {ordem[2]}"}


def folhas_betha_dourados(fim=date(2026, 11, 30)):
    """{org: (lista no formato Fiorilli, mês) | None}: só ativos em 11/2026 (admitidos até o fim do mês, sem rescisão até
    essa data, situação trabalhando ou em licença). Só leitura, pela API pública do Betha."""
    out = {}
    try:
        import betha_transparencia as B
    except Exception:  # noqa: BLE001
        return {k: None for k in BETHA_DOURADOS}
    for org, (h, consulta, filtro) in BETHA_DOURADOS.items():
        try:
            regs, info = leitura_estavel(B.Betha(h), consulta, filtro)
        except Exception:  # noqa: BLE001
            out[org] = None
            continue
        BETHA_LEITURAS[org] = info
        if not info["estavel"]:
            BASE_INSTAVEL.add(org)
        lst = []
        for r in regs:
            adm, resc = _data(r.get("dataAdmissao")), _data(r.get("dataRescisao"))
            if (adm and adm > fim) or (resc and resc <= fim) or not ATIVO_BETHA.search(str(r.get("situacao") or "Trabalhando")):
                continue
            vinc = str(r.get("vinculoEmpregaticio") or "")
            lst.append({"NOME": r.get("nomeServidor"), "CARGO": r.get("cargoAtual"), "CPF": r.get("cpf") or r.get("cpfServidor"), "DIVISAO": r.get("lotacao") or r.get("organograma") or r.get("orgao"),
                        "VINCULO": "AGENTE POLITICO" if vinc.upper().startswith("VEREADOR") else vinc,
                        "DATAADMISSAO": str(r.get("dataAdmissao") or "")[:10]})
        out[org] = (lst, "11/2026") if lst else None
    return out
COMISS_MUN = re.compile(r"COMISS", re.I)
EFET_COMISS = re.compile(r"EFETIV|ESTATUT|ESTAVEL", re.I)


def folhas_municipais(ano=2026, mes=11, pausa=7):
    """{org: (lista Fiorilli, rótulo do mês) | None}; só leitura, 1 acesso a cada `pausa` s; falha = não verificado."""
    import time
    import requests
    out = {}
    for i, (org, _cid, _t, base, emp) in enumerate(MUNICIPAIS):
        if not base:
            continue
        if i:
            time.sleep(pausa)
        url = (f"{base}/VersaoJson/Pessoal/?Listagem=Servidores&Empresa={emp}&Ano={ano}&ConectarExercicio={ano}"
               f"&MesFinalPeriodo={mes:02d}")
        try:
            r = requests.get(url, timeout=150, headers={"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)"})
            d = r.json() if r.status_code == 200 else None
        except Exception:  # noqa: BLE001
            d = None
        lst = d if isinstance(d, list) else next((v for v in (d or {}).values() if isinstance(v, list)), None) if isinstance(d, dict) else None
        out[org] = (lst, f"{mes:02d}/{ano}") if lst else None
    out.update(folhas_betha_dourados())
    return out


def mesma_pessoa(a, b):
    """Mesmo agente em duas fontes (TSE × folha): nome igual, grafia aproximada, mesmo primeiro e último nome, ou um nome
    contido no outro (nome abreviado na folha ou no registro de candidatura)."""
    na, nb = regra._nome_completo(a).split(), regra._nome_completo(b).split()
    if not na or not nb:
        return False
    if na == nb or (na[0] == nb[0] and na[-1] == nb[-1]):
        return True
    curto, longo = sorted((na, nb), key=len)
    if len(curto) >= 2 and curto[0] == longo[0] and set(curto) <= set(longo):
        return True
    import busca_nomeacao as bn
    return bn.casa_nome(" ".join(na), " ".join(nb))


def bases_municipais(com, ag, cob, fora, municipais):
    tse_p = (_j(ROOT / "config" / "prefeitos_tse_2024_ms.json", {}) or {}).get("municipios") or {}
    tse_v = (_j(ROOT / "config" / "vereadores_tse_2024_ms.json", {}) or {}).get("municipios") or {}
    for org, cid, tipo, _b, _e in MUNICIPAIS:
        if tipo == "prefeito":
            m = tse_p.get(cid) or {}
            for papel in ("prefeito", "vice"):
                if (m.get(papel) or {}).get("nome"):
                    ag[org].append({"nome": m[papel]["nome"], "cargo": f"{papel.capitalize()} de {cid} (eleito em 2024)"})
        else:
            for v in (tse_v.get(cid) or {}).get("eleitos") or []:
                if v.get("nome"):
                    ag[org].append({"nome": v["nome"], "cargo": f"Vereador(a) de {cid} (eleito em 2024)"})
        dado = (municipais or {}).get(org)
        if not dado:
            cob[org] = "não verificado: a folha não respondeu nesta execução (agentes do TSE mantidos)"
            continue
        lst, mes = dado
        for x in lst:
            vinc = str(x.get("VINCULO") or "")
            if not x.get("NOME") or str(x.get("DATADESLIGAMENTO") or "").strip():
                continue
            if "AGENTE POLITICO" in vinc.upper():
                # 30/12/2026 (dono): o eleito do TSE e a mesma pessoa na folha contavam 2 vezes (Câmara de Dourados 42 para 21)
                if not any(mesma_pessoa(x["NOME"], p["nome"]) for p in ag[org]):
                    ag[org].append({"nome": x["NOME"], "cargo": f"{x.get('CARGO') or 'agente político'} (folha)",
                                    "_cpf6": psc.cpf6(x.get("CPF") or x.get("cpf"))})
                continue
            if not COMISS_MUN.search(vinc):
                fora[org] += 1
                continue
            efetivo = bool(EFET_COMISS.search(vinc))        # efetivo em comissão: a admissão é a do cargo efetivo → sem data
            com[org].append({"nome": x["NOME"], "cargo": f"{x.get('CARGO') or ''} — {x.get('DIVISAO') or ''}".strip(" —"),
                             "_cpf6": psc.cpf6(x.get("CPF") or x.get("cpf")),
                             "desde": None if efetivo else _data(str(x.get("DATAADMISSAO") or "")[:10]),
                             "fonte": f"folha Fiorilli de {ROTULO[org]}, {mes}"})
        cob[org] = (f"folha {mes} ({'Betha' if org in BETHA_DOURADOS else 'Fiorilli'}): comissionados = vínculo com \"COMISS\" (efetivo em comissão sem data); agentes = "
                    f"eleitos do TSE 2024 + vínculo \"AGENTE POLITICO\"; data = admissão")


def tce_funcao_comissionada(x):
    fn = (x.get("funcaoCargoComissao") or "").strip()
    return bool(fn) and fn.upper() != (x.get("cargo") or "").strip().upper() and bool(TCE_FUNCAO.search(fn))


TCE_TENTATIVAS, TCE_TIMEOUT, TCE_ESPERAS = 3, 180, (30, 90)   # 31/12/2026 (dono): só para a folha do TCE-MS


def _tce_get(s, params, dormir=None):
    """GET na API do TCE-MS com até 3 tentativas e espera crescente (30 s, 90 s) e timeout de 180 s — a fonte cai
    de forma intermitente (timeouts em 30/12 e 31/12/2026, registrados em docs/OPERACAO.md). Esgotadas as
    tentativas, o erro sobe e o TCE-MS fica "não verificado" na rodada."""
    import time
    dormir = dormir or time.sleep
    for i in range(TCE_TENTATIVAS):
        try:
            r = s.get(TCE_API, params=params, timeout=TCE_TIMEOUT)
            r.raise_for_status()
            return r.json()
        except Exception:  # noqa: BLE001
            if i + 1 >= TCE_TENTATIVAS:
                raise
            print(f"⚠️ TCE-MS: tentativa {i + 1} de {TCE_TENTATIVAS} falhou — nova tentativa em {TCE_ESPERAS[i]} s")
            dormir(TCE_ESPERAS[i])


def folha_tce(pausa=7, meses_atras=4):
    """Folha do TCE-MS pela API pública do portal de transparência (diagnóstico de 28/12/2026; sem captcha), mês mais
    recente publicado: membros (conselheiros, substitutos e procuradores de contas) e comissionados. Só nome, cargo,
    função, lotação e datas — matrícula e CPF são descartados na leitura. 1 acesso a cada 7 s, sem paralelo."""
    import time
    import requests
    s = requests.Session()
    s.headers["User-Agent"] = "CofreAbertoMS/1.0 (transparencia publica)"
    h = hoje()
    for k in range(meses_atras):
        ano, mes = divmod(h.year * 12 + h.month - 1 - k, 12)
        mes += 1
        out = {}
        for tipo, vin in TCE_VINCULO.items():
            itens, pag = [], 0  # a API do TCE-MS numera as páginas a partir de 0
            while True:
                time.sleep(pausa)
                d = _tce_get(s, {"vinculo": vin, "ano": ano, "mes": mes, "pageNumber": pag, "pageSize": 100})
                for x in d.get("items") or []:
                    itens.append({c: x.get(c) for c in ("nome", "cargo", "funcaoCargoComissao", "lotacao", "dataNomeacao", "dataExoneracao")})
                if pag + 1 >= (d.get("totalPages") or 1) or not d.get("items"):
                    break
                pag += 1
            out[tipo] = itens
        if out.get("comissionados") or out.get("membros"):
            return out, f"{mes:02d}/{ano}"
    return {}, None


def cpf6_prefeitura_cg(com, baixar=None):
    """31/12/2026 (dono, confirmar identidade nos casos do método 2): os 6 dígitos do meio do CPF dos comissionados da
    Prefeitura de CG, lidos da mesma consulta oficial da folha (SIG), SÓ EM MEMÓRIA — nada é gravado nem impresso.
    Casa pelo nome completo e só quando o nome tem um único CPF na folha. Devolve quantos receberam os dígitos."""
    if baixar is None:
        import requests
        import coletar_prefeitura_cg_funcionarios as cpf
        comp = str((_j(DADOS / "prefeitura_cg_funcionarios.json", {}) or {}).get("competencia") or "")
        if not re.match(r"\d{4}-\d{2}$", comp):
            return 0
        s = requests.Session()
        s.headers.update(cpf.UA)
        linhas = cpf._baixar(s, cpf._token(s), int(comp[:4]), int(comp[5:]))
    else:
        linhas = baixar()
    por_nome = defaultdict(set)
    for x in linhas or []:
        c6 = next((psc.cpf6(v) for k, v in x.items() if "cpf" in str(k).lower() and psc.cpf6(v)), None)
        if c6:
            por_nome[psc.nome(x.get("nomefun") or x.get("nome"))].add(c6)
    n = 0
    for c in com.get("prefeitura_cg") or []:
        ds = por_nome.get(psc.nome(c["nome"]))
        if ds and len(ds) == 1 and not c.get("_cpf6"):
            c["_cpf6"] = next(iter(ds))
            n += 1
    return n


def cpf6_eleitos(ag):
    """Põe em memória os 6 dígitos dos agentes eleitos (cofre do TSE), casando pelo nome completo; só se o nome for único."""
    try:
        import cpf_privado
        if not cpf_privado.disponivel("tse"):
            return 0
        cand = cpf_privado.cofre()["candidatos"]
    except Exception:  # noqa: BLE001
        return 0
    por_nome = defaultdict(set)
    parl = (_j(DADOS / "tse_campanhas.json", {}) or {}).get("parlamentares")
    for k, d in (parl.items() if isinstance(parl, dict) else []):
        if isinstance(d, dict) and cand.get(k) and d.get("nomeCompleto"):
            c6 = cand[k] if isinstance(cand[k], str) else (cand[k] or {}).get("cpf6")
            por_nome[regra._nome_completo(d["nomeCompleto"])].add(psc.cpf6(c6))
    n = 0
    for lst in ag.values():
        for p in lst:
            v = por_nome.get(regra._nome_completo(p.get("nome")))
            if not p.get("_cpf6") and v and len(v) == 1:
                p["_cpf6"] = next(iter(v))
                n += 1
    return n


def metodo2(com, ag, pares):
    """Método 2 (30/12/2026): empresa de comissionado/agente paga por órgão; só com o cofre aberto."""
    try:
        import cpf_privado
        if not cpf_privado.disponivel("socios"):
            return None, {"situacao": "não verificado: cofre dos sócios fechado nesta execução"}
        cofre_s = cpf_privado.cofre()["socios"]
    except Exception as e:  # noqa: BLE001
        return None, {"situacao": f"não verificado: cofre indisponível ({type(e).__name__})"}
    inv = {v: k for k, v in ROTULO.items()}
    rec = [(inv[p["orgaoA"]], inv[p["orgaoB"]]) for p in pares if p["orgaoA"] in inv and p["orgaoB"] in inv]
    orgao_estado = lambda sig: ("est_" + str(sig).strip()) if ("est_" + str(sig or "").strip()) in com else "governo_ms"
    casos, n = psc.casar(com, ag, cofre_s, ROTULO, orgao_estado, rec)
    n["eleitosComCpfParcial"] = cpf6_eleitos.ultimo
    n["coberturaPagamentos"] = psc.COBERTURA_PAGAMENTOS
    return casos, n


def bases(folha_estado=None, tce=None, mpms=None, tjms=None, municipais=None, defensoria=None, sanesul=None):
    """(comissionados, agentes, cobertura): {orgao: [{'nome','cargo','desde','fonte'}]}."""
    com, ag, cob = defaultdict(list), defaultdict(list), {}
    fora = Counter()
    cm = _j(DADOS / "camara_municipal.json", {}) or {}
    for v in cm.get("vereadores") or []:
        ag["camara_cg"].append({"nome": v.get("nomeCompleto") or v.get("nome"), "cargo": "Vereador(a)"})
        for p in (v.get("gabinete") or {}).get("equipe") or []:
            if p.get("nome") and CEDIDO.search(p.get("cargo") or ""):
                fora["camara_cg"] += 1   # cedido (com ou sem ônus) sem função comissionada: fora da regra de vínculo
                continue
            if p.get("nome"):
                com["camara_cg"].append({"nome": p["nome"], "cargo": f"{p.get('cargo') or 'gabinete'} — gabinete de {v.get('nome')}",
                                         "fonte": "folha oficial da Câmara de CG, 11/2026"})
    pf = _j(DADOS / "prefeitura_cg_funcionarios.json", {}) or {}
    for nome, cargo, funcao, lot, _b in pf.get("itens") or []:
        if "DCA" in (cargo or "") or (funcao or "").strip():
            com["prefeitura_cg"].append({"nome": nome, "cargo": f"{cargo}{' / ' + funcao if funcao else ''} — {lot}",
                                         "fonte": f"folha da Prefeitura de CG, {pf.get('competencia')}"})
    for p in (_j(DADOS / "prefeitura_primeiro_escalao.json", {}) or {}).get("itens") or []:
        if p.get("nome"):
            ag["prefeitura_cg"].append({"nome": p["nome"], "cargo": p.get("cargo")})
    al = _j(DADOS / "alems_servidores.json", {}) or {}
    comiss = {g["grupo"] for g in al.get("grupos") or [] if g.get("comissionado")}
    for s in al.get("servidores") or []:
        if s.get("nome") and (s.get("simbolo") or "").split(".")[0] in comiss:
            com["alems"].append({"nome": s["nome"], "cargo": f"{s.get('cargo')} ({s.get('simbolo')})", "fonte": "servidores da ALEMS"})
    for e in (_j(DADOS / "eleicoes.json", {}) or {}).get("atuais") or []:
        if (e.get("cargo") or "").lower().startswith("deputado estadual") or "|deputado-estadual" in (e.get("chave") or "") \
                or (e.get("chave") or "").startswith("deputado_estadual|"):
            ag["alems"].append({"nome": e.get("nomeCompleto") or e.get("nome"), "cargo": "Deputado(a) estadual"})
    if not ag["alems"]:
        for d in (_j(DADOS / "deputados_estaduais_ms.json", {}) or {}).get("vereadores") or []:
            ag["alems"].append({"nome": d.get("nome"), "cargo": "Deputado(a) estadual"})
        cob["alems_agentes"] = "nome parlamentar (sem nome completo do TSE): casamento mais fraco"
    separados = set()
    if folha_estado is not None:
        n_org = Counter()
        for x in folha_estado:
            texto_v = " ".join(str(x.get(k) or "") for k in ("vinculo", "tipoVinculo", "regime", "situacao", "cargo"))
            if not FORA_VINCULO.search(texto_v) and comissionado_estado(x):
                n_org[(x.get("orgao") or "").strip()] += 1
        separados = {o for o in ESTADO_INDIRETA if o in ESTADO_PEDIDOS or n_org[o] >= ESTADO_MIN_COMISS}
        cob["estado_orgaos_separados"] = {ESTADO_INDIRETA[o]: n_org[o] for o in sorted(separados)}
    for p in ((_j(DADOS / "governo_ms.json", {}) or {}).get("primeiroEscalao") or {}).get("pessoas") or []:
        if p.get("ativo") is not False and "EX-" not in (p.get("cargo") or "").upper():
            o = (p.get("orgao") or "").strip()
            ag["est_" + o if o in separados else "governo_ms"].append({"nome": p.get("nome"), "cargo": p.get("cargo"),
                                                                     "desde": _data(p.get("admissao"))})
    if folha_estado is not None:
        for x in folha_estado:
            texto_v = " ".join(str(x.get(k) or "") for k in ("vinculo", "tipoVinculo", "regime", "situacao", "cargo"))
            o = (x.get("orgao") or "").strip()
            chave = "est_" + o if o in separados else "governo_ms"
            if FORA_VINCULO.search(texto_v):
                fora[chave] += 1
                continue
            if chave != "governo_ms" and TOPO_ESTADO.search(x.get("cargo") or "") \
                    and not (x.get("situacao") or "").upper().startswith(("INATIV", "PENSION")):
                if not any(regra._nome_completo(a["nome"]) == regra._nome_completo(x.get("nome")) for a in ag[chave]):
                    ag[chave].append({"nome": x.get("nome"), "cargo": f"{x.get('cargo') or ''} — {o}".strip(" —"),
                                      "desde": _data(x.get("admissao") or x.get("dataAdmissao")), "_cpf6": psc.cpf6(x.get("cpf"))})
            if comissionado_estado(x):
                com[chave].append({"nome": x.get("nome"), "cargo": f"{x.get('cargo') or ''} — {o}".strip(" —"),
                                   "desde": _data(x.get("admissao") or x.get("dataAdmissao")), "fonte": "folha do Governo de MS",
                                   "_cpf6": psc.cpf6(x.get("cpf"))})   # 6 dígitos só em memória (método 2, 30/12/2026)
    else:
        cob["governo_ms_comissionados"] = "não verificado: a folha do Estado só é lida no Actions (rodada sem ela)"
    if tce and any(tce[0].values()):
        dados_tce, mes_tce = tce
        for x in dados_tce.get("membros") or []:
            if x.get("nome") and not x.get("dataExoneracao"):
                ag["tce_ms"].append({"nome": x["nome"], "cargo": x.get("cargo") or "Membro do TCE-MS", "desde": _data(x.get("dataNomeacao"))})
        for x in dados_tce.get("comissionados") or []:
            if x.get("nome") and not x.get("dataExoneracao"):
                fn = (x.get("funcaoCargoComissao") or "").strip()
                com["tce_ms"].append({"nome": x["nome"], "cargo": f"{x.get('cargo') or ''}{' / ' + fn if fn else ''} — {x.get('lotacao') or ''}".strip(" —"),
                                      "desde": _data(x.get("dataNomeacao")), "fonte": f"folha do TCE-MS, {mes_tce} (portal de transparência)"})
        for tipo in ("efetivos", "cedidos", "cedidosMilitares"):
            for x in dados_tce.get(tipo) or []:
                if not x.get("nome") or x.get("dataExoneracao"):
                    continue
                if not tce_funcao_comissionada(x):
                    fora["tce_ms"] += 1   # efetivo/cedido sem função comissionada: fora
                    continue
                # conta só a função; a data de nomeação da folha é a do cargo efetivo, não a da designação → sem data
                com["tce_ms"].append({"nome": x["nome"], "cargo": f"função {x['funcaoCargoComissao'].strip()} ({tipo[:-1]}) — {x.get('lotacao') or ''}".strip(" —"),
                                      "desde": None, "fonte": f"folha do TCE-MS, {mes_tce} (função comissionada; data da designação não publicada)"})
        cob["tce_ms"] = (f"folha {mes_tce} do portal de transparência do TCE-MS: agentes = vínculo MEMBROS (conselheiros, "
                         "substitutos e procuradores de contas); comissionados = vínculo COMISSIONADO, sem exonerados")
    else:
        cob["tce_ms"] = "não verificado: a folha do TCE-MS não foi lida nesta execução (fonte indisponível)"
    if mpms:
        # MPMS: a lista oficial já é só de quem tem função gratificada ou cargo em comissão (pedido do dono, 28/12/2026);
        # membros (procuradores e promotores) = agentes, sem data publicada → nível no máximo médio; matrícula já descartada
        for x in mpms.get("membros") or []:
            if x.get("nome"):
                ag["mpms"].append({"nome": x["nome"], "cargo": x.get("cargo") or "Membro do MPMS", "desde": _data(x.get("desde"))})
        for x in mpms.get("servidores") or []:
            if x.get("nome"):
                com["mpms"].append({"nome": x["nome"], "cargo": f"{x.get('cargo') or ''} — {x.get('lotacao') or ''}".strip(" —"),
                                    "desde": _data(x.get("desde")), "fonte": f"MPMS, funções gratificadas/cargos em comissão {mpms.get('competencia')}"})
        cob["mpms"] = (f"lista oficial do MPMS {mpms.get('competencia')} (portal de transparência, baixada pelo dono): "
                       f"servidores com função/cargo em comissão = comissionados; membros = agentes (sem data de nomeação publicada); "
                       f"{len(mpms.get('naoVerificado') or [])} não verificados (só posto militar)")
    else:
        cob["mpms"] = "não verificado: lista do MPMS não disponível nesta execução"
    if tjms:
        # TJMS (pedido do dono, 28/12/2026): Anexo I da Res. CNJ 215; comissionados = coluna "função de confiança ou cargo
        # em comissão" > 0 (fora magistrados, aposentados, pensionistas, juízes de paz e leigos); agentes = desembargadores e
        # juízes de direito; lotação genérica e sem data de nomeação → nível no máximo médio
        for x in tjms.get("membros") or []:
            if x.get("nome"):
                ag["tjms"].append({"nome": x["nome"], "cargo": x.get("cargo") or "Magistrado(a)", "desde": None})
        for x in tjms.get("servidores") or []:
            if x.get("nome"):
                com["tjms"].append({"nome": x["nome"], "cargo": f"{x.get('cargo') or ''} — {x.get('lotacao') or ''}".strip(" —"),
                                    "desde": None, "fonte": f"TJMS, Anexo I da Res. CNJ 215, {tjms.get('competencia')}"})
        pc = sum(1 for x in tjms.get("servidores") or [] if x.get("porCargo"))
        cob["tjms"] = (f"folha {tjms.get('competencia')} do TJMS (Anexo I da Res. CNJ 215, baixada pelo dono): comissionados = coluna de "
                       f"função/cargo em comissão > 0 ou cargo de assessor ({pc} pelo cargo, coluna zerada; decisão do dono de 28/12/2026); "
                       f"agentes = desembargadores e juízes de direito; sem data de nomeação")
    else:
        cob["tjms"] = "não verificado: folha do TJMS não disponível nesta execução"
    if defensoria:
        # Defensoria (dono, 30/12/2026): API pública de lotação; agentes = defensores; comissionados = SERVIDOR_COMISSIONADO,
        # com a data de admissão; efetivos e cedidos sem função informada ficam fora da regra de vínculo
        for x in defensoria.get("membros") or []:
            if x.get("nome"):
                ag["defensoria"].append({"nome": x["nome"], "cargo": x.get("cargo") or "Defensor(a) público(a)", "desde": None})
        for x in defensoria.get("servidores") or []:
            if x.get("nome"):
                com["defensoria"].append({"nome": x["nome"], "cargo": f"{x.get('cargo') or ''} — {x.get('lotacao') or ''}".strip(" —"),
                                          "desde": _data(x.get("desde")), "fonte": f"Defensoria Pública de MS, lotação {defensoria.get('competencia')}"})
        fora["defensoria"] += sum((defensoria.get("fora") or {}).values())
        cob["defensoria"] = (f"API pública de lotação da Defensoria {defensoria.get('competencia')} (baixada pelo dono): agentes = defensores; "
                             "comissionados = SERVIDOR_COMISSIONADO (data = admissão); efetivos e cedidos fora")
    else:
        cob["defensoria"] = "não verificado: lista da Defensoria não disponível nesta execução"
    if sanesul:
        # Sanesul (aprovado pelo dono em 30/12/2026): comissionados = cargos de gestão (diretores executivos, chefe de gabinete,
        # assessor, assistente de diretoria I/II, gerente, coordenador/II); supervisores fora por ora; agentes = diretores
        # executivos e conselheiros; a fonte não traz data → nível no máximo médio
        for x in sanesul.get("membros") or []:
            if x.get("nome"):
                ag["sanesul"].append({"nome": x["nome"], "cargo": x.get("cargo"), "desde": None})
        for x in sanesul.get("servidores") or []:
            if x.get("nome"):
                com["sanesul"].append({"nome": x["nome"], "cargo": f"{x.get('cargo') or ''} — {x.get('lotacao') or ''}".strip(" —"),
                                       "desde": None, "fonte": f"Sanesul, funcionários {sanesul.get('competencia')}"})
        fora["sanesul"] += int(sanesul.get("fora") or 0)
        cob["sanesul"] = (f"funcionários da Sanesul {sanesul.get('competencia')} (API do portal, baixada pelo dono): comissionados = cargos "
                          "de gestão; supervisores fora; agentes = diretores executivos e conselheiros; sem data")
    else:
        cob["sanesul"] = "não verificado: lista da Sanesul não disponível nesta execução"
    if municipais is not None:
        bases_municipais(com, ag, cob, fora, municipais)
    cob["regraVinculo"] = ("só livre nomeação/indicação (aprovada pelo dono em 28/12/2026): comissionados e efetivos/cedidos com "
                           "função comissionada; fora efetivos sem função, estagiários, terceirizados, cedidos sem função, aposentados e pensionistas")
    cob["foraPorVinculo"] = {ROTULO[k]: v for k, v in fora.items()}
    return com, ag, cob


COMISS_ESTADO = re.compile(r"COMISS|\bDCA\b|\bDAS\b|\bDGA\b|CARGO EM COMISS|FUNCAO GRATIF|FUNÇÃO GRATIF|CONFIAN", re.I)


def comissionado_estado(x):
    texto = " ".join(str(x.get(k) or "") for k in ("vinculo", "tipoVinculo", "regime", "situacao", "cargo", "funcao", "simbolo"))
    return bool(COMISS_ESTADO.search(texto))


# ------------------------------------------------------------------ cruzamento
def data_nomeacao(nomeacoes, nc):
    """Nomeação pelo nome exato ou, se não houver, pelo nome aproximado (erro de grafia no diário; 28/12/2026)."""
    if nc in nomeacoes:
        return nomeacoes[nc]
    import busca_nomeacao as bn
    for k, v in nomeacoes.items():
        if bn.casa_nome(nc, k):
            return (v[0], f"{v[1]} (grafia aproximada no diário)")
    return None


HOMONIMOS_CASOS = []
ATOS_IDX = {}   # nome completo → atos de pessoal dos Diários (pf_atos.carregar_atos), mais recente primeiro


def ato_de(nc, tipo="nomeação/designação"):
    for a in ATOS_IDX.get(nc) or []:
        if a.get("tipo") == tipo:
            return a
    return None


def _ato_resumo(a):
    if not a:
        return None
    return {k: a.get(k) for k in ("fonte", "tipo", "data", "titulo", "link", "autoria", "autoriaSituacao", "orgao", "cargo")}


def raridade(k, sa, sb):
    """-log10 da maior frequência do sobrenome nas duas amostras (raro = número alto); composto: a do mais raro dos dois."""
    import math as _m
    vals = []
    for x in k[1:]:
        piores = []
        for am in (sa, sb):
            freq, total = AMOSTRAS.get(am) or regra._frequencias()
            piores.append((freq.get(x, 0) + 0.5) / max(1, total))
        vals.append(-_m.log10(max(piores)))
    return round(max(vals) if k[0] == "composto" else vals[0], 2)
LIGADO = re.compile(r"GABINETE|ASSESSOR|CHEFE DE GAB|PRESID[ÊE]NCIA|DIRETORIA[- ]PRESID", re.I)


def cruzar(com, ag, nomeacoes=None, janela_dias=365):
    nomeacoes = nomeacoes or {}
    HOMONIMOS_CASOS.clear()
    idx = defaultdict(lambda: defaultdict(list))          # orgao do agente → chave → [agentes]
    nomes_agentes = defaultdict(set)
    for org, lst in ag.items():
        for p in lst:
            for k in chaves_brutas(p["nome"]):
                idx[org][k].append(p)
            nomes_agentes[org].add(regra._nome_completo(p["nome"]))
    ligacoes = defaultdict(list)                          # (orgao do comissionado A, orgao do agente B) → [ligação]
    homonimos = Counter()
    freq_org = {a: Counter(k for c in lst for k in chaves_brutas(c["nome"])) for a, lst in com.items()}
    for a, lst in com.items():
        for c in lst:
            nc = regra._nome_completo(c["nome"])
            kc = chaves_brutas(c["nome"])
            sa = amostra_de(a)
            for b in idx:
                if b == a or nc in nomes_agentes[b]:      # mesmo órgão (não é cruzado) ou a mesma pessoa
                    continue
                sb = amostra_de(b)
                for k in kc:
                    alvos = idx[b].get(k) or []
                    if not alvos or not valida(k, sa, sb):
                        continue
                    if len({regra._nome_completo(p["nome"]) for p in alvos}) > 1:
                        homonimos[(a, b)] += 1            # o sobrenome bate com 2+ agentes de B: não dá para atribuir
                        HOMONIMOS_CASOS.append({"comissionado": c["nome"], "cargo": c.get("cargo"), "orgaoComissionado": ROTULO[a],
                                                "orgaoAgente": ROTULO[b], "regra": k[0], "sobrenome": " ".join(k[1:]),
                                                "agentes": sorted({p["nome"] for p in alvos})[:6], "dataNomeacao": None})
                        continue
                    nm = data_nomeacao(nomeacoes, nc) if not c.get("desde") else None
                    d = c.get("desde") or (nm or (None, None))[0]
                    da = alvos[0].get("desde")
                    ato_c = ato_de(nc)
                    ato_a = ato_de(regra._nome_completo(alvos[0]["nome"]))
                    if not d and ato_c and ato_c.get("data"):
                        d = _data(ato_c["data"])
                    ligacoes[(a, b)].append({"comissionado": c["nome"], "cargo": c.get("cargo"), "orgaoComissionado": ROTULO[a],
                                             "agente": alvos[0]["nome"], "cargoAgente": alvos[0].get("cargo"), "orgaoAgente": ROTULO[b],
                                             "dataAgente": da.isoformat() if hasattr(da, "isoformat") else da,
                                             "freqNoOrgao": f"{freq_org[a][k]} de {len(lst)} comissionados de {ROTULO[a]}",
                                             "freqAmostras": freq_amostras(k, sa, sb),
                                             "cargoLigado": ("sim: gabinete/assessoria" if LIGADO.search(c.get("cargo") or "")
                                                             else "não pelo cargo/lotação informados"),
                                             "regra": k[0], "sobrenome": " ".join(k[1:]),
                                             "dataNomeacao": d.isoformat() if d else None,
                                             "fonteData": (nm or (None, None))[1] or c.get("fonte"),
                                             # 30/12/2026 (dono): ato do Diário (autoria) e raridade numérica do sobrenome
                                             "ato": _ato_resumo(ato_c), "atoAgente": _ato_resumo(ato_a),
                                             "raridade": raridade(k, sa, sb)})
    pares, simples = [], []
    orgs = sorted(set(com) | set(ag))
    for i, a in enumerate(orgs):
        for b in orgs[i + 1:]:
            ab, ba = ligacoes.get((a, b), []), ligacoes.get((b, a), [])
            if ab and ba:
                pares.append(par(a, b, ab, ba, janela_dias))
            elif ab or ba:
                simples.append({"orgaoA": ROTULO[a], "orgaoB": ROTULO[b], "sentido": f"{ROTULO[a if ab else b]} ← {ROTULO[b if ab else a]}",
                                "ligacoes": len(ab or ba)})
    return pares, simples, homonimos, ligacoes


# ------------------------------------------------------------------ linha de base do acaso (pedido do dono, 28/12/2026)
def _estat_par(a, b, kc, ka, nc_ag):
    """Nº de sobrenomes distintos que ligam A e B nos dois sentidos (comissionado de um × agente único do outro), a mesma
    conta de `sinais` em par(): kc[org] = {chave: {comissionados}}; ka[org] = {chave: {agentes}}; a chave só conta se
    vale nas amostras dos dois órgãos (frequência local, 30/12/2026)."""
    sob = set()
    for x, y in ((a, b), (b, a)):
        sx, sy = amostra_de(x), amostra_de(y)
        cx, nag = kc.get(x) or {}, nc_ag.get(y, set())
        for k, al in (ka.get(y) or {}).items():
            if len(al) != 1 or k[1:] in sob:
                continue
            cs = cx.get(k)
            if cs and (cs - nag) and valida(k, sx, sy):
                sob.add(k[1:])
    return len(sob)


def linha_de_base(com, ag, pares_ab, rodadas=1000, semente=13):
    """Permutação aleatória dos sobrenomes: as chaves de sobrenome de todas as pessoas (comissionados e agentes de todos
    os órgãos) são embaralhadas entre elas, o que mantém a frequência de cada sobrenome e o tamanho de cada órgão; a
    regra de raridade de cada par é aplicada depois, com as amostras locais dos dois órgãos.
    Para cada par: observado, esperado (média das rodadas), razão e p-valor unilateral (1 + nº de rodadas ≥ observado)/(1 + rodadas)."""
    import random
    orgs = {o for ab in pares_ab for o in ab}
    pessoas, chaves_p = [], []                                # (papel, órgão, nome completo)
    for papel, base in (("c", com), ("a", ag)):
        for org, lst in base.items():
            for x in lst:
                pessoas.append((papel, org, regra._nome_completo(x["nome"])))
                chaves_p.append(chaves_brutas(x["nome"]))
    nc_ag = defaultdict(set)
    for papel, org, nc in pessoas:
        if papel == "a":
            nc_ag[org].add(nc)
    alvo = [i for i, (_p, org, _n) in enumerate(pessoas) if org in orgs]

    def montar(ch):
        kc, ka = defaultdict(lambda: defaultdict(set)), defaultdict(lambda: defaultdict(set))
        for i in alvo:
            papel, org, nc = pessoas[i]
            for k in ch[i]:
                (kc if papel == "c" else ka)[org][k].add(nc)
        return kc, ka

    kc, ka = montar(chaves_p)
    obs = {ab: _estat_par(ab[0], ab[1], kc, ka, nc_ag) for ab in pares_ab}
    rnd, ch = random.Random(semente), list(chaves_p)
    soma, acima = Counter(), Counter()
    for _ in range(rodadas):
        rnd.shuffle(ch)
        kc, ka = montar(ch)
        for ab in pares_ab:
            v = _estat_par(ab[0], ab[1], kc, ka, nc_ag)
            soma[ab] += v
            acima[ab] += v >= obs[ab]
    out = {}
    for ab in pares_ab:
        esp = soma[ab] / rodadas
        out[ab] = {"observado": obs[ab], "esperado": round(esp, 2), "razao": round(obs[ab] / esp, 2) if esp else None,
                   "p": round((1 + acima[ab]) / (1 + rodadas), 4), "rodadas": rodadas}
    return out


def limiar_bonferroni(n_testes):
    """30/12/2026 (dono): correção para múltiplos testes — p < 0,05 ÷ nº de pares testados, e nunca acima de 0,01."""
    return min(0.01, 0.05 / max(1, n_testes))


def marcar_instaveis(pares, inv):
    """Par com órgão de base instável (lista que muda entre leituras) fica "não verificado"."""
    for p in pares:
        if {inv[p["orgaoA"]], inv[p["orgaoB"]]} & BASE_INSTAVEL:
            p["nivel"], p["baseInstavel"] = "não verificado", True
            p["textoPublicoProposto"] = f"base instável — não verificado: {p['orgaoA']} × {p['orgaoB']}"
    return pares


def aplicar_acaso(pares, base, chave_org, n_testes=None):
    """Só fica "alto" o par muito acima do acaso: observado ≥ 3× o esperado e p < 0,01 (dono, 28/12/2026); senão, no máximo médio."""
    for p in pares:
        b = base.get(chave_org[(p["orgaoA"], p["orgaoB"])])
        p["acaso"] = b
        limiar = limiar_bonferroni(n_testes or len(pares))
        if b:
            b["limiarBonferroni"] = round(limiar, 5)
            b["passaBonferroni"] = b["p"] < limiar
        acima = bool(b and b["p"] < limiar and (b["esperado"] == 0 or b["observado"] >= 3 * b["esperado"]))
        p["acimaDoAcaso"] = acima
        if p["nivel"] == "alto" and not acima:
            p["nivel"], p["forca"] = "médio", 2
            p["textoPublicoProposto"] = p["textoPublicoProposto"].replace("nível alto", "nível médio")
    return pares


def _peso(lig):
    return 2 if lig["regra"] == "raro" else 1


def par(a, b, ab, ba, janela_dias):
    """Força do indício: menor peso entre os dois sentidos (raro 2, composto 1) + 1 se houver nomeação datada dos dois
    lados com menos de `janela_dias` entre elas. 3+ alto, 2 médio, 1 baixo."""
    forca = min(max(map(_peso, ab)), max(map(_peso, ba)))
    da = [_data(x["dataNomeacao"]) for x in ab if x["dataNomeacao"]]
    db = [_data(x["dataNomeacao"]) for x in ba if x["dataNomeacao"]]
    perto = bool(da and db and min(abs((x - y).days) for x in da for y in db) <= janela_dias)
    forca += 1 if perto else 0
    if not perto:
        forca = min(forca, 2)  # 28/12/2026 (dono): sem nomeações datadas e próximas, o sinal não passa de nível médio
    nivel = "alto" if forca >= 3 else "médio" if forca == 2 else "baixo"
    sob = sorted({x.get("sobrenome") or "" for x in ab + ba})  # 28/12/2026 (dono): sinal conta por sobrenome distinto, não por ligação
    return {"orgaoA": ROTULO[a], "orgaoB": ROTULO[b], "nivel": nivel, "forca": forca, "datasProximas": perto,
            "sinais": len(sob), "sobrenomesDistintos": sob,
            "sobrenomesPorSentido": {"AparaB": len({x.get("sobrenome") for x in ab}), "BparaA": len({x.get("sobrenome") for x in ba})},
            "periodo": "ativos nas folhas de out–nov/2026" + ("; nomeações com menos de 12 meses entre si" if perto else ""),
            "textoPublicoProposto": f"sinal de atenção · nível {nivel}: nomeações recíprocas entre {ROTULO[a]} e {ROTULO[b]} com sobrenome raro em comum",
            "ligacoesAparaB": ab, "ligacoesBparaA": ba}


def resumo(com, ag, pares, simples, homonimos, cob):
    return {"geradoEm": hoje().isoformat(), "regra": "sobrenome raro (≤0,1%) ou composto com um não comum (regra de 26/12/2026); "
            "sinal só com reciprocidade entre dois órgãos", "comissionados": {ROTULO[k]: len(v) for k, v in com.items()},
            "agentes": {ROTULO[k]: len(v) for k, v in ag.items()}, "paresReciprocos": len(pares),
            "porNivel": dict(Counter(p["nivel"] for p in pares)),
            "porPar": {f"{p['orgaoA']} × {p['orgaoB']}": {"nivel": p["nivel"], "sinaisPorSobrenomeDistinto": p["sinais"],
                                                          "sobrenomesPorSentido": p["sobrenomesPorSentido"],
                                                          "ligacoes": len(p["ligacoesAparaB"]) + len(p["ligacoesBparaA"]),
                                                          "acaso": p.get("acaso"), "acimaDoAcaso": p.get("acimaDoAcaso")} for p in pares},
            "casosSimples": {f"{s['sentido']}": s["ligacoes"] for s in simples},
            "naoVerificadoHomonimo": {f"{ROTULO[a]} ← {ROTULO[b]}": n for (a, b), n in homonimos.items()},
            "cobertura": cob, "publicacao": "nada publicado; só fila privada; nenhum texto afirma parentesco"}


def juntar_rodada(anterior, novo, rotulo):
    """Troca na rodada anterior só o que envolve `rotulo` (pares, simples, homônimos e contagens do órgão)."""
    tem = lambda *o: rotulo in o
    out = dict(anterior)
    n_testes = len(novo["pares"]) + sum(1 for p in anterior["pares"] if not tem(p["orgaoA"], p["orgaoB"]))
    lim = limiar_bonferroni(n_testes)
    velhos = [p for p in anterior["pares"] if not tem(p["orgaoA"], p["orgaoB"])]
    for p in velhos:   # o limite de Bonferroni depende do total de pares
        b = p.get("acaso")
        if b:
            b["limiarBonferroni"], b["passaBonferroni"] = round(lim, 5), b["p"] < lim
    out["pares"] = velhos + novo["pares"]
    out["simplesCasos"] = [x for x in anterior.get("simplesCasos") or [] if not tem(x["orgaoComissionado"], x["orgaoAgente"])] + \
        [x for x in novo.get("simplesCasos") or [] if tem(x["orgaoComissionado"], x["orgaoAgente"])]
    out["homonimosCasos"] = [x for x in anterior.get("homonimosCasos") or [] if not tem(x["orgaoComissionado"], x["orgaoAgente"])] + \
        [x for x in novo.get("homonimosCasos") or [] if tem(x["orgaoComissionado"], x["orgaoAgente"])]
    r = dict(anterior["resumo"])
    for campo in ("comissionados", "agentes"):
        r[campo] = {**r.get(campo, {}), rotulo: novo["resumo"][campo].get(rotulo, 0)}
    r["paresReciprocos"] = len(out["pares"])
    r["porNivel"] = dict(Counter(p["nivel"] for p in out["pares"]))
    r["geradoEm"] = novo["resumo"]["geradoEm"]
    r["rodadaParcial"] = f"refeitos só os pares de {rotulo} em {novo['resumo']['geradoEm']}; o resto é da rodada de {anterior['resumo'].get('geradoEm')}"
    out["resumo"] = r
    return out


def pontuar_v2(casos, com, ag, ligacoes, nomeacoes, r):
    """30/12/2026 (dono): pontuação v2 (parentesco × troca), cargos políticos, triângulos e cobertura de data/autoria.
    Devolve só contagens (para o log público)."""
    import pf_pontuacao as pp
    conf = pp.carregar_confirmados(_j(Path(os.environ.get("CONFIRMADOS_JSON") or "-"), None))
    verificados, paginas = set(), 0
    if os.environ.get("VERIFICAR_AUTORIA") == "1":
        import pf_atos
        verificados, paginas = pp.verificar_autorias(casos["pares"], pf_atos.verificar_autoria)
    antes = dict(Counter(p.get("nivelAnterior", p.get("nivel")) for p in casos["pares"]))   # rodada parcial: pares antigos já têm v2
    pares, politicos = pp.classificar_v2(casos["pares"], conf)
    recip = {frozenset((p["orgaoA"], p["orgaoB"])) for p in pares}
    planas = [x for lst in ligacoes.values() for x in lst]
    tri = pp.triangulos(planas, conf, recip)
    cobert = pp.cobertura(com, ROTULO, nomeacoes, ATOS_IDX, verificados, regra._nome_completo)
    casos["v2"] = {"regra": (pp.__doc__ or "").strip(), "porNivelAntes": antes, "porNivelDepois": pp.contagem(pares),
                   "cargosPoliticos": politicos, "triangulos": tri, "coberturaDataAutoria": cobert,
                   "confirmadosFonteOficial": len(conf), "paginasPdfLidasParaAutoria": paginas}
    r["porNivelAnterior"], r["porNivel"] = antes, pp.contagem(pares)
    r["porPar"] = {k: {**v, "nivel": next((p["nivel"] for p in pares if f"{p['orgaoA']} × {p['orgaoB']}" == k), v.get("nivel"))}
                   for k, v in (r.get("porPar") or {}).items()}
    r["triangulos"] = {"total": len(tri), "porNivel": pp.contagem(tri)}
    r["cargosPoliticos"] = len({id(x) for g in politicos for x in g["ligacoes"]})
    return {"porNivelAntes": antes, "porNivelDepois": r["porNivel"], "triangulos": r["triangulos"],
            "ligacoesCargoPolitico": r["cargosPoliticos"], "confirmadosFonteOficial": len(conf),
            "paginasPdfLidasParaAutoria": paginas, "autoriasVerificadas": len(verificados)}


def gravar_historico(com, ag):
    """Retrato mensal (sem CPF) + diferença para o retrato anterior, em SAIDA/historico/ (vai só para a fila privada)."""
    import pf_pontuacao as pp
    agora = pp.retrato(com, ag, ROTULO)
    pasta = SAIDA / "historico"
    pasta.mkdir(parents=True, exist_ok=True)
    mes = hoje().strftime("%Y-%m")
    ant_dir = Path(os.environ.get("HISTORICO_DIR") or pasta)
    anteriores = sorted(p for p in ant_dir.glob("????-??.json") if p.stem < mes) if ant_dir.is_dir() else []
    antes = _j(anteriores[-1], None) if anteriores else None
    dif = pp.diferenca((antes or {}).get("orgaos"), agora) if antes else None
    doc = {"mes": mes, "geradoEm": hoje().isoformat(), "semCpf": True, "orgaos": agora,
           "comparadoCom": anteriores[-1].stem if anteriores else None, "diferenca": dif}
    texto = json.dumps(doc, ensure_ascii=False, indent=1)
    if CPF.search(texto):
        raise SystemExit("❌ número com formato de CPF no retrato — nada é gravado")
    (pasta / f"{mes}.json").write_text(texto, encoding="utf-8")
    print("histórico (só contagens):", json.dumps({"mes": mes, "orgaos": len(agora), "pessoas": sum(len(v) for v in agora.values()),
                                                   "comparadoCom": doc["comparadoCom"],
                                                   "diferenca": (dif or {}).get("contagens", {k: None for k in ("entradas", "saidas")})},
                                                  ensure_ascii=False)[:2000])


def main(argv):
    folha = None
    if "--sem-estado" not in argv:
        try:
            import coletar_servidores_socios as css
            folha, mes = css.folha_estado()
            print(f"folha do Estado {mes}: {len(folha)} linhas; campos: {sorted(folha[0].keys()) if folha else []}")
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ folha do Estado indisponível ({type(e).__name__}) — Governo de MS só com os agentes")
    tce = None
    if "--sem-tce" not in argv:
        try:
            tce = folha_tce()
            print(f"folha do TCE-MS {tce[1]}: " + ", ".join(f"{len(v)} {k}" for k, v in tce[0].items()))
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ folha do TCE-MS indisponível ({type(e).__name__}) — TCE-MS fica não verificado")
    mpms = None
    arq = os.environ.get("MPMS_JSON")
    if arq and Path(arq).is_file():
        mpms = _j(Path(arq), None)
        print(f"lista do MPMS {mpms.get('competencia')}: {len(mpms.get('membros') or [])} membros, {len(mpms.get('servidores') or [])} servidores")
    tjms = None
    arq = os.environ.get("TJMS_JSON")
    if arq and Path(arq).is_file():
        tjms = _j(Path(arq), None)
        print(f"folha do TJMS {tjms.get('competencia')}: {len(tjms.get('membros') or [])} magistrados, {len(tjms.get('servidores') or [])} comissionados")
    municipais = None
    if "--sem-municipais" not in argv:
        municipais = folhas_municipais()
        print("folhas municipais: " + ", ".join(f"{ROTULO[k]} {len(v[0]) if v else 'sem resposta'}" for k, v in municipais.items()))
    defensoria = None
    arq = os.environ.get("DEFENSORIA_JSON")
    if arq and Path(arq).is_file():
        defensoria = _j(Path(arq), None)
        print(f"lista da Defensoria {defensoria.get('competencia')}: {len(defensoria.get('membros') or [])} defensores, {len(defensoria.get('servidores') or [])} comissionados")
    sanesul = None
    arq = os.environ.get("SANESUL_JSON")
    if arq and Path(arq).is_file():
        sanesul = _j(Path(arq), None)
        print(f"lista da Sanesul {sanesul.get('competencia')}: {len(sanesul.get('membros') or [])} agentes, {len(sanesul.get('servidores') or [])} comissionados")
    com, ag, cob = bases(folha, tce, mpms, tjms, municipais, defensoria, sanesul)
    cob["amostrasDeFrequencia"] = montar_amostras(folha, municipais)
    try:   # 30/12/2026 (dono): atos de pessoal dos Diários (autoria, data, link)
        import pf_atos
        ATOS_IDX.clear()
        ATOS_IDX.update(pf_atos.indice(pf_atos.carregar_atos()))
        print(f"atos dos Diários: {sum(len(v) for v in ATOS_IDX.values())} atos de {len(ATOS_IDX)} pessoas")
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ atos dos Diários indisponíveis ({type(e).__name__}): autoria fica não verificada")
    nomeacoes = nomeacoes_diarios()
    pares, simples, homonimos, ligacoes = cruzar(com, ag, nomeacoes)
    inv = {v: k for k, v in ROTULO.items()}
    so, anterior = os.environ.get("SO_ORGAO") or None, None
    if so:   # 30/12/2026 (dono): refazer só os pares de um órgão, mantendo o resto da rodada anterior
        anterior = _j(Path(os.environ.get("ANTERIOR_JSON") or "-"), None)
        if not anterior:
            raise SystemExit("❌ SO_ORGAO sem ANTERIOR_JSON (saída da rodada anterior)")
        pares = [p for p in pares if so in (inv[p["orgaoA"]], inv[p["orgaoB"]])]
        print(f"refazendo só {ROTULO[so]}: {len(pares)} par(es) recíproco(s)")
    n_testes = len(pares) + (sum(1 for p in anterior["pares"] if ROTULO[so] not in (p["orgaoA"], p["orgaoB"])) if anterior else 0)
    chave_org = {(p["orgaoA"], p["orgaoB"]): (inv[p["orgaoA"]], inv[p["orgaoB"]]) for p in pares}
    rod = max(int(os.environ.get("ACASO_RODADAS", "1000")), math.ceil(2 / limiar_bonferroni(n_testes)))
    aplicar_acaso(pares, linha_de_base(com, ag, list(chave_org.values()), rodadas=rod), chave_org, n_testes)
    marcar_instaveis(pares, inv)
    for org, info in BETHA_LEITURAS.items():
        cob[f"{org}_leituras"] = ("estável nas 3 leituras" if info["estavel"] else "base instável — não verificado") + \
            f" ({info.get('ordem')}): " + "; ".join(f"{x['lidos']} lidos de {x['totalHits']}, {x['distintos']} pessoas distintas, "
                                                 f"{x['diferentesDa1a']} diferentes da 1ª leitura" for x in info["leituras"])
    r = resumo(com, ag, pares, simples, homonimos, cob)
    SAIDA.mkdir(parents=True, exist_ok=True)
    recip = {(inv[p["orgaoA"]], inv[p["orgaoB"]]) for p in pares} | {(inv[p["orgaoB"]], inv[p["orgaoA"]]) for p in pares}
    casos = {"resumo": r, "pares": pares, "simples": simples,
             "simplesCasos": [x for (a_, b_), lst in ligacoes.items() if (a_, b_) not in recip for x in lst],
             "homonimosCasos": list(HOMONIMOS_CASOS)}
    if anterior:
        casos = juntar_rodada(anterior, casos, ROTULO[so])
        r = casos["resumo"]
    v2 = pontuar_v2(casos, com, ag, ligacoes, nomeacoes, r)
    try:   # 31/12/2026 (dono): dígitos da Prefeitura de CG só em memória, para o casamento forte do método 2
        print(f"Prefeitura de CG: {cpf6_prefeitura_cg(com)} comissionados com 6 dígitos em memória")
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ dígitos da Prefeitura de CG indisponíveis ({type(e).__name__}): casamento sem dígitos")
    try:
        cpf6_eleitos.ultimo = cpf6_eleitos(ag)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ dígitos dos eleitos indisponíveis ({type(e).__name__}): casamento dos eleitos sem CPF parcial")
        cpf6_eleitos.ultimo = 0
    m2, n2 = metodo2(com, ag, casos["pares"])
    print("método 2 (só contagens):", json.dumps({k: v for k, v in n2.items() if k != "coberturaPagamentos"}, ensure_ascii=False))
    if m2 is not None:
        SAIDA.mkdir(parents=True, exist_ok=True)
        (SAIDA / "metodo2_empresas.json").write_text(psc.sem_digitos(json.dumps(
            {"geradoEm": hoje().isoformat(), "contagens": n2, "casos": m2,
             "vinculoPorCargo": getattr(psc.casar, "vinculo_por_cargo", [])}, ensure_ascii=False, indent=1)), encoding="utf-8")
    try:   # 30/12/2026 (dono): método 3 — comissionado doador de campanha (dígitos do cofre só em memória)
        import pf_doacoes_cruzadas as pdc
        import cpf_privado
        cof = cpf_privado.cofre()["doadores"] if cpf_privado.disponivel("tse") else {}
        inv3 = {v: k for k, v in ROTULO.items()}
        rec3 = [(inv3[p["orgaoA"]], inv3[p["orgaoB"]]) for p in casos["pares"] if p["orgaoA"] in inv3 and p["orgaoB"] in inv3]
        c3, a3, n3 = pdc.casar(com, ag, ROTULO, rec3, cof)
        n3["cofreDoadores"] = "aberto" if cof else "fechado: casamento só por nome"
        print("método 3 (só contagens):", json.dumps(n3, ensure_ascii=False))
        SAIDA.mkdir(parents=True, exist_ok=True)
        (SAIDA / "metodo3_doacoes.json").write_text(psc.sem_digitos(json.dumps(
            {"geradoEm": hoje().isoformat(), "contagens": n3, "agregado": a3, "casos": c3}, ensure_ascii=False, indent=1)), encoding="utf-8")
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ método 3 não concluído ({type(e).__name__}): fica não verificado nesta rodada")
    if os.environ.get("METODO1") == "1":   # 30/12/2026 (dono): sócios em comum, lendo a Receita completa em fluxo
        try:
            c1, p1, n1 = psc.metodo1(com, ag, ROTULO)
            print("método 1 (só contagens):", json.dumps(n1, ensure_ascii=False))
            SAIDA.mkdir(parents=True, exist_ok=True)
            (SAIDA / "metodo1_socios_comuns.json").write_text(psc.sem_digitos(json.dumps(
                {"geradoEm": hoje().isoformat(), "contagens": n1, "pares": p1, "casos": c1}, ensure_ascii=False, indent=1)), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ método 1 não concluído ({type(e).__name__}): fica não verificado nesta rodada")
    texto = json.dumps(casos, ensure_ascii=False, indent=1)
    if CPF.search(texto):
        raise SystemExit("❌ número com formato de CPF na saída — nada é gravado")
    (SAIDA / "nepotismo_cruzado.json").write_text(texto, encoding="utf-8")
    gravar_historico(com, ag)
    print("v2 (só contagens):", json.dumps(v2, ensure_ascii=False))
    md = ["# Nepotismo cruzado (SV 13) — piloto, só fila privada", "",
          "Nada afirma parentesco. Sobrenome igual é coincidência até prova em contrário; homônimo = não verificado.", ""]
    for p in sorted(casos["pares"], key=lambda x: -x.get("forca", 0)):
        md += [f"## {p['orgaoA']} × {p['orgaoB']} — nível {p['nivel']}", "", f"Texto público proposto: {p['textoPublicoProposto']}", ""]
        for lado, lst in (("A ← B", p["ligacoesAparaB"]), ("B ← A", p["ligacoesBparaA"])):
            for x in lst:
                md.append(f"- {lado}: {x['comissionado']} ({x['cargo']}) · agente {x['agente']} ({x['cargoAgente']}) · "
                          f"{x['regra']} \"{x['sobrenome']}\" · nomeação {x['dataNomeacao'] or 'sem data'} ({x['fonteData']})")
        md.append("")
    (SAIDA / "nepotismo_cruzado.md").write_text("\n".join(md), encoding="utf-8")
    (SAIDA / "resumo.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
    print("resumo (só contagens):", json.dumps({k: r[k] for k in ("comissionados", "agentes", "paresReciprocos", "porNivel",
                                                                  "porPar", "casosSimples", "naoVerificadoHomonimo", "cobertura")},
                                               ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
