#!/usr/bin/env python3
"""Página própria de cada nota da verba dos vereadores de Campo Grande.

/vereador/<slug>/nota/<id>/ — dados da nota e a imagem da página oficial da
prestação de contas onde ela está discriminada (notas-camara-cg/*.webp).
Nota sem origem registrada ou com imagem bloqueada (CPF) ganha a página com
"não verificado" e o motivo, sem inventar documento.
"""
import json, os, re, shutil, sys, unicodedata
from collections import defaultdict
from datetime import date
from urllib.parse import quote_plus
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gerar_paginas_parlamentares import RODAPE, brl, cabecalho, data_br, e, escreve_se_mudou, limpa_nome  # noqa: E402
from notas_camara_cg import ROOT, anotar_paginas, imagem_da_nota, slug  # noqa: E402

DADOS = ROOT / "dados"
PORTAL = "http://45.225.6.93:8079/transparencia/"


def _digitos(v):
    return re.sub(r"\D", "", str(v or ""))


def _data(v):
    try:
        return date.fromisoformat(str(v)[:10])
    except Exception:
        return None


# Sobrenome muito comum sozinho (Silva, Santos...) não vira sinal de
# parentesco: coincidência é a explicação normal (aprovado pelo dono em 20/12/2026, junto do nome dos sócios).
# 26/12/2026 — regra mais rígida, aprovada pelo dono em 26/12/2026: o sinal só fica com
#   (a) sobrenome RARO (até 0,1% dos servidores da Prefeitura de CG, a amostra de Campo Grande), OU
#   (b) sobrenome composto igual (os dois últimos) com pelo menos um que não seja muito comum, OU
#   (c) nome completo de sócio igual ao do vereador ou de pessoa do gabinete (o texto público continua só com o sobrenome).
# Muito comum = os 50 mais frequentes do Brasil (lista abaixo) ou 0,5% ou mais da amostra; partículas ficam de fora.
# "Fornecedor recorrente" não vale como indício único.
SOBRENOMES_COMUNS = {
    "SILVA", "SANTOS", "OLIVEIRA", "SOUZA", "SOUSA", "RODRIGUES", "FERREIRA", "ALVES", "PEREIRA", "LIMA", "GOMES",
    "COSTA", "RIBEIRO", "MARTINS", "CARVALHO", "ALMEIDA", "LOPES", "SOARES", "FERNANDES", "VIEIRA", "BARBOSA",
    "ROCHA", "DIAS", "NASCIMENTO", "ANDRADE", "MOREIRA", "NUNES", "MARQUES", "MACHADO", "MENDES", "FREITAS",
    "CARDOSO", "RAMOS", "GONCALVES", "SANTANA", "TEIXEIRA", "ARAUJO", "BATISTA", "MOURA", "CORREIA", "REIS",
    "MONTEIRO", "PINTO", "CASTRO", "CAMPOS", "BARROS", "MEDEIROS", "MELO", "DUARTE", "MIRANDA", "MORAIS",
    "MORAES", "NOGUEIRA", "PAULA", "CUNHA", "PIRES", "ROSA", "BORGES",
}
LIMITE_RARO, LIMITE_COMUM = 0.001, 0.005   # fração da amostra de servidores da Prefeitura de CG
_FREQ = None


def _frequencias():
    """{sobrenome: nº de servidores da Prefeitura de CG com ele} e o total (só contagem; nenhum nome sai daqui)."""
    global _FREQ
    if _FREQ is None:
        freq, total = defaultdict(int), 0
        try:
            itens = json.loads((ROOT / "dados" / "prefeitura_cg_funcionarios.json").read_text(encoding="utf-8")).get("itens") or []
        except Exception:
            itens = []
        for it in itens:
            nome = it[0] if isinstance(it, list) else (it or {}).get("nome")
            total += 1
            for s in set(_sobrenomes(nome)):
                freq[s] += 1
        _FREQ = (dict(freq), total)
    return _FREQ


def _classe(sobrenome):
    """'comum', 'raro' ou 'medio'. Sem a amostra, nada é raro (o sinal só fica pelo composto ou pelo nome completo)."""
    freq, total = _frequencias()
    if sobrenome in SOBRENOMES_COMUNS:
        return "comum"
    if not total:
        return "medio"
    f = freq.get(sobrenome, 0) / total
    return "comum" if f >= LIMITE_COMUM else ("raro" if f <= LIMITE_RARO else "medio")
_PARTICULAS = {"DE", "DA", "DO", "DAS", "DOS", "E", "FILHO", "FILHA",
               "NETO", "NETA", "JUNIOR", "SOBRINHO", "SOBRINHA"}


def _sobrenomes(nome):
    """Sobrenomes do nome (sem o primeiro nome nem partículas), normalizados."""
    t = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode().upper()
    partes = [p for p in re.sub(r"[^A-Z ]", " ", t).split() if p not in _PARTICULAS]
    return partes[1:] if len(partes) >= 2 else []


def _nome_completo(nome):
    """Nome completo para a regra "nome igual": tira só as preposições; Júnior, Filho, Neto e Sobrinho ficam, porque
    "Fulano" e "Fulano Júnior" são nomes diferentes (correção de 26/12/2026, antes da publicação da regra)."""
    t = unicodedata.normalize("NFKD", str(nome or "")).encode("ascii", "ignore").decode().upper()
    return " ".join(p for p in re.sub(r"[^A-Z ]", " ", t).split() if p not in {"DE", "DA", "DO", "DAS", "DOS", "E"})


def _indice_sobrenomes(vereadores):
    """Por vereador: sobrenomes dele e da equipe nomeada do gabinete."""
    indice = {}
    for v in vereadores:
        ultimo, sequencia, completo = defaultdict(set), defaultdict(set), defaultdict(set)
        pessoas = [(v.get("nomeCompleto") or v.get("nome"), "vereador")]
        equipe = (v.get("gabinete") or {}).get("equipe") or []
        pessoas += [(p.get("nome"), "gabinete") for p in equipe if p.get("nome")]
        for nome, papel in pessoas:
            sob = _sobrenomes(nome)
            if sob and _classe(sob[-1]) == "raro":                     # (a) sobrenome raro
                ultimo[sob[-1]].add(papel)
            if len(sob) >= 2 and any(_classe(s) != "comum" for s in sob[-2:]):
                sequencia[tuple(sob[-2:])].add(papel)                 # (b) composto com um não comum
            if sob:
                completo[_nome_completo(nome)].add(papel)              # (c) nome completo igual
        indice[v.get("nome")] = {
            "ultimo": dict(ultimo), "sequencia": dict(sequencia), "completo": dict(completo),
            "gabinete_total": len(equipe),
            "gabinete_nomeados": sum(1 for p in equipe if p.get("nome")),
        }
    return indice


def contexto_fornecedores(vereadores):
    """Agrega as notas por CNPJ e lê o cadastro Receita já coletado.

    Nome e qualificação dos sócios entram na página da nota (aprovado pelo
    dono em 20/12/2026), sem CPF. Endereço repetido é o
    logradouro+número/complemento exato do cadastro, entre fornecedores
    distintos da verba.
    """
    cache = {}
    try:
        cache = json.loads((DADOS / "cnpj_cache.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    agg = {}
    for v in vereadores:
        for nota in v.get("despesas") or []:
            cnpj = _digitos(nota.get("cnpj"))
            if len(cnpj) != 14:
                continue
            a = agg.setdefault(cnpj, {"total": 0.0, "notas": 0, "vereadores": set(),
                                      "primeira": None, "por_vereador": defaultdict(float)})
            a["total"] += float(nota.get("valor") or 0)
            a["notas"] += 1
            a["vereadores"].add(v.get("nome"))
            a["por_vereador"][v.get("nome")] += float(nota.get("valor") or 0)
            d = _data(nota.get("data"))
            if d and (a["primeira"] is None or d < a["primeira"]):
                a["primeira"] = d
    por_endereco = defaultdict(list)
    for cnpj in agg:
        cad = cache.get(cnpj) or {}
        endereco = " ".join(str(cad.get("endereco") or "").upper().split())
        if endereco:
            chave = (endereco, str(cad.get("bairro") or "").upper(),
                     _digitos(cad.get("cep")), str(cad.get("municipio") or "").upper())
            por_endereco[chave].append(cnpj)
    repetidos = {}
    for cnpjs in por_endereco.values():
        if len(cnpjs) > 1:
            for cnpj in cnpjs:
                repetidos[cnpj] = [c for c in cnpjs if c != cnpj]
    coordenadas = {}
    try:
        coordenadas = json.loads((DADOS / "fornecedores_coordenadas.json").read_text(encoding="utf-8"))
    except Exception:
        pass
    return {"cache": cache, "agg": agg, "repetidos": repetidos, "coordenadas": coordenadas,
            "sobrenomes": _indice_sobrenomes(vereadores)}


def bloco_fornecedor(v, nota, ctx):
    cnpj = _digitos(nota.get("cnpj"))
    cad = (ctx or {}).get("cache", {}).get(cnpj) if len(cnpj) == 14 else None
    if not cad:
        return ("<h2>Este fornecedor, nesta nota: não verificado</h2>"
                "<p>O CNPJ desta nota não está legível ou não consta no cadastro consultado, "
                "então endereço, situação, proprietários/sócios e foto da rua ficam "
                "<strong>não verificados</strong>, sem inventar empresa.</p>")
    agg = ctx["agg"].get(cnpj) or {}
    total = float(agg.get("total") or 0)
    primeira = agg.get("primeira")
    abertura = _data(cad.get("abertura"))
    data_nota = _data(nota.get("data"))
    data_situacao = _data(cad.get("dataSituacao"))
    situacao = str(cad.get("situacao") or "não verificada").upper()
    capital = cad.get("capital")
    endereco = " ".join(str(cad.get("endereco") or "").split())
    bairro = str(cad.get("bairro") or "").strip()
    municipio = str(cad.get("municipio") or "").strip()
    uf = str(cad.get("uf") or "").strip()
    cep = _digitos(cad.get("cep"))
    cep_fmt = f"{cep[:5]}-{cep[5:]}" if len(cep) == 8 else ""
    linhas = []
    sinais = []

    if endereco:
        endereco_txt = ", ".join(x for x in [endereco.title(), bairro.title(),
                                             f"{municipio.title()}/{uf}" if municipio else uf,
                                             f"CEP {cep_fmt}" if cep_fmt else ""] if x)
        busca = quote_plus(", ".join(x for x in [endereco, bairro, municipio, uf, cep_fmt] if x))
        # Chave restrita ao domínio, só via ambiente/secret; nunca no código.
        chave = os.environ.get("GOOGLE_MAPS_EMBED_API_KEY", "").strip()
        foto = ""
        coord = (ctx.get("coordenadas") or {}).get(cnpj) or {}
        # Street View incorporado exige latitude/longitude; endereço em
        # texto devolve erro 400 e a foto não aparece. E a coordenada tem
        # de ser a do NÚMERO, conferida (IBGE/CNEFE ou OSM com
        # house_number): centroide do trecho da rua ou do CEP mostra
        # outro número — em 22/12/2026 o endereço nº 93 mostrava a foto
        # do nº 1313, a 1,2 km. Sem coordenada do número, sem foto
        # incorporada: fica o botão com o endereço completo.
        tem_foto = bool(re.fullmatch(r"[A-Za-z0-9_-]{20,}", chave)
                        and coord.get("precisao") == "numero"
                        and coord.get("lat") and coord.get("lon"))
        if tem_foto:
            foto = (f"<iframe title='Foto da rua do endereço cadastrado' loading='lazy' "
                    f"referrerpolicy='strict-origin-when-cross-origin' allowfullscreen "
                    f"style='width:100%;aspect-ratio:16/9;border:0;border-radius:12px' "
                    f"src='https://www.google.com/maps/embed/v1/streetview?key={quote_plus(chave)}"
                    f"&amp;location={coord['lat']},{coord['lon']}'></iframe>")
            aviso_foto = ("<p>Foto incorporada na coordenada do número do endereço, "
                          "conferida em fonte pública; a câmera do Google pode ficar a "
                          "poucos metros e mostrar o imóvel vizinho. ")
        else:
            aviso_foto = ("<p>Foto incorporada <strong>não verificada</strong>: a coordenada "
                          "exata do número não foi localizada em fonte pública conferida, e "
                          "ponto aproximado da rua ou do CEP pode mostrar outro número. "
                          "O botão abre a busca pelo endereço completo. ")
        botao = (foto + f"<p><a class='btn' href='https://www.google.com/maps/search/?api=1&amp;query={busca}' "
                 "target='_blank' rel='noopener'>Ver foto da rua no Google Maps ↗</a></p>"
                 + aviso_foto +
                 "Endereço no cadastro confere; funcionamento no local fica "
                 "<strong>não verificado</strong> sem alvará, contrato de locação ou conta no CNPJ. "
                 "Sem placa no local, sozinho, não é sinal de atenção.</p>"
                 "<p><strong>Nota de correção (22/12/2026, válida até 22/03/2027):</strong> "
                 "até 21/12/2026 a foto incorporada podia mostrar outro número da rua, porque "
                 "a coordenada vinha do trecho da rua ou do CEP, não do número do endereço. "
                 "Agora a foto só entra com a coordenada do número conferida; sem ela, fica "
                 "só o botão pelo endereço completo.</p>")
        linhas.append(("Endereço no cadastro", f"<strong>confere</strong> — {e(endereco_txt)}{botao}"))
    else:
        linhas.append(("Endereço no cadastro",
                       "<strong>não verificado</strong> — os espelhos do cadastro consultados não "
                       f"trouxeram logradouro ({e(bairro.title() or 'bairro não informado')}, "
                       f"{e(municipio.title())}/{e(uf)}). Sem endereço completo confirmado, "
                       "não há foto da rua."))
    # Proprietários/sócios: nome e qualificação do cadastro, sem CPF
    # (aprovado pelo dono em 20/12/2026). Empresário individual/MEI não
    # tem quadro societário: o proprietário/responsável é a própria razão
    # social do cadastro, com CPF/dígitos removidos (correção pedida pelo
    # dono em 22/12/2026: faltavam proprietário e endereço da Folha do
    # Guanandy, que outro espelho mostrava).
    socios = [s for s in (cad.get("socios") or []) if isinstance(s, dict) and s.get("nome")]
    proprietario = ""
    if not socios:
        proprietario = re.sub(r"\*+\d+\*+", "", str(cad.get("razao") or ""))
        proprietario = re.sub(r"^[\d.\s]+", "", proprietario).strip(" -")
        if not re.search(r"[A-Za-zÀ-ÿ]{3,}", proprietario):
            proprietario = ""
    if socios:
        itens = "; ".join(
            f"{e(str(s['nome']).title())} — {e(s.get('qualificacao') or 'qualificação não verificada')}"
            for s in socios)
        linhas.append(("Proprietários/sócios",
                       f"<strong>confere</strong> — {itens}. Nome e qualificação do cadastro "
                       "da Receita, sem CPF."))
    elif proprietario:
        linhas.append(("Proprietários/sócios",
                       f"<strong>confere</strong> — {e(proprietario.title())} — proprietário/responsável "
                       f"pelo CNPJ ({e(cad.get('natureza') or 'empresário individual')}, sem quadro "
                       "societário). Nome da razão social do cadastro da Receita, sem CPF."))
    else:
        linhas.append(("Proprietários/sócios",
                       "<strong>não verificado</strong> — o cadastro consultado não traz quadro "
                       f"societário ({e(cad.get('natureza') or 'natureza não verificada')}) nem "
                       "proprietário legível na razão social."))
    tipo_unidade = str(cad.get("tipo") or ("Matriz" if cnpj[8:12] == "0001" else "Filial")).title()
    linhas.append(("Matriz/filiais",
                   f"<strong>confere</strong> — esta unidade é {e(tipo_unidade.lower())} "
                   f"(CNPJ {e(cnpj[:2])}.{e(cnpj[2:5])}.{e(cnpj[5:8])}/{e(cnpj[8:12])}-{e(cnpj[12:])}). "
                   "Filiais: <strong>não verificado</strong> — o cadastro consultado não lista "
                   "as outras unidades da empresa."))
    linhas.append(("Funcionários",
                   "<strong>não verificado</strong> — o cadastro da Receita não traz número "
                   "de funcionários."))
    # Sobrenome do sócio × vereador/gabinete: sinal de atenção, nunca
    # afirmação de parentesco. Sobrenome comum sozinho não sinaliza.
    indice = (ctx.get("sobrenomes") or {}).get(v.get("nome")) or {}
    achados_sob = []
    for s in socios + ([{"nome": proprietario}] if proprietario else []):
        sob = _sobrenomes(s.get("nome"))
        papeis = set()
        rotulo = ""
        if len(sob) >= 2 and tuple(sob[-2:]) in (indice.get("sequencia") or {}):
            papeis = indice["sequencia"][tuple(sob[-2:])]
            rotulo = " ".join(sob[-2:]).title()
        elif sob and sob[-1] in (indice.get("ultimo") or {}):
            papeis = indice["ultimo"][sob[-1]]
            rotulo = sob[-1].title()
        elif sob and _nome_completo(s.get("nome")) in (indice.get("completo") or {}):
            # (c) nome completo igual: o texto público fica só com o sobrenome (decisão do dono de 26/12/2026)
            papeis = indice["completo"][_nome_completo(s.get("nome"))]
            rotulo = (" ".join(sob[-2:]) if len(sob) >= 2 else sob[-1]).title()
        if papeis:
            onde = " e ".join(sorted("do vereador" if p == "vereador" else "de pessoa do gabinete"
                                      for p in papeis))
            achados_sob.append(f"sobrenome {e(rotulo)} igual ao {onde}")
    if achados_sob:
        sinais.append(("Sobrenome × vereador/gabinete",
                       "<strong>sinal de atenção</strong> — " + "; ".join(sorted(set(achados_sob))) +
                       ". Sobrenome igual <strong>não afirma parentesco</strong>: pode ser coincidência, "
                       "família sem relação com a contratação ou homônimo de sobrenome incomum. "
                       "Explicação inocente: contratação pelo serviço, sem vínculo familiar. "
                       "Documento que confirma ou afasta: declaração de parentesco/vínculo do "
                       "vereador e do gabinete e o contrato/entrega do serviço."))
    elif socios or proprietario:
        faltam = (indice.get("gabinete_total") or 0) - (indice.get("gabinete_nomeados") or 0)
        parcial = (f" Conferência parcial: {faltam} pessoa(s) do gabinete sem nome verificado "
                   "na folha ficam fora do cruzamento." if faltam else "")
        linhas.append(("Sobrenome × vereador/gabinete",
                       "<strong>confere</strong> — nenhum sobrenome raro (até 0,1% dos servidores da "
                       "Prefeitura de Campo Grande) de sócio igual ao do vereador ou da equipe nomeada do "
                       "gabinete, nem sobrenome composto igual. Sobrenome comum sozinho (Silva, Santos...) "
                       "não sinaliza, e fornecedor recorrente não conta como indício sozinho." + parcial))
    else:
        linhas.append(("Sobrenome × vereador/gabinete",
                       "<strong>não verificado</strong> — sem sócio nem proprietário legível no cadastro, "
                       "não há sobrenome para cruzar com o vereador e o gabinete."))
    if situacao != "ATIVA" and data_situacao and data_nota and data_situacao <= data_nota:
        dias = (data_nota - data_situacao).days
        sinais.append(("Situação na data da nota",
                       f"<strong>sinal de atenção</strong> — {e(situacao)} desde {e(data_br(str(data_situacao)))}, "
                       f"{dias} dias antes desta nota ({e(data_br(nota.get('data')))}). "
                       "Explicação inocente: pendência cadastral/declaratória não impede operar nem prestar o serviço, "
                       "e a nota pode ser de serviço anterior. Documento que confirma ou afasta: comprovante de "
                       "situação na data, contrato e entrega do serviço."))
    elif situacao != "ATIVA":
        linhas.append(("Situação cadastral",
                       f"{e(situacao)} desde {e(data_br(str(data_situacao)) if data_situacao else 'data não verificada')}; "
                       "a mudança é posterior a esta nota ou a data exata na nota fica não verificada."))
    else:
        linhas.append(("Situação cadastral",
                       f"<strong>confere</strong> — ATIVA no cadastro consultado em "
                       f"{e(data_br(cad.get('consultadoEm')))}; situação desde "
                       f"{e(data_br(str(data_situacao)) if data_situacao else 'não verificada')}."))
    if abertura and primeira:
        idade = (primeira - abertura).days
        txt = (f"aberta em {e(data_br(str(abertura)))}; primeira nota da verba em "
               f"{e(data_br(str(primeira)))}, {idade} dias depois.")
        if 0 <= idade <= 90 and total >= 10000:
            sinais.append(("Idade da empresa", f"<strong>sinal de atenção</strong> — {txt} "
                           "Explicação inocente: profissional ou empresa formalizada para atender o gabinete. "
                           "Documento que confirma ou afasta: contrato, entregas e comprovante de abertura."))
        else:
            linhas.append(("Idade da empresa", f"<strong>confere</strong> — {txt}"))
    else:
        linhas.append(("Idade da empresa", "<strong>não verificado</strong> — abertura ou primeira nota sem data legível."))
    if capital is not None:
        txt = (f"capital social de {e(brl(capital))}; esta nota é de {e(brl(nota.get('valor')))} e o total "
               f"na verba em 2026 é {e(brl(total))} em {agg.get('notas', 0)} nota(s).")
        if float(capital) <= 1000 and total >= 10000:
            sinais.append(("Capital × recebido", f"<strong>sinal de atenção</strong> — {txt} "
                           "Explicação inocente: capital simbólico é comum em MEI e prestador pequeno. "
                           "Documento que confirma ou afasta: contrato, entregas e estrutura de atendimento."))
        else:
            linhas.append(("Capital × recebido", f"<strong>confere</strong> — {txt}"))
    linhas.append(("Atividade × serviço",
                   f"CNAE principal: {e(cad.get('cnaeDesc') or 'não verificado')}. "
                   f"Descrição desta nota: {e(nota.get('descricao') or 'não verificada')}. "
                   "A comparação fica visível; divergência não é marcada automaticamente."))
    repetidos = ctx.get("repetidos", {}).get(cnpj) or []
    if repetidos:
        outros = []
        for outro in repetidos:
            ocad = ctx["cache"].get(outro) or {}
            oagg = ctx["agg"].get(outro) or {}
            outros.append(f"{e(limpa_nome(ocad.get('razao')) or 'outro fornecedor')} "
                          f"({e(brl(oagg.get('total')))} em {oagg.get('notas', 0)} nota(s))")
        sinais.append(("Endereço repetido",
                       "<strong>sinal de atenção</strong> — mesmo endereço exato de " + "; ".join(outros) + ". "
                       "Explicação inocente: coworking, sala compartilhada, mesmo grupo ou contador. "
                       "Documento que confirma ou afasta: contrato de locação/coworking das empresas."))
    elif endereco:
        linhas.append(("Endereço repetido", "<strong>confere</strong> — nenhum outro fornecedor da verba no mesmo endereço exato."))
    if municipio and municipio.upper() != "CAMPO GRANDE":
        linhas.append(("Distância × serviço",
                       f"cadastro em {e(municipio.title())}/{e(uf)}. Serviço digital, pagamento ou telefonia "
                       "não vira sinal pela distância; serviço presencial fora de Campo Grande fica "
                       "<strong>não verificado</strong> sem roteiro ou agenda."))
    else:
        linhas.append(("Distância × serviço", "<strong>confere</strong> — cadastro em Campo Grande/MS."))
    vereadores = sorted(x for x in (agg.get("vereadores") or set()) if x)
    linhas.append(("Concentração",
                   f"{e(brl(total))} em {agg.get('notas', 0)} nota(s), para {len(vereadores)} vereador(es) em 2026; "
                   f"neste gabinete, {e(brl((agg.get('por_vereador') or {}).get(v.get('nome'))))}."))
    todas = sinais + linhas
    tabela = "".join(f"<tr><th style='text-align:left'>{e(k)}</th><td>{val}</td></tr>" for k, val in todas)
    return ("<h2>Este fornecedor, nesta nota</h2>"
            "<p>Conferência específica do cadastro do CNPJ contra esta nota. "
            "<strong>Sinal de atenção não é conclusão de irregularidade</strong>: cada sinal traz a explicação "
            "inocente e o documento que confirma ou afasta.</p>"
            f"<div class='tabela-wrap'><table><tbody>{tabela}</tbody></table></div>"
            f"<p>Fonte do cadastro: Receita Federal (espelho consultado em {e(data_br(cad.get('consultadoEm')))}). "
            "Foto da rua: Google Maps incorporado ou aberto fora do site; nenhuma imagem do Google é copiada ou hospedada aqui.</p>")


def pagina(v, nota, ctx=None):
    nome = v["nome"]
    fornecedor = limpa_nome(nota.get("fornecedor")) or "fornecedor não verificado"
    url = nota["paginaNota"]
    imagem = imagem_da_nota(nota)
    origem = nota.get("origem") or {}
    # data (e documento, quando há) no título: notas iguais do mesmo fornecedor/valor
    # em meses diferentes não podem ter o mesmo título no buscador (23/12/2026)
    _doc = f", doc. {nota.get('nf')}" if nota.get("nf") else ""
    titulo = (f"Nota de {nome} em {data_br(nota.get('data'))}: {fornecedor} — "
              f"{brl(nota.get('valor'))}{_doc} | Cofre Aberto MS")
    # documento/página/ato também na descrição: sem isso, notas iguais no mesmo dia
    # (mesmo fornecedor e valor) ficavam com a descrição duplicada (24/12/2026)
    _pag = f", página {origem.get('pagina')} do PDF" if origem.get("pagina") else ""
    descricao = (f"Nota da verba indenizatória de {nome} (vereador de Campo Grande) em "
                 f"{data_br(nota.get('data'))}: {fornecedor}, {brl(nota.get('valor'))}{_doc}{_pag} "
                 f"({nota.get('ato') or 'Ato 027/028'}). "
                 "Página oficial da prestação de contas da Câmara.")
    if imagem:
        bloco_imagem = (
            f"<h2>Página oficial da prestação de contas</h2>"
            f"<p>É a página {e(origem.get('pagina'))} do PDF oficial do {e(nota.get('ato') or 'Ato 027/028')} "
            f"onde esta nota está discriminada. O PDF oficial da Câmara traz a discriminação das despesas; "
            f"a nota fiscal digitalizada em si não vem no documento publicado. CPF, quando aparece na página, está tarjado.</p>"
            f"<a href='{imagem}' target='_blank' rel='noopener'>"
            f"<img src='{imagem}' alt='Página oficial da prestação de contas de {e(nome)} com a nota de "
            f"{e(fornecedor)}' loading='lazy' style='width:100%;height:auto;border:1px solid var(--border);"
            f"border-radius:12px;background:#fff'/></a>"
            f"<p style='margin-top:8px'><a href='{imagem}' target='_blank' rel='noopener'>Abrir a página em tamanho maior ↗</a></p>")
    elif origem.get("pagina"):
        bloco_imagem = (
            "<h2>Página oficial da prestação de contas: não verificado</h2>"
            "<p>A imagem da página oficial não está publicada aqui (página ainda não gerada ou com dado "
            "pessoal detectado). A nota está na página "
            f"{e(origem.get('pagina'))} do PDF do {e(nota.get('ato') or 'Ato 027/028')} no portal oficial.</p>")
    else:
        bloco_imagem = (
            "<h2>Página oficial da prestação de contas: não verificado</h2>"
            "<p>Esta nota foi lida antes do registro da origem (PDF e página), então não dá para apontar "
            "a página exata sem inventar. O documento está no portal oficial, em Outros Documentos → "
            f"Verba Indenizatória - {e(nota.get('ato') or 'Ato 027/028')} → {e(nome)}.</p>")
    status = (nota.get("statusLeitura") or {}).get("status")
    status_txt = {"confere": "confere (dois extratores concordam)",
                  "nao_verificado": "não verificado na leitura do PDF"}.get(status, "não verificado")
    linhas = [
        ("Vereador", f"<a href='/vereador/{slug(nome)}/'>{e(nome)}</a>"),
        ("Data", e(data_br(nota.get("data")))),
        ("Fornecedor", e(fornecedor)),
        ("CNPJ", e(nota.get("cnpj") or "não verificado")),
        ("Valor", e(brl(nota.get("valor"))) if nota.get("valor") else "valor ilegível no PDF"),
        ("Documento", e(nota.get("nf") or "não verificado")),
        ("Descrição", e(nota.get("descricao") or "não verificado")),
        ("Ato", e(nota.get("ato") or "não verificado")),
        ("Competência", e(nota.get("competencia") or "não verificado")),
        ("Leitura", e(status_txt)),
    ]
    tabela = "".join(f"<tr><th style='text-align:left'>{k}</th><td>{val}</td></tr>" for k, val in linhas)
    corpo = f"""<p class="breadcrumb"><a href="/">Início</a> / <a href="/vereador/">Vereadores de Campo Grande</a> /
<a href="/vereador/{slug(nome)}/">{e(nome)}</a> / Nota</p>
<article>
<p><a class="btn" href="/vereador/{slug(nome)}/">← Voltar para {e(nome)}</a></p>
<h1 style="margin-top:16px">Nota de {e(nome)}</h1>
<p class="cargo">{e(fornecedor)} · {e(brl(nota.get('valor')))} · {e(data_br(nota.get('data')))}</p>
<div class='tabela-wrap'><table><tbody>{tabela}</tbody></table></div>
{bloco_imagem}
{bloco_fornecedor(v, nota, ctx or {})}
<h2>Fonte oficial</h2>
<p>Portal da Transparência da Câmara Municipal de Campo Grande: Outros Documentos →
Verba Indenizatória - {e(nota.get('ato') or 'Ato 027/028')} → {e(nome)} → PDF.
O portal não oferece link direto ao PDF (abre só dentro da sessão dele), por isso a página
oficial está reproduzida acima, sem chave de acesso.</p>
<p><a class="btn" href="{PORTAL}" target="_blank" rel="noopener">Abrir o portal oficial ↗</a></p>
</article>
"""
    return cabecalho(titulo, descricao, url, imagem, None, tipo="article") + corpo + RODAPE


def main():
    cam = json.loads((DADOS / "camara_municipal.json").read_text(encoding="utf-8"))
    vereadores = anotar_paginas(cam.get("vereadores") or [])
    ctx = contexto_fornecedores(vereadores)
    validas = set()
    geradas = com_imagem = 0
    for v in vereadores:
        for nota in v.get("despesas") or []:
            destino = ROOT / nota["paginaNota"].strip("/") / "index.html"
            validas.add(destino.parent)
            geradas += escreve_se_mudou(destino, pagina(v, nota, ctx))
            com_imagem += bool(imagem_da_nota(nota))
    removidas = 0
    for pasta_nota in (ROOT / "vereador").glob("*/nota"):
        for d in pasta_nota.iterdir():
            if d.is_dir() and d not in validas:
                shutil.rmtree(d)
                removidas += 1
    total = sum(len(v.get("despesas") or []) for v in vereadores)
    print(f"páginas de notas CG: {total} notas ({com_imagem} com imagem da página oficial), "
          f"{geradas} alteradas, {removidas} removidas")


if __name__ == "__main__":
    main()
