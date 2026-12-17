#!/usr/bin/env python3
"""Cofre Aberto MS — "Caminho do dinheiro" por fornecedor (item 9 aprovado pelo dono em 13/12/2026).

Em todas as páginas de prefeitura e câmara com dados detalhados (Bloco 3 aprovado em 14/12/2026; antes protótipo em Paranaíba e Aral Moreira). Uma linha por
fornecedor (CNPJ): Contrato PNCP -> Empenhado -> Liquidado/Nota -> Pago.

Regras (desenho aprovado, sem afrouxar):
- A chave de ligação declarada é o CNPJ do fornecedor — ligação "mesmo fornecedor" (fraca).
  Quando a descrição do empenho cita o número do contrato, a linha marca a ligação forte
  ("número citado no empenho"). Nunca se apresenta ligação fraca como se fosse do contrato.
- Etapa ausente é "não verificado" visível, nunca zero: sem contrato no PNCP, sem nota
  coletada, liquidado não publicado pela câmara, fundos fora da entidade principal.
- Percentual pago/contrato só quando há UM contrato do fornecedor no período E ele foi
  assinado no ano dos empenhos; nos demais casos só os valores, com a ressalva de que o
  pago ao fornecedor pode incluir outros contratos e anos.
- Divergência sempre visível: pago acima do empenhado, notas diferentes do liquidado.
- Recorte dos empenhos: compras, serviços e obras (naturezas de A5 do desenho), só
  fornecedor pessoa jurídica (CNPJ); pessoa física nunca entra e CPF nunca é usado.
- Linguagem: sinal de atenção, nunca conclusão de irregularidade. Sem nome de servidor.
"""
import collections
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DADOS = ROOT / "dados"
NATUREZAS = {"339030", "339032", "339033", "339035", "339036", "339037", "339039",
             "339040", "449051", "449052", "449039"}
TOP = 20


def sa(t):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFD", t or "").encode("ascii", "ignore").decode().upper()).strip()


def _dig(t):
    return re.sub(r"\D", "", t or "")


def sem_cpf(t):
    return re.sub(r"\d[\d.\-/ ]{7,}\d",
                  lambda m: "•••" if len(re.sub(r"\D", "", m.group())) >= 9 else m.group(), t or "")


def _cent(v):
    return round(v or 0, 2)


def _jload(p):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}


def registro_pncp(cidade):
    for r in (_jload(DADOS / "pncp_entes.json").get("municipios") or {}).values():
        if sa(r.get("cidade")) == sa(cidade):
            return r
    return None


def _cita_contrato(descricao, numeros):
    """Ligação forte: a descrição do empenho cita o número de um contrato do fornecedor."""
    d = sa(descricao)
    if "CONTRATO" not in d:
        return False
    digitos_desc = re.sub(r"\D", "", d)
    for n in numeros:
        nd = _dig(n)
        if len(nd) >= 4 and nd in digitos_desc:
            return True
        # "005/2024" citado como "5/2024" ou "nº 5"
        m = re.match(r"0*(\d+)[/\-](\d{4})", str(n or ""))
        if m and re.search(r"CONTRATO[^0-9]{0,20}0*" + m.group(1) + r"\s*/\s*" + m.group(2), d):
            return True
    return False


def linhas(ente, dados_cidade, pncp_reg):
    """Linhas do caminho por fornecedor + metadados do universo. dados_cidade = arquivo coletado do ente."""
    bloco_pncp = (pncp_reg or {}).get(ente) or {}
    contratos = bloco_pncp.get("contratos") or []
    if ente == "prefeitura":
        empenhos = (dados_cidade.get("despesas") or {}).get("lista") or []
        codigo_entidade = str(dados_cidade.get("codigoEntidade") or "1")
        notas = [n for n in ((dados_cidade.get("notasFiscais") or {}).get("lista") or [])
                 if str(n.get("entidadeCodigo")) == codigo_entidade
                 and str(n.get("natureza") or "") in NATUREZAS]
        tem_notas = bool((dados_cidade.get("notasFiscais") or {}).get("lista"))
    else:
        empenhos = (dados_cidade.get("despesasInstitucionais") or {}).get("despesas") or []
        notas, tem_notas = [], False
    ano = max(((x.get("data") or "")[:4] for x in empenhos if x.get("data")), default=None)

    por = {}
    def forn(cnpj, nome):
        return por.setdefault(cnpj, {"cnpj": cnpj, "nome": nome or "", "contratos": [],
                                     "empenhos": 0, "empenhado": 0.0, "liquidado": None,
                                     "pago": 0.0, "notas": 0, "totalNotas": 0.0, "citacoes": 0})
    for c in contratos:
        if c.get("cnpjFornecedor"):
            forn(c["cnpjFornecedor"], c.get("fornecedor"))["contratos"].append(c)
    n_emp_recorte = 0
    n_emp_sem_cnpj = 0  # 16/12/2026: Betha não publica CNPJ do fornecedor nos empenhos
    for x in empenhos:
        doc = _dig(x.get("documento") or x.get("cnpj"))
        if str(x.get("natureza") or "") in NATUREZAS and len(doc) != 14:
            n_emp_sem_cnpj += 1
        if len(doc) != 14 or str(x.get("natureza") or "") not in NATUREZAS:
            continue
        f = forn(doc, x.get("fornecedor"))
        if not f["nome"]:
            f["nome"] = x.get("fornecedor") or ""
        f["empenhos"] += 1
        n_emp_recorte += 1
        f["empenhado"] = _cent(f["empenhado"] + (x.get("empenhado") or 0))
        f["pago"] = _cent(f["pago"] + (x.get("pago") or 0))
        if x.get("liquidado") is not None:
            f["liquidado"] = _cent((f["liquidado"] or 0) + x["liquidado"])
        if f["contratos"] and _cita_contrato(x.get("descricao"),
                                             [c.get("numero") for c in f["contratos"]]):
            f["citacoes"] += 1
    for n in notas:
        doc = _dig(n.get("documento"))
        if len(doc) != 14:
            continue
        f = forn(doc, n.get("fornecedor"))
        f["notas"] += 1
        f["totalNotas"] = _cent(f["totalNotas"] + (n.get("valor") or 0))

    out = []
    for f in por.values():
        f["totalContratos"] = _cent(sum(c.get("valor") or 0 for c in f["contratos"]))
        # percentual só com um contrato do ano E empenhado que cabe nele: empenhado acima do
        # contrato indica outros contratos/anos somados ao fornecedor (risco do alerta A2)
        um = len(f["contratos"]) == 1 and (f["contratos"][0].get("assinatura") or "")[:4] == ano \
            and f["totalContratos"] > 0 and f["empenhos"] > 0 and f["empenhado"] <= f["totalContratos"] + 0.005
        f["percentualPago"] = round(f["pago"] / f["totalContratos"] * 100, 1) if um else None
        f["pagoAcimaEmpenhado"] = f["pago"] > f["empenhado"] + 0.005 and f["empenhos"] > 0
        f["notaDivergeLiquidado"] = bool(tem_notas and f["liquidado"] is not None and f["notas"]
                                         and abs(f["totalNotas"] - f["liquidado"]) > 0.005)
        out.append(f)
    out.sort(key=lambda f: (-f["pago"], -f["totalContratos"], sa(f["nome"])))  # sem CNPJ: pago é 0 p/ todos, ordena pelo contrato
    meta = {"ano": ano, "contratosGuardados": len(contratos),
            "totalContratosPncp": bloco_pncp.get("totalContratos"),
            "orgaoSemPncp": not bloco_pncp.get("cnpj") or (bloco_pncp.get("totalContratos") or 0) == 0,
            "erroPncp": bloco_pncp.get("erro"), "motivoPncp": bloco_pncp.get("motivo"),
            "empenhosRecorte": n_emp_recorte, "empenhosSemCnpj": n_emp_sem_cnpj,
            "semCnpjNoPortal": n_emp_sem_cnpj > 0 and n_emp_recorte == 0,
            "sistema": dados_cidade.get("sistema"), "temNotas": tem_notas,
            "fornecedores": len(out), "consultadoEm": (pncp_reg or {}).get("consultadoEm")}
    return out, meta


def bloco_html(ente, slug, dados_cidade, e, brl, milhar, tabela, data_br):
    """Bloco para a página da cidade; "" sem dados detalhados ou sem fornecedor no recorte."""
    if not dados_cidade:
        return ""
    cidade = dados_cidade.get("cidade") or ""
    ls, meta = linhas(ente, dados_cidade, registro_pncp(cidade))
    if not ls and not meta.get("semCnpjNoPortal"):
        return ""
    orgao = "da prefeitura" if ente == "prefeitura" else "da câmara"
    ano = meta["ano"] or ""
    h = [f"<h2>Caminho do dinheiro por fornecedor em {e(ano)}</h2>"
         "<p>Uma linha por fornecedor, ligando as etapas que o site coleta: <b>contrato no PNCP → "
         "empenhado → liquidado/nota fiscal → pago</b>. A ligação é pelo <b>CNPJ do fornecedor</b> "
         "(mesmo fornecedor), não pelo número do contrato, que o empenho quase nunca cita; quando a "
         "descrição do empenho cita o número do contrato, a linha marca essa ligação mais forte. "
         "Etapa que a fonte não publica aparece como <b>não verificado</b>, nunca como zero. "
         f"Os empenhos são os de compras, serviços e obras {orgao} (entidade principal"
         + (", sem os fundos" if ente == "prefeitura" else "") + f") em {e(ano)}: "
         + (f"{milhar(meta['empenhosSemCnpj'])} empenhos no recorte, <b>sem CNPJ do fornecedor publicado "
            "pelo portal</b> (não verificado: o portal Betha não publica o CNPJ do fornecedor nos empenhos), "
            "por isso empenhado, liquidado e pago por fornecedor não são ligados ao contrato e aparecem como "
            "não verificado, nunca como zero.</p>" if meta.get("semCnpjNoPortal") else
            f"{milhar(meta['empenhosRecorte'])} empenhos de {milhar(meta['fornecedores'])} fornecedores com CNPJ. "
            "Mostrando os 20 maiores pelo pago.</p>")]
    if not ls:
        h.append("<p class='aviso'><b>Não verificado:</b> sem CNPJ do fornecedor nos empenhos do portal, "
                 "nenhuma linha fornecedor × contrato pode ser montada. Isso não é pago zero: é falta do "
                 "documento na fonte.</p>")
        return "".join(h)
    if meta["orgaoSemPncp"]:
        h.append("<p class='aviso'><b>Sinal de atenção — primeira etapa não verificada:</b> "
                 + (f"{e(meta['motivoPncp'])}." if meta.get("motivoPncp") else
                    f"nenhum contrato {orgao} foi encontrado no PNCP na consulta de {data_br(meta.get('consultadoEm'))}.")
                 + " O caminho abaixo começa no empenho; contrato que exista só no portal não entra nesta ligação.</p>")
    elif meta["totalContratosPncp"] and meta["contratosGuardados"] < meta["totalContratosPncp"]:
        h.append(f"<p class='aviso'><b>Contratos guardados: {milhar(meta['contratosGuardados'])} de "
                 f"{milhar(meta['totalContratosPncp'])} no PNCP.</b> A coleta completa ainda não passou por esta "
                 "cidade no rodízio, então fornecedor sem contrato na tabela pode ter contrato ainda não guardado "
                 "(não verificado).</p>")
    if not meta["temNotas"]:
        h.append("<p class='nota-p'>Notas fiscais das liquidações: <b>não verificado</b> — ainda não coletadas "
                 f"para esta {'prefeitura' if ente == 'prefeitura' else 'câmara'}.</p>")

    def cel_contrato(f):
        if not f["contratos"]:
            return "<span class='nota-p'>não verificado no PNCP</span>"
        cs = sorted(f["contratos"], key=lambda c: c.get("assinatura") or "", reverse=True)
        det = "; ".join(
            (f"<a href='{e(c['link'])}' target='_blank' rel='noopener'>nº {e(str(c.get('numero') or ''))} ↗</a>"
             if c.get("link") else f"nº {e(str(c.get('numero') or ''))}")
            + f", {data_br(c.get('assinatura'))}" for c in cs[:3])
        if len(cs) > 3:
            det += f" e mais {milhar(len(cs) - 3)}"
        lig = (f"<small>ligação forte: {milhar(f['citacoes'])} empenho(s) citam o número do contrato</small>"
               if f["citacoes"] else "<small>ligação pelo CNPJ do fornecedor</small>")
        return f"{brl(f['totalContratos'])}<small>{milhar(len(cs))} contrato(s): {det}</small>{lig}"

    def cel_liquidado(f):
        if meta.get("semCnpjNoPortal"):
            return "<span class='nota-p'>não verificado: portal sem CNPJ do fornecedor nos empenhos</span>"
        partes = []
        partes.append(brl(f["liquidado"]) if f["liquidado"] is not None
                      else "<span class='nota-p'>liquidado não verificado</span>")
        if meta["temNotas"]:
            if f["notas"]:
                partes.append(f"<small>{milhar(f['notas'])} nota(s): {brl(f['totalNotas'])}</small>")
                if f["notaDivergeLiquidado"]:
                    partes.append("<small><b>sinal de atenção:</b> soma das notas difere do liquidado</small>")
            else:
                partes.append("<small>nenhuma nota vinculada na coleta (não verificado)</small>")
        return "".join(partes)

    def cel_pago(f):
        if meta.get("semCnpjNoPortal"):
            return "<span class='nota-p'>não verificado: portal sem CNPJ do fornecedor nos empenhos</span>"
        s = brl(f["pago"])
        if f["percentualPago"] is not None:
            s += f"<small>{str(f['percentualPago']).replace('.', ',')}% do contrato*</small>"
        if f["pagoAcimaEmpenhado"]:
            s += "<small><b>sinal de atenção:</b> pago acima do empenhado no recorte</small>"
        return s

    linhas_html = [
        f"<tr><td class='f'>{e(sem_cpf(f['nome']))}<small>CNPJ {e(f['cnpj'][:2])}.{e(f['cnpj'][2:5])}."
        f"{e(f['cnpj'][5:8])}/{e(f['cnpj'][8:12])}-{e(f['cnpj'][12:])}</small></td>"
        f"<td class='num'>{cel_contrato(f)}</td>"
        f"<td class='num'>{'<span class=nota-p>não verificado: portal sem CNPJ do fornecedor nos empenhos</span>' if meta.get('semCnpjNoPortal') else (brl(f['empenhado']) if f['empenhos'] else '<span class=nota-p>sem empenho no recorte</span>')}"
        + ("" if meta.get("semCnpjNoPortal") else f"<small>{milhar(f['empenhos'])} empenho(s)</small>") + "</td>"
        f"<td class='num'>{cel_liquidado(f)}</td>"
        f"<td class='num'>{cel_pago(f)}</td></tr>"
        for f in ls[:TOP]]
    h.append(tabela(["Fornecedor", "#Contrato PNCP →", "#Empenhado →", "#Liquidado / nota →", "#Pago"],
                    linhas_html))
    h.append("<p class='nota-p'>* Percentual só quando há um único contrato do fornecedor guardado no PNCP e ele foi "
             f"assinado em {e(ano)}. Nos demais casos o percentual não é mostrado: <b>o pago ao fornecedor pode incluir "
             "outros contratos e outros anos — não é o pago deste contrato</b>. Sinal de atenção não indica "
             "irregularidade; é critério objetivo para olhar a fonte. Fontes: PNCP (contratos) e portal de "
             f"transparência {orgao} (empenhos" + (", liquidações e notas" if meta["temNotas"] else "") + ").</p>")
    return "".join(h)
