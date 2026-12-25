#!/usr/bin/env python3
"""Cofre Aberto MS — retira o nome de servidor dos dados publicados (decisão do dono de 16/12/2026).

Só agentes políticos (vereadores, deputados, senadores, prefeitos, vices, secretários, governador) e, nos
supersalários, magistrados e membros do Ministério Público e do Tribunal de Contas (como publicados pelo CNJ /
DadosJusBr e pelo TCE-MS) ficam com o nome. O resto fica sem nome:

  1. Gabinetes da Câmara de CG: nome, cargo e salário da equipe na página do vereador e no detalhe do vereador
     no painel (autorizado pelo dono via WhatsApp em 19/12/2026 às 16h58, 18h55 e 20h54, usando a composição
     de 11/2026 preservada no cofre quando a folha republicada não separa o gabinete); a lista servidoresNomes
     sai do arquivo publicado. Maiores salários da Câmara: nome só de vereador. Estrutura da Câmara
     (fora dos gabinetes): nome, cargo e salário dos identificáveis pelo cargo na página do órgão
     (aprovado pelo dono em 19/12/2026), sem CPF nem matrícula; cargo misto só com total por cargo.
  2. Folha da ALEMS: nome, cargo, símbolo e vencimento-base da tabela, maiores primeiro (aprovado pelo dono em
     19/12/2026), sem CPF nem matrícula; lotação (gabinete/setor) não verificada, porque a fonte não publica.
  3. Diárias do Governo de MS: sem nome e sem CPF mascarado; fica cargo, órgão, destino e valor.
  4. Interior: nome de servidor na descrição do empenho vira "[servidor]"; o favorecido pessoa física de
     diária/pagamento a servidor também (com o documento mascarado retirado).
  5. Supersalários: a aba Supersalários e os dados dela publicam o nome de todos os servidores, sem CPF (aprovado
     pelo dono em 16/12/2026); fora da aba, nome só de magistrado e membro do MP e do TCE (nome_fora_da_aba).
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
PF_DOC = re.compile(r"^\d{3}\.[X*\d]{3}\.[X*\d]{3}-\d{2}$|^\*{3}\.(?:\d{3}|\*{3})\.(?:\d{3}|\*{3})-\*{2}$")  # 25/12/2026: + máscara total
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
QUALIF = {"MUNICIPAIS", "ESTADUAIS", "FEDERAIS", "PUBLICOS", "PUBLICAS", "EFETIVOS", "EFETIVAS", "COMISSIONADOS", "PUBLICO", "PUBLICA", "MUNICIPAL", "EFETIVO", "EFETIVA", "EM", "COMISSAO", "COMISSIONADO", "COMISSIONADA",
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
    for f in (DADOS / "prefeituras").glob("*.json"):
        esc = ((_j(f, {}) or {}).get("folha") or {}).get("primeiroEscalao") or {}
        for lista in esc.values():
            for p in lista or []:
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
                         r"I|II|III|IV|V|VI|VII|VIII|IX|X|[A-Z]{1,2}\d*|[A-Z]{1,3}\d+)$")


def _item_lista_ok(out, k, f2, agentes):
    """Item da lista "SERVIDORES [servidor], NOME SOBRENOME, ..." que pode virar [servidor]: não é agente político
    nem razão social de empresa (LTDA, ME, EIRELI, S/A logo depois ou no meio do nome) — decisão do dono de 16/12/2026."""
    cand = norm(out[k:f2])
    if any(_eh_agente(p.strip(), agentes) for p in re.split(r"\bE\b", cand) if p.strip()):
        return False
    if set(cand.split()) & ANTES_NAO_PESSOA:
        return False  # lugar ou título ("IRÁ ATÉ JARDIM", "SENADORA X")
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
                if not _item_lista_ok(out, k, f2, agentes) and re.search(r"\s+[Ee]\s+", out[k:f2]):
                    # "X e Y" num trecho só, um deles agente político: troca só quem não é agente
                    partes = re.split(r"(\s+[Ee]\s+)", out[k:f2])
                    novo = "".join(MARCA if i % 2 == 0 and len(norm(pt).split()) >= 2 and _item_lista_ok(pt, 0, len(pt), agentes)
                                   else pt for i, pt in enumerate(partes))
                    if novo != out[k:f2]:
                        out = out[:k] + novo + out[f2:]
                        pos = k + len(novo)
                        continue
                if not _item_lista_ok(out, k, f2, agentes):
                    em = EMPRESA_LISTA.match(out[f2:])
                    pos = f2 + (em.end() if em else 0)  # agente político ou empresa: fica com o nome, a lista segue
                    continue
                out = out[:k] + MARCA + out[f2:]
                pos = k + len(MARCA)
        else:
            pos = m.end()
    return out



# ---------------------------------------------------------------- 4b. qualquer pessoa física nas descrições
# Decisão do dono de 16/12/2026: em descrição de empenho, todo nome de pessoa física vira "[pessoa]" (pacientes e
# beneficiários primeiro: dado de saúde e social). Ficam com nome agente político e empresa (LTDA, ME, EIRELI, EPP,
# S/A). Mantém as exceções de cargo/expressão (CARGO_LISTA, PARA_PALAVRAS). "[servidor]" continua onde já era servidor.
MARCA_P = "[pessoa]"
GATILHO_P = re.compile(r"\b(SRA?\.?|SENHORA?|PACIENTES?|BENEFICI[AÁ]RI[OA]S?|ALUN[OA]S?|MUN[IÍ]CIPES?|USU[AÁ]RI[OA]S?|"
                       r"MENOR|CRIAN[CÇ]AS?|GESTANTES?|IDOS[OA]S?|REQUERENTES?|ACOMPANHANTES?|SOLICITANTES?|"
                       r"INTERESSAD[OA]S?|FAVORECID[OA]S?|NOME DE|FILH[OA] DE|M[AÃ]E DE|PAI DE|ESPOSA DE|ESPOSO DE|"
                       r"VI[UÚ]V[OA] DE|HERDEIR[OA]S? DE|ESP[OÓ]LIO DE|FALECID[OA]|PARTURIENTE|ATLETAS?|ARTISTAS?|"
                       r"PROPRIET[AÁ]RI[OA]|LOCADORA?|INSTRUTORA?|PALESTRANTES?|DOCENTES?)"
                       r"(?:\s*[:\-–]\s*|\s+)(?=[A-ZÀ-Ýa-zà-ÿ])", re.I)
# antes do nome: logradouro, escola, unidade, lugar — "RUA JOSÉ ANTÔNIO", "ESCOLA MUNICIPAL MARIA ..." não é pessoa
LUGAR_ANTES = re.compile(r"\b(RUA|R\.|AV\.?|AVENIDA|TRAVESSA|TV\.?|PRA[CÇ]A|ALAMEDA|RODOVIA|ESTRADA|LINHA|ESCOLA|E\.?\s?M\.?|"
                         r"E\.?\s?E\.?|CEI|CMEI|CEINF|COL[EÉ]GIO|HOSPITAL|POSTO|UBS|ESF|USF|UNIDADE|CENTRO|BAIRRO|JARDIM|JD\.?|"
                         r"VILA|PARQUE|LOTEAMENTO|CONJUNTO|RESIDENCIAL|FAZENDA|S[IÍ]TIO|CH[AÁ]CARA|ASSENTAMENTO|DISTRITO|"
                         r"GIN[AÁ]SIO|EST[AÁ]DIO|PONTE|CRECHE|MUNICIPAL|ESTADUAL|PROFESSORA?|PROF\.?|PREFEITO|GOVERNADOR|"
                         r"SANTA|SANTO|S[AÃ]O|N\.?\s?S(?:RA)?\.?|NOSSA SENHORA|IGREJA|PAR[OÓ]QUIA|CAPELA|CEMIT[EÉ]RIO|"
                         r"FUNDA[CÇ][AÃ]O|INSTITUTO|ASSOCIA[CÇ][AÃ]O|CLUBE|LAR|CASA|ABRIGO|PROJETO|PROGRAMA|PR[EÊ]MIO|"
                         r"TROF[EÉ]U|TORNEIO|COPA|TA[CÇ]A|FESTIVAL|EDITAL|LEI|DECRETO|PORTARIA|CONV[EÊ]NIO)\s*$", re.I)
_PRIM = None
_CIDADES = None


def primeiros_nomes():
    global _PRIM
    if _PRIM is None:
        _PRIM = set((_j(ROOT / "config" / "primeiros_nomes.json", {}) or {}).get("nomes") or [])
    return _PRIM


def _cidades():
    global _CIDADES
    if _CIDADES is None:
        _CIDADES = {norm(f.stem.replace("-", " ")) for f in (DADOS / "prefeituras").glob("*.json")}
        _CIDADES |= {"CAMPO GRANDE", "MATO GROSSO", "MATO GROSSO DO SUL", "SAO PAULO", "RIO DE JANEIRO", "BELO HORIZONTE"}
    return _CIDADES


def _eh_agente(cand, agentes):
    """Agente político: o nome todo, ou parte dele (2+ palavras), ou o nome do agente contido no trecho."""
    if cand in agentes:
        return True
    tt = [t for t in cand.split() if t not in CONECTOR]
    t = set(tt)
    if len(t) < 2:
        return False
    idx = _agentes_por_primeiro(agentes)
    for p in tt:
        for a in idx.get(p, ()):
            if t <= a or (len(a) >= 3 and a <= t):
                return True
    return False


_IDX = {}


def _agentes_por_primeiro(agentes):
    k = id(agentes)
    if k not in _IDX:
        idx = {}
        titulos = {"DR", "DRA", "PROF", "PROFESSOR", "PROFESSORA", "PASTOR", "PASTORA", "CORONEL", "DELEGADO", "DELEGADA",
                   "CAPITAO", "SARGENTO", "TENENTE", "SUBTENENTE", "MAJOR", "IRMAO", "IRMA", "PADRE", "ENFERMEIRA", "ENFERMEIRO"}
        for a in agentes:
            tt = [t for t in a.split() if t not in titulos and t not in CONECTOR]
            for p in set(tt):
                idx.setdefault(p, []).append(set(tt))
        _IDX.clear()
        _IDX[k] = idx
    return _IDX[k]


# palavra antes do nome que diz que é lugar (escola, rua, bairro, unidade) ou agente político (título)
ANTES_NAO_PESSOA = {
    "RUA", "R", "AV", "AVENIDA", "TRAVESSA", "TV", "PRACA", "ALAMEDA", "RODOVIA", "ESTRADA", "LINHA", "ESCOLA", "ESCOLAS",
    "EE", "CEI", "CEIM", "CMEI", "CEINF", "EMEI", "COLEGIO", "HOSPITAL", "POSTO", "UBS", "ESF", "USF", "UNIDADE",
    "UNIDADES", "ESCOLAR", "ESCOLARES", "CENTRO", "INFANTIL", "EXTENSAO", "NUCLEO", "BAIRRO", "JARDIM", "JD", "VILA",
    "PARQUE", "LOTEAMENTO", "CONJUNTO", "RESIDENCIAL", "FAZENDA", "SITIO", "CHACARA", "ASSENTAMENTO", "DISTRITO", "GINASIO",
    "ESTADIO", "PONTE", "CRECHE", "MUNICIPAL", "MUNICIPAIS", "ESTADUAL", "ESTADUAIS", "PROFESSOR", "PROFESSORA", "PROF",
    "SANTA", "SANTO", "SAO", "IGREJA", "PAROQUIA", "CAPELA", "CEMITERIO", "FUNDACAO",
    "INSTITUTO", "ASSOCIACAO", "CLUBE", "LAR", "CASA", "ABRIGO", "PROJETO", "PROGRAMA", "PREMIO", "TROFEU", "TORNEIO",
    "COPA", "TACA", "FESTIVAL", "EDITAL", "LEI", "DECRETO", "PORTARIA", "CONVENIO", "EF", "EDUCACAO", "CIVICO", "MILITAR",
    "VEREADOR", "VEREADORA", "VEREADORES", "PREFEITO", "PREFEITA", "VICE", "SENADOR", "SENADORA", "DEPUTADO", "DEPUTADA",
    "GOVERNADOR", "GOVERNADORA", "SECRETARIO", "SECRETARIA", "PRESIDENTE", "MINISTRO", "MINISTRA", "PARLAMENTAR",
    "GABINETE", "EMENDA", "MANDATO", "EMEIEF", "EMEF", "EMEB", "CIEI", "RUAS", "GRUPO", "DESTINO", "SAIDA", "FINANCEIRO",
    "NACIONAL", "MOTO", "REI", "RAINHA", "HOTEL", "POUSADA", "ALDEIA", "COMUNIDADE", "URBANISTA", "SETE", "OESTE", "NORTE",
    "SUL", "LESTE", "RIO", "LAGOA", "SERRA", "MONTE", "PORTO", "PONTA", "QUEDAS", "CIDADE", "AEROPORTO", "RODOVIARIA",
    "TERMINAL", "QUADRA", "ARENA", "AUDITORIO", "TEATRO", "BIBLIOTECA", "MUSEU", "MEMORIAL", "SALAO", "SALA", "BLOCO",
    "FEIRA", "EXPOSICAO", "SEMANA", "JORNADA", "CONGRESSO", "ENCONTRO", "SEMINARIO", "CURSO", "OFICINA", "EVENTO", "SHOW",
    "BANDA", "DUPLA", "CANTOR", "CANTORA", "TRIO", "CORAL", "ORQUESTRA", "PAVILHAO", "CAPITAO", "SARGENTO", "CORONEL",
    "TENENTE", "MAJOR", "GENERAL", "MARECHAL", "PADRE", "FREI", "DOM", "IRMA", "PASTOR", "BISPO", "PAPA", "SANTUARIO",
    "BANCO", "EMPRESA", "CONSELHO", "IMPRENSA", "MATERNIDADE", "ASSESSORIA", "JUSTICA", "TAIS", "COMO", "CONCRETO", "RIOS",
    "BRASIL", "BRASILEIRA", "CORREIOS", "SEGURANCA", "POLICIA", "TRIBUNAL", "MINISTERIO", "DEFENSORIA", "PROCURADORIA",
    "AGENCIA", "COMPANHIA", "CIA", "CONSORCIO", "SINDICATO", "COOPERATIVA", "UNIVERSIDADE", "FACULDADE", "EDITORA", "RADIO",
    "JORNAL", "REVISTA", "LABORATORIO", "CLINICA", "FARMACIA", "MERCADO", "SUPERMERCADO", "AUTO", "PECAS", "KOLPING",
    "CACIQUE", "INDIGENA", "POLO", "DEPUTADOS", "SENADORES", "PREFEITOS", "SECRETARIOS", "SECRETARIAS", "MINISTROS"}
# palavra que abre o trecho mas não faz parte do nome ("PACIENTES JOÃO ...", "AUTOR FULANO"): o nome começa depois dela
SKIP_INICIO = {"PACIENTE", "PACIENTES", "AUTOR", "AUTORA", "LOCADO", "LOCADA", "LOCADOR", "LOCADORA", "REQUERIDO",
               "REQUERIDA", "REQUERENTE", "ACOMPANHANTE", "BENEFICIARIO", "BENEFICIARIA", "SR", "SRA", "SENHOR", "SENHORA",
               "ALUNO", "ALUNA", "ALUNOS", "ALUNAS", "MUNICIPE", "USUARIO", "USUARIA", "FAVORECIDO", "FAVORECIDA",
               "PROPRIETARIO", "PROPRIETARIA", "INSTRUTOR", "INSTRUTORA", "PALESTRANTE", "DOCENTE", "ATLETA", "ARTISTA"}
EMPRESA_PERTO = re.compile(r"^\W{0,3}(SOCIEDADE|ADVOCACIA|ADVOGADOS|ASSOCIADOS|CONSULTORIA|ENGENHARIA|COM[EÉ]RCIO|"
                           r"SERVI[CÇ]OS|TRANSPORTES?|DISTRIBUIDORA|CONSTRU|EVENTOS|PRODU[CÇ][OÕ]ES|& )", re.I)
EMPRESA_NO_NOME = {"SOCIEDADE", "ADVOCACIA", "ADVOGADOS", "ASSOCIADOS", "CONSULTORIA", "ENGENHARIA", "COMERCIO", "SERVICOS",
                   "TRANSPORTES", "DISTRIBUIDORA", "EVENTOS", "PRODUCOES", "DEERE", "INDIVIDUAL", "SOC"}
# título de agente político ou lugar até 6 palavras antes, na mesma oração
ANTES_FORTE = {"VEREADOR", "VEREADORA", "PREFEITO", "PREFEITA", "VICE", "SECRETARIO", "SECRETARIA", "DEPUTADO", "DEPUTADA",
               "SENADOR", "SENADORA", "GOVERNADOR", "GOVERNADORA", "MINISTRO", "MINISTRA", "GINASIO", "ESTADIO", "ESCOLA",
               "HOSPITAL", "CEI", "CMEI", "CEINF", "EXTENSAO", "UNIDADE", "RUA", "AVENIDA", "BAIRRO", "ASSENTAMENTO",
               "ALDEIA", "COLEGIO", "CRECHE", "PRACA", "PARQUE", "RESIDENCIAL", "LOTEAMENTO", "CACIQUE", "POLO"}
# lista de escolas/unidades ("Escolas Municipais: A, B, C"): os itens depois de vírgula são nomes de escola
LISTA_LUGARES = re.compile(r"\b(ESCOLAS|UNIDADES ESCOLARES|UNIDADES|CEIS|CMEIS|CEINFS|EXTENS[OÕ]ES|BAIRROS|RUAS|"
                           r"ALDEIAS|ASSENTAMENTOS|DISTRITOS|ESCOLAS MUNICIPAIS|ESCOLAS ESTADUAIS)\b[^.;\n]*$", re.I)


def _candidato_ok(out, k, f2, agentes, exige_primeiro=True):
    """O trecho out[k:f2] é nome de pessoa física que pode virar [pessoa]? Um dos dois primeiros nomes tem de ser
    primeiro nome conhecido (config/primeiros_nomes.json); lugar, empresa, cargo e agente político ficam."""
    cand = norm(out[k:f2])
    toks = [t for t in cand.split() if t not in CONECTOR]
    if len(toks) < 2 or len(toks[0]) < 3:
        return False
    if set(toks) & ANTES_NAO_PESSOA:
        return False  # o trecho começa ou contém palavra de lugar/título ("CMEI FULANO", "RUA JOSÉ", "SENADORA X")
    if not (set(toks[:2]) & primeiros_nomes()):
        return False
    if any(CARGO_LISTA.match(t) for t in toks) or (EMPRESA_TOKENS | EMPRESA_NO_NOME) & set(toks) \
            or EMPRESA_LISTA.match(out[f2:]) or EMPRESA_PERTO.match(out[f2:]):
        return False
    if any(cand == c or cand.startswith(c + " ") for c in _cidades()):
        return False
    antes = norm(out[max(0, k - 60):k]).split()[-2:]
    if set(antes) & ANTES_NAO_PESSOA or LUGAR_ANTES.search(out[max(0, k - 40):k]):
        return False
    clausula = re.split(r"[,.;:()\n]", out[max(0, k - 80):k])[-1]
    tc = norm(clausula).split()
    for i in range(len(tc) - 1, -1, -1):  # "SECRETARIA DE SAÚDE ... PACIENTE X": o que vale é depois de PACIENTE
        if tc[i] in SKIP_INICIO:
            tc = tc[i + 1:]
            break
    forte = ANTES_FORTE
    if tc and tc[-1] in {"DR", "DRA", "DOUTOR", "DOUTORA", "SR", "SRA", "SENHOR", "SENHORA"}:
        # "SECRETARIA DE GOVERNO ... DRA. FULANA": o título diz que é pessoa; secretário de verdade fica pela lista de
        # agentes (_eh_agente); escola/hospital/lugar antes ("ESCOLA ... DR. FULANO") continuam barrando
        forte = ANTES_FORTE - {"SECRETARIO", "SECRETARIA", "PRESIDENTE"}
    if set(tc[-6:]) & forte:
        return False  # "SECRETÁRIA MUNICIPAL DE ASSISTÊNCIA SOCIAL X", "GINÁSIO DE ESPORTES X"
    if LISTA_LUGARES.search(out[max(0, k - 250):k]):
        return False
    if re.search(r"[-/]$", out[max(0, k - 1):k]):
        return False  # "PORTARIA 7317/25-EF-NOME": sigla de unidade, não pessoa
    return not _eh_agente(cand, agentes)


def _parece_pessoa(nome):
    """Favorecido "pessoa física" do registro que é mesmo nome de gente (não "IMPRENSA NACIONAL", "BANCO DO BRASIL")."""
    t = [x for x in norm(nome).split() if x not in CONECTOR]
    return len(t) >= 2 and bool(set(t[:2]) & primeiros_nomes()) and not (set(t) & (ANTES_NAO_PESSOA | EMPRESA_TOKENS | EMPRESA_NO_NOME))


def limpa_pessoas(desc, agentes=frozenset()):
    """Troca por [pessoa] nome de pessoa física numa descrição: (1) depois de SR./SRA./PACIENTE/BENEFICIÁRIO/ALUNO...
    (lista "X, Y e Z" também); (2) logo antes de "servidor(a)"; (3) qualquer nome que comece por primeiro nome
    conhecido (config/primeiros_nomes.json). Idempotente."""
    if not desc or not isinstance(desc, str):
        return desc
    out = desc
    # (1) gatilhos: o contexto já diz que é pessoa; o primeiro nome não precisa estar na lista
    pos = 0
    while True:
        m = GATILHO_P.search(out, pos)
        if not m:
            break
        k = m.end()
        f2 = _nome_apos_servidor(out, k, 2)
        if f2 > 0 and _candidato_ok(out, k, f2, agentes, exige_primeiro=False):
            out = out[:k] + MARCA_P + out[f2:]
            pos = k + len(MARCA_P)
            while True:
                e_ = re.match(r"\s*,\s*|\s+e\s+", out[pos:], re.I)
                if not e_:
                    break
                k2 = pos + e_.end()
                f3 = _nome_apos_servidor(out, k2, 2)
                if f3 <= 0 or not _candidato_ok(out, k2, f3, agentes, exige_primeiro=False):
                    break
                out = out[:k2] + MARCA_P + out[f3:]
                pos = k2 + len(MARCA_P)
        else:
            pos = m.end()
    # (2) nome logo antes de "servidor(a)": "FULANO DE TAL, SERVIDOR", "FULANO DE TAL (SERVIDORA"
    for m in reversed(list(SERV.finditer(out))):
        antes = out[:m.start()]
        mm = re.search(r"([A-ZÀ-Ýa-zà-ÿ][A-Za-zÀ-ÿ']+(?:\s+[A-Za-zÀ-ÿ']+){1,6})\s*[,\-–(]?\s*(?:O|A|AO|À)?\s*$", antes)
        if not mm:
            continue
        toks = mm.group(1).split()
        # recorta do fim para trás até uma palavra que não é de nome
        i = len(toks)
        while i > 0 and toks[i - 1][0].isupper() and norm(toks[i - 1]) not in PARA_PALAVRAS | {"AO", "A", "O"} \
                and not CARGO_LISTA.match(norm(toks[i - 1])) or (i > 1 and norm(toks[i - 1]) in CONECTOR):
            i -= 1
        nome = toks[i:]
        while nome and norm(nome[0]) in CONECTOR:
            nome = nome[1:]
        if len(nome) < 2:
            continue
        ini = mm.start(1) + len(" ".join(toks[:len(toks) - len(nome)])) + (1 if len(toks) > len(nome) else 0)
        fim = ini + len(" ".join(nome))
        if out[ini:fim] == " ".join(nome) and _candidato_ok(out, ini, fim, agentes):
            out = out[:ini] + MARCA_P + out[fim:]
    # (3) qualquer nome que comece por primeiro nome conhecido
    prim = primeiros_nomes()
    pos = 0
    while True:
        m = re.compile(r"(?<![A-Za-zÀ-ÿ\[])([A-ZÀ-Ý][A-Za-zÀ-ÿ']+)").search(out, pos)
        if not m:
            break
        if norm(m.group(1)) in SKIP_INICIO:
            pos = m.end()
            continue
        f2 = _nome_apos_servidor(out, m.start(), 2)
        if f2 > 0 and norm(m.group(1)) not in prim and set(norm(out[m.start():f2]).split()[1:2]) & prim:
            pos = m.end()  # "ATIVIDADES MARIA DE ...": o nome começa na palavra seguinte
            continue
        if f2 > 0 and set(norm(out[m.start():f2]).split()[:1]) & prim:
            if f2 > 0 and _candidato_ok(out, m.start(), f2, agentes):
                out = out[:m.start()] + MARCA_P + out[f2:]
                pos = m.start() + len(MARCA_P)
                continue
            if f2 > 0:
                pos = f2  # não é pessoa (lugar, empresa, agente): pula o trecho inteiro
                continue
        pos = m.end()
    return _junta_prenome(out, agentes, prim)


_COMUNS = None
ANTES_MARCA_FICA = {"SR", "SRA", "SRª", "SENHOR", "SENHORA", "DR", "DRA", "DOUTOR", "DOUTORA", "PROPONENTE", "VOVO",
                    "ARQUITETA", "ARQUITETO", "REQUERE", "CASAL", "BENEFICARIA", "BENEFICARIO", "DEPUTADOFEDERAL", "EMEC",
                    "FIES", "RECINTO", "PSICOLOGA", "PSICOLOGO", "ELETICISTA", "ELETRICISTA", "GOODYEAR", "BIOLOGIA",
                    "PROFESORA", "PROFESOR", "AUTORA", "AUTOR", "FORMADORA", "FORMADOR", "RODEIOS", "CONSELHEREIRO",
                    "TREINADOR", "TREINADORA", "INSTRUTOR", "INSTRUTORA", "PROFESSORA", "PROFESSOR", "ENFERMEIRA",
                    "ENFERMEIRO", "MEDICA", "MEDICO", "ADVOGADA", "ADVOGADO", "MOTORISTA", "CANTORA", "CANTOR"}


def palavras_comuns():
    global _COMUNS
    if _COMUNS is None:
        _COMUNS = set((_j(ROOT / "config" / "palavras_comuns.json", {}) or {}).get("palavras") or [])
    return _COMUNS


def _eh_prenome(w, prim):
    n = norm(w)
    if w == "MARCO":  # sem Ç não é o mês: "PAGAMENTO DE MARCO [pessoa]"
        return True
    return len(n) >= 3 and n not in ANTES_MARCA_FICA and n not in PARA_PALAVRAS and n not in CONECTOR \
        and not GATILHO_P.match(w + " X") and (n in prim or n not in palavras_comuns())


def _junta_prenome(out, agentes, prim):
    """(4) 17/12/2026: primeiro nome que não está na lista sobrava antes da marca ("JEZUEL [pessoa]"); e, em lista
    de pacientes separada por ";", o item que começa por nome desconhecido ficava inteiro ("; JEZUEL GUERREIRO E
    ACOMPANHANTE")."""
    if MARCA_P not in out and not GATILHO_P.search(out):
        return out
    while True:
        achou = False
        for m in re.finditer(r"(?<![A-Za-zÀ-ÿ\[])([A-ZÀ-Ý][A-Za-zÀ-ÿ']+) " + re.escape(MARCA_P), out):
            if _eh_prenome(m.group(1), prim) and not _eh_agente(m.group(1) + " X", agentes):
                out = out[:m.start()] + MARCA_P + out[m.end():]
                achou = True
                break
        if not achou:
            break
    for _ in range(6 if re.search(r"\bPACIENTES?\b", out) else 0):
        antes = out
        for m in reversed(list(re.finditer(r"([;:]\s*|\bPACIENTES?\s+|\[pessoa\]\s+E\s+)([A-ZÀ-Ý][A-ZÀ-Ý']+(?:\s+(?:D[AEO]S?\s+)?(?!(?:AO|AOS|À|A|AS|NO|NA|NOS|NAS|PARA|E|COM|EM|O|OS)\b)[A-ZÀ-Ý][A-ZÀ-Ý']+){1,4})"
                                           r"(?=\s+(?:E|AO|À|A|NO|NA|PARA)\b|\s*[;.,]|\s*$)", out))):
            toks = m.group(2).split()
            # contexto de lista de pacientes: basta não ser agente, empresa, cidade ou lugar conhecido
            if _eh_prenome(toks[0], prim) and not _eh_agente(m.group(2), agentes) \
                    and not (set(norm(m.group(2)).split()) & EMPRESA_NO_NOME) and not LISTA_LUGARES.search(m.group(2)) \
                    and norm(m.group(2)) not in _cidades():
                out = out[:m.start(2)] + MARCA_P + out[m.end(2):]
        if out == antes:
            break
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
    if x.get("descricao"):
        nomes_pf = (forn,) if pf and not eh_agente and forn and forn != MARCA and _parece_pessoa(forn) else ()
        d2 = x["descricao"]
        for n in sorted({y for y in nomes_pf if len(norm(y).split()) >= 2}, key=len, reverse=True):
            d2 = re.sub(r"\b" + r"\W+".join(re.escape(t) for t in n.split()) + r"\b", MARCA_P, d2, flags=re.I)
        x["descricao"] = limpa_pessoas(d2, agentes)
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
            if x.get("descricao"):
                novo = limpa_pessoas(x["descricao"], agentes)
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
                # 19/12/2026 20h54: o detalhe do vereador no painel mostra o mesmo bloco nominal da página;
                # a cópia leve mantém nome/cargo/bruto da equipe (sem CPF/matrícula).
            elif f.parent == DADOS:
                # 19/12/2026 18h55: restaurar os nomes de 11/2026 do cofre, só casando a lista inteira
                # (mesma ordem, cargo e bruto). Se a composição mudou, não inventa casamento.
                cof = ((cofre.get("camara") or {}).get("equipes") or {}).get(v.get("nome")) or []
                if eq and len(cof) == len(eq) and all(a.get("nome") and (a.get("cargo"), a.get("bruto")) == (b.get("cargo"), b.get("bruto"))
                                                      for a, b in zip(cof, eq)):
                    for a, b in zip(cof, eq):
                        b["nome"] = a["nome"]
                    mud = True
        sn = d.get("servidoresNomes")
        if sn is not None:
            lista_sn = sn.get("lista") if isinstance(sn, dict) else sn
            if lista_sn and len(lista_sn) >= 100:  # folha parcial nunca apaga os nomes preservados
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
    """ALEMS: nome aprovado pelo dono em 19/12/2026 fica; matrícula e CPF nunca.
    O cofre guarda a mesma lista sem matrícula, para os cruzamentos."""
    n = 0
    for f in (DADOS / "alems_servidores.json", DADOS / "painel" / "alems_servidores.json"):
        d = _j(f)
        if not isinstance(d, dict):
            continue
        ss = d.get("servidores") or []
        if f.parent == DADOS and any(s.get("nome") for s in ss):
            cofre["alems"] = {"atualizadoEm": d.get("ultimaAtualizacao"),
                              "servidores": [{k: s.get(k) for k in ("nome", "cargo", "simbolo", "vencimento")} for s in ss]}
        if any(any(k in s for k in ("matricula", "matrícula", "cpf")) for s in ss):
            for s in ss:
                for k in ("matricula", "matrícula", "cpf"):
                    s.pop(k, None)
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
    """Aba Supersalários: nome de todos os servidores, como nos portais oficiais (aprovado pelo dono em 16/12/2026).
    Aqui só se garante que nenhum CPF (nem mascarado) vá para os dados da aba. Fora da aba (páginas de órgão etc.), o
    nome de quem não é magistrado nem membro não aparece: use nome_fora_da_aba()."""
    n = 0
    for f in (DADOS / "supersalarios.json", DADOS / "painel" / "supersalarios.json", DADOS / "supersalarios_ranking.json",
              DADOS / "painel" / "supersalarios_ranking.json", DADOS / "verificacao" / "conferencia_supersalarios.json",
              DADOS / "tre_ms_magistrados.json"):
        d = _j(f)
        if not isinstance(d, (dict, list)):
            continue
        mud = False

        def tira(o):
            nonlocal mud
            if isinstance(o, dict):
                # matrícula também sai do dado publicado (decisão do dono em 23/12/2026); a conferência usa a folha
                # completa fora do Git (folha_completa/), que mantém a matrícula para consultar a fonte.
                for k in [k for k in o if k.lower() in ("cpf", "cpfmascarado", "cpf_mascarado", "matricula", "matrícula")]:
                    o.pop(k)
                    mud = True
                for v in o.values():
                    tira(v)
            elif isinstance(o, list):
                for v in o:
                    tira(v)
        tira(d)
        if mud:
            _grava(f, d, _compacto(f))
            n += 1
    return n


def nome_fora_da_aba(p):
    """Nome de uma pessoa dos supersalários para publicação FORA da aba Supersalários: só magistrado e membro."""
    return p.get("nome") if p.get("nome") and eh_membro(p) else None


CPF_MASC = re.compile(r"^\*{3}\.(?:\d{3}|\*{3})\.(?:\d{3}|\*{3})-\*{2}$")  # 25/12/2026: + máscara total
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


CPF_MASCARADO = re.compile(r"\s*\*{3}\.(?:\d{3}|\*{3})\.(?:\d{3}|\*{3})-\*{2}")  # 25/12/2026: + máscara total


def _sem_cpf_mascarado(nome):
    """MEI: a razão social traz o CPF mascarado do dono — sai do nome (credores, 17/12/2026)."""
    return CPF_MASCARADO.sub("", nome).strip() if isinstance(nome, str) else nome


def credores():
    n = 0
    f = DADOS / "governo_ms_credores.json"
    d = _j(f)
    agregado = None
    if isinstance(d, dict) and isinstance(d.get("credores"), list):
        lst = d["credores"]
        if any(len(c) > 1 and isinstance(c[1], str) and CPF_MASCARADO.search(c[1]) for c in lst):
            for c in lst:
                if len(c) > 1:
                    c[1] = _sem_cpf_mascarado(c[1])
            _grava(f, d, _compacto(f))
            n += 1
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
        tem_masc = any(isinstance(x.get("credor"), str) and CPF_MASCARADO.search(x["credor"]) for x in g["credores"])
        for x in g["credores"]:
            x["credor"] = _sem_cpf_mascarado(x.get("credor"))
        if not tem_pf and not tem_masc and (not agregado or g.get("pessoasFisicas") == agregado):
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
    """Servidores da ALEMS com nome: do arquivo publicado (aprovado em 19/12/2026) ou do cofre."""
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
