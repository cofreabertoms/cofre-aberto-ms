#!/usr/bin/env python3
"""Cofre Aberto MS — coletor Quality Sistemas (câmaras; expansão do interior, 14/12/2026).

API pública em web.qualitysistemas.com.br/api/v1, com a sessão pública da página do portal
(sem login; sem a visita prévia a API devolve 403). Entidade confirmada pelo nome, cidade e
UF que a própria API devolve antes de qualquer leitura. Só dados públicos.

Câmara: empenhos do ano um a um (pesquisa) + natureza completa no detalhe de cada empenho,
folha do mês mais recente completo (subsídio de vereador; demais só em totais por cargo),
diárias por vereador confirmado pelo TSE 2024 (demais somadas sem nome) e contratos do ano
filtrados pela unidade gestora da câmara. CPF vem completo na pesquisa de despesas: é
filtrado/mascarado na coleta, antes de gravar, como no Fiorilli e no Betha.

Uso: python3 scripts/coletar_quality.py camara "Terenos" [...]
"""
import json, re, sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import coletar_betha as cb  # noqa: E402  (limpeza de CPF/nomes, trava TSE, gravação no mesmo esquema)
import vereadores_tse as vtse  # noqa: E402
import primeiro_escalao as pe  # noqa: E402
from coletar_betha import (ANO, ELEMENTO, ELEMENTOS_SEM_DESCRICAO, MESES, _agora_local_cg,  # noqa: E402
                           anterior, documento, entidade_e_camara, gravar, limpa_nome, limpa_texto,
                           log, norm, valor)

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "quality_portais.json"
BASE = "https://web.qualitysistemas.com.br"


class Quality:
    def __init__(self, slug):
        self.slug = slug
        self._local = __import__("threading").local()

    @property
    def s(self):
        # uma sessão pública por thread (o detalhe de cada empenho vai em paralelo)
        if not hasattr(self._local, "sessao"):
            s = requests.Session()
            s.headers["User-Agent"] = "Mozilla/5.0 (CofreAbertoMS)"
            # sessão pública da página do portal (sem login); sem isso a API devolve 403
            s.get(f"{BASE}/portal/transparencia_publica/{self.slug}", timeout=30)
            self._local.sessao = s
        return self._local.sessao

    def get(self, rota, **params):
        r = self.s.get(f"{BASE}/api/v1/{rota}", params=params or None, timeout=60)
        r.raise_for_status()
        return r.json()


def portais(tipo=None, cidade=None):
    cfg = json.load(open(CONFIG, encoding="utf-8"))["portais"]
    return [p for p in cfg if (not tipo or p["tipo"] == tipo)
            and (not cidade or norm(p["cidade"]) == norm(cidade))]


def abrir(cfg):
    """Trava de entidade: nome, cidade e UF da API têm de ser os do cadastro confirmado."""
    q = Quality(cfg["slug"])
    base = q.get(f"despesas/{cfg['slug']}")
    ent = base.get("entidade") or {}
    if norm(ent.get("cidade")) != norm(cfg["cidade"]) or (ent.get("uf") or "") != "MS" \
            or not entidade_e_camara(ent.get("nome") or "", cfg["cidade"]):
        raise ValueError(f"entidade não confirmada na API Quality: {ent.get('nome')!r} "
                         f"({ent.get('cidade')}/{ent.get('uf')}) — nada lido")
    ugs = [u for u in base.get("unidadesGestoras") or []
           if entidade_e_camara(u.get("nome") or "", cfg["cidade"])]
    if len(ugs) != 1:
        raise ValueError(f"unidade gestora da câmara não confirmada ({len(ugs)} candidatas) — nada gravado")
    return q, ugs[0]["codigo"]


def natureza6(texto):
    """'3.3.90.39.00.00 - Outros Serviços...' -> '339039'."""
    m = re.match(r"\s*(\d)\.(\d)\.(\d{2})\.(\d{2})", texto or "")
    return "".join(m.groups()) if m else None


def coletar_camara(cfg):
    cidade = cfg["cidade"]
    log(f"Coletando Câmara Municipal de {cidade} (Quality Sistemas)…")
    q, ug = abrir(cfg)
    avisos, nao_verificado = [], {}
    slug = cfg["slug"]

    # empenhos do ano (pesquisa) + natureza completa no detalhe, um a um
    regs = q.get(f"despesas/{slug}/pesquisa", unidadeGestora=ug,
                 dataInicial=f"{ANO}0101", dataFinal=f"{ANO}1231")
    if isinstance(regs, dict):
        regs = regs.get("itens") or regs.get("empenhos") or []
    if not regs:
        # 14/12/2026 (dono): câmara com portal confirmado, folha e contratos vivos, mas a
        # pesquisa de despesas devolve 0 empenhos (Angélica, Aparecida do Taboado, Dois
        # Irmãos do Buriti, Miranda, Porto Murtinho): publica o que há, com as despesas
        # "não verificado" e o motivo. Se já houve coleta com empenhos, a trava de queda
        # abaixo continua valendo — fonte que regrede não apaga o dado anterior.
        ant_inst = (anterior("camara", cidade).get("despesasInstitucionais") or {})
        if ant_inst.get("totalNotas"):
            raise ValueError(f"a fonte devolveu 0 empenhos, menos que os "
                             f"{ant_inst['totalNotas']} da coleta anterior — dado anterior mantido")
        nao_verificado["despesas"] = (
            f"não verificado: a consulta de despesas do portal da câmara devolveu nenhum "
            f"empenho de {ANO} (conferido em {_agora_local_cg().strftime('%d/%m/%Y')}), "
            "embora a folha de pagamento e os contratos do mesmo portal estejam publicados; "
            "as despesas da câmara não são publicadas separadamente nesta consulta"
            + (f"; {cfg['notaDespesas']}" if cfg.get("notaDespesas") else "")
            + " — quem quiser os empenhos pode pedir à câmara pela Lei de Acesso à Informação (e-SIC)")
    # trava de queda: fonte que regrede (Terenos perdeu set-nov/2026 durante 14/12/2026) não
    # sobrescreve a coleta anterior mais completa
    ant_inst = (anterior("camara", cidade).get("despesasInstitucionais") or {})
    if ant_inst.get("totalNotas") and len(regs) < ant_inst["totalNotas"]:
        raise ValueError(f"a fonte devolveu {len(regs)} empenhos, menos que os "
                         f"{ant_inst['totalNotas']} da coleta anterior — dado anterior mantido")
    meses = sorted({(r.get("data") or "")[3:5] for r in regs if r.get("data")})
    if meses and meses[-1] < f"{_agora_local_cg().month:02d}":
        avisos.append(f"a fonte só publica empenhos até {meses[-1]}/{ANO} nesta coleta "
                      "(meses seguintes sem empenho na consulta de despesas)")

    # natureza de cada empenho: a pesquisa filtrada por elemento diz o elemento de todos;
    # o detalhe (lento no servidor) só é pedido para os elementos cuja natureza varia
    # (13 obrigações patronais: 3.1.90.13 × 3.1.91.13; 92/94 exercícios anteriores) e para
    # uma amostra de cada outro elemento, que fixa a natureza completa daquele elemento.
    opcoes = q.get(f"despesas/{slug}/pesquisa/opcoes", ano=ANO, unidadeGestora=ug) if regs else {}
    elemento_de = {}

    def _por_elemento(op):
        try:
            regs_el = q.get(f"despesas/{slug}/pesquisa", unidadeGestora=ug,
                            dataInicial=f"{ANO}0101", dataFinal=f"{ANO}1231", elemento=op["codigo"])
        except Exception:
            regs_el = []
        return op, regs_el if isinstance(regs_el, list) else []

    with ThreadPoolExecutor(max_workers=4) as ex:
        for op, regs_el in ex.map(_por_elemento, opcoes.get("elemento") or []):
            for r in regs_el:
                elemento_de[str(r.get("numeroEmpenho"))] = str(op["codigo"]).zfill(2)

    ant_desp = {str(x.get("empenho")): x
                for x in (anterior("camara", cidade).get("despesasInstitucionais") or {}).get("despesas") or []
                if x.get("natureza")}

    def detalhe(r):
        cache = ant_desp.get(str(r.get("numeroEmpenho")))
        if cache and abs((cache.get("empenhado") or 0) - (valor(r.get("empenhado")) or 0)) < 0.005:
            nat = cache["natureza"]
            return {"naturezaDespesa": f"{nat[0]}.{nat[1]}.{nat[2:4]}.{nat[4:6]}.00.00",
                    "historico": cache.get("descricao")}
        try:
            d = q.get(f"despesas/{slug}/empenho", empenho=r.get("numeroEmpenho"),
                      ano=ANO, entidadeCod=ug)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    precisa_detalhe, amostras = [], {}
    for i, r in enumerate(regs):
        el = elemento_de.get(str(r.get("numeroEmpenho")))
        # natureza varia por credor nos elementos 13/92/94 (ex.: INSS 3.1.90.13 × previdência
        # própria 3.1.91.13): detalhe de uma amostra por (elemento, credor)
        chave = (el, norm(r.get("credor"))) if el in ("13", "92", "94") else el
        if el is None or chave not in amostras:
            amostras[chave] = i
            precisa_detalhe.append(i)
    detalhes = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        for i, d in zip(precisa_detalhe, ex.map(detalhe, [regs[i] for i in precisa_detalhe])):
            detalhes[i] = d
    import time
    for rodada in range(2):
        faltam = [i for i in precisa_detalhe if not detalhes[i].get("naturezaDespesa")]
        if not faltam:
            break
        time.sleep(5 * (rodada + 1))
        for i in faltam:
            detalhes[i] = detalhe(regs[i])
    natureza_da_chave = {}
    for chave, i in amostras.items():
        nat = natureza6(detalhes[i].get("naturezaDespesa"))
        if nat:
            natureza_da_chave[chave] = nat
    def _nat(r):
        el = elemento_de.get(str(r.get("numeroEmpenho")))
        chave = (el, norm(r.get("credor"))) if el in ("13", "92", "94") else el
        n = natureza_da_chave.get(chave)
        return f"{n[0]}.{n[1]}.{n[2:4]}.{n[4:6]}.00.00" if n else None
    detalhes = [detalhes.get(i) or {"naturezaDespesa": _nat(r)} for i, r in enumerate(regs)]
    despesas, sem_natureza = [], 0
    for r, d in zip(regs, detalhes):
        nat = natureza6(d.get("naturezaDespesa"))
        if not nat:
            sem_natureza += 1
        el = nat[4:6] if nat else None
        pago, empenhado = valor(r.get("pago")), valor(r.get("empenhado"))
        data = r.get("data") or ""
        m = re.match(r"(\d{2})/(\d{2})/(\d{4})", data)
        despesas.append({
            "data": f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None,
            "fornecedor": limpa_nome(r.get("credor")),
            "cnpj": documento(r.get("cpfCnpj")),
            "categoria": ELEMENTO.get(el, f"Elemento {el}" if el else "Outros"),
            "valor": pago if pago else empenhado,
            "descricao": None if el in ELEMENTOS_SEM_DESCRICAO else limpa_texto(d.get("historico")),
            "empenho": str(r.get("numeroEmpenho") or "") or None,
            "elemento": el, "natureza": nat, "pago": pago, "empenhado": empenhado})
    if sem_natureza:
        avisos.append(f"{sem_natureza} empenho(s) sem a natureza de despesa no detalhe da fonte "
                      "(entram sem natureza, fora da conferência por natureza com o Tesouro)")
    despesas.sort(key=lambda x: -(x.get("valor") or 0))
    por_categoria = defaultdict(float)
    for x in despesas:
        por_categoria[x["categoria"]] = round(por_categoria[x["categoria"]] + (x["valor"] or 0), 2)
    inst = {"totalGeral": round(sum(x["valor"] or 0 for x in despesas), 2),
            "totalNotas": len(despesas), "entidadeNosRegistros": [cfg["nomeConfirmado"]],
            "porCategoria": dict(sorted(por_categoria.items(), key=lambda kv: -kv[1])),
            "despesas": despesas}

    # folha: mês mais recente com pelo menos 5 pessoas; subsídio só de vereador, resto em totais
    vereadores = {}

    def _ver(nome):
        return vereadores.setdefault(norm(nome), {"nome": limpa_nome(nome) or nome, "cargo": "Vereador(a)"})

    folha = None
    agora = _agora_local_cg()
    for recuo in range(4):
        mes = agora.month - recuo
        if mes < 1:
            break
        try:
            orgaos = q.get(f"folha-de-pagamento/{slug}/orgaos", ano=ANO, mes=mes)
            if not orgaos:
                continue
            orgao = orgaos[0]["id"]
            grupos = q.get(f"folha-de-pagamento/{slug}/cargos", ano=ANO, mes=mes, orgao=orgao)
        except Exception as e:
            # competência ainda não publicada pode dar erro (ex.: dezembro) — tenta o mês anterior
            if recuo == 3:
                avisos.append(f"folha da câmara: a consulta não respondeu ({type(e).__name__})")
            continue
        pessoas = [s for g in grupos or [] for s in g.get("servidores") or []]
        if len(pessoas) < 5:
            continue  # mês ainda parcial na fonte (ex.: dezembro com 2 registros)
        por_cargo = defaultdict(lambda: {"servidores": 0, "proventos": 0.0})
        for s in pessoas:
            cargo = (s.get("cargo") or "cargo não informado").strip().upper()
            proventos = round(sum(valor(s.get(k)) or 0 for k in
                                  ("salarioBase", "gratificacao", "outrosProventos", "beneficio")), 2)
            c = por_cargo[cargo]
            c["servidores"] += 1
            c["proventos"] = round(c["proventos"] + proventos, 2)
            if "VEREADOR" in cargo or "ELETIVO" in (s.get("tipoCargo") or "").upper():
                v = _ver(s.get("nome"))
                v["subsidioMensal"] = valor(s.get("salarioBase"))
                v["descontos"] = valor(s.get("descontos"))
                v["referenciaFolha"] = f"{MESES[mes - 1]}/{ANO}"
        folha = {"competencia": f"{ANO}-{mes:02d}", "servidores": len(pessoas),
                 "proventos": round(sum(c["proventos"] for c in por_cargo.values()), 2),
                 "porCargo": dict(sorted(por_cargo.items(), key=lambda kv: -kv[1]["proventos"]))}
        break
    if not folha:
        nao_verificado["subsidio"] = ("não verificado: a folha de pagamento da câmara não devolveu "
                                      "servidores nas competências recentes do portal")
    elif not vereadores:
        nao_verificado["subsidio"] = ("não verificado: a folha de pagamento publicada no portal não "
                                      "traz os vereadores (só servidores); o subsídio não é publicado "
                                      "separadamente nesta consulta")

    # diárias do ano: nome só de vereador confirmado depois da trava do TSE
    diarias_outros = {"pessoas": 0, "diarias": 0, "total": 0.0}
    nomes_outros = set()
    try:
        resp = q.get(f"diarias-e-passagens/{slug}/pesquisa", unidadeGestora=ug,
                     dataInicial=f"{ANO}0101", dataFinal=f"{ANO}1231")
        itens = [i for g in resp.get("grupos") or [] for i in g.get("itens") or []]
        for i in itens:
            nome = limpa_nome(i.get("nome"))
            val = round((valor(i.get("valor")) or 0) - (valor(i.get("valorDevolvido")) or 0), 2)
            periodo = i.get("periodo") or ""
            m = re.match(r"(\d{2})/(\d{2})/(\d{4})", periodo)
            data = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None
            if nome and vtse.situacao_tse(nome, cidade):
                v = _ver(nome)
                v.setdefault("diarias", []).append(
                    {"data": data, "valor": val,
                     "descricao": limpa_texto(f"{i.get('destino') or ''} — {i.get('justificativa') or ''}", 220)})
                v[f"totalDiarias{ANO}"] = round(v.get(f"totalDiarias{ANO}", 0) + val, 2)
                v[f"numDiarias{ANO}"] = v.get(f"numDiarias{ANO}", 0) + 1
            else:  # servidor/assessor ou não confirmado: só somado, sem nome
                diarias_outros["diarias"] += 1
                diarias_outros["total"] = round(diarias_outros["total"] + val, 2)
                if nome:
                    nomes_outros.add(norm(nome))
    except Exception as e:
        avisos.append(f"diárias: a consulta não respondeu ({type(e).__name__})")
    # 19/12/2026 (Rio Verde de Mato Grosso): o site oficial linka a folha/contratos no Quality
    # (até 2022 nas despesas) e as diárias a partir de 2023 numa consulta Betha fora do menu do
    # portal. Com "diariasBetha" na config, as diárias vêm dessa consulta linkada, com a mesma
    # trava de entidade (nome + IBGE) e do TSE; CPF do credor nunca é lido para gravar.
    db = cfg.get("diariasBetha")
    if db and not diarias_outros["diarias"] and not any(v.get("diarias") for v in vereadores.values()):
        try:
            b, _nome = cb.abrir({"tipo": "camara", "cidade": cidade, "ibge": cfg["ibge"],
                                 "hash": db["hash"]})
            regs_b, _ = b.registros_filtro(db["consulta"], {})
            for r in regs_b:
                if str(r.get("ano")) != str(ANO):
                    continue
                nome = limpa_nome(cb.nome_credor(r))
                val = round(valor(r.get("valorTotal")) or 0, 2)
                m = re.match(r"(\d{2})-(\d{2})-(\d{4})", r.get("periodoDiarias") or "")
                data = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None
                if nome and vtse.situacao_tse(nome, cidade):
                    v = _ver(nome)
                    v.setdefault("diarias", []).append(
                        {"data": data, "valor": val,
                         "descricao": limpa_texto(
                             f"{r.get('localDestino') or ''} — {r.get('finalidade') or ''}", 220)})
                    v[f"totalDiarias{ANO}"] = round(v.get(f"totalDiarias{ANO}", 0) + val, 2)
                    v[f"numDiarias{ANO}"] = v.get(f"numDiarias{ANO}", 0) + 1
                else:  # servidor/assessor ou não confirmado: só somado, sem nome
                    diarias_outros["diarias"] += 1
                    diarias_outros["total"] = round(diarias_outros["total"] + val, 2)
                    if nome:
                        nomes_outros.add(norm(nome))
            avisos.append("diárias coletadas na consulta Betha linkada no site oficial da câmara "
                          "(o portal Quality não publica diárias do ano)")
        except Exception as e:
            avisos.append(f"diárias (Betha): a consulta não respondeu ({type(e).__name__})")
    diarias_outros["pessoas"] = len(nomes_outros)

    ficam, outros = vtse.separar(vereadores.values(), cidade, ANO)
    if outros is None:
        avisos.append("município sem lista do TSE 2024 — vereadores não conferidos")
        outros = {"pessoas": 0, "diarias": 0, "total": 0.0, "nomes": [], "juntados": []}
    else:
        # 25/12/2026 (erro nosso, privacidade 2b aprovada pelo dono em 25/12/2026): o log do Actions é público —
        # nome de quem não é vereador confirmado não vai para o log, só a contagem.
        _nomes_fora = outros.pop("nomes")
        if _nomes_fora:
            log(f"  ℹ️ {cidade}: {len(_nomes_fora)} pessoa(s) não confirmada(s) pelo TSE 2024 nem com mandato encerrado registrado — não entram como vereador (nomes fora do log)")
        outros.pop("juntados", None)
    diarias_nao_ver = {"pessoas": diarias_outros["pessoas"] + outros.get("pessoas", 0),
                       "diarias": diarias_outros["diarias"] + outros.get("diarias", 0),
                       "total": round(diarias_outros["total"] + outros.get("total", 0), 2)}
    for v in ficam:
        if v.get("diarias"):
            v["diarias"].sort(key=lambda x: x.get("data") or "", reverse=True)
    lista_ver = sorted(ficam, key=lambda v: v["nome"])

    import camaras_verba as cvb
    dados_tmp = {"vereadores": lista_ver, "despesasInstitucionais": inst}
    if cvb.verba_por_vereador(dados_tmp):
        nao_verificado["notasFiscais"] = "não verificado: " + cvb.TEXTO_NOTAS
    else:
        nao_verificado["verbaIndenizatoria"] = cvb.TEXTO_SEM
        nao_verificado["notasFiscais"] = "não verificado: " + cvb.TEXTO_NOTAS_SEM_VERBA

    # contratos do ano, só os da unidade gestora da câmara (sem fiscal, servidor comum)
    contr = None
    try:
        resp = q.get(f"contratos/{slug}/{ANO}", mes=0, tipo=1)
        todos = resp.get("contratos") or []
        da_camara = [c for c in todos if str(c.get("entidadeCodigo")) == str(ug)]
        if da_camara:
            lista = []
            for c in da_camara:
                vig = c.get("vigencia") or ""
                m = re.match(r"(\d{2})/(\d{2})/(\d{4})", vig)
                lista.append({"numero": c.get("contrato"),
                              "assinatura": f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None,
                              "contratado": limpa_nome(c.get("fornecedor")),
                              "documento": documento(c.get("cpfCnpj")),
                              "objeto": limpa_texto(c.get("objeto"), 220),
                              "valorFinal": valor(c.get("valor")), "situacao": c.get("tipo")})
            lista.sort(key=lambda x: x.get("assinatura") or "", reverse=True)
            contr = {"ano": ANO, "quantidade": len(lista), "totalFonte": len(todos), "lista": lista}
        elif todos:
            nao_verificado["contratos"] = (
                "não verificado: a lista de contratos do portal não traz nenhum contrato da unidade "
                "gestora da câmara (traz contratos de outras unidades); os contratos da câmara não "
                "são publicados separadamente nesta consulta")
        else:
            nao_verificado["contratos"] = (
                f"não verificado: a consulta de contratos do portal não devolveu nenhum contrato de {ANO}")
    except Exception as e:
        avisos.append(f"contratos: a consulta não respondeu ({type(e).__name__})")

    ant = anterior("camara", cidade)
    agora_s = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    dados = {"cidade": cidade, "ibge": str(cfg["ibge"]), "ultimaAtualizacao": agora_s,
             "sistema": "Quality Sistemas" + (" + Betha Cloud (diárias)" if cfg.get("diariasBetha") else ""),
             "fonte": f"Portal de transparência da câmara (Quality Sistemas"
                      + (" + Betha Cloud nas diárias" if cfg.get("diariasBetha") else "")
                      + f") — {agora_s[:10]}",
             "portalOficial": cfg.get("portalOficial") or ant.get("portalOficial")
                              or f"{BASE}/portal/transparencia_publica/{slug}",
             "portalTransparencia": f"{BASE}/portal/transparencia_publica/{slug}",
             "temDadosFinanceiros": bool(inst.get("despesas")),
             "totalVereadores": len([v for v in lista_ver if not v.get("exVereador")]),
             "vereadores": lista_ver, "despesasInstitucionais": inst,
             "naoVerificado": nao_verificado, "avisos": avisos}
    if folha:
        dados["folhaCamara"] = folha
    if contr:
        dados["contratos"] = contr
    if diarias_nao_ver["diarias"]:
        dados["diariasNaoVereadores"] = diarias_nao_ver
    cad = {norm(v.get("nomeCompleto") or v.get("nome")): v for v in ant.get("vereadores") or []}
    cad.update({norm(v.get("nome")): v for v in ant.get("vereadores") or []})
    for v in lista_ver:
        c = cad.get(norm(v["nome"]))
        if c:
            for k in ("partido", "foto", "urlPerfil", "email", "telefone", "nomeCompleto"):
                if c.get(k) and not v.get(k):
                    v[k] = c[k]
    gravar("camara", cidade, dados)
    log(f"  {cidade}: {len(lista_ver)} vereadores, {len(despesas)} empenhos, "
        f"{(contr or {}).get('quantidade', 0)} contratos")
    return dados



# ─────────────────────────────────────────── prefeitura ───────────────────────────────────────────

def empenhos_ug(q, slug, ug, ant_desp=None):
    """Empenhos do ano de uma unidade gestora, com natureza (pesquisa por elemento + detalhe
    só nos elementos cuja natureza varia e numa amostra de cada outro elemento)."""
    regs = q.get(f"despesas/{slug}/pesquisa", unidadeGestora=ug,
                 dataInicial=f"{ANO}0101", dataFinal=f"{ANO}1231")
    if isinstance(regs, dict):
        regs = regs.get("itens") or regs.get("empenhos") or []
    if not regs:
        return [], 0
    opcoes = q.get(f"despesas/{slug}/pesquisa/opcoes", ano=ANO, unidadeGestora=ug)
    elemento_de = {}

    def _por_elemento(op):
        try:
            regs_el = q.get(f"despesas/{slug}/pesquisa", unidadeGestora=ug,
                            dataInicial=f"{ANO}0101", dataFinal=f"{ANO}1231", elemento=op["codigo"])
        except Exception:
            regs_el = []
        return op, regs_el if isinstance(regs_el, list) else []

    with ThreadPoolExecutor(max_workers=4) as ex:
        for op, regs_el in ex.map(_por_elemento, opcoes.get("elemento") or []):
            for r in regs_el:
                elemento_de[str(r.get("numeroEmpenho"))] = str(op["codigo"]).zfill(2)
    ant_desp = ant_desp or {}

    def detalhe(r):
        cache = ant_desp.get(str(r.get("numeroEmpenho")))
        if cache and abs((cache.get("empenhado") or 0) - (valor(r.get("empenhado")) or 0)) < 0.005:
            nat = cache["natureza"]
            return {"naturezaDespesa": f"{nat[0]}.{nat[1]}.{nat[2:4]}.{nat[4:6]}.00.00",
                    "historico": cache.get("descricao")}
        try:
            d = q.get(f"despesas/{slug}/empenho", empenho=r.get("numeroEmpenho"),
                      ano=ANO, entidadeCod=ug)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    precisa, amostras = [], {}
    for i, r in enumerate(regs):
        el = elemento_de.get(str(r.get("numeroEmpenho")))
        chave = (el, norm(r.get("credor"))) if el in ("13", "92", "94") else el
        if el is None or chave not in amostras:
            amostras[chave] = i
            precisa.append(i)
    detalhes = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        for i, d in zip(precisa, ex.map(detalhe, [regs[i] for i in precisa])):
            detalhes[i] = d
    import time
    for rodada in range(2):
        faltam = [i for i in precisa if not detalhes[i].get("naturezaDespesa")]
        if not faltam:
            break
        time.sleep(5 * (rodada + 1))
        for i in faltam:
            detalhes[i] = detalhe(regs[i])
    natureza_da_chave = {}
    for chave, i in amostras.items():
        nat = natureza6(detalhes[i].get("naturezaDespesa"))
        if nat:
            natureza_da_chave[chave] = nat
    itens, sem_natureza = [], 0
    for i, r in enumerate(regs):
        d = detalhes.get(i) or {}
        el_r = elemento_de.get(str(r.get("numeroEmpenho")))
        chave_r = (el_r, norm(r.get("credor"))) if el_r in ("13", "92", "94") else el_r
        nat = natureza6(d.get("naturezaDespesa")) or natureza_da_chave.get(chave_r)
        if not nat:
            sem_natureza += 1
        el = nat[4:6] if nat else None
        data = r.get("data") or ""
        m = re.match(r"(\d{2})/(\d{2})/(\d{4})", data)
        itens.append({"data": f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None,
                      "empenho": str(r.get("numeroEmpenho") or "") or None,
                      "natureza": nat, "fornecedor": limpa_nome(r.get("credor")),
                      "documento": documento(r.get("cpfCnpj")),
                      "empenhado": valor(r.get("empenhado")), "liquidado": valor(r.get("liquidado")),
                      "pago": valor(r.get("pago")),
                      "descricao": None if el in ELEMENTOS_SEM_DESCRICAO
                      else limpa_texto(d.get("historico"))})
    return itens, sem_natureza, natureza_da_chave


def coletar_prefeitura(cfg):
    cidade = cfg["cidade"]
    log(f"Coletando Prefeitura de {cidade} (Quality Sistemas)…")
    slug = cfg["slug"]
    q = Quality(slug)
    base = q.get(f"despesas/{slug}")
    ent = base.get("entidade") or {}
    if norm(ent.get("cidade")) != norm(cidade) or (ent.get("uf") or "") != "MS" \
            or not cb.entidade_e_prefeitura(ent.get("nome") or "", cidade):
        raise ValueError(f"entidade não confirmada na API Quality: {ent.get('nome')!r} "
                         f"({ent.get('cidade')}/{ent.get('uf')}) — nada lido")
    ugs = [u for u in base.get("unidadesGestoras") or [] if u.get("codigo")]
    principais = [u for u in ugs if cb.entidade_e_prefeitura(u.get("nome") or "", cidade)]
    if len(principais) != 1:
        raise ValueError(f"unidade gestora principal não confirmada ({len(principais)} candidatas) — nada gravado")
    principal = principais[0]
    rpps = [u for u in ugs if u is not principal and cb.e_rpps(u.get("nome") or "")]
    outras = [u for u in ugs if u is not principal and u not in rpps]
    avisos, nao_verificado = [], {}

    ant = anterior("prefeitura", cidade)
    ant_desp = {str(x.get("empenho")): x
                for x in (ant.get("despesas") or {}).get("lista") or [] if x.get("natureza")}
    lista, sem_nat, natureza_aprendida = empenhos_ug(q, slug, principal["codigo"], ant_desp)
    if not lista:
        raise ValueError(f"nenhum empenho de {ANO} da prefeitura na API Quality — nada gravado")
    ant_n = (ant.get("despesas") or {}).get("empenhos") or 0
    if ant_n and len(lista) < ant_n:
        raise ValueError(f"a fonte devolveu {len(lista)} empenhos, menos que os {ant_n} da "
                         "coleta anterior — dado anterior mantido")
    if sem_nat:
        avisos.append(f"{sem_nat} empenho(s) sem a natureza de despesa no detalhe da fonte "
                      "(entram sem natureza, fora da conferência por natureza com o Tesouro)")
    lista.sort(key=lambda x: (x.get("data") or "", x.get("empenho") or ""), reverse=True)
    despesas = {"totalEmpenhado": round(sum(x["empenhado"] or 0 for x in lista), 2),
                "totalLiquidado": round(sum(x["liquidado"] or 0 for x in lista), 2),
                "totalPago": round(sum(x["pago"] or 0 for x in lista), 2),
                "empenhos": len(lista), "empenhadoPorNaturezaMes": cb.por_natureza_mes(lista),
                "lista": lista}

    # fundos: totais por natureza/mês da classificação por elemento (1 chamada por UG; a
    # natureza de cada elemento é a aprendida na entidade principal)
    opcoes = q.get(f"despesas/{slug}/pesquisa/opcoes", ano=ANO, unidadeGestora=principal["codigo"])
    elemento_por_descricao = {norm(o.get("descricao")): str(o["codigo"]).zfill(2)
                              for o in opcoes.get("elemento") or []}
    natureza_do_elemento = {chave[0] if isinstance(chave, tuple) else chave: nat
                            for chave, nat in natureza_aprendida.items()}
    outras_ent = {}
    for rot, grupo in (("outras", outras), ("rpps", rpps)):
        if not grupo:
            continue
        por_nat_mes, n_emp = {}, 0
        for u in grupo:
            try:
                regs_u = q.get(f"despesas/{slug}/pesquisa", unidadeGestora=u["codigo"],
                               dataInicial=f"{ANO}0101", dataFinal=f"{ANO}1231")
                n_emp += len(regs_u) if isinstance(regs_u, list) else 0
                classif = q.get(f"despesas/{slug}/classificacao", ano=ANO,
                                unidadeGestora=u["codigo"], tipo="elemento")
            except Exception:
                continue
            for item in classif or []:
                el = elemento_por_descricao.get(norm(item.get("descricao")))
                nat = natureza_do_elemento.get(el)
                if not nat and el:
                    # elemento só dos fundos: natureza de uma amostra de empenho da própria UG
                    try:
                        amostra = q.get(f"despesas/{slug}/pesquisa", unidadeGestora=u["codigo"],
                                        dataInicial=f"{ANO}0101", dataFinal=f"{ANO}1231", elemento=el)
                        if amostra:
                            det = q.get(f"despesas/{slug}/empenho",
                                        empenho=amostra[0].get("numeroEmpenho"), ano=ANO,
                                        entidadeCod=u["codigo"])
                            nat = natureza6((det or {}).get("naturezaDespesa"))
                            if nat:
                                natureza_do_elemento[el] = nat
                    except Exception:
                        nat = None
                if not nat:
                    continue
                meses = por_nat_mes.setdefault(nat, {})
                for i, v in enumerate(item.get("meses") or [], start=1):
                    if v:
                        meses[f"{i:02d}"] = round(meses.get(f"{i:02d}", 0) + v, 2)
        nome_g = grupo[0]["nome"] if len(grupo) == 1 else (
            "Previdência própria do município (entidades do portal)" if rot == "rpps"
            else "Fundos e demais entidades do Executivo (entidades do portal)")
        outras_ent[rot] = {"nome": nome_g, "entidades": [u["nome"] for u in grupo],
                           "empenhos": n_emp,
                           "empenhadoPorNaturezaMes": {n: dict(sorted(m.items()))
                                                       for n, m in sorted(por_nat_mes.items())}}

    # diárias da entidade principal: nome só de prefeito/vice
    diar = []
    try:
        resp = q.get(f"diarias-e-passagens/{slug}/pesquisa", unidadeGestora=principal["codigo"],
                     dataInicial=f"{ANO}0101", dataFinal=f"{ANO}1231")
        for g in resp.get("grupos") or []:
            for i in g.get("itens") or []:
                periodo = i.get("periodo") or ""
                m = re.match(r"(\d{2})/(\d{2})/(\d{4})", periodo)
                diar.append({"data": f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None,
                             "favorecido": None, "cargo": None,
                             "valor": round((valor(i.get("valor")) or 0)
                                            - (valor(i.get("valorDevolvido")) or 0), 2)})
    except Exception as e:
        avisos.append(f"diárias: a consulta não respondeu ({type(e).__name__})")
    diar.sort(key=lambda x: x.get("data") or "", reverse=True)
    if not diar:
        nao_verificado["diarias"] = (f"não verificado: a consulta de diárias do portal não devolveu "
                                     f"diárias de {ANO} da prefeitura nesta coleta")

    # folha: totais por mês somando todos os órgãos; nome só de prefeito/vice
    # folha: a consulta por órgão é lenta no servidor; coleta só o mês atual e o anterior e
    # mantém os meses já coletados antes (o histórico acumula na coleta diária)
    ant_folha = ant.get("folha") or {}
    folha = {"porMes": dict(ant_folha.get("porMes") or {}), "mesesSemPublicacao": [],
             "primeiroEscalao": dict(ant_folha.get("primeiroEscalao") or ant_folha.get("prefeitoVice") or {})}
    if ant_folha.get("porOrgao"):
        folha["porOrgao"] = ant_folha["porOrgao"]
        folha["competenciaMaisRecente"] = ant_folha.get("competenciaMaisRecente")
    agora = _agora_local_cg()
    for mes in sorted({agora.month, max(1, agora.month - 1)}):
        try:
            orgaos = q.get(f"folha-de-pagamento/{slug}/orgaos", ano=ANO, mes=mes)
        except Exception:
            orgaos = []
        pessoas, pv = [], []

        def _cargos(orgao):
            try:
                return orgao, q.get(f"folha-de-pagamento/{slug}/cargos", ano=ANO, mes=mes,
                                    orgao=orgao["id"])
            except Exception:
                return orgao, []

        with ThreadPoolExecutor(max_workers=4) as ex:
            resultados = list(ex.map(_cargos, orgaos or []))
        for orgao, grupos in resultados:
            for gr in grupos or []:
                for s in gr.get("servidores") or []:
                    pessoas.append((orgao.get("descricao") or "", s))
                    if pe.eh_primeiro_escalao(s.get("cargo")):
                        pv.append((orgao.get("descricao") or "", s))
        if len(pessoas) < 100:
            if str(mes) not in folha["porMes"]:
                folha["mesesSemPublicacao"].append(mes)
            continue
        bruto = round(sum(sum(valor(s.get(k)) or 0 for k in
                              ("salarioBase", "gratificacao", "outrosProventos", "beneficio",
                               "decimoTerceiro", "ferias")) for _o, s in pessoas), 2)
        descontos = round(sum(valor(s.get("descontos")) or 0 for _o, s in pessoas), 2)
        liquido = round(sum(valor(s.get("salarioLiquido")) or 0 for _o, s in pessoas), 2)
        folha["porMes"][str(mes)] = {"servidores": len(pessoas), "proventos": bruto,
                                     "descontos": descontos, "liquido": liquido}
        if pv:
            folha["primeiroEscalao"][str(mes)] = pe.ordenar([
                pe.item(limpa_nome(s.get("nome")), s.get("cargo"),
                        round(sum(valor(s.get(k)) or 0 for k in
                                  ("salarioBase", "gratificacao", "outrosProventos", "beneficio")), 2),
                        valor(s.get("descontos")), valor(s.get("salarioLiquido")), org, s)
                for org, s in pv if limpa_nome(s.get("nome"))])
        folha["competenciaMaisRecente"] = f"{ANO}-{mes:02d}"
        por_orgao = defaultdict(lambda: {"servidores": 0, "liquido": 0.0})
        for nome_orgao, s in pessoas:
            c = por_orgao[nome_orgao]
            c["servidores"] += 1
            c["liquido"] = round(c["liquido"] + (valor(s.get("salarioLiquido")) or 0), 2)
        folha["porOrgao"] = dict(sorted(por_orgao.items(), key=lambda kv: -kv[1]["liquido"]))
    if not folha["porMes"]:
        nao_verificado["folha"] = ("não verificado: a folha de pagamento do portal não devolveu "
                                   "servidores nas competências de 2026 nesta coleta")

    # contratos do ano da entidade principal (sem fiscal)
    contr = None
    try:
        resp = q.get(f"contratos/{slug}/{ANO}", mes=0, tipo=1)
        todos = resp.get("contratos") or []
        da_pref = [c for c in todos if str(c.get("entidadeCodigo")) == str(principal["codigo"])]
        if da_pref:
            lista_c = []
            for c in da_pref:
                vig = c.get("vigencia") or ""
                m = re.match(r"(\d{2})/(\d{2})/(\d{4})", vig)
                lista_c.append({"numero": c.get("contrato"),
                                "assinatura": f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None,
                                "contratado": limpa_nome(c.get("fornecedor")),
                                "documento": documento(c.get("cpfCnpj")),
                                "objeto": limpa_texto(c.get("objeto"), 220),
                                "valorFinal": valor(c.get("valor")), "situacao": c.get("tipo")})
            lista_c.sort(key=lambda x: x.get("assinatura") or "", reverse=True)
            contr = {"ano": ANO, "quantidade": len(lista_c), "totalFonte": len(todos), "lista": lista_c}
    except Exception as e:
        avisos.append(f"contratos: a consulta não respondeu ({type(e).__name__})")

    agora_s = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    dados = {"cidade": cidade, "ibge": str(cfg["ibge"]), "ultimaAtualizacao": agora_s,
             "sistema": "Quality Sistemas",
             "fonte": f"Portal de transparência da prefeitura (Quality Sistemas) — {agora_s[:10]}",
             "portalOficial": f"{BASE}/portal/transparencia_publica/{slug}",
             "codigoEntidade": principal["nome"], "entidadeNosRegistros": [principal["nome"]],
             "despesas": despesas,
             "diarias": {"total": round(sum(x["valor"] or 0 for x in diar), 2),
                         "quantidade": len(diar), "lista": diar},
             "folha": folha, "outrasEntidadesExecutivo": outras_ent,
             "naoVerificado": nao_verificado, "avisos": avisos}
    folha["prefeitoVice"] = pe.prefeito_vice(folha.get("primeiroEscalao"))
    if contr:
        dados["contratos"] = contr
    gravar("prefeitura", cidade, dados)
    log(f"  {cidade}: {len(lista)} empenhos, {len(diar)} diárias, folha {len(folha['porMes'])} meses, "
        f"{(contr or {}).get('quantidade', 0)} contratos")
    return dados


def coletar(tipo, cidade):
    cfgs = portais(tipo, cidade)
    if not cfgs:
        raise ValueError(f"portal Quality não confirmado para {tipo} de {cidade}")
    return coletar_prefeitura(cfgs[0]) if tipo == "prefeitura" else coletar_camara(cfgs[0])


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 2:
        print(__doc__)
        sys.exit(2)
    for cidade in args[1:]:
        coletar(args[0], cidade)
