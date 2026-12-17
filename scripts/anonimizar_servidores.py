#!/usr/bin/env python3
"""Cofre Aberto MS — retira o nome de servidor dos dados publicados (decisão do dono de 16/12/2026).

Só agentes políticos (vereadores, deputados, senadores, prefeitos, vices, secretários, governador) e, nos
supersalários, magistrados e membros do Ministério Público e do Tribunal de Contas (como publicados pelo CNJ /
DadosJusBr e pelo TCE-MS) ficam com o nome. O resto fica sem nome:

  1. Gabinetes da Câmara de CG: fica cargo, salário e quantidade por gabinete (equipe sem "nome"; a lista
     servidoresNomes sai do arquivo publicado). Maiores salários da Câmara: nome só de vereador.
  2. Folha da ALEMS: fica cargo, símbolo (nível/lotação da tabela) e salário (sem nome e sem matrícula).
  3. Diárias do Governo de MS: sem nome e sem CPF mascarado; fica cargo, órgão, destino e valor.
  4. Interior: nome de servidor na descrição do empenho vira "[servidor]"; o favorecido pessoa física de
     diária/pagamento a servidor também (com o documento mascarado retirado).
  5. Supersalários: nome só de magistrado e membro do MP e do TCE; demais servidores sem nome (a matrícula,
     que a fonte oficial publica, continua para a conferência).
  6. Credores do Governo de MS (decisão do dono de 16/12/2026): pessoa física (CPF mascarado pela fonte, ou
     credor do exterior que não é empresa) sai da lista; no lugar fica uma linha agregada "Pessoas físicas: N
     credores" com a soma do pago e do empenhado. Empresas continuam com nome e CNPJ.

Os nomes que os cruzamentos precisam (folhas da ALEMS e da Câmara de CG: auditoria e acúmulo de cargos) vão só
para o cofre cifrado: privado/cpf6/nomes/nomes.json (cifrado em cifrado/cpf6-nomes.tar.gpg pelo
scripts/cofre_cpf.sh). Idempotente: rodar de novo num arquivo já anonimizado não muda nada e não apaga o cofre.

Uso: python3 scripts/anonimizar_servidores.py [--sem-cofre]
"""
import csv
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
CONFIG = ROOT / "config"
COFRE = ROOT / "privado" / "cpf6" / "nomes" / "nomes.json"
MARCA = "[servidor]"

POLITICO = re.compile(r"PREFEIT|VICE|SECRET[AÁ]RI|VEREADOR|PRESIDENTE DA C[AÂ]MARA|GOVERNADOR|DEPUTAD|SENADOR", re.I)
MEMBRO_CARGO = re.compile(r"JU[IÍ]Z|DESEMBARG|MINISTR|PROMOTOR|PROCURADOR(A)? (DE JUSTI|DO TRABALHO|REGIONAL|DO MINIST|GERAL)|"
                          r"CONSELHEIR|MAGISTRAD", re.I)
FONTE_MEMBROS = {"tjms", "trt24", "trems", "tre", "mpms", "mpt", "mpf"}  # DadosJusBr / CNJ: só membros
PF_DOC = re.compile(r"^\d{3}\.[X*\d]{3}\.[X*\d]{3}-\d{2}$|^\*{3}\.\d{3}\.\d{3}-\*{2}$")
EMPRESA = re.compile(r"\b(LTDA|EIRELI|S\.?A\.?|S/A|ME|EPP|MEI|CIA|COMPANHIA|ASSOCIA|INSTITUTO|FUNDA[CÇ]|COOPERATIV|"
                     r"SINDICATO|FEDERA|CONS[OÓ]RCIO|PREFEITURA|C[AÂ]MARA|SECRETARIA|FUNDO|BANCO|CAIXA|FOLHA|INSS|RECEITA)\b", re.I)
SERV = re.compile(r"\bSERVIDOR(A|ES|AS)?\b", re.I)
PARA_PALAVRAS = {"PARA", "POR", "COM", "NO", "NA", "NOS", "NAS", "EM", "AO", "AOS", "A", "AS", "O", "OS", "QUE", "REFERENTE",
                 "CONFORME", "DIARIA", "DIARIAS", "VIAGEM", "CURSO", "SECRETARIA", "DEPARTAMENTO", "CARGO", "LOTADO", "LOTADA",
                 "MUNICIPIO", "CIDADE", "PARTICIPAR", "PAGAMENTO", "PUBLICO", "PUBLICA", "PUBLICOS", "MUNICIPAL", "MUNICIPAIS",
                 "EFETIVO", "EFETIVA", "COMISSAO", "COMISSIONADO", "CONTRATADO", "CONTRATADA", "MENCIONADO", "MENCIONADA",
                 "ABAIXO", "ACIMA", "RELACIONADO", "RELACIONADOS", "DESTA", "DESTE", "DA", "DE", "DO", "DAS", "DOS", "E",
                 "ATIVO", "ATIVA", "APOSENTADO", "APOSENTADA", "ESTADUAL", "FEDERAL", "DA", "LOTADOS", "SOLICITANTE",
                 "MOTORISTA", "PROFESSOR", "PROFESSORA", "ENFERMEIRA", "ENFERMEIRO", "AGENTE", "TECNICO", "TECNICA",
                 "ASSESSOR", "ASSESSORA", "AUXILIAR", "OPERADOR", "VIGIA", "MEDICO", "MEDICA", "DIRETOR", "DIRETORA",
                 "CHEFE", "COORDENADOR", "COORDENADORA", "GERENTE", "FISCAL", "ANALISTA", "ASSISTENTE", "PROCURADOR",
                 "CONTADOR", "CONTADORA", "ADVOGADO", "ADVOGADA", "SR", "SRA", "SENHOR", "SENHORA", "NOME", "ACOMPANHAR"}
PARA_PALAVRAS |= {
    "MES", "MESES", "JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO",
    "NOVEMBRO", "DEZEMBRO", "EFETIVOS", "EFETIVAS", "COMISSIONADOS", "COMISSIONADAS", "CONTRATADOS", "CONTRATADAS", "ATIVOS",
    "ATIVAS", "INATIVOS", "INATIVAS", "APOSENTADOS", "APOSENTADAS", "LOTADOS", "LOTADAS", "DESTA", "DESTE", "CASA", "LEGISLATIVO",
    "LEGISLATIVA", "CAMARA", "PREFEITURA", "ESTADO", "SAUDE", "EDUCACAO", "ADMINISTRATIVO", "ADMINISTRATIVA", "GERAL", "REF",
    "ANEXO", "ANEXOS", "LEI", "DECRETO", "PORTARIA", "PROCESSO", "FOLHA", "SALARIO", "SALARIOS", "FERIAS", "RESCISAO", "DECIMO",
    "TERCEIRO", "CONTRIBUICAO", "PATRONAL", "INSS", "RPPS", "PREVIDENCIA", "PREVIDENCIARIA", "VALE", "AUXILIO", "ABONO",
    "GRATIFICACAO", "HORAS", "EXTRAS", "ADICIONAL", "NOTURNO", "INSALUBRIDADE", "PLANTAO", "PLANTOES", "CAPACITACAO", "EVENTO",
    "REUNIAO", "SEMINARIO", "CONGRESSO", "TREINAMENTO", "ENCONTRO", "OFICINA", "CONFORME", "DOCUMENTOS", "DOCUMENTO", "RELATORIO",
    "SOLICITACAO", "REQUERIMENTO", "MEMORANDO", "OFICIO", "PERIODO", "DIAS", "DIA", "REFERENTES", "PAGAMENTOS", "DESPESA",
    "DESPESAS", "EMPENHO", "VALOR", "TOTAL", "PARCELA", "SALDO", "QUE", "QUAL", "QUAIS", "ABAIXO", "SEGUINTES", "SEGUINTE",
    "DIVERSOS", "DIVERSAS", "VARIOS", "VARIAS", "TODOS", "TODAS", "DEMAIS", "QUADRO", "PERMANENTE", "TEMPORARIO", "TEMPORARIOS",
    "MUNICIPE", "CIVIL", "MILITAR", "CARGO", "CARGOS", "FUNCAO", "FUNCOES", "EMPREGO", "EMPREGOS", "DESIGNADO", "DESIGNADA", "NOMEADO", "NOMEADA", "CEDIDO", "CEDIDA"}
CONECTOR = {"DE", "DA", "DO", "DAS", "DOS", "E"}
AGENTE_NO_TEXTO = re.compile(r"\b(VEREADOR|VEREADORA|VEREADORES|PREFEIT[OA]|VICE-?PREFEIT|SECRET[AÁ]RI[OA] MUNICIPAL|PRESIDENTE DA C[AÂ]MARA)\b", re.I)
# o que pode vir entre "servidor" e o nome: vínculo e cargo (nunca "para", "viagem", lugar)
QUALIF = {"PUBLICOS", "PUBLICAS", "EFETIVOS", "EFETIVAS", "COMISSIONADOS", "PUBLICO", "PUBLICA", "MUNICIPAL", "EFETIVO", "EFETIVA", "EM", "COMISSAO", "COMISSIONADO", "COMISSIONADA",
          "CONTRATADO", "CONTRATADA", "ATIVO", "ATIVA", "APOSENTADO", "APOSENTADA", "ESTADUAL", "MOTORISTA", "PROFESSOR",
          "PROFESSORA", "ENFERMEIRA", "ENFERMEIRO", "AGENTE", "TECNICO", "TECNICA", "ASSESSOR", "ASSESSORA", "AUXILIAR",
          "OPERADOR", "VIGIA", "MEDICO", "MEDICA", "DIRETOR", "DIRETORA", "CHEFE", "COORDENADOR", "COORDENADORA", "GERENTE",
          "FISCAL", "ANALISTA", "ASSISTENTE", "CONTADOR", "CONTADORA", "SR", "SRA", "SENHOR", "SENHORA"}


def norm(t):
    t = unicodedata.normalize("NFKD", str(t or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ", t)).strip()


def _j(p, padrao=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return padrao


def _grava(p, d, compacto=False):
    txt = json.dumps(d, ensure_ascii=False, separators=(",", ":")) if compacto else json.dumps(d, ensure_ascii=False, indent=2)
    Path(p).write_text(txt, encoding="utf-8")


def _compacto(p):
    try:
        return not Path(p).read_text(encoding="utf-8")[:200].lstrip().startswith(("{\n", "[\n"))
    except OSError:
        return False


def agentes_politicos():
    """Nomes (normalizados) de agentes políticos do site: podem aparecer com nome."""
    a = set()

    def add(*vs):
        for v in vs:
            if v and isinstance(v, str):
                a.add(norm(v))
    for v in (_j(DADOS / "camara_municipal.json", {}) or {}).get("vereadores") or []:
        add(v.get("nome"), v.get("nomeCompleto"), v.get("nomeCivil"))
    for v in (_j(DADOS / "deputados_estaduais_ms.json", {}) or {}).get("vereadores") or []:
        add(v.get("nome"), v.get("nomeCompleto"), v.get("nomeCivil"))
    for v in (_j(DADOS / "deputados_federais_ms.json", {}) or {}).get("deputados") or []:
        add(v.get("nome"), v.get("nomeCivil"), v.get("nomeCompleto"))
    for v in (_j(DADOS / "senadores_ms.json", {}) or {}).get("senadores") or []:
        add(v.get("nome"), v.get("nomeCompleto"), v.get("nomeCivil"))
    for f in (DADOS / "camaras").glob("*.json"):
        for v in (_j(f, {}) or {}).get("vereadores") or []:
            add(v.get("nome"), v.get("nomeCompleto"))
    for p in ((_j(DADOS / "governo_ms.json", {}) or {}).get("primeiroEscalao") or {}).get("pessoas") or []:
        add(p.get("nome"))
    for arq in ("prefeitos_tse_2024_ms.json", "vereadores_tse_2024_ms.json"):
        def walk(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k.lower().startswith("nome") and isinstance(v, str):
                        add(v)
                    else:
                        walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(_j(CONFIG / arq, {}))
    return {x for x in a if x}


def eh_membro(p):
    """Magistrado ou membro do MP/TCE (nome publicado pelo CNJ/DadosJusBr e pelo TCE-MS)."""
    oid, org, cargo = str(p.get("orgaoId") or "").lower(), str(p.get("orgao") or ""), str(p.get("cargo") or "")
    if "(membros)" in org:
        return True
    if oid in FONTE_MEMBROS or re.match(r"(TJMS|TRT24|TRE-MS|MPMS|MPT|MPF)\b", org):
        return not cargo or bool(MEMBRO_CARGO.search(cargo))
    return bool(MEMBRO_CARGO.search(cargo)) and ("Judici" in str(p.get("poder") or "") or "Minist" in str(p.get("poder") or ""))


# ---------------------------------------------------------------- 4. descrições do interior
def _nome_apos_servidor(texto, inicio, minimo=2):
    """Fim do nome que começa em `inicio` (2 a 7 palavras com letra maiúscula, conectores no meio); -1 se não é nome."""
    tom, fim, n = [], -1, 0
    for m in re.finditer(r"[A-Za-zÀ-ÿ]+", texto[inicio:]):
        anterior = tom[-1].end() if tom else 0
        if texto[inicio + anterior:inicio + m.start()].strip():
            break  # pontuação entre as palavras: o nome acabou
        w = norm(m.group())
        if w in CONECTOR and tom:
            tom.append(m)
            continue
        if not m.group()[0].isupper():
            break
        if w in PARA_PALAVRAS or len(w) < 2:
            break
        tom.append(m)
        n += 1
        fim = inicio + m.end()
        if n >= 7:
            break
    while tom and norm(tom[-1].group()) in CONECTOR:
        tom.pop()
    return fim if n >= minimo else -1


EMPRESA_LISTA = re.compile(r"^\s*(?:-\s*)?(?:LTDA|ME|EIRELI|EPP|S\s*/\s*A|S\.\s*A\.?)\b", re.I)
EMPRESA_TOKENS = {"LTDA", "ME", "EIRELI", "EPP", "SA", "MEI"}
# item de lista que é cargo, sigla ou documento, não nome (16/12/2026): "NOME, GESTOR DE ...", "PORTADORA DO CPF"
CARGO_LISTA = re.compile(r"^(GESTOR|GESTORA|OCUPANTE|PORTADOR|PORTADORA|SUPERINTENDENTE|CONDUTOR|CONDUTORA|SUPERVISOR|SUPERVISORA|"
                         r"PRESIDENTE|VICE|ASSESSOR|ASSESSORA|ASSESOR|ASSESORA|DIRETOR|DIRETORA|COORDENADOR|COORDENADORA|"
                         r"SECRETARIO|SECRETARIA|MOTORISTA|AUXILIAR|AGENTE|TECNICO|TECNICA|PROFESSOR|PROFESSORA|ENFERMEIRO|"
                         r"ENFERMEIRA|CHEFE|ANALISTA|FISCAL|OPERADOR|OPERADORA|ASSISTENTE|MEDICO|MEDICA|GERENTE|ADVOGADO|"
                         r"ADVOGADA|CONTADOR|CONTADORA|PROCURADOR|PROCURADORA|CONTROLADOR|CONTROLADORA|OFICIAL|ESCRITURARIO|"
                         r"VEREADOR|VEREADORA|VEREADORES|VEREADORAS|PREFEITO|PREFEITA|DEPUTADO|DEPUTADA|CARGO|FUNCAO|"
                         r"MATRICULA|CPF|RG|CRM|CRMV|CREA|COREN|OAB|MS|PROGRAMA|CONSELHO|CONSELHEIRO|CONSELHEIRA|MEMBRO|"
                         r"INTEGRANTE|SERVIDOR|SERVIDORA|SERVIDORES|LOTADO|LOTADA|ESTAGIARIO|ESTAGIARIA|ZELADOR|ZELADORA|"
                         r"VIGIA|VIGILANTE|COZINHEIRA|MERENDEIRA|PSICOLOGO|PSICOLOGA|NUTRICIONISTA|FISIOTERAPEUTA|DENTISTA|"
                         r"ODONTOLOGO|FARMACEUTICO|FARMACEUTICA|BIOQUIMICO|ELETRICISTA|PEDREIRO|MECANICO|ENGENHEIRO|"
                         r"ENGENHEIRA|ARQUITETO|ARQUITETA|INSPETOR|INSPETORA|ORIENTADOR|ORIENTADORA|EDUCADOR|EDUCADORA|"
                         r"MONITOR|MONITORA|CUIDADOR|CUIDADORA|ATENDENTE|RECEPCIONISTA|DIGITADOR|TESOUREIRO|TESOUREIRA|"
                         r"AGENTES|PERIODO|PERIODOS|AQUISITIVO|AQUISITIVOS|ESTEVE|ESTEVEM|PRESENTE|PRESENTES|CONSELHERIA|CONSELHARIA|"
                         r"TUTELAR|CONTRATACAO|LICITACAO|COMISSAO|EQUIPE|SETOR|DEPARTAMENTO|ESCOLA|UNIDADE|CENTRO|CURSO|"
                         r"I|II|III|IV|V|VI|VII|VIII|IX|X|[A-Z]{1,3}\d*)$")


def _item_lista_ok(out, k, f2, agentes):
    """Item da lista "SERVIDORES [servidor], NOME SOBRENOME, ..." que pode virar [servidor]: não é agente político
    nem razão social de empresa (LTDA, ME, EIRELI, S/A logo depois ou no meio do nome) — decisão do dono de 16/12/2026."""
    cand = norm(out[k:f2])
    if cand in agentes or any(a in cand for a in agentes if len(a.split()) >= 2 and len(a) >= 8):
        return False
    if EMPRESA_TOKENS & set(cand.split()) or EMPRESA_LISTA.match(out[f2:]):
        return False
    toks = [t for t in cand.split() if t not in CONECTOR]
    if not toks or any(CARGO_LISTA.match(t) and t not in CONECTOR for t in toks) or len(toks[0]) < 3:
        return False
    return True


def limpa_descricao(desc, nomes_extra=(), agentes=frozenset()):
    """Troca por [servidor] o nome que vem logo depois de "servidor(a)/servidores" (com cargo e "público",
    "municipal" etc. no meio) e qualquer nome de `nomes_extra` (o favorecido pessoa física do registro).
    Lista: "SERVIDORES X, Y e Z" troca também Y e Z, com 2 palavras ou mais (desde 16/12/2026, decisão do dono;
    antes, depois de vírgula, só 3+), menos agente político e razão social de empresa."""
    if not desc or not isinstance(desc, str):
        return desc
    out = desc
    for n in sorted({x for x in nomes_extra if x and len(norm(x).split()) >= 2}, key=len, reverse=True):
        out = re.sub(r"\b" + r"\W+".join(re.escape(t) for t in n.split()) + r"\b", MARCA, out, flags=re.I)
    pos = 0
    while True:
        m = SERV.search(out, pos)
        if not m:
            break
        i = m.end()
        # pula qualificadores ("PÚBLICO", "(MOTORISTA)", "EFETIVA", ":")
        while True:
            q = re.match(r"[\s:]*((?:\([^)]{0,40}\))|(?:[A-Za-zÀ-ÿ]+))", out[i:])
            if not q:
                break
            w = norm(q.group(1))
            if q.group(1).startswith("(") or w in QUALIF:
                i += q.end()
                continue
            break
        j = i + len(out[i:]) - len(out[i:].lstrip(" :"))
        ja = out.startswith(MARCA, j)  # rodada anterior já trocou o primeiro nome: segue a lista
        fim = j + len(MARCA) if ja else _nome_apos_servidor(out, j)
        if fim > 0:
            if not ja:
                out = out[:j] + MARCA + out[fim:]
            pos = j + len(MARCA)
            # lista: "servidores X e Y" → também Y
            while True:
                e_ = re.match(r"\s*,\s*|\s+e\s+", out[pos:], re.I)
                if not e_:
                    break
                k = pos + e_.end()
                if out.startswith(MARCA, k):
                    pos = k + len(MARCA)
                    continue
                f2 = _nome_apos_servidor(out, k, 2)
                if f2 <= 0:
                    break
                if not _item_lista_ok(out, k, f2, agentes):
                    em = EMPRESA_LISTA.match(out[f2:])
                    pos = f2 + (em.end() if em else 0)  # agente político ou empresa: fica com o nome, a lista segue
                    continue
                out = out[:k] + MARCA + out[f2:]
                pos = k + len(MARCA)
        else:
            pos = m.end()
    return out


def _pf(fornecedor, documento=None, cnpj=None):
    if documento and PF_DOC.match(str(documento)):
        return True
    if cnpj or (documento and re.sub(r"\D", "", str(documento)).__len__() == 14):
        return False
    return bool(fornecedor) and not EMPRESA.search(str(fornecedor)) and len(norm(fornecedor).split()) >= 2


def _registro_interior(x, agentes, chave_forn="fornecedor", chave_doc="documento"):
    """Um empenho do interior: devolve True se mudou."""
    antes = json.dumps(x, ensure_ascii=False, sort_keys=True)
    forn = x.get(chave_forn)
    desc = x.get("descricao")
    pf = _pf(forn, x.get(chave_doc), x.get("cnpj"))
    de_servidor = bool(SERV.search(str(desc or ""))) or "Diárias — Civil" in str(x.get("categoria") or "") \
        or str(x.get("natureza") or "").startswith("339014") or str(x.get("elemento") or "") == "14"
    eh_agente = norm(forn) in agentes or bool(AGENTE_NO_TEXTO.search(str(desc or "")) and not SERV.search(str(desc or "")))
    if pf and de_servidor and not eh_agente and forn != MARCA:
        x["descricao"] = limpa_descricao(desc, (forn,), agentes)
        x[chave_forn] = MARCA
        if x.get(chave_doc):
            x[chave_doc] = None
    elif desc and SERV.search(str(desc)):
        x["descricao"] = limpa_descricao(desc, (), agentes)
    return json.dumps(x, ensure_ascii=False, sort_keys=True) != antes


def interior(agentes):
    n = 0
    for f in sorted((DADOS / "prefeituras").glob("*.json")) + sorted((DADOS / "camaras").glob("*.json")):
        d = _j(f)
        if not isinstance(d, dict):
            continue
        mud = False
        for x in ((d.get("despesas") or {}).get("lista") or []) if isinstance(d.get("despesas"), dict) else []:
            mud |= _registro_interior(x, agentes)
        for x in ((d.get("despesasInstitucionais") or {}).get("despesas") or []):
            mud |= _registro_interior(x, agentes)
        for x in ((d.get("diarias") or {}).get("lista") or []) if isinstance(d.get("diarias"), dict) else []:
            fav = x.get("favorecido")
            if fav and fav != MARCA and norm(fav) not in agentes and not POLITICO.search(str(x.get("cargo") or "")):
                x["favorecido"] = MARCA
                mud = True
            if x.get("descricao") and SERV.search(str(x["descricao"])):
                novo = limpa_descricao(x["descricao"], (fav,), agentes)
                mud |= novo != x["descricao"]
                x["descricao"] = novo
        if mud:
            _grava(f, d, _compacto(f))
            n += 1
    f = DADOS / "emendas_ponta.json"
    d = _j(f)
    if d is not None:
        mud = False

        def walk(o):
            nonlocal mud
            if isinstance(o, dict):
                if "descricao" in o and ("fornecedor" in o or "favorecido" in o):
                    mud |= _registro_interior(o, agentes, "fornecedor" if "fornecedor" in o else "favorecido",
                                              "cnpj" if "cnpj" in o else "documento")
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(d)
        if mud:
            _grava(f, d, _compacto(f))
            n += 1
    return n


# ---------------------------------------------------------------- 1, 2, 3, 5
def camara_cg(cofre):
    n = 0
    for f in (DADOS / "camara_municipal.json", DADOS / "painel" / "camara_municipal.json"):
        d = _j(f)
        if not isinstance(d, dict):
            continue
        mud = False
        equipes = {}
        for v in d.get("vereadores") or []:
            eq = (v.get("gabinete") or {}).get("equipe") or []
            if any(p.get("nome") for p in eq):
                equipes[v.get("nome")] = [{k: p.get(k) for k in ("nome", "cargo", "bruto")} for p in eq]
                for p in eq:
                    p.pop("nome", None)
                mud = True
        sn = d.get("servidoresNomes")
        if sn is not None:
            if (sn.get("lista") if isinstance(sn, dict) else sn):
                cofre.setdefault("camara", {})["servidoresNomes"] = sn
            d.pop("servidoresNomes")
            mud = True
        for x in (d.get("maioresSalarios") or {}).get("lista") or []:
            if x.get("nome") and not re.search(r"VEREADOR", str(x.get("cargo") or ""), re.I):
                x["nome"] = None
                mud = True
        if equipes and f.parent == DADOS:
            cofre.setdefault("camara", {})["equipes"] = equipes
        if mud:
            _grava(f, d, _compacto(f))
            n += 1
    return n


def alems(cofre):
    n = 0
    for f in (DADOS / "alems_servidores.json", DADOS / "painel" / "alems_servidores.json"):
        d = _j(f)
        if not isinstance(d, dict):
            continue
        ss = d.get("servidores") or []
        if any(s.get("nome") or s.get("matricula") for s in ss):
            if f.parent == DADOS and any(s.get("nome") for s in ss):
                cofre["alems"] = {"atualizadoEm": d.get("ultimaAtualizacao"),
                                  "servidores": [{k: s.get(k) for k in ("matricula", "nome", "cargo", "simbolo", "vencimento")} for s in ss]}
            for s in ss:
                s.pop("nome", None)
                s.pop("matricula", None)
            _grava(f, d, _compacto(f))
            n += 1
    return n


def governo():
    n = 0
    for f in (DADOS / "governo_ms.json", DADOS / "painel" / "governo_ms.json"):
        d = _j(f)
        if not isinstance(d, dict):
            continue
        mud = False
        for x in ((d.get("diarias") or {}).get("maiores") or []):
            if "nome" in x or "cpf" in x:
                x.pop("nome", None)
                x.pop("cpf", None)
                mud = True
        if mud:
            _grava(f, d, _compacto(f))
            n += 1
    return n


def supersalarios():
    n = 0
    for f in (DADOS / "supersalarios.json", DADOS / "painel" / "supersalarios.json", DADOS / "supersalarios_ranking.json",
              DADOS / "painel" / "supersalarios_ranking.json"):
        d = _j(f)
        if not isinstance(d, dict):
            continue
        mud = False
        for x in d.get("ranking") or []:
            if x.get("nome") and not eh_membro(x):
                x["nome"] = None
                mud = True
        for o in d.get("orgaosGoverno") or []:
            for x in o.get("maiores") or []:
                if x.get("nome"):
                    x["nome"] = None
                    mud = True
        if mud:
            _grava(f, d, _compacto(f))
            n += 1
    f = DADOS / "verificacao" / "conferencia_supersalarios.json"
    d = _j(f)
    if isinstance(d, dict):
        mud = False
        for k in ("divergenciasFonte", "sinaisAbateTeto"):
            for x in d.get(k) or []:
                if x.get("nome") and not eh_membro(x):
                    x["nome"] = None
                    mud = True
        if mud:
            _grava(f, d, _compacto(f))
            n += 1
    for f in [DADOS / "verificacao" / "conferencia_supersalarios.csv"] + sorted((DADOS / "verificacao").glob("alertas_*.csv")):
        if not f.exists():
            continue
        txt = f.read_text(encoding="utf-8")
        linhas = list(csv.reader(io.StringIO(txt)))
        if not linhas or "nome" not in linhas[0]:
            continue
        i_n, cab = linhas[0].index("nome"), linhas[0]
        mud = False
        for row in linhas[1:]:
            if len(row) > i_n and row[i_n]:
                reg = dict(zip(cab, row))
                if not eh_membro(reg):
                    row[i_n] = ""
                    mud = True
        if mud:
            buf = io.StringIO()
            csv.writer(buf, lineterminator="\n").writerows(linhas)
            f.write_text(buf.getvalue(), encoding="utf-8")
            n += 1
    return n


CPF_MASC = re.compile(r"^\*{3}\.\d{3}\.\d{3}-\*{2}$")
EMPRESA_EXT = re.compile(r"\b(INC|LLC|LTD|LIMITED|GMBH|SAS|SA|S A|SL|SRL|SPA|BV|AG|AB|CORP|CORPORATION|COMPANY|CO|"
                         r"ASSOCIATION|ORGANIZATION|ORGANIZACION|FOUNDATION|FUNDACION|UNIVERSITY|UNIVERSIDAD|INSTITUTE|"
                         r"EMPRESA|PHARMACEUTICALS|ETABLISSEMENTS|INTERNATIONAL|TRADE|GROUP|HOLDING|CONSULTORES)\b")
TIPO_PF = "pessoas_fisicas"


def credor_pessoa_fisica(doc, nome):
    """CPF mascarado pela fonte, ou credor do exterior (EX...) cujo nome não é de empresa/entidade."""
    doc = str(doc or "")
    if CPF_MASC.match(doc):
        return True
    return doc.upper().startswith("EX") and not EMPRESA_EXT.search(norm(nome))


def rotulo_pf(n):
    return f"Pessoas físicas: {n:,} credores (nomes não publicados)".replace(",", ".")


def n_credores_governo(d):
    """Contagem de credores do ano com as pessoas físicas agregadas contadas uma a uma (para monitor e variação)."""
    lst = (d or {}).get("credores") or []
    pf = (d or {}).get("pessoasFisicas") or {}
    if not pf:
        return len(lst)
    return len(lst) - sum(1 for c in lst if len(c) > 4 and c[4] == TIPO_PF) + (pf.get("credores") or 0)


def credores():
    n = 0
    f = DADOS / "governo_ms_credores.json"
    d = _j(f)
    agregado = None
    if isinstance(d, dict) and isinstance(d.get("credores"), list):
        lst = d["credores"]
        pf = [c for c in lst if len(c) > 1 and credor_pessoa_fisica(c[0], c[1])]
        if pf:
            ant = [c for c in lst if len(c) > 4 and c[4] == TIPO_PF]
            base = d.get("pessoasFisicas") if ant else None
            qtd = len(pf) + ((base or {}).get("credores") or 0)
            pago = round(sum(c[2] or 0 for c in pf) + ((base or {}).get("pago") or 0), 2)
            emp = round(sum(c[3] or 0 for c in pf) + ((base or {}).get("empenhado") or 0), 2)
            resto = [c for c in lst if not (len(c) > 1 and credor_pessoa_fisica(c[0], c[1])) and not (len(c) > 4 and c[4] == TIPO_PF)]
            d["credores"] = resto + [["", rotulo_pf(qtd), pago, emp, TIPO_PF]]
            d["pessoasFisicas"] = {"credores": qtd, "pago": pago, "empenhado": emp,
                                   "nota": "Credores pessoa física agregados numa linha; nomes não publicados (16/12/2026)."}
            _grava(f, d, _compacto(f))
            n += 1
        agregado = d.get("pessoasFisicas")
    for f in (DADOS / "governo_ms.json", DADOS / "painel" / "governo_ms.json"):
        g = _j(f)
        if not isinstance(g, dict) or not isinstance(g.get("credores"), list):
            continue
        tem_pf = any(credor_pessoa_fisica(x.get("cnpj"), x.get("credor")) for x in g["credores"])
        if not tem_pf and (not agregado or g.get("pessoasFisicas") == agregado):
            continue
        lst = [x for x in g["credores"] if not credor_pessoa_fisica(x.get("cnpj"), x.get("credor")) and x.get("tipo") != TIPO_PF]
        if agregado:
            lst.append({"cnpj": "", "credor": rotulo_pf(agregado["credores"]), "empenhado": agregado["empenhado"],
                        "liquidado": None, "pago": agregado["pago"], "tipo": TIPO_PF})
            lst.sort(key=lambda x: -(x.get("pago") or 0))
            g["pessoasFisicas"] = agregado
        g["credores"] = lst
        _grava(f, g, _compacto(f))
        n += 1
    return n


def main(args):
    usar_cofre = "--sem-cofre" not in args
    cofre = (_j(COFRE, {}) or {}) if usar_cofre else {}
    antes = json.dumps(cofre, sort_keys=True)
    agentes = agentes_politicos()
    cont = {"camara": camara_cg(cofre), "alems": alems(cofre), "governo": governo(), "supersalarios": supersalarios(),
            "interior": interior(agentes), "credores": credores()}
    if usar_cofre and json.dumps(cofre, sort_keys=True) != antes:
        COFRE.parent.mkdir(parents=True, exist_ok=True)
        _grava(COFRE, cofre, True)
        print("🔐 nomes dos cruzamentos guardados no cofre (privado/cpf6/nomes) — nunca em dados/")
    print("✅ anonimizar_servidores: arquivos alterados — " + ", ".join(f"{k} {v}" for k, v in cont.items()))
    return 0


def nomes_cofre():
    """Para os cruzamentos (auditoria, acúmulo de cargos): {'alems': {...}, 'camara': {...}} ou {} sem o cofre."""
    return _j(COFRE, {}) or {}


def alems_nominal():
    """Servidores da ALEMS com nome: do arquivo recém-coletado (antes de anonimizar) ou do cofre."""
    ss = ((_j(DADOS / "alems_servidores.json", {}) or {}).get("servidores")) or []
    if any(x.get("nome") for x in ss):
        return ss
    return (nomes_cofre().get("alems") or {}).get("servidores") or []


def camara_servidores_nomes():
    """Lista [nome, cargo, lotação] da folha da Câmara de CG: do arquivo recém-coletado ou do cofre."""
    sn = (_j(DADOS / "camara_municipal.json", {}) or {}).get("servidoresNomes")
    lst = (sn or {}).get("lista") if isinstance(sn, dict) else sn
    if lst:
        return lst
    sn = (nomes_cofre().get("camara") or {}).get("servidoresNomes")
    return ((sn or {}).get("lista") if isinstance(sn, dict) else sn) or []


def equipe_nominal(vereador, equipe):
    """Nomes da equipe de um gabinete, na mesma ordem da lista publicada (None onde não dá para casar)."""
    if any(p.get("nome") for p in equipe):
        return [p.get("nome") for p in equipe]
    cof = ((nomes_cofre().get("camara") or {}).get("equipes") or {}).get(vereador) or []
    if len(cof) != len(equipe) or any((a.get("cargo"), a.get("bruto")) != (b.get("cargo"), b.get("bruto")) for a, b in zip(cof, equipe)):
        return [None] * len(equipe)  # a equipe mudou desde o cofre: sem casar (não inventa)
    return [a.get("nome") for a in cof]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
