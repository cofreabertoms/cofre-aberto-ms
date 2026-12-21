#!/usr/bin/env python3
"""Motor comum dos diários oficiais (ASSOMASUL e DOEMS, aprovados pelo dono
em 17/12/2026, depois do piloto DIOGRANDE).

Regras que valem sem exceção:
- CPF é descartado NA ENTRADA, página a página, antes de qualquer extração
  (formatado, com espaços ou só dígitos depois do rótulo CPF). Nunca é só
  escondido na página: o texto que o extrator enxerga já não tem CPF.
- Filtro forte por tipo de ato: edital de processo seletivo/concurso e lista
  de candidatos não entram; só contrato, aditivo, dispensa/inexigibilidade,
  convênio/fomento, decreto de crédito e nomeação/exoneração.
- Nome de nomeação/exoneração publicado (autorização do dono em 17/12/2026),
  sem CPF. Campo que o extrato não informa: "não verificado" com motivo.
- PDF original não gravado no repo: metadados, SHA-256 e link oficial com a
  página exata (#page=N). Linguagem: "sinal de atenção", nunca "fraude".
"""
import hashlib
import io
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).parent.parent
DADOS = ROOT / "dados"

CPF_FORMATADO = re.compile(r"\b\d{3}[.\s]\d{3}[.\s]\d{3}[-\s]\d{2}\b")
CPF_ROTULADO = re.compile(r"(?i)\bCPF\b[^0-9]{0,12}\d[\d.\-\s]{9,16}\d")
CPF_COLADO = re.compile(r"\b\d{11}\b")  # MEI: CPF colado no nome da empresa
# CPF mascarado pela fonte ainda expõe dígitos (ex.: ***.123.456-** = os 6 do
# meio; 123.XXX.XXX-45 = 5): descartado na entrada igual ao completo.
_MASC = r"(?:\*{2,}|x{2,})"
CPF_MASCARADO = re.compile(
    rf"(?i)(?:{_MASC}[.\s]?\d{{3}}[.\s]?\d{{3}}[-\s]?{_MASC}"
    rf"|\d{{3}}[.\s]?{_MASC}[.\s]?{_MASC}[-\s]?\d{{2}}"
    rf"|{_MASC}\d{{6}}{_MASC})")
# matrícula em qualquer grafia do ato: "matrícula: 12", "Matricula n°. 1234",
# "matrícula nº. 123456789", "matrícula 123/1" — número fora na entrada.
MATRICULA = re.compile(
    r"(?i)\bmatr[íi]cula\s*(?:funcional\s*)?(?:n[ºo°.]+\s*)?[:\-]?\s*"
    r"\d[\d.]*\d(?:\s*[/\-]\s*\d+)?|\bmatr[íi]cula\s*(?:n[ºo°.]+\s*)?[:\-]?\s*\d\b")
CNPJ = re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")


def cnpj_valido(c):
    n = re.sub(r"\D", "", str(c or ""))
    if len(n) != 14 or len(set(n)) == 1:
        return False
    def dv(s, w):
        r = sum(int(x) * y for x, y in zip(s, w)) % 11
        return "0" if r < 2 else str(11 - r)
    return dv(n[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) == n[12] and \
        dv(n[:13], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) == n[13]


def limpar_cnpj_invalido(texto):
    """CNPJ com dígito verificador inválido não é publicado como número."""
    return CNPJ.sub(lambda m: m.group(0) if cnpj_valido(m.group(0)) else "CNPJ não verificado", str(texto or ""))

CABECALHO = re.compile(
    r"(?m)^[ \t]*(EXTRATO[^\n]{0,110}|DECRETO[^\n]{0,90}|PORTARIA[^\n]{0,90}"
    r"|RESOLUÇÃO[^\n]{0,90}|CONTRATAÇÃO DIRETA[^\n]{0,80}"
    r"|DISPENSA DE LICITAÇÃO[^\n]{0,60}|INEXIGIBILIDADE[^\n]{0,60}"
    r"|TERMO ADITIVO[^\n]{0,80}|CONVÊNIO[^\n]{0,80}|AVISO DE (?:DISPENSA|INEXIGIBILIDADE)[^\n]{0,60}"
    r"|ATO[^\n]{0,80}|EDITAL[^\n]{0,90})\s*$")

ROTULO = {"contrato": "Extrato de contrato", "aditivo": "Termo aditivo",
          "dispensa-inexigibilidade": "Dispensa / inexigibilidade",
          "convenio-fomento": "Convênio / termo de fomento",
          "ata-registro-precos": "Ata de registro de preços",
          "decreto-credito": "Decreto de crédito", "nomeacao": "Nomeação/designação",
          "exoneracao": "Exoneração"}

# edital/seletivo/concurso não é ato de fiscalização deste recorte
FORA = ("PROCESSO SELETIVO", "CONCURSO", "EDITAL DE CONVOCACAO", "LISTA DE CANDIDATOS",
        "RESULTADO FINAL", "HOMOLOGACAO DO PROCESSO SELETIVO", "INSCRICOES")


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", s).strip()


def descartar_cpf(texto):
    """Remove CPF (completo ou mascarado) e matrícula na entrada.
    Devolve (texto limpo, quantos CPF removidos)."""
    texto = texto or ""
    n = (len(CPF_MASCARADO.findall(texto)) + len(CPF_FORMATADO.findall(texto))
         + len(CPF_ROTULADO.findall(texto)) + len(CPF_COLADO.findall(texto)))
    texto = CPF_MASCARADO.sub("[CPF descartado na coleta]", texto)
    texto = CPF_ROTULADO.sub("CPF [descartado na coleta]", texto)
    texto = CPF_FORMATADO.sub("[CPF descartado na coleta]", texto)
    texto = CPF_COLADO.sub("[CPF descartado na coleta]", texto)
    # matrícula também é dado pessoal: fora na entrada, em qualquer grafia
    texto = MATRICULA.sub("matrícula [descartada na coleta]", texto)
    return texto, n


def limpar_textos(obj):
    """Aplica o descarte a todo texto de atos já gravados (coleta incremental
    mantém atos antigos: sem isto, CPF mascarado/matrícula de edição anterior
    continuaria publicado). Devolve quantos textos mudaram."""
    mudados = 0
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, str):
                limpo, _ = descartar_cpf(v)
                if limpo != v:
                    obj[k] = limpo
                    mudados += 1
            else:
                mudados += limpar_textos(v)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, str):
                limpo, _ = descartar_cpf(v)
                if limpo != v:
                    obj[i] = limpo
                    mudados += 1
            else:
                mudados += limpar_textos(v)
    return mudados


def paginas_texto(pdf_bytes):
    from pypdf import PdfReader
    rd = PdfReader(io.BytesIO(pdf_bytes))
    paginas, removidos = [], 0
    for p in rd.pages:
        t, n = descartar_cpf(p.extract_text() or "")
        paginas.append(t)
        removidos += n
    return paginas, removidos


def limpar(trecho, limite=260):
    return re.sub(r"\s+", " ", trecho or "").strip()[:limite]


def valor_brl(trecho):
    m = re.search(r"R\$\s*([\d.]+,\d{2})", trecho or "")
    return float(m.group(1).replace(".", "").replace(",", ".")) if m else None


def classificar(titulo, corpo):
    t, c = norm(titulo), norm(corpo[:700])
    if any(x in t for x in FORA) or any(x in c[:300] for x in FORA[:4]):
        return None
    if "TERMO ADITIVO" in t or "APOSTILAMENTO" in t or "ADITIVO" in t:
        return "aditivo"
    if "DISPENSA" in t or "INEXIGIBILIDADE" in t or "CONTRATACAO DIRETA" in t:
        return "dispensa-inexigibilidade"
    if "FOMENTO" in t or "COLABORACAO" in t or "CONVENIO" in t or "PARCERIA" in t:
        return "convenio-fomento"
    if "ATA DE REGISTRO DE PRECOS" in t:
        return "ata-registro-precos"
    if "CONTRATO" in t:
        return "contrato"
    if t.startswith("DECRETO") and "CREDITO" in c:
        return "decreto-credito"
    if re.search(r"\b(EXONERAR|EXONERA)\b", c):
        return "exoneracao"
    if re.search(r"\b(NOMEAR|NOMEIA|DESIGNAR|DESIGNA)\b", c):
        return "nomeacao"
    return None


def nome_pessoal(corpo):
    """Nome em ato de nomeação/exoneração (publicado por autorização de
    17/12/2026). Só padrão explícito NOMEAR/EXONERAR + nome; senão None."""
    m = re.search(r"(?i:\b(?:nomear|exonerar|designar)\b)\s+(?:o servidor|a servidora|o|a)?\s*"
                  r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç]+"
                  r"(?:\s+(?:de|da|do|dos|das|e)\s+|\s+)"
                  r"(?:[A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-Za-zÁÉÍÓÚÂÊÔÃÕÇáéíóúâêôãõç]+\s*){1,5})", corpo)
    if not m:
        m2 = re.search(r"(?i:\b(?:nomear|exonerar|designar)\b)[^A-ZÁÉÍÓÚÂÊÔÃÕÇ]{0,80}?"
                       r"([A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}(?:\s+(?:DE|DA|DO|DOS|DAS|E)\s+|\s+)"
                       r"(?:[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}\s*){1,5})", corpo)
        if m2:
            nome = limpar(m2.group(1), 80).strip(" ,.;").title()
            if 2 <= len(nome.split()) <= 7 and "Cargo" not in nome and "Funcao" not in nome:
                return nome
        return None
    nome = limpar(m.group(1), 80).strip(" ,.;")
    if nome.isupper():
        nome = nome.title()
    return nome if 2 <= len(nome.split()) <= 7 else None


def extrair_atos(paginas, edicao, data, url, secoes=None):
    """secoes: lista (pagina_inicial, rotulo) do sumário; o ato herda a última
    seção cuja página inicial <= página do ato."""
    texto = "\n\f\n".join(paginas)
    marcos, pos = [], 0
    for i, p in enumerate(paginas):
        marcos.append((pos, i + 1))
        pos += len(p) + 3

    def pagina_de(i):
        pg = 1
        for ini, n in marcos:
            if ini <= i:
                pg = n
        return pg

    def secao_de(pg):
        atual = None
        for ini, rotulo in (secoes or []):
            if ini <= pg:
                atual = rotulo
        return atual

    achados = list(CABECALHO.finditer(texto))
    atos = []
    for k, m in enumerate(achados):
        titulo = limpar(m.group(1), 140)
        fim = achados[k + 1].start() if k + 1 < len(achados) else min(len(texto), m.end() + 5000)
        corpo = texto[m.end():min(fim, m.end() + 5000)]
        tipo = classificar(titulo, corpo)
        if not tipo:
            continue
        pessoal = tipo in ("nomeacao", "exoneracao")
        pg = pagina_de(m.start())
        cnpjs_brutos = sorted(set(CNPJ.findall(corpo))) if not pessoal else []
        cnpjs = [c for c in cnpjs_brutos if cnpj_valido(c)]
        mv = re.search(r"(?:VALOR|NO VALOR DE)[^R]{0,80}R\$\s*[\d.]+,\d{2}", corpo, re.I | re.S)
        valor = valor_brl(mv.group(0)) if mv else None
        if valor is not None and valor < 100 and tipo in ("aditivo", "ata-registro-precos"):
            valor = None
        mp = re.search(r"PROCESSO[^:\n]{0,30}:\s*([0-9][0-9./\- ]{4,30})", corpo, re.I)
        mpr = re.search(r"(PRAZO|VIG[ÊE]NCIA)\s*:\s*([^\n]{4,120})", corpo, re.I)
        mo = re.search(r"OBJETO\s*:\s*(.{20,400}?)(?:\n[A-ZÇÃÕ ]{4,}:|\Z)", corpo, re.I | re.S)
        me = re.search(r"(?:CONTRATADA|CONTRATADO|EMPRESA|FAVORECID[OA])\s*:\s*([^\n]{4,120})", corpo, re.I)
        ato = {
            "id": f"{edicao}-{pg}-{k}", "edicao": edicao, "data": data, "pagina": pg,
            "tipo": tipo, "rotulo": ROTULO[tipo], "titulo": titulo,
            "secao": secao_de(pg), "orgao": secao_de(pg),
            "empresa": limpar_cnpj_invalido(limpar(me.group(1), 120)) if me and not pessoal else None,
            "cnpjs": cnpjs, "valor": valor,
            "processo": limpar(mp.group(1), 40) if mp else None,
            "prazo": limpar(mpr.group(2), 120) if mpr else None,
            "nome": nome_pessoal(corpo) if pessoal else None,
            # ato pessoal: resumo a partir do verbo (nome/cargo/lotação), não do preâmbulo
            "resumo": limpar_cnpj_invalido(limpar(
                mo.group(1) if mo else
                (corpo[re.search(r"(?i)\b(?:nomear|exonerar|designar)\b", corpo).start():][:300]
                 if pessoal and re.search(r"(?i)\b(?:nomear|exonerar|designar)\b", corpo)
                 else corpo[:300]))),
            "link": f"{url}#page={pg}", "sinais": [], "naoVerificado": [],
        }
        if pessoal and not ato["nome"]:
            ato["naoVerificado"].append("nome não extraído com segurança do ato; conferir no PDF oficial")
        if not pessoal:
            if len(cnpjs) < len(cnpjs_brutos):
                ato["naoVerificado"].append("CNPJ não verificado — o ato traz número com dígito verificador inválido")
            if not cnpjs and tipo in ("contrato", "aditivo", "dispensa-inexigibilidade", "convenio-fomento"):
                ato["naoVerificado"].append("CNPJ não informado no extrato publicado")
            if valor is None:
                ato["naoVerificado"].append("valor total não informado/rotulado no extrato publicado")
        if tipo == "dispensa-inexigibilidade":
            ato["sinais"].append("sinal de atenção: contratação sem licitação — conferir fundamento legal e preço no ato")
        if tipo == "aditivo" and valor:
            ato["sinais"].append("sinal de atenção: aditivo com valor — conferir se é prorrogação, acréscimo ou os dois")
        if len(ato["cnpjs"]) > 5:
            ato["cnpjsAnexo"] = len(ato["cnpjs"])
            ato["cnpjs"] = []
            ato["naoVerificado"].append("extrato traz anexo com lista de entidades/CNPJs; CNPJ único do ato não verificado")
        atos.append(ato)
    vistos, unicos = set(), []
    for a in atos:
        chave = (a["titulo"], a["pagina"], a["tipo"])
        if chave in vistos:
            continue
        vistos.add(chave)
        unicos.append(a)
    return unicos


def cruzar_empresas(atos):
    try:
        empresas = json.loads((DADOS / "empresas_index.json").read_text(encoding="utf-8"))
    except Exception:
        empresas = {}
    for ato in atos:
        cruz = []
        for cnpj in ato.get("cnpjs") or []:
            dig = re.sub(r"\D", "", cnpj)
            cruz.append({"cnpj": cnpj,
                         "empresaUrl": f"/empresa/{dig[:8]}/" if dig[:8] in empresas else None})
            if dig[:8] not in empresas:
                ato["sinais"].append("sinal de atenção: CNPJ do ato sem página de empresa nas bases coletadas (pode ser fornecedor novo ou lacuna nossa)")
        ato["cruzamento"] = cruz
    return atos


def gravar(saida_path, fonte, nota, edicoes, atos, gerado_em, max_edicoes=20):
    edicoes = sorted(edicoes.values(), key=lambda e: (e["data"], e["numero"]), reverse=True)
    manter = {(e["numero"], e["data"]) for e in edicoes[:max_edicoes]}
    atos = [a for a in atos if (a["edicao"], a["data"]) in manter]
    atos = cruzar_empresas(sorted(atos, key=lambda a: (a["data"], a["edicao"], a["pagina"]), reverse=True))
    # 20/12/2026: nome protegido ao lado de "servidor" fica oculto (o job de gravação repete com a lista do dia)
    try:
        import ocultar_nomes_diarios as ond
        n_ocultos = ond.ocultar_atos(atos)
        if n_ocultos:
            print(f"🔒 {saida_path.name}: nome protegido ocultado em {n_ocultos} ato(s)")
    except Exception as exc:  # o job commit_e_push repete a ocultação antes de qualquer página
        print(f"⚠️ ocultação de nomes protegidos não rodou no coletor ({type(exc).__name__}): repetida no job de gravação")
    limpar_textos(atos)  # atos antigos da coleta incremental também limpos
    saida = {"geradoEm": gerado_em, "fonte": fonte, "nota": nota,
             "edicoes": edicoes[:max_edicoes], "atos": atos}
    texto = json.dumps(saida, ensure_ascii=False, indent=1)
    assert not CPF_FORMATADO.search(texto), "CPF formatado na saída — coleta abortada"
    assert not CPF_MASCARADO.search(texto), "CPF mascarado na saída — coleta abortada"
    assert not MATRICULA.search(texto), "matrícula na saída — coleta abortada"
    saida_path.write_text(texto, encoding="utf-8")
    return saida


def sha256(b):
    return hashlib.sha256(b).hexdigest()
