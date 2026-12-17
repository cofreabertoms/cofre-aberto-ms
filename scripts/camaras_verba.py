"""Cofre Aberto MS — despesas de cada vereador nas câmaras do interior (02/12/2026; ampliado em 13/12/2026).

Critério (o mesmo para todas as câmaras, no padrão da Câmara de Campo Grande): só é despesa "de um vereador"
o empenho cujo FAVORECIDO é o próprio vereador, agrupado pelo CÓDIGO do elemento de despesa (não pelo nome,
que muitas vezes vem vazio): 14 = diárias, 93 = verba indenizatória/ressarcimento (3.3.90.93), 33 = passagens
e locomoção; qualquer outro elemento entra com o nome da categoria que o portal publica. Empenho em nome de
fornecedor, de folha agregada ou da instituição NÃO é atribuído a vereador nenhum: continua no gasto
institucional da câmara. Os portais mostram o valor pago a cada vereador, mas não publicam as notas fiscais
da verba indenizatória.
"""
import re
import unicodedata

TEXTO_NOTAS = ("o portal mostra o valor pago a cada vereador, mas não publica as notas fiscais nem a prestação de contas "
               "de cada um; quem quiser as notas pode pedir à câmara pela Lei de Acesso à Informação (e-SIC)")
# 13/12/2026 (Aral Moreira, pergunta do dono): sem verba indenizatória separada por vereador, também não há nota
# fiscal de vereador para mostrar — em Campo Grande as notas vêm dos PDFs de prestação de contas de cada vereador
# (menu "Outros Documentos" do portal); onde esse documento não existe, fica "não verificado", com o caminho da LAI.
TEXTO_NOTAS_SEM_VERBA = ("o portal da câmara não publica verba indenizatória nem notas fiscais separadas por vereador, "
                         "e não há prestação de contas de cada vereador no portal; quem quiser as notas pode pedir à "
                         "câmara pela Lei de Acesso à Informação (e-SIC)")
TEXTO_SEM = ("não verificado: no portal desta câmara não há empenho de indenização (elemento 3.3.90.93) pago a vereador; "
             "se a câmara paga verba indenizatória, ela não aparece separada por vereador")


def _norm(t):
    return [p for p in re.sub(r"[^A-Z ]", " ", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper()).split()
            if len(p) > 2 and p not in ("DOS", "DAS", "DES")]


def e_indenizacao(x):
    el = re.sub(r"\D", "", str(x.get("elemento") or ""))
    return el.endswith("93") or el == "93" or (x.get("categoria") or "").startswith("Indenizações e Restituições")


def vereador_do_favorecido(fornecedor, vereadores, aliases=None):
    f = set(_norm(fornecedor))
    # 16/12/2026 (Dourados, erro nosso): favorecido truncado sem o último sobrenome
    # ("LIANDRA ANA BRAMBILLA" x folha "...DA SILVA") não casava e a vereadora aparecia
    # sem despesa. Casa com 3+ palavras em comum (primeira igual) só se um único vereador
    # da casa tiver essa combinação; 2 palavras em comum não bastam ("ANA PAULA" + outro
    # sobrenome é outra pessoa e não pode somar na vereadora Ana Paula).
    candidatos = []
    for v in vereadores:
        p = _norm(v)
        if len(p) >= 2 and p[0] in f and p[-1] in f:
            return v
        if len(p) >= 3 and p[0] in f and len(set(p) & f) >= 3:
            candidatos.append(v)
    if len(candidatos) == 1:
        return candidatos[0]
    # Alias do TSE 2024 (nome civil/urna): só casa se todas as palavras do alias estão no
    # favorecido E (o favorecido é exatamente o alias, ou traz o último sobrenome do
    # vereador, ou o alias tem 3+ palavras). Alias curto de 2 palavras ("ANA PAULA")
    # nunca casa favorecido com sobrenome diferente.
    for alias, v in (aliases or {}).items():
        p = _norm(alias)
        pv = _norm(v)
        if len(p) >= 2 and set(p) <= f and (f == set(p) or (pv and pv[-1] in f) or len(p) >= 3):
            return v
    return None


def valor_pago(x):
    """Pago puro (16/12/2026, erro nosso): empenho ainda não pago entra com pago zero,
    nunca com o empenhado no lugar. Sem campo pago na fonte, vale o valor publicado."""
    if "pago" in x:
        return x.get("pago") or 0
    return x.get("valor") or 0


def _aliases_tse(dados):
    """{nome do candidato/urna no TSE 2024: nome do vereador na folha} para casar favorecido curto."""
    try:
        import vereadores_tse as vtse
    except Exception:
        return {}
    cidade = dados.get("cidade") or ""
    out = {}
    for v in dados.get("vereadores") or []:
        _sit, cand = vtse.candidato_tse(v.get("nome"), cidade)
        if cand:
            out[cand["nome"]] = v["nome"]
            if cand.get("urna"):
                out[cand["urna"]] = v["nome"]
    return out


def verba_por_vereador(dados):
    """{vereador: {"total": R$, "empenhos": [despesa, ...]}} a partir das despesas da câmara (só o ano da coleta)."""
    ver = [v["nome"] for v in dados.get("vereadores") or []]
    aliases = _aliases_tse(dados)
    out = {}
    for x in (dados.get("despesasInstitucionais") or {}).get("despesas") or []:
        if not e_indenizacao(x):
            continue
        v = vereador_do_favorecido(x.get("fornecedor"), ver, aliases)
        if v:
            d = out.setdefault(v, {"total": 0.0, "empenhos": []})
            d["total"] = round(d["total"] + valor_pago(x), 2)
            d["empenhos"].append(x)
    for d in out.values():
        d["empenhos"].sort(key=lambda x: x.get("data") or "", reverse=True)
    return out


ROTULOS = {"14": "Diárias", "93": "Verba indenizatória", "33": "Passagens e locomoção",
           "11": "Vencimentos (subsídio)"}


def rotulo_categoria(x):
    el = re.sub(r"\D", "", str(x.get("elemento") or ""))
    if el in ROTULOS:
        return ROTULOS[el]
    if e_indenizacao(x):
        return ROTULOS["93"]
    if (x.get("categoria") or "").startswith("Diárias"):
        return ROTULOS["14"]
    return x.get("categoria") or "Outras despesas"


def despesas_por_vereador(dados):
    """{vereador: {"total", "porCategoria": {rótulo: R$}, "porMes": {"AAAA-MM": R$}, "empenhos": [...]}}
    com TODOS os empenhos do ano cujo favorecido é o vereador (só o ano da coleta)."""
    ver = [v["nome"] for v in dados.get("vereadores") or []]
    aliases = _aliases_tse(dados)
    out = {}
    for x in (dados.get("despesasInstitucionais") or {}).get("despesas") or []:
        v = vereador_do_favorecido(x.get("fornecedor"), ver, aliases)
        if not v:
            continue
        d = out.setdefault(v, {"total": 0.0, "totalEmpenhado": 0.0, "porCategoria": {}, "porMes": {}, "empenhos": []})
        valor = valor_pago(x)
        d["total"] = round(d["total"] + valor, 2)
        d["totalEmpenhado"] = round(d["totalEmpenhado"] + (x.get("empenhado") or 0), 2)
        rot = rotulo_categoria(x)
        d["porCategoria"][rot] = round(d["porCategoria"].get(rot, 0.0) + valor, 2)
        mes = str(x.get("data") or "")[:7]
        if re.fullmatch(r"\d{4}-\d{2}", mes):
            d["porMes"][mes] = round(d["porMes"].get(mes, 0.0) + valor, 2)
        d["empenhos"].append(x)
    for d in out.values():
        d["empenhos"].sort(key=lambda x: x.get("data") or "", reverse=True)
        d["porCategoria"] = dict(sorted(d["porCategoria"].items(), key=lambda kv: -kv[1]))
        d["porMes"] = dict(sorted(d["porMes"].items()))
    return out


def folha_agregada(dados):
    """Empenhos de folha em nome do conjunto (ex.: "FOLHA DE PAGAMENTO DOS VEREADORES", "…DO PRESIDENTE"):
    o portal não separa por vereador, então o valor fica agregado, sem atribuição individual.
    {favorecido: {"totalPago", "meses": [{"competencia", "pago", "empenhado"}], "ultimoPago"}}"""
    out = {}
    for x in (dados.get("despesasInstitucionais") or {}).get("despesas") or []:
        nome = (x.get("fornecedor") or "").upper()
        if "FOLHA" not in nome or not re.search(r"VEREADOR|PRESIDENTE", nome):
            continue
        m = re.search(r"(\d{2})/(\d{4})", x.get("descricao") or "")
        comp = f"{m.group(2)}-{m.group(1)}" if m else str(x.get("data") or "")[:7]
        d = out.setdefault(x["fornecedor"], {"totalPago": 0.0, "meses": []})
        d["meses"].append({"competencia": comp, "pago": x.get("pago"), "empenhado": x.get("empenhado")})
        d["totalPago"] = round(d["totalPago"] + (x.get("pago") or 0), 2)
    for d in out.values():
        d["meses"].sort(key=lambda m: m["competencia"])
        pagos = [m for m in d["meses"] if m["pago"]]
        d["ultimoPago"] = pagos[-1] if pagos else None
    return out
