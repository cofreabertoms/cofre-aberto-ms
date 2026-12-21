#!/usr/bin/env python3
"""Cofre Aberto MS — piloto DIOGRANDE (aprovado pelo dono em 17/12/2026).

Extrai atos de fiscalização do Diário Oficial de Campo Grande
(diogrande.campogrande.ms.gov.br): extrato de contrato, termo aditivo,
dispensa/inexigibilidade, convênio/termo de fomento, decreto de crédito e
nomeação/exoneração com nome, cargo e órgão do ato oficial (aprovado pelo dono em
17/12/2026), sem CPF e sem matrícula.

O PDF original NÃO é gravado no repositório (0,3–5 MB por edição, todo dia
incharia o repo): guardamos metadados, SHA-256, tamanho, nº de páginas e o
link oficial com a página exata do ato (#page=N). Campo que o extrato não
informa fica "não verificado" com o motivo; divergência com contratos/
empenhos já coletados fica visível, sem dizer qual número está certo.
Linguagem: "sinal de atenção", nunca "fraude".
"""
import base64
import hashlib
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import diarios_comum as dc  # noqa: E402
from datas_cg import agora_local  # noqa: E402

ROOT = Path(__file__).parent.parent
DADOS = ROOT / "dados"
SAIDA = DADOS / "diogrande.json"
BASE = "https://diogrande.campogrande.ms.gov.br/download_edicao/{}.pdf"
# piso de sondagem do código sequencial da edição (codigodia); 10691 = n. 8.574, 17/12/2026
PISO_CODIGO = 10680

ORGAOS = {
    "SEMED": "Secretaria Municipal de Educação", "SESAU": "Secretaria Municipal de Saúde",
    "SEMADI": "Secretaria Municipal de Administração e Inovação",
    "SEFIN": "Secretaria Municipal de Finanças e Planejamento",
    "SISEP": "Secretaria Municipal de Infraestrutura e Serviços Públicos",
    "SEMADUR": "Secretaria Municipal de Meio Ambiente e Desenvolvimento Urbano",
    "SAS": "Secretaria Municipal de Assistência Social", "FUNESP": "Fundação Municipal de Esporte",
    "FMAS": "Fundo Municipal de Assistência Social", "FMS": "Fundo Municipal de Saúde",
    "AGETEC": "Agência Municipal de Tecnologia da Informação e Inovação",
    "FUNSAT": "Fundação Social do Trabalho", "EMHA": "Agência Municipal de Habitação e Assuntos Fundiários",
    "SELC": "Secretaria Especial de Licitações e Contratos", "GAPRE": "Gabinete da Prefeita",
    "PGM": "Procuradoria-Geral do Município", "CGM": "Controladoria-Geral do Município",
    "PLANURB": "Agência Municipal de Meio Ambiente e Planejamento Urbano",
    "AGETRAN": "Agência Municipal de Transporte e Trânsito", "IMPCG": "Instituto Municipal de Previdência",
    "SERVIMED": "Serviço de Assistência à Saúde do Servidor Municipal",
    "SECTUR": "Secretaria Municipal de Cultura e Turismo", "SIDAGRO": "Secretaria Municipal de Inovação, Desenvolvimento Econômico e Agronegócio",
    "SEJUV": "Secretaria Municipal da Juventude", "SEMU": "Secretaria Municipal da Mulher",
    "CÂMARA": "Câmara Municipal de Campo Grande", "CAMARA": "Câmara Municipal de Campo Grande",
}

MESES = {m: i + 1 for i, m in enumerate(
    ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
     "agosto", "setembro", "outubro", "novembro", "dezembro"])}

# título do ato no início de linha (o PDF é texto selecionável, duas colunas)
CABECALHO = re.compile(
    r"(?m)^[ \t]*(EXTRATO[^\n]{0,110}|DECRETO[^\n]{0,90}|RESOLUÇÃO[^\n]{0,90}|PORTARIA[^\n]{0,90}"
    r"|CONTRATAÇÃO DIRETA[^\n]{0,80}|DISPENSA DE LICITAÇÃO[^\n]{0,60}|INEXIGIBILIDADE[^\n]{0,60}"
    r"|TERMO DE ADJUDICAÇÃO[^\n]{0,60})\s*$")


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", s).strip()


def url_edicao(codigo):
    b = base64.b64encode(json.dumps({"codigodia": str(codigo)}).encode()).decode()
    return BASE.format(b)


def baixar(codigo, sessao=None):
    import requests
    s = sessao or requests.Session()
    r = s.get(url_edicao(codigo), timeout=90,
              headers={"User-Agent": "CofreAbertoMS/1.0 (transparencia publica)"})
    if r.status_code != 200 or not r.content.startswith(b"%PDF") or len(r.content) < 5000:
        return None
    return r.content


def paginas_texto(pdf_bytes):
    # CPF (completo ou mascarado) e matrícula descartados NA ENTRADA, página
    # a página, pelo mesmo motor dos outros diários (diarios_comum). A palavra
    # "matrícula" fica como âncora de leitura do nome; o número sai.
    from pypdf import PdfReader
    rd = PdfReader(io.BytesIO(pdf_bytes))
    return [dc.descartar_cpf(p.extract_text() or "")[0] for p in rd.pages]


def cabecalho_edicao(paginas):
    t = paginas[0] if paginas else ""
    m = re.search(r"ANO\s+\w+\s+n\.\s*([\d.]+)\s*-\s*[^,]+,\s*(\d{1,2}) de (\w+) de (\d{4})", t, re.I)
    if not m:
        return None
    numero = int(m.group(1).replace(".", ""))
    data = f"{m.group(4)}-{MESES.get(m.group(3).lower(), 1):02d}-{int(m.group(2)):02d}"
    return numero, data


def valor_brl(trecho):
    m = re.search(r"R\$\s*([\d.]+,\d{2})", trecho or "")
    if not m:
        return None
    return float(m.group(1).replace(".", "").replace(",", "."))


def limpar(trecho, limite=260):
    t = re.sub(r"\s+", " ", trecho or "").strip()
    t = re.sub(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", "[CPF não publicado]", t)
    return t[:limite]


def classificar(titulo, corpo):
    t, c = norm(titulo), norm(corpo[:600])
    if "TERMO ADITIVO" in t or "APOSTILAMENTO" in t:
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
    if "CONTRATO DE TRABALHO" in t:
        return "nomeacao"
    if re.search(r"\b(EXONERAR|EXONERA)\b", c):
        return "exoneracao"
    if re.search(r"\b(NOMEAR|NOMEIA|DESIGNAR|DESIGNA|AUTORIZAR A CEDENCIA)\b", c):
        return "nomeacao"
    return None


ROTULO = {"contrato": "Extrato de contrato", "aditivo": "Termo aditivo",
          "dispensa-inexigibilidade": "Dispensa / inexigibilidade",
          "convenio-fomento": "Convênio / termo de fomento",
          "ata-registro-precos": "Ata de registro de preços",
          "decreto-credito": "Decreto de crédito", "nomeacao": "Nomeação/designação", "exoneracao": "Exoneração"}


PALAVRAS_NAO_NOME = {"SERVIDOR", "SERVIDORA", "SERVIDORES", "MUNICIPAL", "SECRETARIA",
                     "SECRETARIO", "CAMPO", "GRANDE", "RESOLVE", "MATRÍCULA", "MATRICULA"}


def _nome_valido(nome):
    nome = limpar(nome, 90).strip(" ,;:")
    # tabela matrícula+nome+cargo/escola na mesma linha: corta no cargo/escola/órgão
    nome = re.split(r"\s+(?:EM|T[ée]cnico|Tecnico|Assistente|Professor|Profissional|M[ée]dico|Medico|"
                    r"Enfermeiro|Agente|Analista|Gerente|Diretor|Chefe|Fiscal|PROCESSO|"
                    r"SESAU|SEMED|SEMADI|SAS|CGM|SISEP|AGETEC)\b", nome, flags=re.I)[0].strip(" ,;:-")
    nome = re.sub(r"^(?:Fiscal|Gestor|Gestora|Suplente)\s+", "", nome)
    palavras = [w for w in re.split(r"\s+", nome) if w]
    if len(palavras) < 2 or len(nome) < 8:
        return None
    if any(norm(w) in PALAVRAS_NAO_NOME for w in palavras):
        return None
    if not all(re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ'\.-]+", w) for w in palavras):
        return None
    return nome.title() if nome.isupper() else nome


def _cargo_do_trecho(trecho):
    t = re.sub(r"\s+", " ", trecho or "")
    for padrao in (r"ocupante do cargo de ([^,.;]{3,70})",
                   r"(?:para desempenhar a função de|para exercer a função de|função de) ([^,.;]{3,70})",
                   r"para o cargo (?:comissionado )?de ([^,.;]{3,70})",
                   r"como (fiscal(?: de contrato)?|gestor(?:a)?(?: de contrato)?|suplente|presidente da comissão[^,.;]{0,40})",
                   r"\b(FISCAL DE CONTRATO|GESTOR DE CONTRATO)\b"):
        m = re.search(padrao, t, re.I)
        if m:
            cargo = limpar(m.group(1), 80).strip(" ,;:")
            cargo = re.sub(r"\s+(na|no|da|do|para|com|referente|firmado)\s+.*$", "", cargo, flags=re.I)
            if len(cargo) >= 3:
                return cargo[0].upper() + cargo[1:]
    if re.search(r"comporem a Comissão|compor a Comissão|Comissão de", t, re.I):
        return "Membro de comissão"
    if re.search(r"cedência|cedencia", t, re.I):
        return "Cedência autorizada"
    return None


def extrair_pessoas(corpo, orgao, data):
    """Nome+cargo+órgão+data do ato de pessoal (aprovado pelo dono em 17/12/2026).
    Sem CPF e sem matrícula: a matrícula só serve de âncora de leitura e não é gravada."""
    texto = re.sub(r"[ \t]+", " ", corpo or "")
    achados = []  # (posição, nome)
    # 1) NOME, matrícula ... (padrão dominante, inclui listas com ; e "e NOME, matrícula")
    for m in re.finditer(r"([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'\.-]+(?:\s+(?:de|da|do|das|dos|e|[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'\.-]+)){1,7})\s*,?\s*matr[íi]cula", texto):
        nome = _nome_valido(m.group(1))
        if nome:
            achados.append((m.start(), m.end(), nome))
    # 2) tabela "Matrícula Servidor/Nome ..." — linhas matrícula + nome (+ sigla/cargo)
    if re.search(r"Matr[íi]cula\s+(Servidor|Nome)", texto):
        for m in re.finditer(r"(?m)^\s*\d{5,7}(?:/\d{2})?\s+([A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'\.-]+(?:\s+(?:de|da|do|das|dos|e|[A-ZÀ-ÖØ-Þ][A-Za-zÀ-ÖØ-öø-ÿ'\.-]+)){1,7})\s*([A-Z]{3,9})?\s*$", texto):
            nome = _nome_valido(m.group(1))
            if nome:
                achados.append((m.start(), m.end(), nome))
    # 3) EXONERAR/NOMEAR ... servidor(a) comissionado(a) NOME, ocupante (sem matrícula no ato)
    for m in re.finditer(r"(?:EXONERAR|NOMEAR|DESIGNAR)[^.;]{0,120}?servidor\(a\)(?:\s+comissionado\(a\))?\s+([A-ZÀ-ÖØ-Þ][A-ZÀ-ÖØ-Þ'\.-]+(?:\s+(?:DE|DA|DO|DAS|DOS|E|[A-ZÀ-ÖØ-Þ][A-ZÀ-ÖØ-Þ'\.-]+)){1,7})\s*,", texto):
        nome = _nome_valido(m.group(1))
        if nome:
            achados.append((m.start(1), m.end(1), nome))
    achados.sort()
    pessoas, vistos = [], set()
    for i, (ini, fim, nome) in enumerate(achados):
        if norm(nome) in vistos:
            continue
        vistos.add(norm(nome))
        prox = achados[i + 1][0] if i + 1 < len(achados) else min(len(texto), fim + 700)
        trecho = texto[fim:min(prox, fim + 700)]
        # cargo pode vir antes do nome na mesma frase (ex.: "como fiscal, NOME")
        antes = texto[max(0, ini - 160):ini]
        cargo = _cargo_do_trecho(trecho) or _cargo_do_trecho(antes) or _cargo_do_trecho(texto[:600])
        mv = re.search(r"(?:a contar de|a partir de|no período de|com efeitos? a contar de)\s+([^.;]{4,60})",
                       trecho + " " + texto[:800], re.I)
        pessoas.append({"nome": nome, "cargo": cargo, "orgao": orgao, "data": data,
                        "vigencia": limpar(mv.group(1), 70) if mv else None})
    return pessoas



def extrair_atos(paginas, edicao, data, url):
    texto = "\n\f\n".join(paginas)
    # página de cada posição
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

    achados = list(CABECALHO.finditer(texto))
    atos = []
    for k, m in enumerate(achados):
        titulo = limpar(m.group(1), 140)
        fim = achados[k + 1].start() if k + 1 < len(achados) else min(len(texto), m.end() + 6000)
        corpo = texto[m.end():min(fim, m.end() + 6000)]
        tipo = classificar(titulo, corpo)
        if not tipo:
            continue
        pessoal = tipo in ("nomeacao", "exoneracao")
        cnpjs = sorted(set(re.findall(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b", corpo))) if not pessoal else []
        # valor: o rotulado VALOR; senão o primeiro R$ do ato
        mv = re.search(r"(?:VALOR|NO VALOR DE)[^R]{0,80}R\$\s*[\d.]+,\d{2}", corpo, re.I | re.S)
        valor = valor_brl(mv.group(0)) if mv else None
        if valor is not None and valor < 100 and tipo in ("aditivo", "ata-registro-precos"):
            valor = None  # preço unitário de item da ata, não o valor do ato
        mp = re.search(r"PROCESSO[^:\n]{0,30}:\s*([0-9][0-9./\- ]{4,30})", corpo, re.I)
        mpr = re.search(r"(PRAZO|VIG[ÊE]NCIA)\s*:\s*([^\n]{4,120})", corpo, re.I)
        mo = re.search(r"OBJETO\s*:\s*(.{20,400}?)(?:\n[A-ZÇÃÕ ]{4,}:|\Z)", corpo, re.I | re.S)
        me = re.search(r"(?:CONTRATADA|CONTRATADO|EMPRESA|FAVORECID[OA])\s*:\s*([^\n]{4,120})", corpo, re.I)
        orgao = next((sigla for sigla in ORGAOS if re.search(rf"\b{re.escape(sigla)}\b", titulo + " " + corpo[:800])), None)
        ato = {
            "id": f"{edicao}-{pagina_de(m.start())}-{k}",
            "edicao": edicao, "data": data, "pagina": pagina_de(m.start()),
            "tipo": tipo, "rotulo": ROTULO[tipo], "titulo": titulo,
            "orgao": orgao, "orgaoNome": ORGAOS.get(orgao) if orgao else None,
            "empresa": limpar(me.group(1), 120) if me and not pessoal else None,
            "cnpjs": cnpjs,
            "valor": valor,
            "processo": limpar(mp.group(1), 40) if mp else None,
            "prazo": limpar(mpr.group(2), 120) if mpr else None,
            "resumo": None if pessoal else limpar(mo.group(1) if mo else corpo[:300]),
            "link": f"{url}#page={pagina_de(m.start())}",
            "sinais": [], "naoVerificado": [],
        }
        if pessoal:
            # nome+cargo+órgão+data do ato oficial (aprovado pelo dono em 17/12/2026), sem CPF/matrícula
            ato["pessoas"] = extrair_pessoas(corpo, orgao, data)
            if not ato["pessoas"]:
                ato["naoVerificado"].append("nome/cargo não extraídos nesta leitura do ato; conferir no PDF oficial")
            elif any(not p.get("cargo") for p in ato["pessoas"]):
                ato["naoVerificado"].append("cargo de parte das pessoas não informado/extraído no ato; conferir no PDF oficial")
        else:
            if not cnpjs and tipo in ("contrato", "aditivo", "dispensa-inexigibilidade", "convenio-fomento"):
                ato["naoVerificado"].append("CNPJ não informado no extrato publicado")
            if valor is None:
                ato["naoVerificado"].append(
                    "valor total no anexo do decreto, não somado nesta extração" if tipo == "decreto-credito"
                    else "valor total não informado/rotulado no extrato publicado")
        if tipo == "dispensa-inexigibilidade":
            ato["sinais"].append("sinal de atenção: contratação sem licitação — conferir fundamento legal e preço no ato")
        if tipo == "aditivo" and valor:
            ato["sinais"].append("sinal de atenção: aditivo com valor — conferir se é prorrogação, acréscimo ou os dois")
        if len(ato["cnpjs"]) > 5:  # anexo com lista de entidades: não é CNPJ do ato
            ato["cnpjsAnexo"] = len(ato["cnpjs"])
            ato["cnpjs"] = []
            ato["naoVerificado"].append("extrato traz anexo com lista de entidades/CNPJs; CNPJ único do ato não verificado")
        atos.append(ato)
    # mesmo título repetido na mesma página (referência no cabeçalho do anexo) é um ato só
    vistos, unicos = set(), []
    for a in atos:
        chave = (a["titulo"], a["pagina"], a["tipo"])
        if chave in vistos:
            continue
        vistos.add(chave)
        unicos.append(a)
    return unicos


def cruzar(atos):
    """Cruza CNPJ do ato com contratos e empenhos da Prefeitura CG já coletados."""
    def carregar(nome):
        try:
            return json.loads((DADOS / nome).read_text(encoding="utf-8"))
        except Exception:
            return {}
    contratos = carregar("prefeitura_contratos.json").get("contratos") or []
    despesas = carregar("prefeitura.json").get("despesas") or []
    empresas = carregar("empresas_index.json")
    por_cnpj_c, por_cnpj_d = {}, {}
    for c in contratos:
        por_cnpj_c.setdefault(re.sub(r"\D", "", c.get("cnpj") or ""), []).append(c)
    for d in despesas:
        por_cnpj_d.setdefault(re.sub(r"\D", "", d.get("cnpj") or ""), []).append(d)
    for ato in atos:
        cruz = []
        for cnpj in ato.get("cnpjs") or []:
            dig = re.sub(r"\D", "", cnpj)
            cs, ds = por_cnpj_c.get(dig) or [], por_cnpj_d.get(dig) or []
            cruz.append({
                "cnpj": cnpj,
                "contratosPrefeitura": len(cs),
                "valorContratosPrefeitura": round(sum(float(c.get("valor") or 0) for c in cs), 2) or None,
                "empenhosPrefeitura": len(ds),
                "empenhadoPrefeitura": round(sum(float(d.get("empenhado") or 0) for d in ds), 2) or None,
                "empresaUrl": f"/empresa/{dig[:8]}/" if dig[:8] in empresas else None,
            })
            if not cs and not ds:
                ato["sinais"].append(
                    "sinal de atenção: CNPJ do ato sem contrato nem empenho da Prefeitura CG nas bases coletadas (pode ser contrato novo, de outro órgão ou lacuna nossa)")
        ato["cruzamento"] = cruz
    return atos


def coletar(codigos=None, ultimas=5):
    import requests
    s = requests.Session()
    atual = {}
    if SAIDA.exists():
        try:
            atual = json.loads(SAIDA.read_text(encoding="utf-8"))
        except Exception:
            atual = {}
    edicoes = {e["codigo"]: e for e in atual.get("edicoes") or []}
    atos = {a["id"]: a for a in atual.get("atos") or []}
    if codigos is None:
        inicio = max([PISO_CODIGO] + [c + 1 for c in edicoes])
        codigos, vazios, cod = [], 0, inicio
        while vazios < 3 and cod < inicio + 40:
            codigos.append(cod)
            cod += 1
            vazios = 0  # a parada é pelo download vazio, abaixo
            if len(codigos) >= 40:
                break
        # sem base anterior: semeia as últimas edições andando para trás do maior código válido
        if not edicoes:
            codigos = list(range(inicio, inicio + 40))
    novas = 0
    vazios_seguidos = 0
    for cod in codigos:
        if cod in edicoes and not globals().get("_REPROCESSAR"):
            continue
        pdf = baixar(cod, s)
        if pdf is None:
            vazios_seguidos += 1
            if vazios_seguidos >= 3 and novas:
                break
            continue
        vazios_seguidos = 0
        paginas = paginas_texto(pdf)
        cab = cabecalho_edicao(paginas)
        if not cab:
            print(f"⚠️ código {cod}: PDF sem cabeçalho de edição reconhecido — não gravado")
            continue
        numero, data = cab
        url = url_edicao(cod)
        novos = extrair_atos(paginas, numero, data, url)
        edicoes[cod] = {"codigo": cod, "numero": numero, "data": data, "paginas": len(paginas),
                        "bytes": len(pdf), "sha256": hashlib.sha256(pdf).hexdigest(),
                        "url": url, "atos": len(novos)}
        for a in novos:
            atos[a["id"]] = a
        novas += 1
        print(f"DIOGRANDE n. {numero} ({data}): {len(paginas)} páginas, {len(pdf)} bytes, {len(novos)} atos")
    # semeadura: mantém só as últimas `ultimas` edições quando a base nasceu agora
    if not atual.get("edicoes") and len(edicoes) > ultimas:
        manter = sorted(edicoes)[-ultimas:]
        edicoes = {c: edicoes[c] for c in manter}
        nums = {e["numero"] for e in edicoes.values()}
        atos = {i: a for i, a in atos.items() if a["edicao"] in nums}
    lista_atos = cruzar(sorted(atos.values(), key=lambda a: (a["data"], a["edicao"], a["pagina"]), reverse=True))
    dc.limpar_textos(lista_atos)  # atos antigos da coleta incremental também limpos
    saida = {
        "geradoEm": agora_local().strftime("%Y-%m-%dT%H:%M:%S"),
        "fonte": "Diário Oficial de Campo Grande — DIOGRANDE (diogrande.campogrande.ms.gov.br)",
        "nota": ("Piloto aprovado pelo dono em 17/12/2026. PDF original não gravado no repositório "
                 "(tamanho por edição registrado); metadados, SHA-256 e link oficial com página exata. "
                 "Nomeação/exoneração com nome, cargo e órgão do ato oficial (aprovado pelo dono em 17/12/2026), sem CPF e sem matrícula."),
        "edicoes": sorted(edicoes.values(), key=lambda e: e["numero"], reverse=True),
        "atos": lista_atos,
    }
    texto_saida = json.dumps(saida, ensure_ascii=False, indent=1)
    assert not dc.CPF_FORMATADO.search(texto_saida), "CPF formatado na saída — coleta abortada"
    assert not dc.CPF_MASCARADO.search(texto_saida), "CPF mascarado na saída — coleta abortada"
    assert not dc.MATRICULA.search(texto_saida), "matrícula na saída — coleta abortada"
    SAIDA.write_text(texto_saida, encoding="utf-8")
    print(f"✅ diogrande.json: {len(saida['edicoes'])} edições, {len(lista_atos)} atos")
    return saida


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--codigos" in args:
        i = args.index("--codigos")
        globals()["_REPROCESSAR"] = True  # relê edições já gravadas (ex.: regra de nome mudou)
        coletar([int(x) for x in args[i + 1].split(",")])
    else:
        coletar()
