#!/usr/bin/env python3
"""
Cofre Aberto MS — emenda parlamentar federal até a ponta (decisão do dono de
16/12/2026, item 4 de "Faz tudo").

Até aqui a ponta só fechava onde a descrição do empenho da entidade principal
citava a emenda (571 empenhos, 6 com código) e R$ 365,1 mi pagos a fundos
municipais ficavam fora, porque os fundos só entravam em totais agregados.

O que esta coleta lê, sempre na fonte oficial e só MS (IBGE iniciado em 50,
conferido antes de qualquer requisição):
  a) a FONTE DE RECURSO do empenho, que os portais já publicavam e a coleta
     descartava: Fiorilli (FONTE_STN + COMP_EP, o complemento STN que
     identifica emenda individual/bancada/comissão/relator), Quality (filtro
     por fonte + detalhamentoFonte no detalhe), Elotech e Ágili
     (fonteRecurso com o complemento), Megasoft (campo de fonte, se o portal
     responder) e Betha (consulta própria "Emendas Parlamentares - Execução
     Orçamentária e Financeira", origem Federal, com o favorecido da ponta).
     Fonte 706 = Transferência Especial da União (emenda Pix).
  b) os empenhos dos FUNDOS e demais entidades do Executivo (saúde,
     assistência etc.), entidade a entidade, sem dupla contagem: cada
     empenho pertence a uma única entidade no portal e entra uma vez;
     Câmara (outro Poder) fica fora. Nada aqui é somado aos totais da
     prefeitura — é um recorte dos empenhos cuja fonte declara emenda.
  c) os planos de ação/trabalho das Emendas Pix no Transferegov (API pública
     de Transferências Especiais): autor, município beneficiário, objeto,
     valor, situação do plano de trabalho, executor e empenho federal.
     Conta bancária e e-mail que a API publica NÃO são gravados.

Vínculo só quando a fonte declara: complemento/fonte de emenda, código de
12 dígitos na descrição que casa com a base da CGU, consulta Betha de origem
Federal ou plano do Transferegov. Empenho que só cita "emenda" na descrição,
sem código nem fonte, é compatível — contado à parte, nunca como vínculo.
Autor só pelo código da emenda casado na CGU (ou o nome que o Transferegov
publica); nenhum vínculo por CNPJ ou nome sozinho. Pessoa física sai só como
"pessoa física", sem nome e sem CPF.

Grava dados/emendas_ponta.json. Cidade/sistema que não responder fica
"não verificado" com o motivo e a data; o arquivo anterior da cidade é
mantido quando a rodada falha (cobertura declarada, nunca zero inventado).

Uso: python3 scripts/coletar_emendas_ponta.py [Cidade ...] [--sem-transferegov]
"""
import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora_local as _agora_local_cg  # noqa: E402
import collections, json, os, re, sys, time, unicodedata
from regra_cnpj import e_empresa  # noqa: E402 — regra única CNPJ × CPF (25/12/2026)
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
SAIDA = DADOS / "emendas_ponta.json"
ANO = int(os.environ.get("ANO_REF") or _agora_local_cg().year)
PARALELO = int(os.environ.get("EMENDAS_PONTA_PARALELO", "6"))

# Complemento da fonte STN que identifica emenda parlamentar (texto que os
# próprios portais publicam ao lado do código). 1xxx = emenda com finalidade
# definida; 3xxx = transferência especial. O texto manda: código fora da
# tabela só entra se a descrição da fonte falar em emenda.
COMPLEMENTO = {
    "1110": "emenda individual", "3110": "emenda individual",
    "1120": "emenda de bancada", "3120": "emenda de bancada",
    "1130": "emenda de comissão", "3130": "emenda de comissão",
    "1140": "emenda de relator", "3140": "emenda de relator",
}
FONTE_PIX = "706"  # Transferência Especial da União (Emenda Pix, EC 105/2019)
# Fontes onde emenda federal pode estar escondida sem complemento na lista:
# só o detalhe do empenho (Quality) separa. 570/631/665/700 = convênios da
# União (emenda com finalidade definida entra por convênio/fundo a fundo).
FONTES_CANDIDATAS_QUALITY = {"570", "600", "601", "631", "660", "665", "700", FONTE_PIX}


def log(m):
    print(m, flush=True)


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ",
                  unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper())).strip()


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()).strip("-")


def tipo_do_complemento(codigo, texto=""):
    """Tipo da emenda pelo complemento da fonte; None se a fonte não declara emenda."""
    cod = re.sub(r"\D", "", str(codigo or ""))[-4:]
    if cod in COMPLEMENTO:
        return COMPLEMENTO[cod]
    t = norm(texto)
    if "EMENDA" in t:
        if "INDIVIDUA" in t:
            return "emenda individual"
        if "BANCADA" in t:
            return "emenda de bancada"
        if "COMISS" in t:
            return "emenda de comissão"
        if "RELATOR" in t:
            return "emenda de relator"
        return "emenda parlamentar federal (tipo não declarado na fonte)"
    return None


def classifica_fonte(fonte_codigo, fonte_descricao="", complemento_codigo="", complemento_texto=""):
    """(tipo|None, motivo) — vínculo só com declaração da fonte.

    fonte_codigo: código STN de 3 dígitos (706 = Pix) ou completo com
    complemento (ex.: 1600.3110000, 1.600.1110, 16001110)."""
    bruto = str(fonte_codigo or "")
    digitos = re.sub(r"\D", "", bruto)
    comp = re.sub(r"\D", "", str(complemento_codigo or ""))
    if not comp and len(digitos) >= 8:  # 1.600.1110 / 16001110 / 1600.3110000
        comp = digitos[4:8]
    if comp[:2] in ("32", "33"):  # complemento de emenda estadual/municipal (ex.: 3210)
        return None, "nao_federal:estadual/municipal (complemento " + comp + ")"
    if not comp:
        m = re.match(r"\s*(\d{4})\b", str(complemento_texto or ""))
        comp = m.group(1) if m else ""
    tipo = tipo_do_complemento(comp, complemento_texto)
    if tipo:
        return tipo, f"complemento da fonte {comp}"
    fd = norm(fonte_descricao)
    if digitos[1:4] == FONTE_PIX or digitos[:3] == FONTE_PIX or "TRANSFERENCIA ESPECIAL DA UNIAO" in fd:
        return "emenda individual (transferência especial)", "fonte 706 — Transferência Especial da União"
    if "EMENDA" in fd and ("FEDERAL" in fd or "UNIAO" in fd):
        return "emenda parlamentar federal (tipo não declarado na fonte)", "descrição da fonte de recurso"
    return None, None


def origem_nao_federal(texto):
    """Emenda de vereador/estadual/municipal declarada na fonte: fora do recorte federal."""
    t = norm(texto)
    if "EMENDA" not in t:
        return None
    if "VEREADOR" in t or "MUNICIPAL" in t or "MUNICIPAIS" in t:
        return "municipal (vereadores)"
    if "ESTADUAL" in t or "ESTADUAIS" in t:
        return "estadual"
    return None


class Contexto:
    """Códigos de emenda da CGU (autor pelo código, nunca por nome/CNPJ)."""

    def __init__(self):
        self.autor_por_codigo = {}
        try:
            d = json.load(open(DADOS / "emendas_municipios.json", encoding="utf-8"))
            for p in d.get("pagamentosMS") or []:
                if p.get("emenda") and p.get("autor"):
                    self.autor_por_codigo.setdefault(str(p["emenda"]), p["autor"])
        except Exception:
            pass

    def codigo_na_descricao(self, texto):
        for cod in re.findall(r"\b20\d{10}\b", texto or ""):
            if cod in self.autor_por_codigo:
                return cod
        return None


def registro(ctx, *, cidade, ibge, sistema, entidade, empenho, data, fornecedor, documento,
             natureza, empenhado, liquidado, pago, descricao, fonte_codigo, fonte_descricao,
             complemento, tipo, vinculo, codigo_emenda=None, objeto=None):
    doc = re.sub(r"\D", "", str(documento or ""))
    # 25/12/2026 (erro nosso, aprovado pelo dono em 25/12/2026): regra única de scripts/regra_cnpj.py — só é empresa
    # o CNPJ válido que não seja CPF completado com zeros. A antiga descartava todo "000…" (Banco do Brasil) e,
    # com "/" no documento, mantinha o nome mesmo de CPF completado; agora o nome só fica se for empresa ou se a
    # fonte não trouxer documento de pessoa física.
    cnpj = doc if len(doc) == 14 and e_empresa(doc, fornecedor) else None
    e_pf = (len(doc) == 11 or "***" in str(documento or "") or (len(doc) == 14 and not cnpj))
    nome_fornecedor = (fornecedor if (cnpj or not e_pf)
                       else "pessoa física") or "favorecido não informado na fonte"
    cod = codigo_emenda or ctx.codigo_na_descricao(descricao) or ctx.codigo_na_descricao(objeto)
    return {
        "cidade": cidade, "ibge": str(ibge), "sistema": sistema, "entidade": entidade,
        "empenho": str(empenho) if empenho not in (None, "") else None, "data": data,
        "fornecedor": nome_fornecedor,
        "cnpj": cnpj, "natureza": natureza,
        "empenhado": round(empenhado or 0, 2), "liquidado": round(liquidado or 0, 2),
        "pago": round(pago or 0, 2),
        "descricao": (descricao or objeto or "")[:220] or None,
        "fonteCodigo": fonte_codigo, "fonteDescricao": fonte_descricao,
        "complemento": complemento, "tipoEmenda": tipo, "vinculo": vinculo,
        "codigoEmenda": cod,
        "autor": ctx.autor_por_codigo.get(cod) if cod else None,
    }


def e_fundo(entidade):
    return bool(re.search(r"\b(FUNDO|FUNDEB|FUNDACAO|FUND)\b", norm(entidade)))


def dedup(registros):
    """Duplicidade exata da fonte sai uma vez e é contada (problema na fonte)."""
    vistos, out, dup = set(), [], 0
    for r in registros:
        chave = (r["cidade"], norm(r["entidade"]), r["empenho"], r["data"],
                 norm(r["fornecedor"]), r["empenhado"], r["pago"], r["codigoEmenda"])
        if chave in vistos:
            dup += 1
            continue
        vistos.add(chave)
        out.append(r)
    return out, dup


# ───────────────────────── Fiorilli (42 prefeituras) ─────────────────────────

def coleta_fiorilli(ctx, cfg):
    import coletar_prefeituras_ms as cf
    cidade, ibge = cfg["cidade"], str(cfg["ibge"])
    assert ibge.startswith("50"), f"fora de MS: {cidade} {ibge}"
    base, cod = cfg["urlBase"].rstrip("/"), cfg["empresa"]
    # Consulta consolidada: principal + fundos + fundações numa leitura só,
    # cada empenho com a sua entidade (modelo Corumbá). Câmara fora.
    regs = cf.get_json(f"{base}/VersaoJson/" + cf.DESP.format(a=ANO, e=cfg.get("empresaConsolidada") or cod)
                       .replace("MostraDadosConsolidado=False", "MostraDadosConsolidado=True"),
                       tentativas=2, timeout=300)
    if not regs:
        raise ValueError("consulta consolidada voltou vazia")
    entidades = sorted({str(r.get("NOMEEMPRESA") or "").strip() for r in regs if r.get("NOMEEMPRESA")})
    if not any(cf.entidade_e_prefeitura(n, cidade) or cfg.get("somarEntidadesExecutivo") for n in entidades):
        raise ValueError(f"entidade não confirmada pelo nome na consolidada (veio: {', '.join(entidades[:2])})")
    out, compativeis, nao_federais = [], 0, collections.Counter()
    lidos = 0
    for r in regs:
        nome_ent = str(r.get("NOMEEMPRESA") or "").strip()
        if re.search(r"\bCAMARA\b", norm(nome_ent)):
            continue
        lidos += 1
        desc = cf.sem_cpf((r.get("PRODU") or "").strip())
        fonte_desc = " ".join(x for x in (r.get("FONTE_STNDESC"), r.get("DESCFONREC")) if x)
        tipo, vinculo = classifica_fonte(r.get("FONTE_STN"), fonte_desc,
                                         complemento_codigo=str(r.get("FONCODIGO") or ""),
                                         complemento_texto=str(r.get("COMP_EP") or ""))
        if not tipo and vinculo and vinculo.startswith("nao_federal"):
            nao_federais[vinculo.split(":", 1)[1]] += 1
            continue
        if not tipo:
            cod = ctx.codigo_na_descricao(desc)
            if cod:
                tipo, vinculo = "emenda parlamentar federal (código na descrição)", "código da emenda na descrição do empenho"
            elif re.search(r"\bEMENDA\b", desc, re.I):
                origem = origem_nao_federal(desc) or origem_nao_federal(fonte_desc)
                if origem:
                    nao_federais[origem] += 1
                else:
                    compativeis += 1
                continue
            else:
                origem = origem_nao_federal(fonte_desc)
                if origem:
                    nao_federais[origem] += 1
                continue
        out.append(registro(
            ctx, cidade=cidade, ibge=ibge, sistema="Fiorilli SCPI", entidade=nome_ent or None,
            empenho=str(r.get("CODIGO") or "").strip() or None, data=cf.data_iso(r.get("DATAE")),
            fornecedor=cf.fornecedor_sem_cpf(r.get("NOMEFOR")),
            documento=cf.documento_mascarado(r.get("CPFFORMATADO"), r.get("NOMEFOR")),
            natureza=cf.natureza(r), empenhado=cf.valor(r.get("EMPENHADO")),
            liquidado=cf.valor(r.get("LIQUIDADO")), pago=cf.valor(r.get("PAGO")),
            descricao=desc, fonte_codigo=str(r.get("FONTE_STN") or "") or None,
            fonte_descricao=(r.get("FONTE_STNDESC") or r.get("DESCFONREC") or None),
            complemento=(str(r.get("COMP_EP") or "").strip() or str(r.get("FONCODIGO") or "").strip() or None),
            tipo=tipo, vinculo=vinculo))
    cobertura = {"cidade": cidade, "ibge": ibge, "sistema": "Fiorilli SCPI", "status": "ok",
                 "entidadesLidas": [n for n in entidades if not re.search(r"\bCAMARA\b", norm(n))],
                 "empenhosLidos": lidos, "registrosPonta": len(out),
                 "compativeisSemVinculo": compativeis,
                 "emendasNaoFederaisForaDoRecorte": dict(nao_federais)}
    return out, cobertura


# ───────────────────────── Betha (16 prefeituras) ─────────────────────────

def coleta_betha(ctx, cfg):
    import coletar_betha as cb
    cidade, ibge = cfg["cidade"], str(cfg["ibge"])
    assert ibge.startswith("50"), f"fora de MS: {cidade} {ibge}"
    b, _nome = cb.abrir(cfg)  # trava nome+IBGE do /api/portal
    cs = cb.consultas(b)
    cid, tit = cb.achar(cs, r"Emendas Parlamentares - Execução Orçamentária e Financeira", excluir=None)
    if not cid:
        return [], {"cidade": cidade, "ibge": ibge, "sistema": "Betha Cloud", "status": "nao_verificado",
                    "motivo": f"não verificado: o portal Betha não tem a consulta de execução de emendas "
                              f"parlamentares no menu (conferido em {_hoje_cg().strftime('%d/%m/%Y')}); "
                              "a listagem de empenhos da Betha não traz fonte de recurso"}
    regs, total = b.registros_filtro(cid, {})
    # Código completo da emenda: consulta de federais/consolidado traz
    # "Emenda N 202641810006 - ..." na forma de repasse; casa pelo número
    # curto só quando ele é único na consulta (sem inventar vínculo).
    codigo_por_numero = {}
    for padrao in (r"^Emendas Parlamentares Federais$", r"^Emendas Parlamentares - Consolidado$"):
        cid2, _ = cb.achar(cs, padrao, excluir=None)
        if not cid2:
            continue
        try:
            regs2, _ = b.registros_filtro(cid2, {})
        except Exception:
            continue
        for r in regs2:
            if norm(r.get("origem")) != "FEDERAL":
                continue
            codigos = re.findall(r"\b20\d{10}\b", str(r.get("formaRepasse") or ""))
            numero = str(r.get("numero") or "").strip()
            if codigos and numero:
                codigo_por_numero.setdefault(numero, set()).update(codigos)
    out, nao_federais = [], collections.Counter()
    for r in regs:
        origem = norm(r.get("origem"))
        if origem != "FEDERAL":
            if origem:
                nao_federais[origem.lower()] += 1
            continue
        numero = re.sub(r"_\d+$", "", str(r.get("numero") or "").strip())
        codigos = codigo_por_numero.get(numero) or set()
        codigo = next(iter(codigos)) if len(codigos) == 1 else (
            numero if re.fullmatch(r"20\d{10}", numero) else None)
        tipo_bruto = norm(r.get("tipo"))
        tipo = ("emenda individual" if "INDIVIDUA" in tipo_bruto else
                "emenda de bancada" if "BANCADA" in tipo_bruto else
                "emenda de comissão" if "COMISS" in tipo_bruto else
                "emenda parlamentar federal (tipo não declarado na fonte)")
        out.append(registro(
            ctx, cidade=cidade, ibge=ibge, sistema="Betha Cloud",
            entidade="consulta de execução de emendas do portal (entidade não separada na consulta)",
            empenho=None, data=None,
            fornecedor=cb.limpa_nome(r.get("favorecido")),
            documento=cb.documento(r.get("cpfCnpjFavorecido")),
            natureza=None, empenhado=cb.valor(r.get("valorEmpenhado")),
            liquidado=cb.valor(r.get("liquidado")), pago=cb.valor(r.get("pago")),
            descricao=cb.limpa_texto(r.get("objeto"), 220),
            fonte_codigo=None, fonte_descricao=None, complemento=None,
            tipo=tipo, vinculo=f"consulta Betha '{tit}', origem Federal declarada na fonte",
            codigo_emenda=codigo, objeto=str(r.get("objeto") or "")))
        previsto = cb.valor(r.get("valorPrevisto"))
        out[-1]["valorPrevisto"] = previsto
        if previsto is not None and (out[-1]["empenhado"] or 0) > max(previsto, 0) * 1.5 + 0.01:
            out[-1]["aviso"] = ("sinal de atenção, problema na fonte: empenhado muito acima do "
                                "valor previsto da emenda na mesma consulta; os dois valores "
                                "ficam como a fonte publica, sem ajuste")
    cobertura = {"cidade": cidade, "ibge": ibge, "sistema": "Betha Cloud",
                 "status": "ok" if out else "nao_verificado",
                 **({} if out else {"motivo": f"não verificado: a consulta de execução de emendas do "
                                              f"portal Betha só traz emendas municipais/estaduais "
                                              f"({total} registros, nenhum de origem Federal; conferido em "
                                              f"{_hoje_cg().strftime('%d/%m/%Y')}) e a listagem de empenhos "
                                              "da Betha não traz fonte de recurso — LAI pronta em "
                                              "docs/lai-emenda-ponta.md"}),
                 "consulta": tit, "registrosNaConsulta": total, "registrosPonta": len(out),
                 "emendasNaoFederaisForaDoRecorte": dict(nao_federais),
                 "nota": "registro por emenda/favorecido na consulta de execução (não é empenho "
                         "individual); valor previsto não entra, só empenhado/liquidado/pago"}
    return out, cobertura


# ───────────────────────── Quality (11 prefeituras) ─────────────────────────

def coleta_quality(ctx, cfg):
    import coletar_betha as cb
    import coletar_quality as cq
    cidade, ibge = cfg["cidade"], str(cfg["ibge"])
    assert ibge.startswith("50"), f"fora de MS: {cidade} {ibge}"
    q = cq.Quality(cfg["slug"])
    base = q.get(f"despesas/{cfg['slug']}")
    ent = base.get("entidade") or {}
    if norm(ent.get("cidade")) != norm(cidade) or (ent.get("uf") or "") != "MS":
        raise ValueError(f"entidade não confirmada na API Quality: {ent.get('nome')!r} "
                         f"({ent.get('cidade')}/{ent.get('uf')}) — nada lido")
    ugs = [u for u in base.get("unidadesGestoras") or []
           if str(u.get("codigo")) != "0" and not re.search(r"\bCAMARA\b", norm(u.get("nome")))]
    out, lidos, compativeis = [], 0, 0
    for ug in ugs:
        opcoes = q.get(f"despesas/{cfg['slug']}/pesquisa/opcoes", ano=ANO, unidadeGestora=ug["codigo"])
        fontes = {str(f.get("codigo")): f.get("descricao") for f in opcoes.get("fonte") or []}
        candidatas = [c for c in fontes if c in FONTES_CANDIDATAS_QUALITY
                      or "EMENDA" in norm(fontes[c])]
        for fonte in candidatas:
            regs = q.get(f"despesas/{cfg['slug']}/pesquisa", unidadeGestora=ug["codigo"],
                         dataInicial=f"{ANO}0101", dataFinal=f"{ANO}1231", fonte=fonte)
            if isinstance(regs, dict):
                regs = regs.get("itens") or regs.get("empenhos") or []
            lidos += len(regs)
            if fonte == FONTE_PIX:
                detalhes = [{}] * len(regs)  # a fonte 706 já declara a emenda Pix
            else:
                def detalhe(r, ug=ug):
                    try:
                        d = q.get(f"despesas/{cfg['slug']}/empenho", empenho=r.get("numeroEmpenho"),
                                  ano=ANO, entidadeCod=ug["codigo"])
                        return d if isinstance(d, dict) else {}
                    except Exception:
                        return {}
                with ThreadPoolExecutor(max_workers=8) as ex:
                    detalhes = list(ex.map(detalhe, regs))
            for r, d in zip(regs, detalhes):
                tipo, vinculo = classifica_fonte(
                    d.get("fonteRecursos") or fonte, fontes.get(fonte) or "",
                    complemento_texto=str(d.get("detalhamentoFonte") or ""))
                desc = cb.limpa_texto(d.get("historico"), 220)
                if not tipo and vinculo and vinculo.startswith("nao_federal"):
                    compativeis += 0
                    continue
                if not tipo:
                    cod = ctx.codigo_na_descricao(desc or "")
                    if cod:
                        tipo, vinculo = ("emenda parlamentar federal (código na descrição)",
                                         "código da emenda na descrição do empenho")
                    elif desc and re.search(r"\bEMENDA\b", desc, re.I):
                        compativeis += 1
                        continue
                    else:
                        continue
                m = re.match(r"(\d{2})/(\d{2})/(\d{4})", r.get("data") or "")
                out.append(registro(
                    ctx, cidade=cidade, ibge=ibge, sistema="Quality Sistemas",
                    entidade=ug.get("nome"), empenho=r.get("numeroEmpenho"),
                    data=f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None,
                    fornecedor=cb.limpa_nome(r.get("credor")),
                    documento=cb.documento(r.get("cpfCnpj")),
                    natureza=cq.natureza6(d.get("naturezaDespesa")),
                    empenhado=cb.valor(r.get("empenhado")), liquidado=cb.valor(r.get("liquidado")),
                    pago=cb.valor(r.get("pago")), descricao=desc,
                    fonte_codigo=str(d.get("fonteRecursos") or fonte).split(" - ")[0].strip(),
                    fonte_descricao=fontes.get(fonte),
                    complemento=(str(d.get("detalhamentoFonte") or "").strip() or None),
                    tipo=tipo, vinculo=vinculo))
    cobertura = {"cidade": cidade, "ibge": ibge, "sistema": "Quality Sistemas", "status": "ok",
                 "entidadesLidas": [u.get("nome") for u in ugs], "empenhosLidos": lidos,
                 "registrosPonta": len(out), "compativeisSemVinculo": compativeis,
                 "nota": "lidos os empenhos das fontes candidatas (706 Pix; 570/600/601/631/660/665/700 "
                         "com o detalhamento da fonte no detalhe de cada empenho)"}
    return out, cobertura


# ───────────────────────── Elotech (Naviraí) ─────────────────────────

def coleta_elotech(ctx, cfg):
    import coletar_betha as cb
    import coletar_elotech as ce
    cidade, ibge = cfg["cidade"], str(cfg["ibge"])
    assert ibge.startswith("50"), f"fora de MS: {cidade} {ibge}"
    e = ce.Elotech(cfg)  # trava nome/cidade/UF na lista de entidades
    entidades = [x for x in e.todas
                 if norm(x.get("cidade")) == norm(cidade) and (x.get("uf") or "") == "MS"
                 and not re.search(r"\bCAMARA\b", norm(x.get("nome")))]
    out, lidos, compativeis = [], 0, 0
    for ent in entidades:
        regs, pagina = [], 0
        while True:
            r = e.s.get(e.base + "/empenhos/lista",
                        params={"search": f"id.entidade=={ent['id']} and id.exercicio=={ANO}",
                                "page": pagina, "size": 500}, timeout=120)
            r.raise_for_status()
            j = r.json()
            lote = j.get("content") or []
            regs += lote
            if len(regs) >= (j.get("totalElements") or 0) or not lote:
                break
            pagina += 1
        lidos += len(regs)
        for r in regs:
            fonte = str(r.get("fonteRecurso") or "")
            fonte_codigo, _, fonte_desc = fonte.partition(" - ")
            tipo, vinculo = classifica_fonte(fonte_codigo, fonte_desc)
            desc = cb.limpa_texto(r.get("historico"), 220)
            if not tipo and vinculo and vinculo.startswith("nao_federal"):
                continue
            if not tipo:
                cod = ctx.codigo_na_descricao(desc or "")
                if cod:
                    tipo, vinculo = ("emenda parlamentar federal (código na descrição)",
                                     "código da emenda na descrição do empenho")
                elif desc and re.search(r"\bEMENDA\b", desc, re.I):
                    compativeis += 1
                    continue
                else:
                    continue
            nome, doc = ce.fornecedor(r)
            out.append(registro(
                ctx, cidade=cidade, ibge=ibge, sistema="Elotech", entidade=ent.get("nome"),
                empenho=r.get("empenho"), data=(r.get("data") or "")[:10] or None,
                fornecedor=nome, documento=doc, natureza=None,
                empenhado=round((cb.valor(r.get("valorEmpenhado")) or 0)
                                - (cb.valor(r.get("valorAnulado")) or 0), 2),
                liquidado=cb.valor(r.get("valorLiquidado")), pago=cb.valor(r.get("valorPago")),
                descricao=desc, fonte_codigo=fonte_codigo or None,
                fonte_descricao=fonte_desc or None, complemento=None,
                tipo=tipo, vinculo=vinculo))
    cobertura = {"cidade": cidade, "ibge": ibge, "sistema": "Elotech", "status": "ok",
                 "entidadesLidas": [x.get("nome") for x in entidades], "empenhosLidos": lidos,
                 "registrosPonta": len(out), "compativeisSemVinculo": compativeis}
    return out, cobertura


# ───────────────────────── Ágili (4 prefeituras) ─────────────────────────

def coleta_agili(ctx, cfg):
    import coletar_agili as ca
    import coletar_betha as cb
    cidade, ibge = cfg["cidade"], str(cfg["ibge"])
    assert ibge.startswith("50"), f"fora de MS: {cidade} {ibge}"
    a = ca.Agili(cfg)  # trava nome/cidade/UF + IBGE 50
    regs = a.empenhos()
    out, compativeis = [], 0
    for r in regs:
        fonte = str(r.get("fonteRecurso") or "")
        fonte_codigo, _, fonte_desc = fonte.partition(" - ")
        tipo, vinculo = classifica_fonte(fonte_codigo, fonte_desc)
        desc = cb.limpa_texto(r.get("historico"), 220)
        if not tipo and vinculo and vinculo.startswith("nao_federal"):
            continue
        if not tipo:
            cod = ctx.codigo_na_descricao(desc or "")
            if cod:
                tipo, vinculo = ("emenda parlamentar federal (código na descrição)",
                                 "código da emenda na descrição do empenho")
            elif desc and re.search(r"\bEMENDA\b", desc, re.I):
                compativeis += 1
                continue
            else:
                continue
        entidade = re.sub(r"^\d+\s*-\s*", "", str(r.get("orgao") or r.get("unidadeGestora") or "")).strip()
        out.append(registro(
            ctx, cidade=cidade, ibge=ibge, sistema="Ágili", entidade=entidade or None,
            empenho=str(r.get("numeroAno") or "").split("/")[0] or None,
            data=(r.get("dataEmpenho") or "")[:10] or None,
            fornecedor=cb.limpa_nome(r.get("nomeFavorecido")),
            documento=cb.documento(r.get("cpfcnpjFavorecido")),
            natureza=ca.natureza(r), empenhado=cb.valor(r.get("empenhado")),
            liquidado=cb.valor(r.get("liquidado")), pago=cb.valor(r.get("pago")),
            descricao=desc, fonte_codigo=fonte_codigo or None,
            fonte_descricao=fonte_desc or None, complemento=None,
            tipo=tipo, vinculo=vinculo))
    cobertura = {"cidade": cidade, "ibge": ibge, "sistema": "Ágili", "status": "ok",
                 "entidadesLidas": sorted({re.sub(r"^\d+\s*-\s*", "", str(r.get("orgao") or "")).strip()
                                           for r in regs if r.get("orgao")}),
                 "empenhosLidos": len(regs), "registrosPonta": len(out),
                 "compativeisSemVinculo": compativeis,
                 "nota": "a consulta traz todos os órgãos/fundos da unidade gestora; o órgão de "
                         "cada empenho separa o fundo sem dupla contagem"}
    return out, cobertura


# ───────────────────────── Megasoft (2 prefeituras) ─────────────────────────

def coleta_megasoft(ctx, cfg):
    import coletar_betha as cb
    import coletar_megasoft as cm
    cidade, ibge = cfg["cidade"], str(cfg["ibge"])
    assert ibge.startswith("50"), f"fora de MS: {cidade} {ibge}"
    m, _titulo = cm.abrir(cfg)  # trava título/cidade/UF
    regs, pagina = [], 1
    while True:
        r = m.s.get(m.base + "/api/receitas-e-despesas/empenho/paginado",
                    params={"dataInicial": f"01/01/{ANO}", "dataFinal": f"31/12/{ANO}",
                            "pagina": pagina, "tamanhoDaPagina": 500}, timeout=90)
        r.raise_for_status()
        j = r.json()
        lote = j.get("registros") or []
        regs += lote
        if len(regs) >= (j.get("total") or 0) or not lote:
            break
        pagina += 1
    campos_fonte = sorted({k for r in regs[:50] for k in r
                           if re.search(r"fonte|recurso|destin|vincul|emenda", k, re.I)})
    out, compativeis = [], 0
    for r in regs:
        if cb.entidade_e_camara(cm.orgao_de(r), cidade):
            continue
        fonte_texto = " ".join(str(r.get(k) or "") for k in campos_fonte)
        tipo, vinculo = classifica_fonte(fonte_texto, fonte_texto)
        desc = cb.limpa_texto(r.get("historico"), 220)
        if not tipo and vinculo and vinculo.startswith("nao_federal"):
            continue
        if not tipo:
            cod = ctx.codigo_na_descricao(desc or "")
            if cod:
                tipo, vinculo = ("emenda parlamentar federal (código na descrição)",
                                 "código da emenda na descrição do empenho")
            elif desc and re.search(r"\bEMENDA\b", desc, re.I):
                compativeis += 1
                continue
            else:
                continue
        item = cm.item_prefeitura(r)
        out.append(registro(
            ctx, cidade=cidade, ibge=ibge, sistema="Megasoft", entidade=cm.orgao_de(r),
            empenho=item["empenho"], data=item["data"], fornecedor=item["fornecedor"],
            documento=item["documento"], natureza=item["natureza"],
            empenhado=item["empenhado"], liquidado=item["liquidado"], pago=item["pago"],
            descricao=desc, fonte_codigo=fonte_texto or None, fonte_descricao=None,
            complemento=None, tipo=tipo, vinculo=vinculo))
    cobertura = {"cidade": cidade, "ibge": ibge, "sistema": "Megasoft", "status": "ok",
                 "entidadesLidas": sorted({cm.orgao_de(r) for r in regs}),
                 "empenhosLidos": len(regs), "registrosPonta": len(out),
                 "compativeisSemVinculo": compativeis, "camposFonteNaFonte": campos_fonte}
    if not campos_fonte:
        cobertura["nota"] = ("a listagem de empenhos do Megasoft não traz campo de fonte de recurso; "
                             "só fecha o empenho cuja descrição traz o código da emenda")
    return out, cobertura


# ───────────────────────── Transferegov — Emendas Pix ─────────────────────────

TRANSFEREGOV = "https://api-publica.transferegov.gestao.gov.br/especiais"


def _tg_get(caminho, **params):
    for tentativa in range(3):
        try:
            r = requests.get(TRANSFEREGOV + caminho, params=params, timeout=60,
                             headers={"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)"})
            r.raise_for_status()
            return r.json()
        except Exception:
            if tentativa == 2:
                raise
            time.sleep(3 * (tentativa + 1))


def _tg_todos(caminho, **params):
    out, pagina = [], 1
    while True:
        j = _tg_get(caminho, pagina=pagina, tamanho_da_pagina=200, **params)
        out += j.get("data") or []
        if pagina >= (j.get("total_pages") or 1):
            return out
        pagina += 1


def coleta_transferegov(municipios_ms):
    """Planos de ação/trabalho das Transferências Especiais (Pix) de MS.

    Beneficiário filtrado por UF=MS na própria API antes de qualquer outra
    leitura; município casado pelo nome normalizado com a lista IBGE 50 do
    site (o Estado entra rotulado à parte). Conta bancária/e-mail não gravados."""
    beneficiarios = _tg_todos("/beneficiarios-especiais", uf_beneficiario="MS")
    por_nome = {norm(m["cidade"]): m for m in municipios_ms}

    def planos_de(b):
        return b, _tg_todos("/planos-acao-especiais", ano_plano_acao=ANO,
                            id_beneficiario=b["id_beneficiario"])

    planos = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for b, ps in ex.map(planos_de, beneficiarios):
            nome = re.sub(r"^MUNICIPIO DE ", "", norm(b.get("nome_beneficiario")))
            mun = por_nome.get(nome)
            for p in ps:
                planos.append((b, mun, p))

    def detalhe(item):
        b, mun, p = item
        pid = p["id_plano_acao"]
        trabalho = _tg_todos("/planos-trabalho-especiais", id_plano_acao=pid)
        executores = _tg_todos("/executores-especiais", id_plano_acao=pid)
        empenhos = _tg_todos("/empenhos-especiais", id_plano_acao=pid)
        return b, mun, p, trabalho, executores, empenhos

    out = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for b, mun, p, trabalho, executores, empenhos in ex.map(detalhe, planos):
            pt = trabalho[0] if trabalho else {}
            out.append({
                "cidade": mun["cidade"] if mun else None,
                "ibge": str(mun["ibge"]) if mun else None,
                "beneficiario": b.get("nome_beneficiario"),
                "beneficiarioCnpj": re.sub(r"\D", "", str(b.get("cnpj_beneficiario") or "")) or None,
                "planoAcao": p.get("codigo_plano_acao"), "idPlanoAcao": p.get("id_plano_acao"),
                "autor": p.get("nome_parlamentar_emenda_plano_acao"),
                "codigoEmenda": str(p.get("numero_emenda_parlamentar_plano_acao") or "") or None,
                "objeto": p.get("nome_objeto"),
                "detalhamentoObjeto": (p.get("detalhamento_objeto") or "")[:300] or None,
                "area": p.get("codigo_descricao_areas_politicas_publicas_plano_acao"),
                "categoria": p.get("categoria_despesa_plano_acao"),
                "valorCusteio": p.get("valor_custeio_plano_acao"),
                "valorInvestimento": p.get("valor_investimento_plano_acao"),
                "valorTotal": round((p.get("valor_custeio_plano_acao") or 0)
                                    + (p.get("valor_investimento_plano_acao") or 0), 2),
                "situacaoPlanoAcao": p.get("situacao_plano_acao"),
                "dataAceite": p.get("data_aceite_plano_acao"),
                "planoTrabalho": {
                    "situacao": pt.get("situacao_plano_trabalho"),
                    "inicioExecucao": pt.get("data_inicio_execucao_plano_trabalho"),
                    "fimExecucao": pt.get("data_fim_execucao_plano_trabalho"),
                    "prazoMeses": pt.get("prazo_execucao_meses_plano_trabalho"),
                } if trabalho else None,
                "executores": [{
                    "nome": x.get("nome_executor"),
                    "cnpj": re.sub(r"\D", "", str(x.get("cnpj_executor") or "")) or None,
                    "objeto": (x.get("objeto_executor") or "")[:300] or None,
                    "valorCusteio": x.get("vl_custeio_executor"),
                    "valorInvestimento": x.get("vl_investimento_executor"),
                } for x in executores],
                "empenhosFederais": [{
                    "numero": x.get("numero_empenho"), "data": x.get("data_emissao_empenho"),
                    "valor": x.get("valor_empenho"), "situacao": x.get("descricao_situacao_empenho"),
                } for x in empenhos],
                "empenhadoFederal": round(sum(x.get("valor_empenho") or 0 for x in empenhos), 2),
            })
    out.sort(key=lambda x: -x["valorTotal"])
    return {
        "fonte": TRANSFEREGOV + " (API pública de Transferências Especiais do Transferegov)",
        "ano": ANO, "beneficiariosMS": len(beneficiarios), "planos": len(out),
        "municipiosComPlano": len({x["cidade"] for x in out if x["cidade"]}),
        "valorTotal": round(sum(x["valorTotal"] for x in out), 2),
        "empenhadoFederal": round(sum(x["empenhadoFederal"] for x in out), 2),
        "semPlanoTrabalho": sum(1 for x in out if not x["planoTrabalho"]),
        "porSituacaoPlanoTrabalho": dict(collections.Counter(
            (x["planoTrabalho"] or {}).get("situacao") or "sem plano de trabalho publicado" for x in out)),
        "lista": out,
        "nota": "Plano de ação/trabalho da Emenda Pix como o município declarou no Transferegov: "
                "autor, objeto, valor e executor são os da fonte; a execução no município "
                "(empresa contratada e entrega) fecha no empenho municipal de fonte 706, quando "
                "o portal publica. Conta bancária e e-mail da API não são gravados.",
    }


# ───────────────────────── orquestração ─────────────────────────

def tarefas(filtro=None):
    """(coletor, cfg) de todas as prefeituras coletadas, só IBGE 50."""
    out = []
    fiorilli = json.load(open(RAIZ / "config/prefeituras_ms.json", encoding="utf-8"))["prefeituras"]
    out += [(coleta_fiorilli, c) for c in fiorilli]
    for arq, coletor in (("betha_portais.json", coleta_betha), ("quality_portais.json", coleta_quality),
                         ("megasoft_portais.json", coleta_megasoft), ("elotech_portais.json", coleta_elotech),
                         ("agili_portais.json", coleta_agili)):
        cfgs = json.load(open(RAIZ / "config" / arq, encoding="utf-8"))["portais"]
        out += [(coletor, c) for c in cfgs if c["tipo"] == "prefeitura" and c.get("coletar")]
    out = [(f, c) for f, c in out if str(c["ibge"]).startswith("50")]
    if filtro:
        out = [(f, c) for f, c in out if norm(c["cidade"]) in filtro]
    return out


def municipios_ms():
    """79 municípios de MS (nome+IBGE) das configs e da camada básica."""
    vistos = {}
    for _f, c in tarefas():
        vistos[str(c["ibge"])] = {"cidade": c["cidade"], "ibge": str(c["ibge"])}
    try:
        base = json.load(open(DADOS / "camada_basica.json", encoding="utf-8"))["municipios"]
        for ibge, m in base.items():
            if str(ibge).startswith("50"):
                vistos.setdefault(str(ibge), {"cidade": m["cidade"], "ibge": str(ibge)})
    except Exception:
        pass
    return sorted(vistos.values(), key=lambda x: x["cidade"])


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    sem_tg = "--sem-transferegov" in argv
    filtro = {norm(a) for a in argv if not a.startswith("--")} or None
    ctx = Contexto()
    anterior = {}
    if SAIDA.exists():
        try:
            anterior = json.load(open(SAIDA, encoding="utf-8"))
        except Exception:
            anterior = {}
    ant_cobertura = {c["cidade"]: c for c in anterior.get("cobertura") or []}
    ant_registros = collections.defaultdict(list)
    for r in anterior.get("registros") or []:
        ant_registros[r["cidade"]].append(r)

    # 23/12/2026: o passo tem 25 min no workflow e morria no limite sem gravar nada (cidades já lidas perdidas, base
    # prefeituras-ms marcada como falha duas coletas seguidas). Passado o prazo, as cidades que faltam ficam com o dado
    # anterior, marcado, e o arquivo é gravado.
    prazo = time.monotonic() + float(os.environ.get("PONTA_PRAZO_MIN", "15")) * 60

    def trabalho(item):
        coletor, cfg = item
        if time.monotonic() > prazo:
            return cfg["cidade"], None, {
                "cidade": cfg["cidade"], "ibge": str(cfg["ibge"]),
                "sistema": coletor.__name__.replace("coleta_", "").title(),
                "status": "nao_verificado",
                "motivo": f"não coletado nesta rodada: prazo da coleta esgotado em "
                          f"{_hoje_cg().strftime('%d/%m/%Y')} — vale o dado anterior, se houver"}
        try:
            regs, cobertura = coletor(ctx, cfg)
            return cfg["cidade"], regs, cobertura
        except Exception as e:
            return cfg["cidade"], None, {
                "cidade": cfg["cidade"], "ibge": str(cfg["ibge"]),
                "sistema": coletor.__name__.replace("coleta_", "").title(),
                "status": "nao_verificado",
                "motivo": f"não verificado: o portal não respondeu nesta coleta "
                          f"({type(e).__name__}: {str(e)[:140]}; tentativa em "
                          f"{_hoje_cg().strftime('%d/%m/%Y')}) — vale o dado anterior, se houver"}

    lista = tarefas(filtro)
    registros, cobertura = [], []
    # corte firme (23/12/2026): passado o prazo + 5 min, não espera cidade ainda em andamento (vale o dado anterior)
    from concurrent.futures import as_completed, TimeoutError as _Tempo
    ex = ThreadPoolExecutor(max_workers=PARALELO)
    futuros = {ex.submit(trabalho, it): it for it in lista}
    resultados = []
    try:
        for f in as_completed(futuros, timeout=max(1.0, prazo + 300 - time.monotonic())):
            resultados.append(f.result())
    except _Tempo:
        for f, (coletor, cfg) in futuros.items():
            if not f.done():
                resultados.append((cfg["cidade"], None, {
                    "cidade": cfg["cidade"], "ibge": str(cfg["ibge"]),
                    "sistema": coletor.__name__.replace("coleta_", "").title(), "status": "nao_verificado",
                    "motivo": f"não coletado nesta rodada: o portal ainda respondia quando o prazo da coleta acabou "
                              f"({_hoje_cg().strftime('%d/%m/%Y')}) — vale o dado anterior, se houver"}))
        log("⚠️ corte firme do prazo: cidades em andamento ficam com o dado anterior")
    ex.shutdown(wait=False, cancel_futures=True)
    if True:
        for cidade, regs, cob in resultados:
            if regs is None and cidade in ant_registros:
                regs = ant_registros[cidade]
                cob = {**cob, "registrosPonta": len(regs), "dadoAnteriorMantido": True,
                       "coletadoEmAnterior": (ant_cobertura.get(cidade) or {}).get("coletadoEm")}
            cob["coletadoEm"] = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
            registros += regs or []
            cobertura.append(cob)
            log(f"{cidade} ({cob['sistema']}): {cob['status']} — {cob.get('registrosPonta', 0)} registros da ponta"
                + (f" — {cob.get('motivo', '')[:110]}" if cob["status"] != "ok" else ""))
    if filtro:  # rodada parcial não apaga o resto
        feitas = {c["cidade"] for c in cobertura}
        registros += [r for r in anterior.get("registros") or [] if r["cidade"] not in feitas]
        cobertura += [c for c in anterior.get("cobertura") or [] if c["cidade"] not in feitas]
    registros, duplicados = dedup(registros)
    registros.sort(key=lambda r: (-(r["pago"] or 0), -(r["empenhado"] or 0)))
    cobertura.sort(key=lambda c: c["cidade"])

    transferegov = anterior.get("transferegovPix")
    if not sem_tg and not filtro and time.monotonic() > prazo:
        log("⚠️ prazo da coleta esgotado: Transferegov Pix fica com o dado anterior nesta rodada")
    elif not sem_tg and not filtro:
        try:
            transferegov = coleta_transferegov(municipios_ms())
            log(f"Transferegov Pix: {transferegov['planos']} planos de MS, "
                f"R$ {transferegov['valorTotal']:,.2f}")
        except Exception as e:
            log(f"⚠️ Transferegov não respondeu ({type(e).__name__}: {str(e)[:140]}) — anterior mantido")

    por_sistema, por_tipo, por_cidade = {}, {}, {}
    for r in registros:
        for chave, destino in ((r["sistema"], por_sistema), (r["tipoEmenda"], por_tipo),
                               (r["cidade"], por_cidade)):
            d = destino.setdefault(chave, {"registros": 0, "empenhado": 0.0, "pago": 0.0})
            d["registros"] += 1
            d["empenhado"] = round(d["empenhado"] + r["empenhado"], 2)
            d["pago"] = round(d["pago"] + r["pago"], 2)
    fundos = [r for r in registros if e_fundo(r["entidade"])]
    saida = {
        "ano": ANO, "geradoEm": _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S"),
        "metodo": "vínculo só declarado pela fonte: complemento/fonte de recurso de emenda no "
                  "empenho (principal e fundos), código de 12 dígitos casado na CGU, consulta "
                  "Betha de origem Federal e plano Pix do Transferegov; nenhum vínculo por "
                  "CNPJ/nome sozinho; Câmara fora; sem dupla contagem (cada empenho numa "
                  "entidade só, recorte fora dos totais da prefeitura)",
        "totais": {
            "registros": len(registros),
            "empenhado": round(sum(r["empenhado"] for r in registros), 2),
            "liquidado": round(sum(r["liquidado"] for r in registros), 2),
            "pago": round(sum(r["pago"] for r in registros), 2),
            "cidadesComRegistro": len(por_cidade),
            "comCodigoEmenda": sum(1 for r in registros if r["codigoEmenda"]),
            "comAutorIdentificado": sum(1 for r in registros if r["autor"]),
            "emFundos": {"registros": len(fundos),
                         "empenhado": round(sum(r["empenhado"] for r in fundos), 2),
                         "pago": round(sum(r["pago"] for r in fundos), 2)},
            "duplicadosExatosNaFonte": duplicados,
            "compativeisSemVinculo": sum(c.get("compativeisSemVinculo") or 0 for c in cobertura),
            "notaDivergenciaCgu": "o pago da ponta é o empenho municipal de 2026 cuja fonte declara "
                                  "emenda (inclui fonte de exercício anterior); o total da CGU é o "
                                  "pagamento federal no ano ao município/fundo. Os dois não reconciliam "
                                  "cidade a cidade e a diferença fica visível, sem ajuste",
            "porSistema": por_sistema, "porTipo": por_tipo,
            "porCidade": [{"cidade": c, **v} for c, v in
                          sorted(por_cidade.items(), key=lambda kv: -kv[1]["pago"])],
        },
        "cobertura": cobertura,
        "registros": registros,
        "transferegovPix": transferegov,
    }
    SAIDA.write_text(json.dumps(saida, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    t = saida["totais"]
    log(f"✅ emendas_ponta.json: {t['registros']} registros, R$ {t['empenhado']:,.2f} empenhados, "
        f"R$ {t['pago']:,.2f} pagos, {t['comCodigoEmenda']} com código, "
        f"{sum(1 for c in cobertura if c['status'] == 'ok')}/{len(cobertura)} cidades ok")
    return saida


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)  # 23/12/2026: não espera thread de portal ainda pendurada depois do corte firme (o arquivo já foi gravado)
