#!/usr/bin/env python3
"""Cofre Aberto MS — conferência registro por registro: contratos do PNCP × empenhos do portal.

13/12/2026 (decisão do dono, itens 2 e 3): indicador À PARTE, visível por cidade nas páginas de
prefeitura e de câmara e resumido no ICP, SEM mudar nota, peso ou fórmula nesta fase. O nível 2
parcial (conferência contando na nota) só entra depois da coleta completa de todos os contratos
das prefeituras (item 1) — regra registrada na seção 3.0 do ICP_DOCUMENTACAO.md.

Critérios exatos, sem tolerância (os mesmos da simulação de 13/12/2026):
- Universo conferível: município com empenhos coletados e atuais (portal coletado nos últimos
  45 dias), contrato assinado no ano dos empenhos coletados, fornecedor pessoa jurídica com
  CNPJ, valor > 0. Fora do universo = "não verificado", com o motivo contado à parte.
- Candidatos: empenhos do mesmo ente com o mesmo CNPJ de fornecedor; empenhado líquido soma
  lançamentos e anulações.
- O número do empenho se repete entre entidades/fundos do mesmo município (o PNCP publica tudo sob o CNPJ da
  prefeitura e o portal coletado é o da entidade prefeitura): divergência provada e "confere por número" só
  valem com o objeto compatível nas duas fontes; número igual com objeto diferente é "não verificado"
  (empenho de outra entidade), nunca divergência.
- Categorias: confere (empenho de mesmo número, objeto e valor; soma ao fornecedor igual ao contrato,
  único contrato do fornecedor; ou um empenho líquido igual), divergência provada (tipo
  "Empenho" no PNCP, mesmo número e CNPJ, lançamento original diferente — mesmo documento nas
  duas fontes do município: "problema na fonte", item 3), empenhado parcial (soma menor:
  execução, não divergência), empenhado acima (soma maior: sinal de atenção, pode haver outros
  contratos), contrato sem empenho, soma igual ambígua (2+ contratos do fornecedor).
Contrato é valor global e empenho é execução do ano: parcial/acima NÃO são divergência provada.
Pessoa física nunca é cruzada por nome e CPF nunca é usado.
"""
import collections
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
ATUAL_DIAS = 45  # portal coletado há mais que isso não sustenta conferência: "não verificado"

ROTULOS = {
    "confere": "confere",
    "divergencia_provada": "divergência provada (problema na fonte)",
    "empenhado_parcial": "empenhado parcial (contrato em execução)",
    "empenhado_acima": "empenhado acima do contrato (sinal de atenção)",
    "contrato_sem_empenho": "contrato sem empenho no portal (sinal de atenção)",
    "ambiguo": "soma igual, mas com mais de um contrato do fornecedor (não dá para atribuir)",
}


def sa(t):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().upper()).strip()


def _cent(v):
    return round(v or 0, 2)


def _digitos(t):
    return re.sub(r"\D", "", t or "")


_INDICE = {}


def empenhos_do_portal(ente, cidade):
    """(empenhos, ultimaAtualizacao) do arquivo coletado do ente na cidade, ou ([], None)."""
    if ente not in _INDICE:  # índice cidade -> arquivo, montado uma vez (a página de cada cidade consulta o seu)
        pasta = DADOS / ("prefeituras" if ente == "prefeitura" else "camaras")
        _INDICE[ente] = {}
        for p in sorted(pasta.glob("*.json")):
            try:
                _INDICE[ente][sa(json.load(open(p, encoding="utf-8")).get("cidade"))] = p
            except Exception:
                continue
    p = _INDICE[ente].get(sa(cidade))
    for p in ([p] if p else []):
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception:
            continue
        if sa(d.get("cidade")) != sa(cidade):
            continue
        if ente == "prefeitura":
            lista = (d.get("despesas") or {}).get("lista") or []
        else:
            lista = (d.get("despesasInstitucionais") or {}).get("despesas") or []
        emp = []
        for x in lista:
            doc = _digitos(x.get("documento") or x.get("cnpj"))
            emp.append({"data": x.get("data"), "empenho": str(x.get("empenho") or ""),
                        "fornecedor": x.get("fornecedor") or "", "descricao": x.get("descricao") or "",
                        "cnpj": doc if len(doc) == 14 else None,
                        "empenhado": _cent(x.get("empenhado"))})
        return emp, (d.get("ultimaAtualizacao") or "")[:10] or None
    return [], None


def _objeto_compativel(objeto_pncp, descricao_portal):
    """Mesmo documento: objetos com a maioria das palavras em comum (o portal trunca a descrição)."""
    a = set(re.findall(r"[A-Z0-9]+", sa(objeto_pncp)))
    b = set(re.findall(r"[A-Z0-9]+", sa(descricao_portal)))
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= 0.5


def _atual(atualizacao, hoje):
    if not atualizacao:
        return False
    try:
        return (hoje - date.fromisoformat(atualizacao)).days <= ATUAL_DIAS
    except ValueError:
        return False


def _grupo_casa_exato(contrato, contratos, cand, ano):
    """Grupo do fornecedor casa um a um: contratos do ano (CNPJ, valor > 0) somam o mesmo que os empenhos
    líquidos por número, e existe casamento perfeito contrato↔empenho de valor exato com objeto compatível."""
    grupo = [o for o in contratos if o.get("cnpjFornecedor") == contrato["cnpjFornecedor"]
             and (o.get("assinatura") or "")[:4] == ano and _cent(o.get("valor")) > 0]
    por_num = collections.defaultdict(list)
    for x in cand:
        por_num[x["empenho"].lstrip("0") or "0"].append(x)
    emps = [(num, _cent(sum(x["empenhado"] for x in xs)), xs) for num, xs in por_num.items()]
    emps = [e for e in emps if e[1] > 0]
    if len(grupo) != len(emps) or _cent(sum(_cent(o["valor"]) for o in grupo)) != _cent(sum(e[1] for e in emps)):
        return False
    usados = [False] * len(emps)

    def casa(i):
        if i == len(grupo):
            return True
        o = grupo[i]
        for j, (_, v, xs) in enumerate(emps):
            if usados[j] or v != _cent(o["valor"]):
                continue
            if not any(_objeto_compativel(o.get("objeto"), x.get("descricao")) for x in xs):
                continue
            usados[j] = True
            if casa(i + 1):
                return True
            usados[j] = False
        return False

    return casa(0)


def indicador_cidade(ente, registro_pncp, empenhos, atualizacao, hoje):
    """Indicador PNCP de uma cidade/ente. registro_pncp: bloco de dados/pncp_entes.json do município."""
    bloco = (registro_pncp or {}).get(ente) or {}
    contratos = bloco.get("contratos") or []
    ind = {"cidade": (registro_pncp or {}).get("cidade"), "ente": ente,
           "totalContratosPncp": bloco.get("totalContratos"), "contratosGravados": len(contratos),
           "coletaCompleta": bool(bloco.get("coletaCompleta")) if "coletaCompleta" in bloco
           else (bloco.get("totalContratos") is not None and len(contratos) >= (bloco.get("totalContratos") or 0)),
           "categorias": {}, "naoVerificado": {}, "divergenciasProvadas": [], "universo": 0, "confere": 0,
           "portalAtualizacao": atualizacao}
    if not bloco.get("cnpj"):
        ind["motivoNaoVerificado"] = bloco.get("motivo") or "o ente não foi encontrado no PNCP com o nome confirmado"
        ind["naoVerificado"]["sem_cnpj_no_pncp"] = len(contratos)
        return ind
    if not empenhos or not _atual(atualizacao, hoje):
        ind["motivoNaoVerificado"] = ("o portal desta cidade ainda não é coletado pelo site" if not empenhos
                                      else f"o portal foi coletado pela última vez em {atualizacao} (desatualizado)")
        ind["naoVerificado"]["sem_portal_atual"] = len(contratos)
        return ind
    ano = max((x["data"] or "")[:4] for x in empenhos if x.get("data")) if empenhos else str(hoje.year)
    ind["anoEmpenhos"] = ano
    # 16/12/2026 (erro nosso, Betha): portal que não publica CNPJ do fornecedor nos
    # empenhos não sustenta a ligação contrato×empenho. Os contratos saem do universo
    # como não verificados — nunca como "contrato sem empenho" — sem afrouxar o ICP.
    if empenhos and not any(x.get("cnpj") for x in empenhos):
        ind["motivoNaoVerificado"] = ("o portal de transparência não publica o CNPJ do fornecedor nos "
                                      "empenhos (portal Betha), então nenhum contrato pode ser ligado ao "
                                      "empenho pelo CNPJ")
        ind["naoVerificado"]["empenhos_sem_cnpj_no_portal"] = len(contratos)
        return ind
    por_cnpj = collections.defaultdict(list)
    for x in empenhos:
        if x["cnpj"]:
            por_cnpj[x["cnpj"]].append(x)
    contratos_ano_pj = collections.Counter(
        c["cnpjFornecedor"] for c in contratos
        if (c.get("assinatura") or "")[:4] == ano and c.get("cnpjFornecedor"))
    cats, nv = collections.Counter(), collections.Counter()
    for c in contratos:
        valor = _cent(c.get("valor"))
        if (c.get("assinatura") or "")[:4] != ano:
            nv["assinatura_fora_do_ano_dos_empenhos"] += 1
            continue
        if not c.get("cnpjFornecedor"):
            nv["fornecedor_sem_cnpj"] += 1
            continue
        if valor <= 0:
            nv["sem_valor"] += 1
            continue
        cand = por_cnpj.get(c["cnpjFornecedor"], [])
        soma = _cent(sum(x["empenhado"] for x in cand))
        por_num = collections.defaultdict(float)
        for x in cand:
            por_num[x["empenho"].lstrip("0") or "0"] += x["empenhado"]
        num = str(c.get("numero") or "").lstrip("0") or "0"
        mesmo_numero = [x for x in cand if (x["empenho"].lstrip("0") or "0") == num and x["empenhado"] > 0] \
            if c.get("tipo") == "Empenho" else []
        originais = [x for x in mesmo_numero if _objeto_compativel(c.get("objeto"), x.get("descricao"))]
        if mesmo_numero and not originais:
            nv["empenho_de_outra_entidade"] += 1  # número igual, objeto diferente: fundo/entidade distinta
            continue
        if originais and valor not in [x["empenhado"] for x in originais]:
            cat = "divergencia_provada"
            ind["divergenciasProvadas"].append({
                "cidade": ind["cidade"], "ente": ente, "empenho": c.get("numero"),
                "fornecedor": c.get("fornecedor"), "cnpjFornecedor": c.get("cnpjFornecedor"),
                "valorPncp": valor, "valorPortal": originais[0]["empenhado"],
                "dataPortal": originais[0].get("data"), "assinaturaPncp": c.get("assinatura"),
                "objeto": c.get("objeto"), "linkPncp": c.get("link"),
                "classificacao": "problema na fonte"})
        elif originais:
            cat = "confere"
        elif not cand:
            cat = "contrato_sem_empenho"
        elif soma == valor and contratos_ano_pj[c["cnpjFornecedor"]] == 1:
            cat = "confere"
        elif soma == valor and _grupo_casa_exato(c, contratos, cand, ano):
            # 15/12/2026 (plano ICP, bloco 3): vários contratos do fornecedor, mas o conjunto casa um a um —
            # soma dos contratos do ano = soma dos empenhos e cada contrato tem um empenho líquido de valor
            # exato distinto, com objeto compatível. Sem tolerância; fora disso continua ambíguo.
            cat = "confere"
        elif soma == valor:
            cat = "ambiguo"
        elif any(_cent(v) == valor for v in por_num.values()) and \
                sum(1 for o in contratos if o.get("cnpjFornecedor") == c["cnpjFornecedor"]
                    and _cent(o.get("valor")) == valor) == 1:
            cat = "confere"
        elif soma < valor:
            cat = "empenhado_parcial"
        else:
            cat = "empenhado_acima"
        cats[cat] += 1
    ind["categorias"] = dict(cats)
    ind["naoVerificado"] = dict(nv)
    ind["universo"] = sum(cats.values())
    ind["confere"] = cats.get("confere", 0)
    return ind


def indicadores(hoje=None):
    """{ente: {cidade_normalizada: indicador}, ...} + totais, a partir dos arquivos de dados."""
    from datas_cg import hoje as _hoje_cg
    hoje = hoje or _hoje_cg()
    pncp = (json.load(open(DADOS / "pncp_entes.json", encoding="utf-8")).get("municipios") or {}) \
        if (DADOS / "pncp_entes.json").exists() else {}
    out = {}
    for ente in ("prefeitura", "camara"):
        por_cidade = {}
        for r in pncp.values():
            if ente == "camara" and sa(r.get("cidade")) == "CAMPO GRANDE":
                continue  # Câmara de CG tem base própria
            emp, atu = empenhos_do_portal(ente, r.get("cidade"))
            por_cidade[sa(r.get("cidade"))] = indicador_cidade(ente, r, emp, atu, hoje)
        cats = collections.Counter()
        nv = collections.Counter()
        for ind in por_cidade.values():
            cats.update(ind["categorias"])
            nv.update(ind["naoVerificado"])
        out[ente] = {"porCidade": por_cidade, "categorias": dict(cats), "naoVerificado": dict(nv),
                     "universo": sum(cats.values()), "confere": cats.get("confere", 0),
                     "divergenciasProvadas": [d for ind in por_cidade.values()
                                              for d in ind["divergenciasProvadas"]],
                     "cidadesComPortalAtual": sum(1 for i in por_cidade.values() if i["universo"] or i["categorias"]),
                     "coletaCompletaCidades": sum(1 for i in por_cidade.values() if i["coletaCompleta"])}
    return out


def texto_indicador(ind, milhar):
    """Frase do indicador para a página da cidade (sem HTML)."""
    if ind.get("motivoNaoVerificado"):
        return f"Não verificado: {ind['motivoNaoVerificado']}."
    if not ind["universo"]:
        return ("Não verificado: nenhum contrato gravado entra no universo conferível "
                f"(assinatura em {ind.get('anoEmpenhos')}, fornecedor com CNPJ e valor).")
    partes = [f"{milhar(ind['confere'])} confere" + ("m" if ind["confere"] != 1 else "")]
    for cat in ("divergencia_provada", "empenhado_parcial", "empenhado_acima", "contrato_sem_empenho", "ambiguo"):
        n = ind["categorias"].get(cat) or 0
        if n:
            partes.append(f"{milhar(n)} {ROTULOS[cat]}")
    nv = sum(ind["naoVerificado"].values())
    txt = (f"Conferência registro por registro com os empenhos do portal (entra na nota do ICP como nível 2 parcial, "
           f"com teto de cobertura): dos {milhar(ind['universo'])} contratos conferíveis assinados em {ind.get('anoEmpenhos')} "
           f"(fornecedor com CNPJ e valor), " + "; ".join(partes) + ".")
    if nv:
        txt += f" Outros {milhar(nv)} contratos gravados ficam \"não verificado\" (assinatura fora do ano dos empenhos, fornecedor sem CNPJ ou sem valor)."
    if not ind["coletaCompleta"]:
        txt += (" A coleta de todos os contratos ainda não passou por esta cidade no rodízio, "
                "então o universo é só o dos contratos já guardados.")
    txt += (" Contrato é o valor global e empenho é a execução do ano: empenhado parcial ou acima não é "
            "divergência provada.")
    return txt


def linhas_divergencias(ind, e, brl):
    """Linhas da tabela de divergências provadas (problema na fonte) para a página da cidade."""
    out = []
    for d in ind.get("divergenciasProvadas") or []:
        link = (f"<a href='{e(d['linkPncp'])}' target='_blank' rel='noopener'>PNCP ↗</a>"
                if d.get("linkPncp") else "—")
        out.append(f"<tr><td>{e(str(d.get('empenho') or ''))}</td><td class='f'>{e(d.get('fornecedor') or '')}</td>"
                   f"<td class='num'>{brl(d.get('valorPncp'))}</td><td class='num'>{brl(d.get('valorPortal'))}</td>"
                   f"<td>{link}</td></tr>")
    return out
