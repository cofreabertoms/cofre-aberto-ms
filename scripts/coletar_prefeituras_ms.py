#!/usr/bin/env python3
"""
Cofre Aberto MS — Prefeituras do interior no sistema Fiorilli SCPI (job próprio: coletar_prefeituras_ms).

Lista: config/prefeituras_ms.json (36 prefeituras com a entidade confirmada pelo nome no diagnóstico de 02–03/12/2026).
Cada prefeitura roda num processo separado, com tempo máximo (PREFEITURA_TEMPO_MAX, padrão 180 s); um portal lento ou
fora do ar não atrasa as outras. Até PREFEITURAS_PARALELO (padrão 6) ao mesmo tempo.

Regra de entidade (03/12/2026): o código da entidade muda de um portal para outro (1, 2, 14…) e a mesma instalação traz
prefeitura, câmara, fundos, previdência e fundações. Só é gravado o que vier com o NOME da prefeitura em cada registro
(NOMEEMPRESA = "Prefeitura/Município de <cidade>", com abreviações como "PREF. MUN. DE"); fundo, fundação, previdência,
instituto, câmara, autarquia ou consórcio nunca passam. Se nenhum empenho tiver o nome da prefeitura, nada é gravado e a
coleta conta como falha (o dado anterior fica).

O que é gravado em dados/prefeituras/<cidade>.json:
  - despesas do ano (empenhos): data, fornecedor, documento como o portal publica (CPF já vem mascarado; o robô mascara de
    novo no fim), natureza (6 dígitos), empenhado, liquidado, pago, número do empenho e descrição curta;
  - totais por natureza e mês de emissão (para a conferência com o SICONFI);
  - diárias do ano: data, cargo e valor (nome do favorecido só de prefeito e vice; sem descrição, que traz nomes);
  - folha: SÓ TOTAIS por mês e por órgão (servidores, proventos, descontos), sem nome nem CPF de servidor. Exceção:
    prefeito e vice-prefeito (agentes políticos), com nome, cargo e valores do mês;
  - "naoVerificado": o que a fonte não informa, com o motivo (folha vazia ou incompleta, diárias vazias);
  - "notasFiscais" (13/12/2026, só prefeituras com "notasFiscais": true na config; scripts/prefeituras_notas.py): notas
    fiscais vinculadas às liquidações de todas as entidades do Executivo coletadas, por fornecedor, com a conferência
    notas × liquidações empenho a empenho e as divergências registradas.
Também grava dados/prefeituras_status.json (situação de cada prefeitura, regra de fonte fora do ar de 7 dias igual à das
câmaras) e, para a conferência com o SICONFI, os totais por natureza das OUTRAS entidades do Executivo do mesmo portal
(fundos etc.), só somas, sem registros.

Uso: python3 scripts/coletar_prefeituras_ms.py [Cidade ...]
"""

import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora as _agora_cg, agora_local as _agora_local_cg  # noqa: E402,F401 — datas em Campo Grande
import json, multiprocessing as mp, os, re, sys, time, unicodedata
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import requests
sys.path.insert(0, str(Path(__file__).resolve().parent))
import primeiro_escalao as pe  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
CONFIG = RAIZ / "config" / "prefeituras_ms.json"
STATUS = DADOS / "prefeituras_status.json"
TEMPO_MAX = int(os.environ.get("PREFEITURA_TEMPO_MAX", "180"))
PARALELO = int(os.environ.get("PREFEITURAS_PARALELO", "6"))
ENTIDADES_MAX = int(os.environ.get("PREFEITURA_ENTIDADES_MAX", "40"))
DIAS_FORA = 7
MIN_SERVIDORES = 100  # uma folha de prefeitura com menos que isso está incompleta (o menor município de MS passa de 200)
ANO = int(os.environ.get("ANO_REF") or _agora_local_cg().year)
UA = {"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)", "Accept": "application/json,*/*"}

DESP = ("Despesas/?Listagem=DespesasGerais&DiaInicioPeriodo=01&MesInicialPeriodo=01&DiaFinalPeriodo=31&MesFinalPeriodo=12"
        "&Ano={a}&ConectarExercicio={a}&Empresa={e}&MostrarFornecedor=True&MostraDadosConsolidado=False&UFParaFiltroCOVID="
        "&MostrarCNPJFornecedor=True&ApenasIDEmpenho=False")
DIAR = ("Despesas/?Listagem=Diarias&DiaInicioPeriodo=01&MesInicialPeriodo=01&DiaFinalPeriodo=31&MesFinalPeriodo=12&Ano={a}"
        "&ConectarExercicio={a}&Empresa={e}&MostraDadosConsolidado=False")
FOLHA = "Pessoal/?Listagem=Servidores&Ano={a}&ConectarExercicio={a}&Empresa={e}&MesFinalPeriodo={m:02d}"
CPF_TXT = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")


def log(m):
    print(m, flush=True)


def norm(t):
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper())).strip()


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()).strip("-")


NAO_PREFEITURA = r"\b(FUNDO|FUND|FUNDEB|FUNDACAO|PREVID\w*|INSTITUTO|INST|CAMARA|AUTARQ\w*|SAAE|CONSORCIO|HOSPITAL|SECRETARIA|AGENCIA|EMPRESA|SERVICO|RPPS|ASSOCIACAO)\b"


def entidade_e_prefeitura(nome, cidade):
    """"PREFEITURA MUNICIPAL DE X", "MUNICIPIO DE X", "PREF. MUN. DE X", "PREFEITURA MUN DE X", "PM DE X" — e nunca fundo,
    fundação, previdência, instituto, câmara, autarquia etc. As palavras do nome da cidade (com mais de 2 letras) têm de estar
    todas no nome da entidade."""
    n = norm(nome)
    if re.search(NAO_PREFEITURA, n):
        return False
    if not re.search(r"\b(PREFEITURA|PREF|MUNICIPIO|PM)\b", n):
        return False
    return all(p in n.split() for p in norm(cidade).split() if len(p) > 2)


def valor(x):
    try:
        return float(str(x if x not in (None, "") else "0").strip().replace(".", "").replace(",", "."))
    except ValueError:
        return 0.0


def data_iso(t):
    try:
        d, m, a = str(t or "").split(" ")[0].split("/")
        return f"{a}-{m}-{d}"
    except ValueError:
        return None


def get_json(url, tentativas=2, timeout=120):
    ult = None
    for i in range(tentativas):
        try:
            r = requests.get(url, headers=UA, timeout=(10, timeout))
            r.raise_for_status()
            j = r.json()
            return j if isinstance(j, list) else next((v for v in j.values() if isinstance(v, list)), []) if isinstance(j, dict) else []
        except Exception as e:
            ult = e
            if getattr(getattr(e, "response", None), "status_code", None) == 500:
                break  # 500 = recurso inexistente no Fiorilli: tentar de novo só gasta tempo
            time.sleep(2 * (i + 1))
    raise ult


def natureza(r):
    try:
        return f"{int(r.get('CATEGORIA'))}{int(r.get('GRUPONATUREZA'))}{int(r.get('MODALIDADE')):02d}{int(r.get('ELEMENTO')):02d}"
    except (TypeError, ValueError):
        return None


def sem_cpf(t):
    # 15/12/2026 (Corumbá): descrição trazia "CPF\n000.000.000-00" — quebra de linha/espaço entre
    # o rótulo e o número, e dentro do número, também sai.
    t = re.sub(r"(?i)\bCPF(?![A-Za-zÀ-ÿ])[\s:.-]*\d{3}[.\s]*\d{3}[.\s]*\d{3}[-\s]*\d{2}\b", "CPF [omitido]", t or "")
    return CPF_TXT.sub("[CPF omitido]", t)


def fornecedor_sem_cpf(t):
    # 14/12/2026 (Jardim, Nova Alvorada do Sul e Sidrolândia): razão social de MEI vem com o CPF
    # do dono colado no fim do nome — os dígitos nunca vão para o arquivo (regra do dono).
    t = re.sub(r"\d{3}\.\d{3}\.\d{3}-\d{2}", "", t or "")  # CPF pontuado colado no nome (Japorã)
    return re.sub(r"\s*\b\d{11}\b\s*$", "", t.strip()).strip(" -") or None


def documento_mascarado(t):
    # 14/12/2026: alguns portais devolvem o CPF completado por zeros no formato de CNPJ
    # (00.0xx.xxx/xxxx-xx) — vale como CPF completo.
    # 25/12/2026 (erro nosso corrigido): a máscara gravada ("123.XXX.XXX-45") mostrava 5 dígitos do CPF e não é a do
    # Portal da Transparência (que mostra os 6 do meio) — somadas, as duas remontariam o CPF. Agora nenhum dígito:
    # "***.***.***-**", como no coletor Betha. Também CPF de 11 dígitos e máscara parcial vinda da fonte.
    t = (t or "").strip() or None
    if t:
        d = re.sub(r"\D", "", t)
        if (len(d) == 14 and d.startswith("000")) or len(d) == 11 or re.search(r"(?i)[*x]{2,}", t):
            return "***.***.***-**"
    return t


def gravar(cfg, cidade, cod, base, hoje, nomes, despesas, por_nat_mes, tot, diarias, folha, meses_vazios, agentes, outras, nv, avisos, notas=None, entidades_somadas=None):
    host = base.split("//")[1].split("/")[0]
    data = {
        "cidade": cidade, "ibge": cfg["ibge"], "ultimaAtualizacao": hoje, "sistema": "Fiorilli SCPI",
        "fonte": f"Portal de transparência da prefeitura (Fiorilli, {host}) — Dados Abertos (VersaoJson) — {hoje[:10]}",
        "portalOficial": cfg.get("portalOficial"), "codigoEntidade": cod,
        "entidadeNosRegistros": (nomes[:1] if entidades_somadas else [n for n in nomes if entidade_e_prefeitura(n, cidade)][:3]),
        "despesas": {"totalEmpenhado": round(tot["empenhado"], 2), "totalLiquidado": round(tot["liquidado"], 2), "totalPago": round(tot["pago"], 2),
                     "empenhos": len(despesas),
                     "empenhadoPorNaturezaMes": {k: {m: round(v, 2) for m, v in sorted(ms.items())} for k, ms in sorted(por_nat_mes.items())},
                     "lista": despesas},
        "diarias": {"total": round(sum(x["valor"] for x in diarias), 2), "quantidade": len(diarias), "lista": diarias},
        "folha": {"porMes": folha, "mesesSemPublicacao": meses_vazios, "primeiroEscalao": agentes, "prefeitoVice": pe.prefeito_vice(agentes)},
        "outrasEntidadesExecutivo": outras,
        **({"entidadesSomadas": entidades_somadas} if entidades_somadas else {}),
        **({"notasFiscais": notas} if notas is not None else {}),
        "naoVerificado": nv,
        "avisos": avisos,
    }
    (DADOS / "prefeituras").mkdir(parents=True, exist_ok=True)
    (DADOS / "prefeituras" / f"{slug(cidade)}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def coletar_prefeitura(cfg):
    t_inicio = time.monotonic()
    base, cod, cidade = cfg["urlBase"].rstrip("/"), cfg["empresa"], cfg["cidade"]
    hoje = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    nv, avisos = {}, []

    # 1) despesas do ano — e a confirmação da entidade pelo nome
    # 15/12/2026 (decisão do dono: "Corumba soma"): prefeitura sem entidade própria de despesas no portal
    # ("somarEntidadesExecutivo" na config) soma a consulta CONSOLIDADA do Executivo — secretarias, fundos,
    # fundações e agências — sem a Câmara (outro Poder) e sem a previdência própria (RPPS, outro código no
    # SICONFI: vai em outrasEntidadesExecutivo só em totais, para a conferência à parte). Sem dupla contagem:
    # cada empenho da consolidada traz uma única entidade (EMPRESA/NOMEEMPRESA) e entra uma vez.
    somar = bool(cfg.get("somarEntidadesExecutivo"))
    entidades_somadas, outras_pre, codigos_diarias = None, {}, [cod]
    if somar:
        regs = get_json(f"{base}/VersaoJson/" + DESP.format(a=ANO, e=cfg.get("empresaConsolidada") or cod)
                        .replace("MostraDadosConsolidado=False", "MostraDadosConsolidado=True"), timeout=300)
        rpps = re.compile(r"PREV(?!EN)|APOSENT|PENS(AO|OES)|\bRPPS\b")
        bons, regs_rpps = [], []
        for r in regs:
            n = norm(r.get("NOMEEMPRESA"))
            if re.search(r"\bCAMARA\b", n):
                continue
            (regs_rpps if rpps.search(n) else bons).append(r)
        if not bons:
            return {"status": "entidade_nao_confirmada",
                    "motivo": "a consulta consolidada do portal não trouxe empenho do Executivo; nada foi gravado"}
        por_ent = defaultdict(lambda: {"empenhos": 0, "empenhado": 0.0, "pago": 0.0})
        for r in bons:
            e = por_ent[(str(r.get("EMPRESA") or "").strip(), str(r.get("NOMEEMPRESA") or "").strip())]
            e["empenhos"] += 1; e["empenhado"] += valor(r.get("EMPENHADO")); e["pago"] += valor(r.get("PAGO"))
        entidades_somadas = [{"codigo": c, "nome": n, "empenhos": v["empenhos"],
                              "empenhado": round(v["empenhado"], 2), "pago": round(v["pago"], 2)}
                             for (c, n), v in sorted(por_ent.items(), key=lambda kv: -kv[1]["empenhado"])]
        codigos_diarias = [c for c, _ in por_ent if c]
        nomes = [f"Executivo municipal somado ({len(entidades_somadas)} entidades: secretarias, fundos, fundações e "
                 f"agências do portal; sem a Câmara e sem a previdência própria)"]
        avisos.append("metodologia (decisão do dono em 15/12/2026): o portal não tem entidade única da prefeitura nas "
                      "despesas; a página soma secretarias, fundos, fundações e agências da consulta consolidada, "
                      "sem a Câmara e sem a previdência própria (conferida à parte no SICONFI)")
        if regs_rpps:
            pn = defaultdict(lambda: defaultdict(float))
            for r in regs_rpps:
                nat, d = natureza(r), data_iso(r.get("DATAE"))
                if nat and d:
                    pn[nat][d[5:7]] += valor(r.get("EMPENHADO"))
            cod_rpps = str(regs_rpps[0].get("EMPRESA") or "rpps").strip()
            outras_pre[cod_rpps] = {"nome": str(regs_rpps[0].get("NOMEEMPRESA") or "").strip() or None,
                                    "empenhos": len(regs_rpps),
                                    "empenhadoPorNaturezaMes": {k: {m: round(v, 2) for m, v in sorted(ms.items())}
                                                                for k, ms in sorted(pn.items())}}
    else:
        regs = get_json(f"{base}/VersaoJson/" + DESP.format(a=ANO, e=cod), timeout=150)
        nomes = sorted({str(r.get("NOMEEMPRESA")).strip() for r in regs if r.get("NOMEEMPRESA")})
        bons = [r for r in regs if entidade_e_prefeitura(r.get("NOMEEMPRESA"), cidade)]
        if not bons:
            return {"status": "entidade_nao_confirmada",
                    "motivo": f"nenhum empenho com o nome da prefeitura no código {cod} (veio: {', '.join(nomes[:2]) or 'nada'}); nada foi gravado"}
        if len(bons) < len(regs):
            avisos.append(f"{len(regs) - len(bons)} registros de outra entidade descartados ({', '.join(n for n in nomes if not entidade_e_prefeitura(n, cidade))[:120]})")
    despesas, por_nat_mes = [], defaultdict(lambda: defaultdict(float))
    tot = {"empenhado": 0.0, "liquidado": 0.0, "pago": 0.0}
    for r in bons:
        nat, emp, liq, pag = natureza(r), valor(r.get("EMPENHADO")), valor(r.get("LIQUIDADO")), valor(r.get("PAGO"))
        d = data_iso(r.get("DATAE"))
        despesas.append({"data": d, "empenho": str(r.get("CODIGO") or "").strip() or None, "natureza": nat,
                         **({"entidade": str(r.get("NOMEEMPRESA") or "").strip() or None} if somar else {}),
                         "fornecedor": fornecedor_sem_cpf(r.get("NOMEFOR")), "documento": documento_mascarado(r.get("CPFFORMATADO")),
                         "empenhado": round(emp, 2), "liquidado": round(liq, 2), "pago": round(pag, 2),
                         "descricao": sem_cpf((r.get("PRODU") or "").strip())[:200] or None})
        if nat and d:
            por_nat_mes[nat][d[5:7]] += emp
        tot["empenhado"] += emp; tot["liquidado"] += liq; tot["pago"] += pag
    despesas.sort(key=lambda x: (x["data"] or "", x["empenho"] or ""), reverse=True)

    # 2) diárias do ano
    diarias = []
    try:
        regs_diar = []
        for c_diar in codigos_diarias:  # somar: diárias de cada entidade do Executivo somado
            try:
                regs_diar += get_json(f"{base}/VersaoJson/" + DIAR.format(a=ANO, e=c_diar), tentativas=1, timeout=60)
            except Exception:
                if not somar:
                    raise
                avisos.append(f"diárias da entidade de código {c_diar} não responderam nesta coleta")
        for r in regs_diar:
            if not somar and r.get("NOMEEMPRESA") and not entidade_e_prefeitura(r["NOMEEMPRESA"], cidade):
                continue
            # 03/12/2026: nome do favorecido só de prefeito e vice (agentes políticos); servidor não tem nome nem descrição
            # gravados (a descrição costuma trazer o nome de quem viajou) — a página mostra as diárias somadas por cargo
            cargo = (r.get("CARGO") or "").strip() or None
            agente = bool(re.fullmatch(r"(VICE[ -])?PREFEIT[OA]( MUNICIPAL)?", norm(cargo)))
            diarias.append({"data": data_iso(r.get("DATA")), "favorecido": ((r.get("FAVORECIDO") or "").strip() or None) if agente else None,
                            "cargo": cargo, "valor": round(valor(r.get("VALOR")), 2)})
        if not diarias:
            nv["diarias"] = f"não verificado: o portal de transparência da prefeitura não publica diárias de {ANO} (a consulta volta vazia; tentativa em {hoje[:10]})"
    except Exception as e:
        nv["diarias"] = f"não verificado: a consulta de diárias não respondeu no portal da prefeitura ({type(e).__name__}; tentativa em {hoje[:10]})"

    # 3) folha: só totais por mês e por órgão; prefeito e vice com nome
    folha, agentes, meses_vazios, meses_pequenos = {}, {}, [], []
    for m in range(1, (_agora_local_cg().month if ANO == _agora_local_cg().year else 12) + 1):
        if time.monotonic() - t_inicio > TEMPO_MAX * 0.6:
            meses_vazios.append(f"{m:02d} (não lido: tempo)")
            continue
        try:
            fol = [r for r in get_json(f"{base}/VersaoJson/" + FOLHA.format(a=ANO, e=cod, m=m), tentativas=1, timeout=90)
                   if not r.get("NOMEEMPRESA") or entidade_e_prefeitura(r["NOMEEMPRESA"], cidade)]
        except Exception as e:
            fol, erro = None, type(e).__name__
        if fol is None:
            meses_vazios.append(f"{m:02d} (erro {erro})")
            continue
        if not fol:
            meses_vazios.append(f"{m:02d}")
            continue
        orgaos = defaultdict(lambda: {"servidores": 0, "proventos": 0.0, "descontos": 0.0})
        for r in fol:
            o = (r.get("DIVISAO") or r.get("LOCALDETRABALHO") or "não informado").strip() or "não informado"
            orgaos[o]["servidores"] += 1
            orgaos[o]["proventos"] += valor(r.get("PROVENTOS"))
            orgaos[o]["descontos"] += valor(r.get("DESCONTOS"))
            if pe.eh_primeiro_escalao(r.get("CARGO")) and (r.get("NOME") or "").strip():
                prov, desc = round(valor(r.get("PROVENTOS")), 2), round(valor(r.get("DESCONTOS")), 2)
                agentes.setdefault(f"{m:02d}", []).append(pe.item((r.get("NOME") or "").strip(), r.get("CARGO"), prov, desc,
                                                                  round(prov - desc, 2), r.get("DIVISAO") or r.get("LOCALDETRABALHO"), r))
        folha[f"{m:02d}"] = {"servidores": len(fol), "proventos": round(sum(o["proventos"] for o in orgaos.values()), 2),
                             "descontos": round(sum(o["descontos"] for o in orgaos.values()), 2),
                             "porOrgao": {k: {"servidores": v["servidores"], "proventos": round(v["proventos"], 2), "descontos": round(v["descontos"], 2)}
                                          for k, v in sorted(orgaos.items(), key=lambda kv: -kv[1]["proventos"])}}
        if len(fol) < MIN_SERVIDORES:
            meses_pequenos.append(f"{m:02d} ({len(fol)} servidores)")
    if not folha:
        nv["folha"] = (f"não verificado: o portal de transparência da prefeitura não publica a folha de pagamento de {ANO} "
                       f"(a consulta volta vazia ou com erro em todos os meses; tentativa em {hoje[:10]})")
    elif meses_pequenos:
        nv["folha"] = (f"não verificado: a folha publicada no portal está incompleta em {', '.join(meses_pequenos)} — menos de "
                       f"{MIN_SERVIDORES} servidores, abaixo do quadro de qualquer prefeitura de MS; os totais desses meses não são do quadro inteiro")
    if folha and not agentes:
        nv["primeiroEscalao"] = "não verificado: a folha publicada não traz prefeito, vice ou secretário titular identificável pelo cargo"

    # 4) outras entidades do Executivo no mesmo portal: só totais por natureza (para a conferência com o SICONFI). Só com
    # tempo de sobra: o arquivo da prefeitura já está gravado antes (abaixo, gravar()).
    outras, raw_outras = dict(outras_pre), {}
    gravar(cfg, cidade, cod, base, hoje, nomes, despesas, por_nat_mes, tot, diarias, folha, meses_vazios, agentes, outras, nv, avisos,
           entidades_somadas=entidades_somadas)
    vazios, falhas = 0, []
    # 03/12/2026: códigos até ENTIDADES_MAX (40); para depois de 10 códigos seguidos sem nada (a partir do 16)
    # somar: a consolidada já trouxe todas as entidades — varrer de novo duplicaria a soma na conferência
    for c in ([] if somar else range(1, ENTIDADES_MAX + 1)):
        if c > 15 and vazios >= 10:
            break
        if time.monotonic() - t_inicio > TEMPO_MAX * 0.9:
            avisos.append("outras entidades do Executivo não lidas por completo (tempo)")
            break
        if str(c) == str(cod):
            continue
        try:
            rr = get_json(f"{base}/VersaoJson/" + DESP.format(a=ANO, e=c), tentativas=3, timeout=90)
        except Exception as e:
            if getattr(getattr(e, "response", None), "status_code", None) == 500:
                vazios += 1  # o Fiorilli responde 500 para código de entidade que não existe (prévia de 03/12: 982 de 982)
                continue
            # 03/12/2026: código que dá erro NÃO é "vazio" (antes contava como vazio, em silêncio, e um fundo inteiro podia
            # ficar de fora — Sete Quedas sem o Fundo de Saúde). Fica registrado e a conferência dá "não verificado".
            st = getattr(getattr(e, "response", None), "status_code", None)
            falhas.append(f"{c} ({type(e).__name__}{f' {st}' if st else ''})")
            print(f"  ⚠️ {cidade}: entidade de código {c} não lida depois de 3 tentativas ({type(e).__name__}{f' {st}' if st else ''})", flush=True)
            continue
        if not rr:
            vazios += 1
            continue
        vazios = 0
        nome = sorted({str(r.get("NOMEEMPRESA")).strip() for r in rr if r.get("NOMEEMPRESA")})[:1]
        if nome and re.search(r"\bCAMARA\b", norm(nome[0])):
            continue
        pn = defaultdict(lambda: defaultdict(float))
        for r in rr:
            nat, d = natureza(r), data_iso(r.get("DATAE"))
            if nat and d:
                pn[nat][d[5:7]] += valor(r.get("EMPENHADO"))
        outras[str(c)] = {"nome": nome[0] if nome else None, "empenhos": len(rr),
                          "empenhadoPorNaturezaMes": {k: {m: round(v, 2) for m, v in sorted(ms.items())} for k, ms in sorted(pn.items())}}
        raw_outras[str(c)] = rr

    if falhas:
        avisos.append(f"outras entidades do Executivo não lidas: código(s) {', '.join(falhas)}")
    # 03/12/2026 (regra do dono): trava da consulta CONSOLIDADA. Toda entidade do Executivo que aparece nela com empenho
    # precisa ter sido lida (pelo nome do órgão); se não foi (código com 500, fora da faixa ou não lido), a prefeitura fica
    # "não verificado" com o nome da entidade — um fundo real nunca some da soma em silêncio. Consolidada indisponível:
    # vale a regra anterior (só o que foi lido por código).
    if somar:
        pass  # a soma veio da própria consolidada; a trava abaixo é para a leitura por código
    elif time.monotonic() - t_inicio <= TEMPO_MAX * 0.95:
        faltam, erro_cons = entidades_nao_lidas(base, cod, nomes, outras, completar=True)
        if erro_cons:
            print(f"  ℹ️ {cidade}: consulta consolidada indisponível ({erro_cons}); vale a leitura por código", flush=True)
        elif faltam:
            avisos.append("outras entidades do Executivo não lidas (aparecem com empenho na consulta consolidada): " + "; ".join(faltam))
            print(f"  ⚠️ {cidade}: entidade(s) com empenho na consolidada e não lidas: {'; '.join(faltam)}", flush=True)
    else:
        print(f"  ℹ️ {cidade}: sem tempo para a consulta consolidada; vale a leitura por código", flush=True)
    # 5) notas fiscais das liquidações, por fornecedor (13/12/2026, pedido do dono a partir de Aral Moreira): só nas
    # prefeituras ligadas na config ("notasFiscais": true) — é empenho a empenho no portal e leva minutos; as demais
    # entram quando o tempo de cada portal for medido. Entidade lida só pela consolidada (sem registros por código)
    # fica de fora das notas, com aviso — nunca em silêncio.
    notas = None
    if cfg.get("notasFiscais"):
        import prefeituras_notas as pnotas
        entidades = [{"codigo": str(cod), "nome": nomes[0] if nomes else cidade, "registros": bons}]
        for c, o in outras.items():
            if c in raw_outras:
                entidades.append({"codigo": c, "nome": o.get("nome") or f"entidade {c}", "registros": raw_outras[c]})
            else:
                avisos.append(f"notas fiscais: entidade {o.get('nome') or c} fora da coleta de notas (lida só pela consulta consolidada)")
        try:
            notas = pnotas.coletar_notas(base, ANO, entidades, get_json, valor, data_iso, natureza,
                                         paralelo=int(os.environ.get("PREFEITURA_NOTAS_PARALELO", "12")),
                                         log=lambda m: print(f"  {cidade}: {m}", flush=True))
            notas["coletadoEm"] = hoje
            if notas["divergencias"]:
                avisos.append(f"notas fiscais: {len(notas['divergencias'])} empenho(s) com divergência entre notas e liquidações (visível na página)")
        except Exception as e:
            nv["notasFiscais"] = f"não verificado: a coleta das notas fiscais não terminou ({type(e).__name__}; tentativa em {hoje[:10]})"
    gravar(cfg, cidade, cod, base, hoje, nomes, despesas, por_nat_mes, tot, diarias, folha, meses_vazios, agentes, outras, nv, avisos, notas,
           entidades_somadas=entidades_somadas)
    return {"status": "ok", "empenhos": len(despesas), "diarias": len(diarias), "mesesFolha": len(folha),
            **({"notasFiscais": notas["quantidade"]} if notas else {}),
            "naoVerificado": sorted(nv), "avisos": avisos}


def entidades_nao_lidas(base, cod, nomes, outras, ler=None, completar=False):
    """(["NOME (R$ x)" das entidades com empenho na consolidada que não foram lidas], erro ou None). Câmara fica de fora
    (é outro Poder). Comparação pelo nome do órgão, sem acento e sem diferença de caixa.
    10/12/2026 (correção de erro nosso): com completar=True, a entidade que a consulta por código não devolve (o portal
    responde erro 500 para ela, como o FUNTUR de Glória de Dourados, código 15) é lida das linhas da própria consulta
    consolidada do portal (mesma fonte, mesmo formato) e entra em `outras` com "origem"; só fica em "faltam" a que não
    tem código na consolidada."""
    ler = ler or (lambda: get_json(f"{base}/VersaoJson/" + DESP.format(a=ANO, e=cod).replace("MostraDadosConsolidado=False",
                                                                                           "MostraDadosConsolidado=True"),
                                   tentativas=2, timeout=300))
    try:
        rr = ler()
    except Exception as e:
        st = getattr(getattr(e, "response", None), "status_code", None)
        return [], f"{type(e).__name__}{f' {st}' if st else ''}"
    if not rr:
        return [], "a consulta veio vazia"
    soma = defaultdict(float)
    for r in rr:  # a consolidada traz o código (EMPRESA) e o nome (NOMEEMPRESA) de cada entidade
        soma[(str(r.get("EMPRESA") or "").strip(), str(r.get("NOMEEMPRESA") or "").strip())] += valor(r.get("EMPENHADO"))
    lidos = {norm(n) for n in nomes} | {norm(o.get("nome")) for o in outras.values() if o.get("nome")}
    cods = {str(cod)} | {str(c) for c in outras}
    if completar:
        novas = defaultdict(list)
        for r in rr:
            c, n = str(r.get("EMPRESA") or "").strip(), str(r.get("NOMEEMPRESA") or "").strip()
            if c and c not in cods and norm(n) not in lidos and not re.search(r"\bCAMARA\b", norm(n)):
                novas[(c, n)].append(r)
        for (c, n), linhas in novas.items():
            pn = defaultdict(lambda: defaultdict(float))
            for r in linhas:
                nat, d = natureza(r), data_iso(r.get("DATAE"))
                if nat and d:
                    pn[nat][d[5:7]] += valor(r.get("EMPENHADO"))
            if not pn:
                continue
            outras[c] = {"nome": n or None, "empenhos": len(linhas), "origem": "consulta consolidada do portal (a consulta por código dá erro na fonte)",
                         "empenhadoPorNaturezaMes": {k: {m: round(v, 2) for m, v in sorted(ms.items())} for k, ms in sorted(pn.items())}}
        lidos |= {norm(o.get("nome")) for o in outras.values() if o.get("nome")}
        cods |= {str(c) for c in outras}
    faltam = [f"{n or 'entidade sem nome'}{f' (código {c})' if c else ''}: R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
              for (c, n), v in sorted(soma.items(), key=lambda x: -abs(x[1]))
              if abs(v) >= 0.005 and c not in cods and norm(n) not in lidos and not re.search(r"\bCAMARA\b", norm(n))]
    return faltam, None


def _trabalho(cfg, fila):
    try:
        if cfg.get("sistema") in ("Betha Cloud", "Quality Sistemas", "Megasoft", "Elotech", "Ágili"):  # 14/12/2026 (configs *_portais.json)
            if cfg["sistema"] == "Quality Sistemas":
                import coletar_quality as cq
                d = cq.coletar_prefeitura(cfg)
            elif cfg["sistema"] == "Megasoft":
                import coletar_megasoft as cm
                d = cm.coletar_prefeitura(cfg)
            elif cfg["sistema"] == "Elotech":
                import coletar_elotech as ce
                d = ce.coletar_prefeitura(cfg)
            elif cfg["sistema"] == "Ágili":
                import coletar_agili as ca
                d = ca.coletar_prefeitura(cfg)
            else:
                import coletar_betha as cb
                d = cb.coletar_prefeitura(cfg)
            fila.put({"status": "ok", "empenhos": (d.get("despesas") or {}).get("empenhos"),
                      "diarias": (d.get("diarias") or {}).get("quantidade"),
                      "mesesFolha": len((d.get("folha") or {}).get("porMes") or {}),
                      "naoVerificado": sorted((d.get("naoVerificado") or {}).keys()),
                      "avisos": d.get("avisos") or []})
            return
        fila.put(coletar_prefeitura(cfg))
    except Exception as e:
        fila.put({"status": "sem_resposta", "motivo": f"o portal não respondeu ({type(e).__name__}: {str(e)[:120]}); o dado anterior foi mantido"})


def situacao(desde, agora):
    try:
        dias = (datetime.fromisoformat(agora[:19]) - datetime.fromisoformat(desde[:19])).days
    except Exception:
        dias = 0
    return ("fora_do_ar" if dias >= DIAS_FORA else "sem_resposta"), dias


def main(filtro=None):
    cfgs = [c for c in json.load(open(CONFIG, encoding="utf-8"))["prefeituras"] if not filtro or c["cidade"] in filtro]
    for arq, sistema in (("betha_portais.json", "Betha Cloud"), ("quality_portais.json", "Quality Sistemas"), ("megasoft_portais.json", "Megasoft"), ("elotech_portais.json", "Elotech"), ("agili_portais.json", "Ágili")):
        try:  # só portais com "coletar": true (14/12/2026, expansão do interior)
            cfgs += [{**c, "sistema": sistema}
                     for c in json.load(open(RAIZ / "config" / arq, encoding="utf-8"))["portais"]
                     if c["tipo"] == "prefeitura" and c.get("coletar") and (not filtro or c["cidade"] in filtro)]
        except Exception:
            pass
    agora = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")
    try:
        ant = json.load(open(STATUS, encoding="utf-8")).get("prefeituras") or {}
    except Exception:
        ant = {}
    out, fila_cfg, rodando = {}, list(cfgs), []
    while fila_cfg or rodando:
        while fila_cfg and len(rodando) < PARALELO:
            cfg = fila_cfg.pop(0)
            q = mp.Queue()
            p = mp.Process(target=_trabalho, args=(cfg, q), daemon=True)
            p.start()
            rodando.append((cfg, p, q, time.monotonic()))
        time.sleep(0.5)
        for item in list(rodando):
            cfg, p, q, t0 = item
            r = None
            if not q.empty():
                r = q.get()
            elif not p.is_alive():
                r = {"status": "sem_resposta", "motivo": "o processo da coleta terminou sem resposta; o dado anterior foi mantido"}
            elif time.monotonic() - t0 > TEMPO_MAX:
                p.terminate()
                r = {"status": "tempo_esgotado", "motivo": f"passou de {TEMPO_MAX} s; o dado anterior foi mantido"}
            if r is None:
                continue
            rodando.remove(item)
            p.join(5)
            r["segundos"] = round(time.monotonic() - t0, 1)
            sl, a = slug(cfg["cidade"]), ant.get(slug(cfg["cidade"])) or {}
            ok = r["status"] == "ok"
            reg = {"cidade": cfg["cidade"], "sistema": cfg.get("sistema") or "Fiorilli SCPI",
                   "ultimaTentativa": agora, **r,
                   "ultimaColetaOk": agora if ok else a.get("ultimaColetaOk")}
            if ok:
                reg.update(situacao="no_ar", semRespostaDesde=None)
            else:
                desde = a.get("semRespostaDesde") or a.get("ultimaColetaOk") or agora
                sit, dias = situacao(desde, agora)
                reg.update(situacao=sit, semRespostaDesde=desde, diasSemResposta=dias)
            out[sl] = reg
            log(f"Prefeitura de {cfg['cidade']}: {r['status']}" + (f" — {r.get('empenhos')} empenhos, {r.get('diarias')} diárias, "
                                                                     f"{r.get('mesesFolha')} meses de folha, não verificado: {r.get('naoVerificado') or '—'}"
                                                                     if ok else f" — {r.get('motivo')}") + f" ({r['segundos']} s)")
            for av in r.get("avisos") or []:
                log(f"  ⚠️ {cfg['cidade']}: {av}")
    if filtro:
        ant.update(out)
        out = ant
    STATUS.write_text(json.dumps({"geradoEm": agora, "tempoMaximoPorPrefeitura": TEMPO_MAX, "prefeituras": out}, ensure_ascii=False, indent=1), encoding="utf-8")
    n_ok = sum(1 for v in out.values() if v.get("status") == "ok")
    log(f"✅ prefeituras do interior: {n_ok} coletadas de {len(out)} (Fiorilli + Betha + Quality)")


if __name__ == "__main__":
    main(set(sys.argv[1:]) or None)
