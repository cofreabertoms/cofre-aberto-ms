#!/usr/bin/env python3
"""
Cofre Aberto MS — Script de coleta automática de dados
Roda via GitHub Actions todo dia às 6h BRT

Fontes:
- Câmara Federal: dadosabertos.camara.leg.br (lista) + camara.leg.br/cotas/Ano-AAAA.csv.zip (CEAP completo)
- Senado Federal: adm.senado.gov.br/ergon-ng-reports (API REST)
- ALEMS: transparencia2.al.ms.gov.br/ceap (API JSON própria, token por deputado)
"""

import sys as _sys_cg, pathlib as _pl_cg  # noqa: E401
_sys_cg.path.insert(0, str(_pl_cg.Path(__file__).resolve().parent))
from datas_cg import hoje as _hoje_cg, agora as _agora_cg, agora_local as _agora_local_cg  # noqa: E402,F401 — datas em Campo Grande
import json, requests, csv, io, os, sys, time
from datetime import datetime, date, timedelta
from pathlib import Path

import re as _re
PASSAGEM = _re.compile(r"SIGEPA|PASSAGE[MN]S? A[EÉ]REA - RPA", _re.I)  # na API da Câmara só estas não vêm com o sinal invertido (o reembolso de passagem vem)
# Paginação da API da Câmara (/deputados/{id}/despesas): sem ordenação, repete e pula despesas entre as páginas (a
# mesma deputada veio com 472 e com 360 linhas, 61 repetidas, em duas leituras seguidas); ordenada pela data no ano
# inteiro, também perde linhas (um deputado veio com 351 de 490). Lida mês a mês (cada mês cabe numa página de 100),
# ordenada pela data, a leitura é completa e igual entre rodadas.
ORDEM_API = {"ordenarPor": "dataDocumento", "ordem": "ASC"}


def despesas_api_por_mes(dep_id, ano, timeout=30, get=None):
    """Todas as despesas do deputado no ano pela API, mês a mês (ordenadas pela data dentro do mês). Levanta exceção
    se alguma página não vier — leitura parcial não serve."""
    get = get or (lambda params: requests.get(f"https://dadosabertos.camara.leg.br/api/v2/deputados/{dep_id}/despesas",
                                              params=params, headers=HEADERS, timeout=timeout))
    hoje = _hoje_cg()
    ult = 12 if int(ano) < hoje.year else hoje.month
    out = []
    for mes in range(1, ult + 1):
        pagina = 1
        while True:
            r = get({"ano": ano, "mes": mes, "itens": 100, "pagina": pagina, **ORDEM_API})
            r.raise_for_status()
            j = r.json()
            out += [{**it, "ano": it.get("ano") or ano, "mes": it.get("mes") or mes} for it in (j.get("dados") or [])]
            if not any(l.get("rel") == "next" for l in j.get("links") or []):
                break
            pagina += 1
    return out

ROOT = Path(__file__).parent.parent
DADOS = ROOT / "dados"
sys.path.insert(0, str(Path(__file__).parent))
from ano_ref import ano_referencia
import limite_cgu
# Ano de referência: vira em 1º de fevereiro (ver scripts/ano_ref.py) — em janeiro
# ainda chegam as notas de dezembro, então o ano anterior fecha completo.
ANO = ano_referencia()
MESES_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def mes_fim_periodo():
    """Último mês do período coletado, em português (dez se o ano de referência já fechou)."""
    return "dez" if ANO < _hoje_cg().year else MESES_PT[_hoje_cg().month - 1]


def mesmo_ano(dados_ant):
    """Os dados anteriores são do mesmo ano de referência? (na virada, não podem ser reaproveitados)"""
    return (dados_ant or {}).get("ano", 2026) == ANO
hoje = _agora_local_cg().strftime("%Y-%m-%dT%H:%M:%S")

# Headers padrão para evitar bloqueios
HEADERS = {
    "User-Agent": "CoffreAbertoMS/1.0 (github.com/cofre-aberto-ms; transparencia publica)",
    "Accept": "application/json",
}

def get_com_retry(url, tentativas=3, **kwargs):
    headers = {**HEADERS, **kwargs.pop("headers", {})}
    for i in range(tentativas):
        try:
            if "api.portaldatransparencia.gov.br" in url:
                limite_cgu.esperar_vez()  # cada tentativa conta: 400/min de dia, 700/min de madrugada — passar suspende o token
            r = requests.get(url, headers=headers, timeout=60, **kwargs)
            r.raise_for_status()
            return r
        except Exception as e:
            if i == tentativas - 1:
                raise
            st = getattr(getattr(e, "response", None), "status_code", None)
            if st == 429:  # limite da API: espera o que ela pedir (Retry-After) ou 30–60 s, até 2 repetições
                espera = limite_cgu.espera_429(e.response.headers.get("Retry-After"))
                log(f"  429 (limite de requisições) — esperando {espera:.0f} s antes da repetição {i + 1} de {tentativas - 1}")
                time.sleep(espera)
                continue
            log(f"  Tentativa {i+1} falhou, tentando novamente...")
            time.sleep(5)


def log(msg): print(f"[{_agora_local_cg().strftime('%H:%M:%S')}] {msg}")
def salvar(nome, data):
    path = DADOS / nome
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    log(f"✅ {nome} salvo ({path.stat().st_size//1024}KB)")

# ============================================================
# CEAP — arquivo completo da Câmara (camara.leg.br/cotas/Ano-AAAA.csv.zip)
# ============================================================
# O endpoint /deputados/{id}/despesas da API passou a devolver lista vazia
# (desde ago/2026, para qualquer ano). O arquivo anual completo, publicado
# pela própria Câmara e atualizado diariamente, tem as mesmas notas — é a
# fonte primária; a API por deputado fica só como fallback.
_CEAP_BULK = {}

def _cnpj_publico(txt, nome=None):
    # CPF nunca vai para arquivo público (regra do projeto): só CNPJ de 14 dígitos que não
    # seja CPF completado com zeros à esquerda (formato que alguns portais Fiorilli devolvem).
    # 25/12/2026 (erro nosso, aprovado pelo dono em 25/12/2026): a regra antiga descartava todo número começado
    # por "000" e apagava CNPJ verdadeiro (Banco do Brasil 00.000.000/0001-91); agora vale a regra única de
    # scripts/regra_cnpj.py (CNPJ válido e não CPF completado com zeros).
    from regra_cnpj import e_empresa
    n = "".join(ch for ch in str(txt or "") if ch.isdigit())
    if len(n) == 14 and e_empresa(n, nome):
        return (txt or "").strip() if isinstance(txt, str) else n
    return None

def _cnpj_valido(n):
    if len(n) != 14 or len(set(n)) == 1:
        return False
    def dv(s, w):
        r = sum(int(x) * y for x, y in zip(s, w)) % 11
        return "0" if r < 2 else str(11 - r)
    return dv(n[:12], [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) == n[12] and \
        dv(n[:13], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) == n[13]


def _formata_cnpj_cpf(txt):
    # O CSV da Câmara traz a máscara deslocada (ex.: "049.904.400/0019-4")
    n = "".join(ch for ch in (txt or "") if ch.isdigit())
    if len(n) == 14:
        # placeholder/inválido da fonte (ex.: telefonia) não é CNPJ: não publicar como número
        return f"{n[:2]}.{n[2:5]}.{n[5:8]}/{n[8:12]}-{n[12:]}" if _cnpj_valido(n) else None
    if len(n) == 11:
        return f"{n[:3]}.{n[3:6]}.{n[6:9]}-{n[9:]}"
    return (txt or "").strip()

def salvar_notas_por_uf(pasta, ids_uf, notas_por_id, fonte):
    """Grava dados/<pasta>/<UF>.json = {"deputados"/"parlamentares": {id: [notas]}}.
    Um arquivo por estado: o painel só baixa o do parlamentar que o usuário abrir.
    Se notas_por_id estiver vazio (fonte fora do ar), não mexe nos arquivos."""
    if not notas_por_id:
        log(f"  ⚠️ Sem notas para {pasta} — mantendo arquivos anteriores")
        return
    por_uf = {}
    for pid, uf in ids_uf:
        if not uf:
            continue
        por_uf.setdefault(uf, {})[str(pid)] = notas_por_id.get(pid, [])
    def compacta(n):
        # sem campos vazios nem "mes" (já está na data) — reduz o arquivo ~40%
        return {k: v for k, v in n.items() if v not in (None, "") and k != "mes"}
    (DADOS / pasta).mkdir(parents=True, exist_ok=True)
    for uf, mapa in sorted(por_uf.items()):
        cab = {"ultimaAtualizacao": hoje, "ano": ANO, "uf": uf, "fonte": fonte,
               "totalNotas": sum(len(v) for v in mapa.values())}
        # JSON compacto, uma linha por parlamentar (diffs diários pequenos)
        linhas = [f"{json.dumps(pid)}:{json.dumps([compacta(n) for n in notas], ensure_ascii=False, separators=(',', ':'))}"
                  for pid, notas in sorted(mapa.items(), key=lambda x: int(x[0]))]
        texto = json.dumps(cab, ensure_ascii=False)[:-1] + ',"parlamentares":{\n' + ",\n".join(linhas) + "\n}}\n"
        path = DADOS / pasta / f"{uf}.json"
        path.write_text(texto, encoding="utf-8")
    log(f"✅ {pasta}/: {len(por_uf)} estados salvos")


def carregar_ceap_bulk(ano):
    """Devolve {ideCadastro: {"cotaGastaAno", "ceapCategorias", "totalNotasFiscais", "despesas"}}
    ou None se o arquivo não puder ser baixado/lido."""
    if ano in _CEAP_BULK:
        return _CEAP_BULK[ano]
    import zipfile, tempfile
    url = f"https://www.camara.leg.br/cotas/Ano-{ano}.csv.zip"
    log(f"Baixando CEAP completo da Câmara ({url})...")
    try:
        with tempfile.TemporaryFile() as tmp:
            with requests.get(url, headers={**HEADERS, "Accept": "*/*"}, timeout=300, stream=True) as r:
                r.raise_for_status()
                for bloco in r.iter_content(1 << 20):
                    tmp.write(bloco)
            tmp.seek(0)
            z = zipfile.ZipFile(tmp)
            nome_csv = next(n for n in z.namelist() if n.lower().endswith(".csv"))
            por_dep = {}
            with z.open(nome_csv) as f:
                leitor = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"), delimiter=";")
                linhas_ms = [row for row in leitor if (row.get("sgUF") or "").strip().upper() == "MS"]
                # 23/12/2026: o arquivo anual passou a trazer o vlrLiquido com o sinal invertido nas despesas comuns,
                # como a API desde nov/2026 (passagens do SIGEPA não). Mesma detecção da API, pela própria resposta.
                inv_arq = arquivo_invertido(linhas_ms)
                if inv_arq:
                    log("  ⚠️ arquivo anual com o valor líquido invertido nas despesas comuns — sinal corrigido (como na API)")
                for row in linhas_ms:
                    try:
                        dep_id = int(row.get("ideCadastro") or 0)
                    except ValueError:
                        continue
                    if not dep_id:
                        continue  # (só MS: 26/11/2026, "Foco em MS", inclusive suplentes que exerceram no ano)
                    valor = float((row.get("vlrLiquido") or "0").replace(",", ".") or 0)
                    if inv_arq and not PASSAGEM.search(row.get("txtDescricao") or ""):
                        valor = -valor
                    d = por_dep.setdefault(dep_id, {"total": 0.0, "cats": {}, "despesas": [], "uf": row.get("sgUF")})
                    cat = row.get("txtDescricao") or "Outros"
                    d["total"] += valor
                    d["cats"][cat] = d["cats"].get(cat, 0) + valor
                    mes = int(row.get("numMes") or 0) or None
                    d["despesas"].append({
                        "data": (row.get("datEmissao") or "")[:10] or (f"{ano}-{mes:02d}-01" if mes else None),
                        "categoria": cat,
                        "fornecedor": (row.get("txtFornecedor") or "").strip(),
                        "cnpjCpfFornecedor": _formata_cnpj_cpf(row.get("txtCNPJCPF")),
                        "valor": round(valor, 2),
                        "doc": (row.get("txtNumero") or "").strip(),
                        "urlNotaFiscal": row.get("urlDocumento") or None,
                        "mes": mes,
                        "codDocumento": (row.get("ideDocumento") or "").strip() or None,
                    })
    except Exception as e:
        log(f"  ⚠️ CEAP completo indisponível: {e} — usando API por deputado")
        _CEAP_BULK[ano] = None
        return None

    # O arquivo anual da Câmara demora a receber os lançamentos recentes, e em 2026 deixou de trazer as passagens
    # aéreas do SIGEPA. A API tem os dois: completa o que falta no arquivo (o arquivo prevalece quando chegar).
    # 03/12/2026: olhar o próprio arquivo ANTES de completar os meses encolhidos. Antes, as passagens do SIGEPA trazidas
    # pela API nesse complemento faziam parecer que o arquivo já tinha SIGEPA, e as passagens novas (de meses que não
    # encolheram) ficavam de fora — Marcos Pollon (R$ 2.158,12) e Rodolfo Nogueira (R$ 1.580,14) desde 26/11.
    sigepa_no_arquivo = any("SIGEPA" in c for d in por_dep.values() for c in d["cats"])
    try:
        complementar_encolhidos(por_dep, _notas_publicadas(ano), ano)
    except Exception as e:
        log(f"  ⚠️ complemento dos meses encolhidos falhou: {e} — a proteção da publicação decide")
    ordem = sorted(por_dep)  # só MS (o arquivo já vem filtrado por UF)
    n_api = n_dup = 0
    for dep_id, itens in despesas_api_de(ordem, ano).items():
        d = por_dep[dep_id]
        novas, dups = complemento_api(d["despesas"], itens, incluir_sigepa=not sigepa_no_arquivo)
        for n in novas:
            d["total"] += n["valor"]
            d["cats"][n["categoria"]] = d["cats"].get(n["categoria"], 0) + n["valor"]
            d["despesas"].append(n)
        n_api += len(novas)
        n_dup += dups
    n_sinal = sum(sinalizar_duplicidade_arquivo(d["despesas"]) for d in por_dep.values())
    log(f"  CEAP {ano}: {n_api} notas completadas pela API (ainda fora do arquivo anual); {n_dup} problema(s) na fonte (API); "
        f"{n_sinal} nota(s) do arquivo anual sinalizadas como possível reembolso em duplicidade")

    resultado = {}
    for dep_id, d in por_dep.items():
        d["despesas"].sort(key=lambda x: x["data"] or "", reverse=True)
        resultado[dep_id] = {
            "cotaGastaAno": round(d["total"], 2),
            "ceapCategorias": [{"categoria": k, "valor": round(v, 2)}
                               for k, v in sorted(d["cats"].items(), key=lambda x: -x[1])],
            "totalNotasFiscais": len(d["despesas"]),
            "despesas": d["despesas"],
        }
    log(f"  CEAP {ano}: {sum(x['totalNotasFiscais'] for x in resultado.values())} notas de {len(resultado)} deputados")
    _CEAP_BULK[ano] = resultado
    return resultado


def arquivo_invertido(linhas):
    """Arquivo anual (CSV): mesma regra de api_invertida — se a maioria das despesas comuns com documento positivo
    vem com líquido negativo, o arquivo está invertido (visto em 23/12/2026: 2.114 de 2.134 linhas de MS)."""
    num = lambda v: float((v or "0").replace(",", ".") or 0)
    comuns = [r for r in linhas if not PASSAGEM.search(r.get("txtDescricao") or "") and num(r.get("vlrDocumento")) > 0]
    neg = sum(1 for r in comuns if num(r.get("vlrLiquido")) < 0)
    return bool(comuns) and neg > len(comuns) / 2


def api_invertida(itens):
    """A API da Câmara passou (nov/2026) a devolver o valorLiquido com o sinal invertido em relação ao arquivo anual
    oficial em todas as despesas comuns (as passagens do SIGEPA não). Detecta pela própria resposta: se a maioria das
    despesas comuns com documento positivo vem com líquido negativo, a resposta está invertida."""
    comuns = [x for x in itens if not PASSAGEM.search(x.get("tipoDespesa") or "") and float(x.get("valorDocumento") or 0) > 0]
    neg = sum(1 for x in comuns if float(x.get("valorLiquido") or 0) < 0)
    return bool(comuns) and neg > len(comuns) / 2


def _valor_api(item, invertida=False):
    """Valor líquido de uma despesa da API, com o sinal do arquivo anual oficial da Câmara (conferido centavo por centavo)."""
    liq = float(item.get("valorLiquido") or 0)
    if PASSAGEM.search(item.get("tipoDespesa") or ""):  # SIGEPA, RPA...
        return liq  # passagens: sinal certo (negativo = estorno de bilhete)
    return -liq if invertida else liq


ORIGEM_API = "API da Câmara (ainda não está no arquivo anual)"


# 26/11/2026 — arquivo anual da Câmara incompleto (desde 25/11 traz menos notas que a versão publicada). Quando a queda
# passa do limite da proteção da publicação (total −2% ou notas −10%, tests/test_variacoes.py), os meses que encolheram
# de cada deputado são lidos da API, mês a mês e por data; as notas que faltam no arquivo entram marcadas com esta
# origem. Cada coleta recomeça do arquivo: quando ele se normalizar, volta a prevalecer sozinho. A proteção continua:
# se arquivo + API ainda ficarem abaixo da versão publicada, a versão anterior é mantida.
LIMITE_TOTAL, LIMITE_NOTAS = 0.98, 0.90


def origem_incompleto(hoje=None):
    return f"API da Câmara (arquivo anual incompleto em {(hoje or _hoje_cg()).strftime('%d/%m')})"


def _mes_da_nota(n):
    m = n.get("mes")
    if m:
        return int(m)
    d = str(n.get("data") or "")
    return int(d[5:7]) if len(d) >= 7 and d[5:7].isdigit() else None


def _por_mes(notas):
    out = {}
    for n in notas:
        m = _mes_da_nota(n)
        if m:
            c = out.setdefault(m, [0, 0.0])
            c[0] += 1
            c[1] += float(n.get("valor") or 0)
    return out


def arquivo_encolheu(por_dep, publicado):
    """(encolheu, total_arquivo, total_publicado, notas_arquivo, notas_publicadas) dos deputados da versão publicada."""
    ta = tp = na = np_ = 0
    for dep_id, notas_pub in publicado.items():
        arq = (por_dep.get(dep_id) or {}).get("despesas") or []
        ta += sum(float(n.get("valor") or 0) for n in arq)
        na += len(arq)
        tp += sum(float(n.get("valor") or 0) for n in notas_pub)
        np_ += len(notas_pub)
    encolheu = bool(publicado) and ((tp > 1000 and ta < tp * LIMITE_TOTAL) or (np_ > 20 and na < np_ * LIMITE_NOTAS))
    return encolheu, ta, tp, na, np_


def meses_encolhidos(notas_arquivo, notas_publicadas):
    """Meses em que o arquivo tem menos notas ou menos valor que a versão publicada (ordem crescente)."""
    a, p = _por_mes(notas_arquivo), _por_mes(notas_publicadas)
    return sorted(m for m, (n, v) in p.items() if a.get(m, [0, 0.0])[0] < n or a.get(m, [0, 0.0])[1] < v - 0.01)


def despesas_api_meses(dep_id, ano, meses, tentativas=4, espera=time.sleep, get=None):
    """Despesas do deputado só nos meses pedidos, mês a mês, ordenadas pela data (ORDEM_API), com novas tentativas
    por página. {mes: itens}; mês que não veio inteiro fica de fora (leitura parcial não serve)."""
    get = get or (lambda params: requests.get(f"https://dadosabertos.camara.leg.br/api/v2/deputados/{dep_id}/despesas",
                                              params=params, headers=HEADERS, timeout=40))
    out = {}
    for mes in meses:
        itens, pagina, ok = [], 1, True
        while ok:
            for t in range(1, tentativas + 1):
                try:
                    r = get({"ano": ano, "mes": mes, "itens": 100, "pagina": pagina, **ORDEM_API})
                    r.raise_for_status()
                    j = r.json()
                    break
                except Exception:
                    if t == tentativas:
                        ok = False
                        break
                    espera(3 * t)
            if not ok:
                break
            itens += [{**it, "ano": it.get("ano") or ano, "mes": it.get("mes") or mes} for it in (j.get("dados") or [])]
            if not any(l.get("rel") == "next" for l in j.get("links") or []):
                break
            pagina += 1
            espera(0.3)
        if ok:
            out[mes] = itens
    return out


def complementar_encolhidos(por_dep, publicado, ano, hoje=None, ler=None):
    """Completa pela API os meses que encolheram no arquivo anual. Devolve {dep_id: {"meses": [...], "lidos": [...],
    "novas": n}} (vazio quando o arquivo não encolheu além do limite)."""
    encolheu, ta, tp, na, np_ = arquivo_encolheu(por_dep, publicado)
    if not encolheu:
        return {}
    log(f"  ⚠️ arquivo anual da Câmara abaixo da versão publicada ({na} notas, R$ {ta:,.2f} × {np_} notas, R$ {tp:,.2f}) — "
        "completando pela API os meses que encolheram")
    ler = ler or (lambda dep_id, meses: despesas_api_meses(dep_id, ano, meses))
    rel, rotulo = {}, origem_incompleto(hoje)
    for dep_id, notas_pub in publicado.items():
        d = por_dep.setdefault(dep_id, {"total": 0.0, "cats": {}, "despesas": [], "uf": "MS"})
        meses = meses_encolhidos(d["despesas"], notas_pub)
        if not meses:
            continue
        lidos = ler(dep_id, meses)
        itens = [it for m in sorted(lidos) for it in lidos[m]]
        novas, _ = complemento_api(d["despesas"], itens, incluir_sigepa=True)
        for n in novas:
            n["origem"] = rotulo
            d["total"] += n["valor"]
            d["cats"][n["categoria"]] = d["cats"].get(n["categoria"], 0) + n["valor"]
            d["despesas"].append(n)
        rel[dep_id] = {"meses": meses, "lidos": sorted(lidos), "novas": len(novas)}
        faltou = [m for m in meses if m not in lidos]
        log(f"    deputado {dep_id}: meses {meses} → {len(novas)} notas da API" + (f"; sem resposta nos meses {faltou}" if faltou else ""))
    encolheu, ta, tp, na, np_ = arquivo_encolheu(por_dep, publicado)
    log(f"  arquivo + API: {na} notas, R$ {ta:,.2f} (versão publicada: {np_} notas, R$ {tp:,.2f})"
        + (" — ainda abaixo: a proteção da publicação mantém a versão anterior" if encolheu else ""))
    return rel


def _notas_publicadas(ano):
    """{dep_id: notas} da versão publicada de deputados_federais_ms.json (só do mesmo ano)."""
    try:
        pub = json.load(open(DADOS / "deputados_federais_ms.json", encoding="utf-8"))
    except Exception:
        return {}
    if str(pub.get("ano") or ano) != str(ano):
        return {}
    return {d["id"]: d.get("despesas") or [] for d in pub.get("deputados", []) if d.get("despesas")}


def _nota_api(it, invertida):
    # 18/12/2026 (erro nosso): a API não informa dataDocumento na telefonia coletiva nem na
    # complementação do auxílio-moradia; o arquivo anual grava essas notas no dia 01 do mês.
    # Sem normalizar, a mesma nota entrava duas vezes (dia 01 × data nula na chave do complemento).
    data = (it.get("dataDocumento") or "")[:10] or None
    if not data and it.get("ano") and it.get("mes"):
        data = f"{int(it['ano']):04d}-{int(it['mes']):02d}-01"
    return {"data": data, "categoria": it.get("tipoDespesa"),
            "fornecedor": (it.get("nomeFornecedor") or "").strip(), "cnpjCpfFornecedor": _formata_cnpj_cpf(it.get("cnpjCpfFornecedor")),
            "valor": round(_valor_api(it, invertida), 2), "doc": (it.get("numDocumento") or "").strip(),
            "urlNotaFiscal": it.get("urlDocumento") or None, "mes": it.get("mes"), "codDocumento": str(it.get("codDocumento") or "") or None}


def complemento_api(notas_arquivo, itens_api, incluir_sigepa=True):
    """Notas da API que ainda não estão no arquivo anual: (novas, n_duplicidades).
    Casa pelo código do documento + valor (a API usa o mesmo código para bilhete e reembolso parcial, então só o
    código não basta); nota comum cujo código + nº + data já estão no arquivo com outro valor não entra (é diferença
    de valor). Código igual com nº/data diferentes é nota distinta — fatura coletiva de telefonia repete o código
    entre meses e deputados (17/12/2026: o arquivo perdeu a telefonia de 4 deputados e o complemento descartou
    R$ 15.829,36 por esse código repetido). Nota da API igual a uma do arquivo (CNPJ/CPF, nº, valor e data) mas com outro código = possível
    duplicidade na fonte: não entra no total; a nota do arquivo fica marcada com os dois códigos."""
    import re as _r
    dig = lambda t: _r.sub(r"\D", "", str(t or ""))
    inv = api_invertida(itens_api)
    chave_nota = lambda n: (str(n.get("codDocumento") or ""), round(n["valor"], 2),
                            str(n.get("doc") or "").strip(), (n.get("data") or "")[:10])
    no_arquivo = {chave_nota(n) for n in notas_arquivo}
    cod_arquivo = {(str(n["codDocumento"]), str(n.get("doc") or "").strip(), (n.get("data") or "")[:10])
                   for n in notas_arquivo if n.get("codDocumento")}
    por_conteudo = {}
    for n in notas_arquivo:
        por_conteudo.setdefault((dig(n.get("cnpjCpfFornecedor")), n.get("doc"), round(n["valor"], 2), (n.get("data") or "")[:10]), n)
    novas, dups = [], 0
    for it in itens_api:
        sig = PASSAGEM.search(it.get("tipoDespesa") or "")
        if sig and not incluir_sigepa:
            continue
        n = _nota_api(it, inv)
        if not n["valor"] or chave_nota(n) in no_arquivo:
            continue
        if not sig and (n["codDocumento"], str(n.get("doc") or "").strip(), (n.get("data") or "")[:10]) in cod_arquivo:
            continue  # a mesma nota está no arquivo com outro valor: diferença de valor (o conferidor mostra)
        igual = por_conteudo.get((dig(n["cnpjCpfFornecedor"]), n["doc"], n["valor"], (n["data"] or "")[:10]))
        if igual is not None and igual.get("codDocumento") and igual.get("codDocumento") != n["codDocumento"]:
            pd = igual.setdefault("possivelDuplicidade", {"texto": "problema na fonte (Câmara): a mesma nota aparece com dois códigos de documento",
                                                          "codigos": [igual["codDocumento"]]})
            if n["codDocumento"] not in pd["codigos"]:
                pd["codigos"].append(n["codDocumento"])
                dups += 1
            continue
        n["origem"] = ORIGEM_API
        novas.append(n)
        no_arquivo.add(chave_nota(n))
    return novas, dups


def sinalizar_duplicidade_arquivo(notas):
    """O site segue o arquivo anual oficial: quando o próprio arquivo traz a mesma nota duas vezes (mesmo nº, valor,
    CNPJ/CPF e data, com códigos de documento diferentes), as duas continuam no total e cada uma é sinalizada.
    Duplicidade da fonte é sinalizada, nunca corrigida pelo site. Devolve quantas notas foram sinalizadas."""
    import re as _r
    dig = lambda t: _r.sub(r"\D", "", str(t or ""))
    grupos = {}
    for n in notas:
        doc = str(n.get("doc") or "").strip()
        if not doc or doc.lower() in ("s/n", "sn", "0") or PASSAGEM.search(n.get("categoria") or "") or n.get("origem"):
            continue
        grupos.setdefault((dig(n.get("cnpjCpfFornecedor")), doc, round(n["valor"], 2), (n.get("data") or "")[:10]), []).append(n)
    total = 0
    for xs in grupos.values():
        cods = [str(x.get("codDocumento")) for x in xs if x.get("codDocumento")]
        if len(xs) > 1 and len(set(cods)) == len(xs):
            texto = ("sinal de atenção: possível reembolso em duplicidade — a Câmara registrou a mesma nota "
                     f"{'duas' if len(xs) == 2 else len(xs)} vezes (códigos {' e '.join(cods) if len(cods) == 2 else ', '.join(cods)})")
            for x in xs:
                x["sinalAtencao"] = {"texto": texto, "codigos": cods}
            total += len(xs)
    return total


def despesas_api_de(dep_ids, ano, limite_seg=9 * 60):
    """{dep_id: [despesas da API no ano]} lidas mês a mês por deputado (em paralelo, com limite de tempo)."""
    from concurrent.futures import ThreadPoolExecutor
    t0 = time.monotonic()

    def um(dep_id):
        if time.monotonic() - t0 > limite_seg:
            return dep_id, None
        try:
            return dep_id, despesas_api_por_mes(dep_id, ano)
        except Exception:
            return dep_id, None

    res, sem = {}, []
    with ThreadPoolExecutor(8) as ex:
        for dep_id, itens in ex.map(um, dep_ids):
            if itens is None:
                sem.append(dep_id)
            else:
                res[dep_id] = itens
    # 03/12/2026: quem ficou sem resposta na leitura em paralelo é lido de novo, um por vez, com pausa (antes ficava de
    # fora em silêncio e as passagens do SIGEPA desses deputados não entravam: Pollon e Rodolfo Nogueira desde 26/11)
    for tentativa in (1, 2):
        if not sem or time.monotonic() - t0 > limite_seg:
            break
        time.sleep(5 * tentativa)
        de_novo, sem = sem, []
        for dep_id in de_novo:
            _, itens = um(dep_id)
            if itens is None:
                sem.append(dep_id)
            else:
                res[dep_id] = itens
    log(f"  API da Câmara: despesas de {len(res)} deputados lidas ({sum(len(v) for v in res.values())} lançamentos)")
    if sem:
        log(f"  ⚠️ API da Câmara sem resposta para {len(sem)} deputado(s) (ids {', '.join(map(str, sem))}): as notas que ainda "
            "não estão no arquivo anual desses deputados (inclusive passagens do SIGEPA) não entram nesta coleta")
    return res


def sigepa_pela_api(dep_ids, ano, limite_seg=9 * 60):
    """{dep_id: [notas de passagem aérea SIGEPA]} lidas da API por deputado (em paralelo, com limite de tempo)."""
    from concurrent.futures import ThreadPoolExecutor
    t0 = time.monotonic()

    def um(dep_id):
        if time.monotonic() - t0 > limite_seg:
            return dep_id, None
        try:
            itens = despesas_api_por_mes(dep_id, ano)
        except Exception:
            return dep_id, None
        out = []
        for it in itens:
            if "SIGEPA" in (it.get("tipoDespesa") or ""):
                v = round(_valor_api(it), 2)
                out.append({"data": (it.get("dataDocumento") or "")[:10] or None, "categoria": it.get("tipoDespesa"),
                            "fornecedor": (it.get("nomeFornecedor") or "").strip(), "cnpjCpfFornecedor": _formata_cnpj_cpf(it.get("cnpjCpfFornecedor")),
                            "valor": v, "doc": (it.get("numDocumento") or "").strip(), "urlNotaFiscal": it.get("urlDocumento") or None,
                            "mes": it.get("mes")})
        return dep_id, out

    res, falhas = {}, 0
    with ThreadPoolExecutor(8) as ex:
        for dep_id, notas in ex.map(um, dep_ids):
            if notas is None:
                falhas += 1
            elif notas:
                res[dep_id] = notas
    log(f"  SIGEPA: passagens aéreas de {len(res)} deputados lidas pela API ({sum(len(v) for v in res.values())} bilhetes)"
        + (f"; {falhas} sem resposta" if falhas else ""))
    return res


def ceap_do_deputado(dep_id, ceap_anterior, nome, incluir_notas):
    """CEAP de um deputado: arquivo completo primeiro, API como fallback,
    e nunca apaga um valor já publicado por causa de uma resposta vazia."""
    bulk = carregar_ceap_bulk(ANO)
    if bulk is not None:
        ceap = dict(bulk.get(dep_id) or {"cotaGastaAno": None, "ceapCategorias": [], "totalNotasFiscais": 0, "despesas": []})
    else:
        try:
            ceap = buscar_ceap_deputado_agregado(dep_id, ANO)
        except Exception as e:
            log(f"    CEAP erro para {nome}: {e} — mantendo dado anterior")
            ceap = ceap_anterior
    if not incluir_notas:
        ceap.pop("despesas", None)
    return _preservar_ceap_se_vazio(ceap, ceap_anterior, nome)


# ============================================================
# 1. DEPUTADOS FEDERAIS DE MS — API da Câmara
# ============================================================
def coletar_dep_federais_ms():
    log("Coletando deputados federais de MS...")

    # Lista deputados em exercício por UF
    try:
        url = f"https://dadosabertos.camara.leg.br/api/v2/deputados?siglaUf=MS&ordem=ASC&ordenarPor=nome"
        r = get_com_retry(url)
        r.raise_for_status()
        deputados = r.json().get("dados", [])
    except Exception as e:
        deputados = None
        log(f"  ⚠️ API Câmara indisponível: {e}")

    try:
        dados_ant = json.load(open(DADOS / "deputados_federais_ms.json", encoding="utf-8"))
        ceap_ant = {d["id"]: d for d in dados_ant.get("deputados", [])}
    except:
        dados_ant, ceap_ant = {}, {}
    if not mesmo_ano(dados_ant):
        # virada do ano: a lista anterior serve de reserva, mas o CEAP/notas não
        ceap_ant = {k: {kk: vv for kk, vv in v.items() if kk not in ("cotaGastaAno", "ceapCategorias", "totalNotasFiscais", "despesas")}
                    for k, v in ceap_ant.items()}

    # quem está em exercício hoje (lista da API); None = lista indisponível (vale a marcação da coleta anterior)
    em_exercicio = {d["id"] for d in deputados} if deputados else None
    if not deputados:
        # Lista da API fora do ar: reaproveita a lista anterior (o CEAP vem do arquivo completo)
        if not ceap_ant or carregar_ceap_bulk(ANO) is None:
            log("  ⚠️ Sem lista de deputados — mantendo dados anteriores")
            return None
        log("  Usando a lista de deputados da coleta anterior")
        deputados = [{"id": a["id"], "nome": a.get("nome"), "siglaPartido": a.get("partido"),
                      "urlFoto": a.get("foto"), "_ant": a} for a in ceap_ant.values()]
    # suplentes de MS que exerceram mandato no ano: estão no arquivo anual (UF=MS) e não na lista de quem está em exercício
    ids_lista = {d["id"] for d in deputados}
    for dep_id in sorted(set(carregar_ceap_bulk(ANO) or {}) - ids_lista):
        try:
            x = get_com_retry(f"https://dadosabertos.camara.leg.br/api/v2/deputados/{dep_id}").json().get("dados", {})
            us = x.get("ultimoStatus") or {}
            deputados.append({"id": dep_id, "nome": us.get("nomeEleitoral") or us.get("nome") or x.get("nomeCivil"),
                              "siglaPartido": us.get("siglaPartido"), "urlFoto": us.get("urlFoto")})
            log(f"  + suplente de MS que exerceu mandato no ano: {deputados[-1]['nome']} ({dep_id})")
        except Exception as e:
            a = ceap_ant.get(dep_id)
            if a:
                deputados.append({"id": dep_id, "nome": a.get("nome"), "siglaPartido": a.get("partido"), "urlFoto": a.get("foto"), "_ant": a})
            log(f"  ⚠️ suplente {dep_id} no arquivo anual sem dados na API: {e}")
    # Transição de mandatos (05/12/2026, item 1): quem exerceu mandato no ano e saiu (fim de mandato, licença, troca com
    # suplente) continua no site com as notas do ano, marcado — mesmo que ainda não apareça no arquivo anual
    if mesmo_ano(dados_ant):
        for a in (dados_ant.get("deputados") or []):
            if a["id"] not in {d["id"] for d in deputados} and a.get("despesas"):
                deputados.append({"id": a["id"], "nome": a.get("nome"), "siglaPartido": a.get("partido"), "urlFoto": a.get("foto"), "_ant": a})
                log(f"  + deputado(a) de MS que exerceu mandato no ano e saiu de exercício: {a.get('nome')} ({a['id']})")
    log(f"  {len(deputados)} deputados federais de MS encontrados")

    resultado = []
    for d in deputados:
        dep_id = d["id"]
        time.sleep(0.3)  # respeitar rate limit

        # Buscar detalhes completos
        try:
            det = requests.get(
                f"https://dadosabertos.camara.leg.br/api/v2/deputados/{dep_id}",
                headers=HEADERS, timeout=20
            ).json().get("dados", {})
        except:
            det = {}
        if not det and d.get("_ant"):
            a = d["_ant"]
            det = {"nomeCivil": a.get("nomeCompleto"), "ultimoStatus": {"email": a.get("email"), "gabinete": a.get("gabinete", {})}}

        # Buscar CEAP do ano atual (paginado — um deputado pode ter mais de 100 notas/ano).
        # Se a API falhar, mantém o CEAP anterior em vez de zerar o dado já publicado.
        ant = ceap_ant.get(dep_id, {})
        ceap_anterior = {
            "cotaGastaAno": ant.get("cotaGastaAno"),
            "ceapCategorias": ant.get("ceapCategorias", []),
            "totalNotasFiscais": ant.get("totalNotasFiscais", 0),
            "despesas": ant.get("despesas", []),
        }
        ceap = ceap_do_deputado(dep_id, ceap_anterior, d.get("nome"), incluir_notas=True)
        exerce = (dep_id in em_exercicio) if em_exercicio is not None else ant.get("emExercicio", True) is not False
        situacao = None
        if not exerce:  # fora de exercício hoje: a página mostra os gastos do período em que exerceu, com a situação da Câmara
            datas = sorted(str(n.get("data"))[:10] for n in ceap.get("despesas") or [] if n.get("data"))
            st_ = (det.get("ultimoStatus") or {}).get("situacao")
            br_ = lambda x: f"{x[8:10]}/{x[5:7]}/{x[:4]}"
            situacao = ((f"{st_.lower()} — " if st_ and st_.lower() != "exercício" else "")
                        + f"gastos do período em que exerceu o mandato em {ANO}"
                        + (f" (notas de {br_(datas[0])} a {br_(datas[-1])})" if datas else ""))

        resultado.append({
            "id": dep_id,
            "nome": d.get("nome"),
            "nomeCompleto": det.get("nomeCivil", d.get("nome")),
            "partido": d.get("siglaPartido"),
            "uf": "MS",
            "cargo": "Deputado(a) Federal",
            "foto": d.get("urlFoto"),
            "email": det.get("ultimoStatus", {}).get("email"),
            "gabinete": det.get("ultimoStatus", {}).get("gabinete", {}),
            "urlPerfil": f"https://www.camara.leg.br/deputados/{dep_id}",
            "urlCeap": f"https://dadosabertos.camara.leg.br/api/v2/deputados/{dep_id}/despesas?ano={ANO}",
            "salarioBase": 46366.19,  # Decreto Legislativo 172/2022: R$ 46.366,19 desde fev/2025 (era 41.650,92, valor de abr/2023)
            **ceap,
            "emExercicio": exerce,
            **({"situacaoExercicio": situacao} if situacao else {}),
        })
        log(f"  ✓ {d.get('nome')} — CEAP: R$ {ceap['cotaGastaAno']:,.2f}" if ceap["cotaGastaAno"] else f"  ✓ {d.get('nome')}")

    data = {
        "ultimaAtualizacao": hoje,
        "ano": ANO,
        "fonte": f"API da Câmara dos Deputados (dadosabertos.camara.leg.br) — {hoje}",
        "total": len(resultado),
        "deputados": resultado,
    }
    salvar("deputados_federais_ms.json", data)
    # notas dos deputados de MS também em dados/ceap_federal/MS.json (dados abertos; antes saía da coleta nacional)
    salvar_notas_por_uf("ceap_federal", ((d["id"], "MS") for d in resultado), {d["id"]: d.get("despesas") or [] for d in resultado},
                        "CEAP — arquivo anual da Câmara (camara.leg.br/cotas), completado pela API quando incompleto")
    return resultado

# ============================================================
# 2. SENADORES DE MS — API do Senado
# ============================================================
def mandato_fim_senador(p):
    """Data de fim do mandato (AAAA-MM-DD) na lista do Senado: fim da 2ª legislatura do mandato (ou da 1ª)."""
    m = p.get("Mandato") or {}
    for k in ("SegundaLegislaturaDoMandato", "PrimeiraLegislaturaDoMandato"):
        fim = ((m.get(k) or {}).get("DataFim") or "")[:10]
        if fim:
            return fim
    return None


def buscar_recursos_senador(sen_id, ano):
    """Busca CEAPS, gastos extras, benefícios e pessoal de um senador na API oficial.
    A API redireciona (302) de ergon-ng-reports para adm-dadosabertos e agrupa tudo
    dentro de data[0] — não usar o formato plano (ceaps/gastosNaoCeaps) do endpoint antigo.
    """
    r = requests.get(
        f"https://adm.senado.gov.br/ergon-ng-reports/api/v1/senadores/{sen_id}/recursos-utilizados"
        f"?ano={ano}&formato=json",
        headers=HEADERS, timeout=20
    )
    r.raise_for_status()
    registros = r.json().get("data") or []
    if not registros:
        return None
    reg = registros[0]

    ceaps = {item["recurso"]: float(item.get("valor") or 0) for item in reg.get("cotas", {}).get("despesas", [])}
    extras = {item["recurso"]: float(item.get("valor") or 0) for item in reg.get("gastosNaoInclusos", {}).get("despesas", [])}

    pessoal = {}
    for grupo in reg.get("pessoal", []):
        comissionados = sum(v["quantidade"] for v in grupo.get("vinculos", []) if v.get("vinculo") == "Comissionado")
        if grupo.get("local") == "Gabinete":
            pessoal["gabinete"] = grupo.get("quantidadeTotalEscritorio")
            pessoal["gabineteComissionados"] = comissionados
        elif "Apoio" in (grupo.get("local") or ""):
            pessoal["escritorio"] = grupo.get("quantidadeTotalEscritorio")
            pessoal["escritorioComissionados"] = comissionados

    beneficios = {}
    for b in reg.get("beneficios", []):
        if b.get("beneficio") == "Auxílio-Moradia":
            beneficios["auxilioMoradia"] = b.get("utilizacao")
        elif b.get("beneficio") == "Imóvel Funcional":
            beneficios["imovelFuncional"] = b.get("utilizacao")

    return {
        "ceaps": ceaps,
        "gastosExtras": extras,
        "pessoal": pessoal,
        "beneficios": beneficios,
        "totalCeaps": reg.get("cotas", {}).get("totalValor"),
        "totalExtras": reg.get("gastosNaoInclusos", {}).get("totalValor"),
        "ano": reg.get("ano", ano),
    }


_CEAPS_NOTAS = {}

def _doc_sem_cpf(t):
    """CNPJ fica como veio; CPF (11 dígitos) ou CPF mascarado pela fonte com qualquer dígito vira "***.***.***-**"."""
    d = "".join(ch for ch in t if ch.isdigit())
    if t and (len(d) == 11 or ("*" in t or "X" in t.upper()) and len(d) < 14):
        return "***.***.***-**"
    return t


def carregar_notas_ceaps_senado(ano):
    """Notas fiscais individuais da CEAPS de todos os senadores no ano, da API
    de dados abertos do Senado. Devolve {codSenador: [notas]} ou None."""
    if ano in _CEAPS_NOTAS:
        return _CEAPS_NOTAS[ano]
    import re
    url = f"https://adm.senado.gov.br/adm-dadosabertos/api/v1/senadores/despesas_ceaps/{ano}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=180)
        r.raise_for_status()
        itens = r.json()
        if not isinstance(itens, list):
            raise ValueError("formato inesperado")
    except Exception as e:
        log(f"  ⚠️ Notas CEAPS indisponíveis: {e} — mantendo notas anteriores")
        _CEAPS_NOTAS[ano] = None
        return None
    por_sen = {}
    for n in itens:
        por_sen.setdefault(n.get("codSenador"), []).append({
            "data": n.get("data"),
            "mes": n.get("mes"),
            "categoria": re.split(r",\s*(?:compreendendo|inclusive)\b", n.get("tipoDespesa") or "")[0].strip().rstrip("."),
            "fornecedor": (n.get("fornecedor") or "").strip(),
            # 25/12/2026 (erro nosso corrigido): o Senado publica o CPF do fornecedor como "123.***.***-45" (5 dígitos),
            # fora do padrão do Portal da Transparência; somadas, as máscaras remontariam o CPF. Pessoa física: nenhum dígito.
            "cnpjCpf": _doc_sem_cpf((n.get("cpfCnpj") or "").strip()),
            "doc": (n.get("documento") or "").strip(),
            "tipoDocumento": n.get("tipoDocumento"),
            "detalhamento": n.get("detalhamento"),
            "valor": round(float(n.get("valorReembolsado") or 0), 2),
        })
    for L in por_sen.values():
        L.sort(key=lambda x: x["data"] or "", reverse=True)
    log(f"  Notas CEAPS {ano}: {len(itens)} notas de {len(por_sen)} senadores")
    _CEAPS_NOTAS[ano] = por_sen
    return por_sen


def coletar_senadores_ms():
    log("Coletando senadores de MS...")

    # Lista senadores em exercício
    try:
        r = requests.get(
            "https://legis.senado.leg.br/dadosabertos/senador/lista/atual",
            headers={**HEADERS, "Accept": "application/json"},
            timeout=60
        )
        r.raise_for_status()
        parlamentares = r.json().get("ListaParlamentarEmExercicio", {}).get("Parlamentares", {}).get("Parlamentar", [])
    except Exception as e:
        log(f"  ⚠️ API Senado indisponível: {e} — mantendo dados anteriores")
        return None

    senadores_ms = [p for p in parlamentares
                   if p.get("IdentificacaoParlamentar", {}).get("UfParlamentar") == "MS"]
    log(f"  {len(senadores_ms)} senadores de MS encontrados")

    # Carregar dados anteriores para manter fotos embutidas e dados históricos
    dados_ant = {}
    try:
        ant = json.load(open(DADOS / "senadores_brasil.json"))
        for s in ant.get("senadores", []):
            dados_ant[s["id"]] = s
    except: pass

    notas_ant = {}
    try:
        _sen_ant = json.load(open(DADOS / "senadores_ms.json", encoding="utf-8"))
        if mesmo_ano(_sen_ant):  # na virada do ano, notas antigas não valem para o ano novo
            for s_ant in _sen_ant.get("senadores", []):
                notas_ant[s_ant["id"]] = s_ant.get("notasCeaps", [])
    except: pass
    notas_ceaps = carregar_notas_ceaps_senado(ANO)

    # Troca titular ↔ suplente: quem exerceu o mandato no ano e saiu de exercício continua no site, com as notas do
    # período em que exerceu (cada um na sua página). Vem do arquivo anterior do mesmo ano; só se tiver notas no ano.
    atuais = {int(p["IdentificacaoParlamentar"]["CodigoParlamentar"]) for p in senadores_ms}
    saidos = []
    try:
        _ant_ms = json.load(open(DADOS / "senadores_ms.json", encoding="utf-8"))
        if mesmo_ano(_ant_ms):
            for s_ in _ant_ms.get("senadores", []):
                sid_ = int(s_["id"])
                if sid_ not in atuais and (s_.get("notasCeaps") or (notas_ceaps or {}).get(sid_)):
                    saidos.append({"IdentificacaoParlamentar": {"CodigoParlamentar": str(sid_), "NomeParlamentar": s_.get("nome"),
                                                                "NomeParlamentarFormatado": s_.get("nome"), "SiglaPartidoParlamentar": s_.get("partido"),
                                                                "UrlFotoParlamentar": s_.get("foto")}, "_foraDeExercicio": True,
                                   "_mandatoFim": s_.get("mandatoFim")})
    except Exception:
        pass
    if saidos:
        log(f"  {len(saidos)} senador(es) de MS fora de exercício com gastos em {ANO}: "
            + ", ".join(x["IdentificacaoParlamentar"]["NomeParlamentar"] for x in saidos))

    resultado = []
    for p in senadores_ms + saidos:
        ident = p["IdentificacaoParlamentar"]
        sen_id = int(ident["CodigoParlamentar"])
        time.sleep(0.5)
        notas = (notas_ceaps or {}).get(sen_id) if notas_ceaps is not None else None
        if not notas:
            notas = notas_ant.get(sen_id, [])  # API fora do ar ou vazia: não apaga as notas já publicadas

        # Buscar recursos utilizados via API JSON — tenta o ano corrente, cai para o anterior
        recursos = None
        ano_dados = ANO
        for tentativa_ano in (ANO, ANO - 1):
            try:
                recursos = buscar_recursos_senador(sen_id, tentativa_ano)
                if recursos and (recursos["totalCeaps"] or recursos["totalExtras"]):
                    ano_dados = tentativa_ano
                    break
            except Exception as e:
                log(f"    API Senado erro para {ident.get('NomeParlamentar')} ({tentativa_ano}): {e}")
        recursos = recursos or {"ceaps": {}, "gastosExtras": {}, "pessoal": {}, "beneficios": {}, "totalCeaps": None, "totalExtras": None}

        ant_s = dados_ant.get(sen_id, {})
        total_ceaps = recursos["totalCeaps"] or 0
        total_extras = recursos["totalExtras"] or 0
        # Como em Deputados: o total do site é a soma das notas publicadas. A API de totais do Senado ("recursos") às vezes
        # atualiza antes da lista de notas (despesas_ceaps): a diferença fica "aguardando a fonte", com aviso, e some
        # sozinha quando a lista de notas sincronizar.
        aguardando = None
        cats_ceaps = recursos["ceaps"]
        soma_notas = round(sum(n.get("valor") or 0 for n in notas), 2) if notas else 0
        if notas and total_ceaps and abs(total_ceaps - soma_notas) > 1 and ano_dados == ANO:
            dif = round(total_ceaps - soma_notas, 2)
            br = lambda v: f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            aguardando = {"totalSenado": round(total_ceaps, 2), "somaNotas": soma_notas, "diferenca": dif,
                          "texto": (f"o Senado já informa {br(total_ceaps)} no total de {ANO}; {br(dif)} ainda sem nota individual publicada" if dif > 0 else
                                    f"a lista de notas do Senado soma {br(-dif)} a mais que o total de {br(total_ceaps)} informado para {ANO}")}
            total_ceaps = soma_notas
            cats_ceaps = {}
            for n in notas:
                cats_ceaps[n.get("categoria") or "Outros"] = cats_ceaps.get(n.get("categoria") or "Outros", 0) + (n.get("valor") or 0)
            log(f"    ⏳ {ident.get('NomeParlamentar')}: {aguardando['texto']}")

        resultado.append({
            "id": sen_id,
            "nome": ident.get("NomeParlamentarFormatado") or ident.get("NomeParlamentar"),
            "partido": ident.get("SiglaPartidoParlamentar"),
            "uf": "MS",
            "cargo": "Senador(a)",
            "foto": ant_s.get("fotoBase64") or ident.get("UrlFotoParlamentar") or
                    f"https://legis.senado.leg.br/senadores/fotos-oficiais/{sen_id}",
            "urlTransparencia": f"https://www6g.senado.leg.br/transparencia/sen/{sen_id}/?ano={ANO}",
            "anoReferencia": ano_dados,
            "ceaps": recursos["ceaps"],
            "gastosExtras": recursos["gastosExtras"],
            "pessoal": recursos["pessoal"],
            "beneficios": recursos["beneficios"],
            "cotaGastaAno": round(total_ceaps, 2) if total_ceaps else (ant_s.get("cotaGastaAno") if ant_s.get("anoReferencia") == ano_dados else None),
            "totalGasto": round(total_ceaps + total_extras, 2) if total_ceaps else None,
            "ceapsCategorias": [{"categoria": k, "valor": round(v, 2)}
                                for k, v in sorted(cats_ceaps.items(), key=lambda x: -x[1]) if v > 0],
            "aguardandoFonte": aguardando,
            "despesas": ant_s.get("despesas", []),
            "notasCeaps": notas,
            "totalNotasFiscais": len(notas),
            "escritorioApoio": ant_s.get("escritorioApoio", ""),
            "fonteCeaps": f"adm.senado.gov.br — dados de {hoje}",
            "nota": "" if total_ceaps else f"Dados de {ANO} ainda não publicados. Exibindo {ano_dados}.",
            "emExercicio": not p.get("_foraDeExercicio"),
            # fim do mandato (transição de mandatos, 05/12/2026): da lista do Senado; quem saiu guarda o da coleta anterior
            "mandatoFim": mandato_fim_senador(p) or p.get("_mandatoFim"),
        })
        if p.get("_foraDeExercicio"):  # saiu de exercício: a página mostra os gastos do período em que exerceu
            datas = sorted(str(n.get("data"))[:10] for n in notas if n.get("data"))
            br = lambda d: f"{d[8:10]}/{d[5:7]}/{d[:4]}"
            fim_m = resultado[-1]["mandatoFim"]
            resultado[-1]["periodoNotas"] = {"de": datas[0], "ate": datas[-1]} if datas else None
            resultado[-1]["situacaoExercicio"] = ((f"mandato encerrado em {br(fim_m)} — " if fim_m and fim_m < _hoje_cg().isoformat() else "")
                                                  + f"gastos do período em que exerceu o mandato em {ANO}"
                                                  + (f" (notas de {br(datas[0])} a {br(datas[-1])})" if datas else ""))
        log(f"  ✓ {ident.get('NomeParlamentar')} — CEAPS {ano_dados}: R$ {total_ceaps:,.2f} — {len(notas)} notas")

    data = {
        "ultimaAtualizacao": hoje,
        "ano": ANO,
        "fonte": f"API do Senado Federal (adm.senado.gov.br) — {hoje}",
        "total": len(resultado),
        "senadores": resultado,
    }
    salvar("senadores_ms.json", data)
    return resultado

# ============================================================
# 3. DEPUTADOS ESTADUAIS ALEMS — CSV público
# ============================================================
def _alems_parse_valor(txt):
    txt = (txt or "").replace("R$", "").strip().replace(".", "").replace(",", ".")
    try:
        return float(txt)
    except:
        return 0.0


def _alems_parse_data(txt):
    # vem como DD/MM/YYYY; formatDate() do front-end espera ISO (new Date(iso))
    try:
        d, m, a = txt.strip().split("/")
        return f"{a}-{m}-{d}"
    except:
        return txt


def legislatura_alems(mes=None, data=None, ano=None):
    """Legislatura da ALEMS de uma nota (transição de mandatos, 05/12/2026): a 12ª vai de 01/02/2023 a 31/01/2027; cada
    uma dura 4 anos e começa em 1º de fevereiro. Usa o mês de lançamento (janeiro = legislatura anterior); sem mês, a data."""
    ano = ano or ANO
    try:
        m = int(str(mes or "").strip()[:2])
    except ValueError:
        m = None
    if not m and _re.match(r"\d{4}-\d{2}", str(data or "")):
        ano, m = int(str(data)[:4]), int(str(data)[5:7])
    if not m:
        return None
    inicio = ano if m >= 2 else ano - 1
    n = 12 + (inicio - 2023) // 4
    a0 = 2023 + 4 * (n - 12)
    return f"{n}ª ({a0}–{a0 + 4})"


def coletar_dep_estaduais():
    # Em ago/2026 a ALEMS migrou o portal de consulta.transparencia.al.ms.gov.br
    # (ScriptCase, HTML raspado) para transparencia2.al.ms.gov.br (API JSON própria).
    # O endpoint /ceap/data lista os deputados com gasto no ano e um "detalheToken"
    # por deputado; /ceap/notas (paginado, perPage=50) devolve as notas fiscais
    # daquele deputado usando esse token — sem precisar simular formulário/sessão.
    log("Coletando deputados estaduais ALEMS (CEAP)...")
    import re

    BASE = "https://transparencia2.al.ms.gov.br/ceap"

    try:
        # perPage padrão do endpoint é 10 — sem informar explicitamente, a
        # resposta vem truncada e a maioria dos deputados nem aparece.
        linhas = []
        pagina = 1
        while True:
            r = requests.get(f"{BASE}/data", params={"ano": ANO, "page": pagina, "perPage": 50},
                              headers={**HEADERS, "Accept": "application/json"}, timeout=30)
            r.raise_for_status()
            pag = r.json()
            linhas.extend(pag.get("rows", []))
            if len(linhas) >= pag.get("total", len(linhas)):
                break
            pagina += 1
        log(f"  {len(linhas)} deputados com gastos no filtro da ALEMS")
    except Exception as e:
        log(f"  ⚠️ ALEMS indisponível ao abrir o filtro: {e} — mantendo dados anteriores")
        return None

    try:
        dados_ant = json.load(open(DADOS / "deputados_estaduais_ms.json", encoding="utf-8"))
        deps_ant = {d["nome"]: d for d in dados_ant.get("vereadores", [])}
    except:
        dados_ant = {}
        deps_ant = {}
    if not mesmo_ano(dados_ant):
        # Virada do ano: mantém o cadastro (foto, partido, gabinete), zera CEAP e notas
        # e leva a cota anual para o ano novo (o valor da cota é o mesmo até mudar a lei).
        ano_ant = dados_ant.get("ano", 2026)
        for d in deps_ant.values():
            vi = d.get("verbaIndenizatoria") or {}
            cota = vi.get(f"cotaAnual{ano_ant}")
            d["verbaIndenizatoria"] = {k: v for k, v in vi.items() if not re.search(r"\d{4}$", k) and k not in ("categorias", "percentualUsado")}
            if cota:
                d["verbaIndenizatoria"][f"cotaAnual{ANO}"] = cota
            d["despesas"], d["totalNotasFiscais"] = [], 0
        dados_ant = {k: v for k, v in dados_ant.items() if k != "resumo"} | {"resumo": {
            k: v for k, v in (dados_ant.get("resumo") or {}).items() if not re.search(r"\d{4}$", k)}}
        log(f"  Virada do ano ({ano_ant} → {ANO}): CEAP e notas zerados, cadastro mantido")

    resultados = {}
    total_geral = 0.0
    for i, linha in enumerate(linhas):
        nome_dep = linha.get("deputado", "")
        token = linha.get("detalheToken")
        if not token:
            continue
        try:
            # A API pagina de 50 em 50. Ordenada por data de emissão (muitas notas com a
            # mesma data), a ordem entre páginas não é estável: notas se repetiam e
            # outras sumiam (6 deputados com total diferente do portal em nov/2026).
            # Ordenando por documento e por valor, junta-se sem repetição e confere-se
            # a soma com o total que o próprio portal informa para o deputado.
            total_portal = _alems_parse_valor(linha.get("total")) if linha.get("total") else None
            vistas, notas = set(), []
            for ordem in ("documento", "valor", "emissao"):
                pagina = 1
                while True:
                    r2 = requests.get(f"{BASE}/notas", params={
                        "ano": ANO, "token": token, "sort": ordem, "dir": "asc",
                        "page": pagina, "perPage": 50,
                    }, headers={**HEADERS, "Accept": "application/json"}, timeout=30)
                    r2.raise_for_status()
                    pag = r2.json()
                    for n in pag.get("rows", []):
                        chave = tuple(str(n.get(k) or "") for k in ("documento", "comprovante", "valor", "emissao",
                                                                     "lancamento", "fornecedor", "cpfCnpj", "mes", "categoria"))
                        if chave in vistas:
                            continue
                        vistas.add(chave)
                        notas.append({
                            "categoria": n.get("categoria", ""),
                            "mes": n.get("mes", ""),
                            "fornecedor": (n.get("fornecedor") or "").strip(),
                            "cnpj": (n.get("cpfCnpj") or "").strip(),
                            "nf": (n.get("documento") or "").strip(),
                            "data": _alems_parse_data(n.get("emissao", "")),
                            "valor": round(_alems_parse_valor(n.get("valor")), 2),
                            "urlPdf": n.get("comprovante", ""),
                            "legislatura": legislatura_alems(n.get("mes"), _alems_parse_data(n.get("emissao", ""))),
                        })
                    if not pag.get("hasMore"):
                        break
                    pagina += 1
                    time.sleep(0.2)
                soma = round(sum(n["valor"] for n in notas), 2)
                if total_portal is None or abs(soma - total_portal) < 0.01:
                    break
            if total_portal is not None and abs(round(sum(n["valor"] for n in notas), 2) - total_portal) >= 0.01:
                log(f"  ⚠️ {nome_dep}: soma das notas R$ {sum(n['valor'] for n in notas):,.2f} ≠ total do portal R$ {total_portal:,.2f}")
            notas.sort(key=lambda n: n["data"] or "", reverse=True)

            if not notas:
                continue

            por_categoria = {}
            for n in notas:
                por_categoria[n["categoria"]] = round(por_categoria.get(n["categoria"], 0) + n["valor"], 2)
            total_dep = round(sum(n["valor"] for n in notas), 2)
            resultados[nome_dep] = {"notas": notas, "categorias": por_categoria, "total": total_dep}
            total_geral += total_dep
            log(f"  [{i+1}/{len(linhas)}] {nome_dep}: {len(notas)} notas, R$ {total_dep:,.2f}")
        except Exception as e:
            log(f"  ⚠️ {nome_dep}: {e} — pulando")
            continue

    if not resultados:
        log("  ⚠️ Nenhum resultado da ALEMS — mantendo dados anteriores")
        return None

    log(f"  Total ALEMS {ANO}: R$ {total_geral:,.2f} — {len(resultados)} deputados com gastos")

    # Deputados sem despesas registradas no ano nem aparecem em /ceap/data —
    # mantém quem já estava no arquivo (nome_norm) para não sumir do ranking.
    gastos_por_nome_norm = {
        re.sub(r'^Dep\.?\s*', '', nome_dep, flags=re.I).strip(): gastos
        for nome_dep, gastos in resultados.items()
    }
    deps = []
    for nome_norm in {**deps_ant, **gastos_por_nome_norm}:
        ant = deps_ant.get(nome_norm, {})
        gastos = gastos_por_nome_norm.get(nome_norm)
        ant.pop("notasFiscais", None)  # campo da carga manual de jun/2026, substituído por "despesas"
        if gastos is None:
            deps.append(ant)
            continue
        cota_anual = (ant.get("verbaIndenizatoria") or {}).get(f"cotaAnual{ANO}")
        deps.append({
            **ant,
            "nome": ant.get("nome", nome_norm),
            "ultimaAtualizacao": hoje,
            "verbaIndenizatoria": {
                **ant.get("verbaIndenizatoria", {}),
                f"gastoPago{ANO}": gastos["total"],
                "categorias": gastos["categorias"],
                "periodoColetado": f"Jan–{mes_fim_periodo().capitalize()}/{ANO}",
                "percentualUsado": round(gastos["total"] / cota_anual * 100, 1) if cota_anual else None,
                "descricaoGeral": "CEAP — Cota do Exercício da Atividade Parlamentar (ALEMS).",
                "fonte": f"Portal da Transparência ALEMS — transparencia2.al.ms.gov.br/ceap — {hoje}",
            },
            "despesas": gastos["notas"],
            "totalNotasFiscais": len(gastos["notas"]),
            # transição de mandatos (05/12/2026): em quais legislaturas o deputado teve gasto no ano
            "legislaturasNoAno": sorted({n["legislatura"] for n in gastos["notas"] if n.get("legislatura")}),
        })

    # 04/12/2026: o site novo da ALEMS não tem página de perfil de deputado — o endereço antigo (/Deputados/Visualizar/N) dá 404
    for d in deps:
        if "/Deputados/Visualizar/" in str(d.get("urlPerfil") or ""):
            d.pop("urlPerfil", None)
        # Correção em 19/12/2026: o campo legado dizia equipe de gabinete "até 7",
        # mas a lista oficial tem 747 assessores de gabinete (média 31,1 por cadeira)
        # e a ALEMS não publica a lotação — equipe de cada gabinete: não verificada.
        gab = d.get("gabinete")
        if isinstance(gab, dict):
            gab.pop("equipeEstimada", None)
            gab.pop("equipeEstimadaNota", None)
    (dados_ant.get("resumo") or {}).pop("folhaSalarialMensal", None)  # 04/12/2026: era 25 × subsídio, chamado de "folha"
    data = {
        **dados_ant,
        "ano": ANO,
        "ultimaAtualizacao": hoje,
        "fonte": f"Despesas CEAP: Portal da Transparência ALEMS (transparencia2.al.ms.gov.br/ceap) — coleta automática {hoje}. Total geral {ANO}: R$ {total_geral:,.2f}.",
        "resumo": {
            **(dados_ant.get("resumo") or {}),
            "totalDeputados": len(deps),
            **estimativa_folha_alems(deps, (dados_ant.get("resumo") or {}).get("subsidioMensal")),
            f"totalVerbaIndenizatoriaPaga{ANO}": round(total_geral, 2),
            "periodoColetado": f"Jan–{mes_fim_periodo().capitalize()}/{ANO}",
        },
        "vereadores": deps,
    }
    salvar("deputados_estaduais_ms.json", data)
    return deps

# ============================================================
# 4. SENADO BRASIL — lista completa 81 senadores
# ============================================================
def exercicio_senador(p, hoje_iso=None):
    """(em exercício?, texto) pelo exercício mais recente do mandato: sem data de fim, ou com fim depois de hoje = em
    exercício. A lista "atual" da API do Senado traz, no dia da troca, o titular que voltou e o suplente que saiu (e,
    em licença, o suplente em exercício e o titular licenciado): a contagem usa só quem está em exercício."""
    hoje_iso = hoje_iso or _hoje_cg().isoformat()
    m = p.get("Mandato") or {}
    ex = (m.get("Exercicios") or {}).get("Exercicio") or []
    ex = ex if isinstance(ex, list) else [ex]
    if not ex:
        return True, None
    ult = max(ex, key=lambda e: e.get("DataInicio") or "")
    fim = ult.get("DataFim")
    if fim and fim[:10] <= hoje_iso:
        causa = (ult.get("DescricaoCausaAfastamento") or "").strip()
        papel = (m.get("DescricaoParticipacao") or "").strip()
        dia = f"{fim[8:10]}/{fim[5:7]}/{fim[:4]}"
        if papel.lower() == "titular":
            return False, f"titular licenciado desde {dia}" + (f" ({causa.lower()})" if causa else "")
        return False, f"{papel.lower() or 'suplente'} — exercício encerrado em {dia}" + (f" ({causa.lower()})" if causa else "")
    return True, None


def coletar_senado_brasil():
    log("Coletando lista completa do Senado...")

    # Carregar dados anteriores
    try:
        dados_ant = json.load(open(DADOS / "senadores_brasil.json"))
        sens_ant = {s["id"]: s for s in dados_ant.get("senadores", [])}
    except:
        sens_ant = {}

    try:
        r = requests.get(
            "https://legis.senado.leg.br/dadosabertos/senador/lista/atual",
            headers={**HEADERS, "Accept": "application/json"},
            timeout=60
        )
        r.raise_for_status()
        parlamentares = r.json().get("ListaParlamentarEmExercicio", {}).get("Parlamentares", {}).get("Parlamentar", [])
    except Exception as e:
        log(f"  ⚠️ API Senado indisponível: {e} — mantendo dados anteriores")
        return None

    senadores = []
    for p in parlamentares:
        ident = p.get("IdentificacaoParlamentar", {})
        sid = int(ident.get("CodigoParlamentar", 0))
        uf = ident.get("UfParlamentar") or (p.get("Mandato") or {}).get("UfParlamentar")  # suplente: a UF vem no mandato
        ant = sens_ant.get(sid, {})
        em_exercicio, situacao = exercicio_senador(p)

        registro = {
            **ant,
            "id": sid,
            "nome": ident.get("NomeParlamentarFormatado") or ident.get("NomeParlamentar"),
            "partido": ident.get("SiglaPartidoParlamentar"),
            "uf": uf,
            "foto": ant.get("fotoBase64") or ident.get("UrlFotoParlamentar") or
                    f"https://legis.senado.leg.br/senadores/fotos-oficiais/{sid}",
            "urlTransparencia": f"https://www6g.senado.leg.br/transparencia/sen/{sid}/?ano={ANO}",
            "emExercicio": em_exercicio,
            "situacaoExercicio": situacao,
        }

        # Enriquecer todos os senadores com CEAPS/gastos extras/pessoal/benefícios reais
        time.sleep(0.5)
        recursos = None
        for tentativa_ano in (ANO, ANO - 1):
            try:
                recursos = buscar_recursos_senador(sid, tentativa_ano)
                if recursos and (recursos["totalCeaps"] or recursos["totalExtras"]):
                    break
            except Exception as e:
                log(f"    API Senado erro para {registro['nome']} ({tentativa_ano}): {e}")
        if recursos:
            registro.update({
                "ceaps": recursos["ceaps"],
                "gastosExtras": recursos["gastosExtras"],
                "pessoal": recursos["pessoal"],
                "beneficios": recursos["beneficios"],
                "cotaGastaAno": round(recursos["totalCeaps"], 2) if recursos["totalCeaps"] else (ant.get("cotaGastaAno") if ant.get("anoReferencia") == recursos["ano"] else None),
                "anoReferencia": recursos["ano"],
                "fonteCeaps": f"adm.senado.gov.br — dados de {hoje}",
            })

        senadores.append(registro)

    n_ex = sum(1 for s in senadores if s.get("emExercicio", True))
    log(f"  {n_ex} senadores em exercício" + (f" (+{len(senadores) - n_ex} na lista fora de exercício: "
        + "; ".join(f"{s['nome']} — {s['situacaoExercicio']}" for s in senadores if not s.get("emExercicio", True)) + ")" if n_ex < len(senadores) else ""))

    # Senadores de MS: mesmo total do site em toda parte (soma das notas publicadas, com o aviso "aguardando a fonte"
    # quando a API de totais do Senado está à frente da lista de notas). senadores_ms.json é coletado antes, nesta execução.
    try:
        ms = {x["id"]: x for x in json.load(open(DADOS / "senadores_ms.json", encoding="utf-8")).get("senadores", [])}
        for r_ in senadores:
            m_ = ms.get(r_["id"])
            if m_ and m_.get("cotaGastaAno") is not None and m_.get("anoReferencia") == r_.get("anoReferencia"):
                r_["cotaGastaAno"], r_["aguardandoFonte"] = m_["cotaGastaAno"], m_.get("aguardandoFonte")
                if m_.get("aguardandoFonte"):
                    r_["ceaps"] = {c["categoria"]: c["valor"] for c in m_.get("ceapsCategorias") or []}
                    r_["ceapsCategorias"] = m_.get("ceapsCategorias")
    except Exception as e:
        log(f"  ⚠️ senadores de MS no arquivo nacional sem o total das notas: {e}")

    data = {
        **(dados_ant if sens_ant else {}),
        "ultimaAtualizacao": hoje,
        "fonte": f"API do Senado Federal — {hoje}",
        "totalSenadores": n_ex,
        "totalNaLista": len(senadores),
        "senadores": senadores,
    }
    salvar("senadores_brasil.json", data)
    notas = carregar_notas_ceaps_senado(ANO)
    if notas is not None:
        ids_nac = {s["id"] for s in senadores}
        try:  # senadores de MS fora de exercício que gastaram no ano também têm as notas no arquivo de MS
            fora_ms = [(x["id"], "MS") for x in json.load(open(DADOS / "senadores_ms.json", encoding="utf-8")).get("senadores", [])
                       if x["id"] not in ids_nac]
        except Exception:
            fora_ms = []
        salvar_notas_por_uf("ceaps_senado", [(s["id"], s.get("uf")) for s in senadores] + fora_ms, notas,
                            "CEAPS — API de dados abertos do Senado (adm.senado.gov.br)")
    return senadores

# ============================================================
# 5. DEPUTADOS FEDERAIS BRASIL — lista completa 513
# ============================================================
def _preservar_ceap_se_vazio(ceap, ceap_anterior, nome=None):
    """A API da Câmara às vezes responde 200 com lista vazia (instabilidade do
    lado deles). Uma resposta vazia não pode apagar um CEAP já publicado: o
    gasto acumulado no ano nunca diminui para zero."""
    if ceap.get("cotaGastaAno") is None and ceap_anterior.get("cotaGastaAno") is not None:
        log(f"    CEAP vazio para {nome} — API sem notas, mantendo dado anterior")
        return ceap_anterior
    return ceap


def buscar_ceap_deputado_agregado(dep_id, ano):
    """Soma a CEAP de um deputado no ano pela API (reserva, quando o arquivo anual não baixa), paginando.
    A inversão de sinal da API é detectada sobre todas as despesas do deputado, não página a página."""
    itens_todos = despesas_api_por_mes(dep_id, ano, timeout=20)
    inv = api_invertida(itens_todos)
    total, categorias = 0.0, {}
    for item in itens_todos:
        tipo = item.get("tipoDespesa", "Outros")
        valor = _valor_api(item, inv)
        categorias[tipo] = categorias.get(tipo, 0) + valor
        total += valor
    notas = len(itens_todos)
    cats = [{"categoria": k, "valor": round(v, 2)} for k, v in sorted(categorias.items(), key=lambda x: -x[1])]
    return {"cotaGastaAno": round(total, 2) if notas else None, "ceapCategorias": cats, "totalNotasFiscais": notas}


# coletar_dep_federais_brasil() saiu em 26/11/2026 ("Foco em MS"): o site só acompanha os deputados de MS.

# ============================================================
# 6. GERAR TIMESTAMP de última atualização
# ============================================================
def gerar_status():
    status = {
        "ultimaAtualizacao": hoje,
        "ano": ANO,
        "fontes": {
            "camaraFederal": "dadosabertos.camara.leg.br",
            "senadoFederal": "adm.senado.gov.br/ergon-ng-reports",
            "alems": "transparencia2.al.ms.gov.br/ceap",
            "camaraCG": "dados manuais (portal sem API)",
        }
    }
    salvar("status.json", status)

# ============================================================
# 6. PREFEITURA DE CAMPO GRANDE — CSV de Despesas
# ============================================================
def _pref_baixar_sig(ano):
    """Exportação JSON da consulta de despesas do SIG-Transparência (dados do
    dia). O formulário é Laravel: GET para pegar _token + cookie, POST com
    download=json para o período do ano inteiro."""
    import re as _re
    base = "https://sig-transparencia.campogrande.ms.gov.br/despesas/consulta"
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)"})
    r = s.get(base, timeout=90)
    r.raise_for_status()
    m = _re.search(r'name="_token" value="([^"]+)"', r.text)
    if not m:
        raise RuntimeError("token do formulário não encontrado")
    fim = _hoje_cg() if ano == _hoje_cg().year else date(ano, 12, 31)
    r = s.post(base, timeout=600, data={
        "_token": m.group(1), "page": "1", "orderColumn": "dataempenho", "orderDirection": "DESC",
        "download": "json", "periodo-inicio": f"{ano}-01-01", "periodo-fim": fim.isoformat(),
        "orgao": "", "fornecedor": "", "cpf_cnpj": "", "categoria": "",
    })
    r.raise_for_status()
    linhas = r.json()
    if not isinstance(linhas, list) or not linhas:
        raise RuntimeError("exportação vazia")
    for x in linhas:  # normaliza para o formato do CSV de dados abertos
        d = str(x.get("dataempenho") or "")
        if _re.match(r"\d{2}/\d{2}/\d{4}$", d):
            x["dataempenho"] = f"{d[6:]}-{d[3:5]}-{d[:2]}"
        x.setdefault("itemclassificacaodespesaitemclassificacaodespesa", x.get("itemclassificacaodespesa"))
    return linhas


PREF_PAGOS_CACHE = DADOS / "prefeitura_pagos_cache.json"


def _pref_num(v):
    if isinstance(v, (int, float)):
        return float(v)
    t = str(v or "0").replace("R$", "").strip()
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t or 0)
    except ValueError:
        return 0.0


def _pref_atualizar_pagos(linhas, limite_seg=12 * 60, hilos=6):
    """A consulta/exportação do SIG congelou os valores pagos em 02/10/2026, mas a página de detalhe de cada empenho
    continua recebendo os pagamentos. Aqui lemos o detalhe dos empenhos com saldo a pagar (os nunca lidos primeiro,
    depois os lidos há mais tempo, os de maior saldo antes) e guardamos empenhado/liquidado/pago em cache."""
    import html as _html, re as _re, time as _time
    from concurrent.futures import ThreadPoolExecutor
    try:
        cache = json.load(open(PREF_PAGOS_CACHE, encoding="utf-8"))
    except Exception:
        cache = {}
    hoje_s = _hoje_cg().isoformat()
    ontem_s = (_hoje_cg() - timedelta(days=1)).isoformat()
    cand = []
    for x in linhas:
        k = f"{x.get('ano')}/{x.get('uge')}/{x.get('num')}"
        emp, pago = _pref_num(x.get("total_empenhado")), _pref_num(x.get("total_pago"))
        c = cache.get(k)
        if c and c.get("p", 0) >= c.get("e", 0) - 0.01:
            continue  # já quitado no detalhe
        if c and c.get("d", "") >= ontem_s:
            continue  # lido há menos de 2 dias
        if emp - max(pago, (c or {}).get("p", 0)) > 0.01:
            cand.append((c.get("d", "") if c else "", -(emp - pago), k))
    cand.sort()
    s = requests.Session()
    s.headers.update({"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)"})
    t0 = _time.monotonic()

    def ler(k):
        if _time.monotonic() - t0 > limite_seg:
            return k, None
        for t in range(3):
            try:
                r = s.get(f"https://sig-transparencia.campogrande.ms.gov.br/despesas/detalhe/{k}", timeout=60)
                if r.status_code != 200:
                    _time.sleep(2)
                    continue
                txt = _re.sub(r"\s+", " ", _html.unescape(_re.sub(r"<[^>]+>", " ", _re.sub(r"<script.*?</script>", "", r.text, flags=_re.S))))
                m = _re.search(r"Saldo a Pagar \*\* ((?:R\$ [\d.,]+ ){9})", txt)
                if not m:
                    return k, None
                v = [_pref_num(z) for z in _re.findall(r"R\$ [\d.,]+", m.group(1))]
                return k, {"e": round(v[4], 2), "l": round(v[5], 2), "p": round(v[6], 2), "d": hoje_s}
            except Exception:
                _time.sleep(3)
        return k, None

    n = 0
    with ThreadPoolExecutor(hilos) as ex:
        for k, v in ex.map(ler, [k for _, _, k in cand]):
            if v:
                cache[k] = {**(cache.get(k) or {}), **v}  # mescla: não apaga o órgão confirmado da SEMADI (0505F)
                n += 1
    PREF_PAGOS_CACHE.write_text(json.dumps(cache, separators=(",", ":")), encoding="utf-8")
    log(f"  detalhes de empenho: {n} lidos agora ({len(cand)} com saldo a pagar; {len(cache)} no cache)")
    return cache


# UGE 0505F (SEMADI) empenha a folha e despesas de várias secretarias, mas a exportação do SIG lança tudo como
# "Secretaria Municipal de Gestão". O órgão de verdade está na página de cada empenho (unidade gestora e dotação).
# Decidido em 25/11/2026: o site usa a unidade gestora da página; erro na página = fatia própria, nunca Gestão.
PREF_UGE_CENTRAL = "0505F"
PREF_NAO_CONFIRMADO = "Órgão não confirmado (SEMADI)"
PREF_A_CONFIRMAR = "SEMADI — órgão em confirmação"
PREF_NOTA_CENTRAL = ("a exportação do SIG classifica como Secretaria Municipal de Gestão os empenhos da unidade 0505F (SEMADI), "
                     "que empenha folha e despesas de várias secretarias; o Cofre Aberto MS usa o órgão indicado na página de cada empenho")
PREF_ORGAO_MAX_PAGINAS = 450   # por coleta (a 1ª carga, ~1.350 empenhos, se divide em ~3 coletas, com checkpoint no cache)
PREF_ORGAO_LIMITE_SEG = 9 * 60
PREF_ORGAO_HILOS = 3           # no máximo 3 páginas do SIG ao mesmo tempo
PREF_ORGAO_REPETE_DIAS = 7     # página que deu erro: nova tentativa depois de 7 dias, no máximo 3 vezes


def _pref_detalhe_central(s, k):
    """Lê a página do empenho: unidade gestora e órgão (e os valores empenhado/liquidado/pago, aproveitando a leitura).
    Devolve (dados, erro)."""
    import html as _html, re as _re, time as _time
    erro = None
    for t in range(3):
        try:
            r = s.get(f"https://sig-transparencia.campogrande.ms.gov.br/despesas/detalhe/{k}", timeout=60)
            if r.status_code != 200:
                erro = f"HTTP {r.status_code}"
                _time.sleep(2 * (t + 1))
                continue
            txt = _re.sub(r"\s+", " ", _html.unescape(_re.sub(r"<[^>]+>", " ", _re.sub(r"<script.*?</script>", "", r.text, flags=_re.S))))
            ug = _re.search(r"Unidade Gestora (.*?) Dotação Orçamentária", txt)
            og = _re.search(r"Órgão (.*?) Unidade Gestora", txt)
            if not ug or not ug.group(1).strip():
                return None, "página sem unidade gestora"
            out = {"o": ug.group(1).strip(), "og": (og.group(1).strip() if og else None)}
            m = _re.search(r"Saldo a Pagar \*\* ((?:R\$ [\d.,]+ ){9})", txt)
            if m:
                v = [_pref_num(z) for z in _re.findall(r"R\$ [\d.,]+", m.group(1))]
                out.update({"e": round(v[4], 2), "l": round(v[5], 2), "p": round(v[6], 2), "d": _hoje_cg().isoformat()})
            return out, None
        except Exception as e:
            erro = type(e).__name__
            _time.sleep(3)
    return None, erro


def _pref_orgao_central(linhas, cache, max_paginas=PREF_ORGAO_MAX_PAGINAS, limite_seg=PREF_ORGAO_LIMITE_SEG, hilos=PREF_ORGAO_HILOS,
                        ler=None):
    """Confirma pela página do empenho o órgão dos empenhos da UGE 0505F ainda sem órgão no cache (os de maior valor
    primeiro). Uma leitura por empenho; o cache (prefeitura_pagos_cache.json) é o checkpoint entre coletas."""
    import time as _time
    from concurrent.futures import ThreadPoolExecutor
    hoje = _hoje_cg()
    cand = []
    for x in linhas:
        if str(x.get("uge") or "").strip() != PREF_UGE_CENTRAL:
            continue
        k = f"{x.get('ano')}/{x.get('uge')}/{x.get('num')}"
        c = cache.get(k) or {}
        if c.get("o"):
            continue
        if c.get("oErro"):
            try:
                ult = date.fromisoformat(c.get("oTent") or "1900-01-01")
            except ValueError:
                ult = date(1900, 1, 1)
            if c.get("oTentativas", 0) >= 3 or (hoje - ult).days < PREF_ORGAO_REPETE_DIAS:
                continue
        cand.append((-_pref_num(x.get("total_empenhado")), k))
    cand = [k for _, k in sorted(cand)][:max_paginas]
    if not cand:
        return 0
    if ler is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0 (CofreAbertoMS; transparencia publica)"})
        ler = lambda k: _pref_detalhe_central(s, k)
    t0 = _time.monotonic()

    def um(k):
        if _time.monotonic() - t0 > limite_seg:
            return k, None, "tempo"
        return (k, *ler(k))

    ok = err = 0
    with ThreadPoolExecutor(hilos) as ex:
        for k, dados, erro in ex.map(um, cand):
            if erro == "tempo":
                continue
            c = dict(cache.get(k) or {})
            if dados:
                c.update(dados)
                for z in ("oErro", "oTent", "oTentativas"):
                    c.pop(z, None)
                ok += 1
            else:
                c.update({"oErro": erro, "oTent": hoje.isoformat(), "oTentativas": c.get("oTentativas", 0) + 1})
                err += 1
            cache[k] = c
    PREF_PAGOS_CACHE.write_text(json.dumps(cache, separators=(",", ":")), encoding="utf-8")
    log(f"  órgão dos empenhos da SEMADI (0505F): {ok} confirmados agora, {err} com erro na página ({len(cand)} na fila desta coleta)")
    return ok


def _pref_orgao_da_linha(row, cache, contagem):
    """Unidade gestora usada no site. 0505F: a da página do empenho; erro na página: fatia própria; ainda não lida:
    "em confirmação" (nunca volta para Gestão)."""
    ug = (row.get("nomeunidadegestora") or row.get("orgao") or "Outros").strip()
    if str(row.get("uge") or "").strip() != PREF_UGE_CENTRAL:
        return ug
    c = cache.get(f"{row.get('ano')}/{row.get('uge')}/{row.get('num')}") or {}
    v = _pref_num(row.get("total_empenhado"))
    chave = "confirmados" if c.get("o") else "naoConfirmados" if c.get("oErro") else "emConfirmacao"
    contagem[chave] = contagem.get(chave, 0) + 1
    contagem[chave + "Valor"] = contagem.get(chave + "Valor", 0) + v
    return c["o"] if c.get("o") else PREF_NAO_CONFIRMADO if c.get("oErro") else PREF_A_CONFIRMAR


def _pref_baixar_csv_dados_abertos(ano):
    """CSV de 'Despesas – Dados Abertos'. O link muda de pasta a cada upload
    (uploads/AAAA/MM/), então é lido da própria página em vez de fixo."""
    import csv, io, re as _re
    pag = get_com_retry("https://transparencia.campogrande.ms.gov.br/canais/despesas-dados-abertos/").text
    links = _re.findall(rf'href="(https://cdn\.campogrande\.ms\.gov\.br/[^"]*Consulta_de_Despesas__{ano}\.csv)"', pag)
    if not links:
        raise RuntimeError(f"link do CSV {ano} não encontrado na página de dados abertos")
    r = get_com_retry(links[0])
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig", errors="replace")), delimiter=";"))


def _pref_resumo_central(c):
    n = c.get("confirmados", 0) + c.get("naoConfirmados", 0) + c.get("emConfirmacao", 0)
    if not n:
        return None
    return {"uge": PREF_UGE_CENTRAL, "empenhos": n, "confirmados": c.get("confirmados", 0), "naoConfirmados": c.get("naoConfirmados", 0),
            "emConfirmacao": c.get("emConfirmacao", 0), "pctConfirmados": round(100 * c.get("confirmados", 0) / n, 1),
            "valorEmpenhado": round(sum(c.get(z + "Valor", 0) for z in ("confirmados", "naoConfirmados", "emConfirmacao")), 2),
            "valorNaoConfirmado": round(c.get("naoConfirmadosValor", 0), 2), "valorEmConfirmacao": round(c.get("emConfirmacaoValor", 0), 2),
            "nota": PREF_NOTA_CENTRAL, "rotuloNaoConfirmado": PREF_NAO_CONFIRMADO, "rotuloEmConfirmacao": PREF_A_CONFIRMAR}


def coletar_prefeitura():
    log("Coletando despesas da Prefeitura de CG...")
    ano = ANO
    fonte = None
    try:
        linhas = _pref_baixar_sig(ano)
        fonte = "SIG-Transparência da Prefeitura (sig-transparencia.campogrande.ms.gov.br/despesas) — exportação do dia"
        log(f"  {len(linhas)} empenhos na consulta online (SIG-Transparência)")
    except Exception as e:
        log(f"  ⚠️ Consulta online indisponível: {e} — tentando o CSV de dados abertos")
        try:
            linhas = _pref_baixar_csv_dados_abertos(ano)
            fonte = "Dados Abertos da Prefeitura (transparencia.campogrande.ms.gov.br) — CSV de despesas"
            log(f"  {len(linhas)} linhas no CSV de dados abertos")
        except Exception as e2:
            log(f"  ⚠️ Prefeitura indisponível: {e2} — mantendo dados anteriores")
            return None

    def parse_valor(valor_str):
        v = str(valor_str or "0").strip().replace("R$", "").strip()
        if "," in v:
            v = v.replace(".", "").replace(",", ".")
        return float(v or 0)

    try:
        dados_ant = json.load(open(DADOS / "prefeitura.json", encoding="utf-8"))
    except:
        dados_ant = {}

    try:
        pagos = _pref_atualizar_pagos(linhas) if fonte and fonte.startswith("SIG") else {}
    except Exception as e:
        log(f"  ⚠️ detalhes de empenho: {e}")
        pagos = {}
    if not pagos:
        try:
            pagos = json.load(open(PREF_PAGOS_CACHE, encoding="utf-8"))
        except Exception:
            pagos = {}
    try:
        if fonte and fonte.startswith("SIG"):
            _pref_orgao_central(linhas, pagos)
    except Exception as e:
        log(f"  ⚠️ órgão dos empenhos da SEMADI: {e}")
    central = {}
    por_secretaria = {}
    total_geral = total_empenhado = total_liquidado = 0.0
    despesas = []
    for row in linhas:
        try:
            # A exportação do SIG traz em "orgao" nomes antigos/trocados (ex.: "FUNDO MUNICIPAL
            # DO IDOSO" em empenhos da FUNDAC, "GABINETE DO PREFEITO" na Casa Civil); a
            # unidade gestora é a que de fato fez a despesa — e é a que aparece no detalhe.
            secretaria = _pref_orgao_da_linha(row, pagos, central)
            valor = parse_valor(row.get("total_pago"))
            empenhado = parse_valor(row.get("total_empenhado"))
            liquidado = parse_valor(row.get("total_liquidado"))
            c_ = pagos.get(f"{row.get('ano')}/{row.get('uge')}/{row.get('num')}")
            if c_ and c_.get("p", 0) > valor:  # a página de detalhe tem pagamentos que a exportação ainda não mostra
                valor, liquidado, empenhado = c_["p"], max(liquidado, c_.get("l", 0)), c_.get("e", empenhado) or empenhado
            por_secretaria[secretaria] = por_secretaria.get(secretaria, 0) + valor
            total_geral += valor
            total_empenhado += empenhado
            total_liquidado += liquidado
            if valor > 0:
                ano_row = str(row.get("ano") or "").strip()
                uge = str(row.get("uge") or "").strip()
                num = str(row.get("num") or "").strip()
                item = {
                    "data": row.get("dataempenho"),
                    "orgao": secretaria,
                    "categoria": (row.get("itemclassificacaodespesaitemclassificacaodespesa") or "").strip(),
                    "fornecedor": (row.get("nomefornecedor") or "").strip(),
                    "cnpj": _cnpj_publico(row.get("cnpjfornecedor"), row.get("nomefornecedor")) or "",
                    "valor": round(valor, 2),
                    "empenhado": round(empenhado, 2),
                    "urlDetalhe": f"https://sig-transparencia.campogrande.ms.gov.br/despesas/detalhe/{ano_row}/{uge}/{num}"
                        if ano_row and uge and num else None,
                }
                if row.get("modalidadelicitacao"):
                    item["modalidade"] = row["modalidadelicitacao"].strip()
                if str(row.get("processoorigem") or "").strip():
                    item["processo"] = str(row["processoorigem"]).strip()
                despesas.append(item)
        except Exception:
            continue

    # Não regride: se a fonte trouxer menos pago que o já publicado (no MESMO ano), mantém
    if dados_ant.get("ano") == ano and total_geral < (dados_ant.get("totalDespesas") or 0) * 0.98:
        log(f"  ⚠️ Total pago caiu (R$ {total_geral:,.2f} < R$ {dados_ant.get('totalDespesas'):,.2f}) — mantendo dados anteriores")
        return None

    despesas.sort(key=lambda x: x["data"] or "", reverse=True)
    data = {
        **dados_ant,
        "ultimaAtualizacao": hoje,
        "ano": ano,
        "totalDespesas": round(total_geral, 2),
        "totalEmpenhado": round(total_empenhado, 2),
        "totalLiquidado": round(total_liquidado, 2),
        "ultimoEmpenho": max((str(r.get("dataempenho") or "") for r in linhas), default=None),
        "fonte": f"{fonte} — {hoje}",
        "porSecretaria": {k: round(v, 2) for k, v in sorted(por_secretaria.items(), key=lambda x: -x[1])[:20]},
        "orgaoCentral": _pref_resumo_central(central),
        "totalLinhas": len(linhas),
        "totalNotasFiscais": len(despesas),
        "despesas": despesas,
    }
    # compacto (sem indentação): ~12 mil empenhos, o arquivo cai de ~5 MB para ~3 MB
    with open(DADOS / "prefeitura.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    log(f"✅ prefeitura.json salvo ({(DADOS / 'prefeitura.json').stat().st_size // 1024}KB)")
    log(f"  Total pago {ano}: R$ {total_geral:,.2f} — {len(despesas)} empenhos com valor pago")
    return data

# ============================================================
# EMENDAS PARLAMENTARES \u2014 deputados federais e senadores de MS
# Fonte: Portal da Transpar\u00eancia (api.portaldatransparencia.gov.br)
# Requer chave pessoal em PORTAL_TRANSPARENCIA_API_KEY (vari\u00e1vel de
# ambiente / secret do GitHub Actions) \u2014 n\u00e3o \u00e9 embutida no c\u00f3digo.
# ============================================================
def _emendas_parse_valor(txt):
    txt = (txt or "0").strip().replace(".", "").replace(",", ".")
    try:
        return float(txt)
    except:
        return 0.0


def _emendas_buscar_autor(nome_autor, api_key):
    emendas = []
    pagina = 1
    while True:
        r = get_com_retry(
            "https://api.portaldatransparencia.gov.br/api-de-dados/emendas",
            headers={**HEADERS, "chave-api-dados": api_key},
            params={"ano": ANO, "nomeAutor": nome_autor, "pagina": pagina},
        )
        lote = r.json()
        if not lote:
            break
        emendas.extend(lote)
        pagina += 1
    return emendas


def coletar_emendas_ms():
    log("Coletando emendas parlamentares de MS...")

    api_key = limite_cgu.chave()
    if not api_key:
        log("  ⚠️ PORTAL_TRANSPARENCIA_API_KEY não configurada — pulando emendas pela API (o arquivo de download continua)")
        return None

    try:
        deps = json.load(open(DADOS / "deputados_federais_ms.json", encoding="utf-8")).get("deputados", [])
    except:
        deps = []
    try:
        sens = json.load(open(DADOS / "senadores_ms.json", encoding="utf-8")).get("senadores", [])
    except:
        sens = []

    parlamentares = [{"nome": d["nome"], "cargo": "Deputado(a) Federal", "partido": d.get("partido")} for d in deps] \
        + [{"nome": s["nome"], "cargo": "Senador(a)", "partido": s.get("partido")} for s in sens]

    resultados = []
    total_geral_pago = 0.0
    for p in parlamentares:
        try:
            brutas = _emendas_buscar_autor(p["nome"].upper(), api_key)
        except Exception as e:
            log(f"  \u26a0\ufe0f {p['nome']}: {e} \u2014 pulando")
            continue

        if not brutas:
            continue

        itens = []
        por_tipo = {}
        total_empenhado = total_pago = 0.0
        for e in brutas:
            empenhado = _emendas_parse_valor(e.get("valorEmpenhado"))
            pago = _emendas_parse_valor(e.get("valorPago"))
            tipo = "Emenda Pix" if "Especiais" in (e.get("tipoEmenda") or "") else "Projeto Definido"
            itens.append({
                "numero": e.get("numeroEmenda"),
                "tipo": tipo,
                "municipio": e.get("localidadeDoGasto"),
                "funcao": e.get("funcao"),
                "subfuncao": e.get("subfuncao"),
                "valorEmpenhado": round(empenhado, 2),
                "valorPago": round(pago, 2),
            })
            por_tipo[tipo] = round(por_tipo.get(tipo, 0) + pago, 2)
            total_empenhado += empenhado
            total_pago += pago

        itens.sort(key=lambda x: x["valorPago"], reverse=True)
        resultados.append({
            "nome": p["nome"],
            "cargo": p["cargo"],
            "partido": p["partido"],
            "totalEmpenhado": round(total_empenhado, 2),
            "totalPago": round(total_pago, 2),
            "porTipo": por_tipo,
            "totalEmendas": len(itens),
            "emendas": itens,
        })
        total_geral_pago += total_pago
        log(f"  {p['nome']}: {len(itens)} emendas, R$ {total_pago:,.2f} pago")

    if not resultados:
        log("  \u26a0\ufe0f Nenhuma emenda coletada \u2014 mantendo dados anteriores")
        return None

    resultados.sort(key=lambda x: x["totalPago"], reverse=True)
    data = {
        "ultimaAtualizacao": hoje,
        "ano": ANO,
        "fonte": f"Portal da Transpar\u00eancia (api.portaldatransparencia.gov.br/api-de-dados/emendas) \u2014 {hoje}",
        "totalGeralPago": round(total_geral_pago, 2),
        "parlamentares": resultados,
    }
    salvar("emendas_ms.json", data)
    log(f"  Total emendas MS {ANO}: R$ {total_geral_pago:,.2f} \u2014 {len(resultados)} parlamentares")
    return data

# ============================================================
# C\u00c2MARAS MUNICIPAIS DO INTERIOR DE MS
# Cada c\u00e2mara pode usar um sistema diferente (SAPL, Fiorilli, etc.);
# uma fun\u00e7\u00e3o por c\u00e2mara, salvando em dados/camaras/<cidade>.json.
# ============================================================
def _preservar_financeiro_betha(data, arquivo):
    """14/12/2026 (piloto Betha Dourados): a coleta SAPL (legislativo) e a Betha (financeiro) gravam o
    mesmo arquivo em jobs diferentes; quem roda depois preserva a parte da outra, sem apagar financeiro
    já coletado nem voltar o aviso de "financeiro não verificado" por cima dele."""
    try:
        ant = json.load(open(DADOS / arquivo, encoding="utf-8"))
    except Exception:
        return data
    if not (ant.get("despesasInstitucionais") or {}).get("despesas"):
        return data
    for k in ("despesasInstitucionais", "folhaCamara", "ceap", "contratos", "diariasNaoVereadores",
              "naoVerificado", "avisos", "portalTransparencia"):
        if ant.get(k) is not None:
            data[k] = ant[k]
    data["temDadosFinanceiros"] = True
    data.pop("notaFinanceiro", None)
    data["sistema"] = "Betha Cloud + SAPL/Interlegis (legislativo)"
    # subsídio/diárias/CEAP dos vereadores vêm do financeiro; o cadastro SAPL entra por cima
    fin = {str(v.get("nome") or "").upper(): v for v in ant.get("vereadores") or []}
    for v in data.get("vereadores") or []:
        f = fin.get(str(v.get("nomeCompleto") or "").upper()) or fin.get(str(v.get("nome") or "").upper())
        if f:
            for k in ("subsidioMensal", "descontos", "referenciaFolha", "diarias",
                      "totalDiarias2026", "numDiarias2026", "fonteVereador", "ceap"):
                if f.get(k) is not None and v.get(k) is None:
                    v[k] = f[k]
    return data


def coletar_camara_dourados():
    log("Coletando C\u00e2mara Municipal de Dourados (SAPL)...")
    import re

    BASE = "https://sapl.dourados.ms.leg.br/api"
    try:
        parlamentares = get_com_retry(f"{BASE}/parlamentares/parlamentar/?page_size=50").json()["results"]
        filiacoes = get_com_retry(f"{BASE}/parlamentares/filiacao/?page_size=50").json()["results"]
    except Exception as e:
        log(f"  \u26a0\ufe0f SAPL Dourados indispon\u00edvel: {e} \u2014 mantendo dados anteriores")
        return None

    filiacao_por_parlamentar = {f["parlamentar"]: f for f in filiacoes}

    def limpar_html(txt):
        import html
        txt = re.sub(r"<[^>]+>", " ", txt or "")
        txt = html.unescape(txt)
        txt = re.sub(r"\s+", " ", txt).strip()
        return txt

    vereadores = []
    for p in parlamentares:
        if not p.get("ativo"):
            continue
        fil = filiacao_por_parlamentar.get(p["id"], {})
        partido_str = fil.get("__str__", "")
        partido_sigla = partido_str.split(" - ")[1] if " - " in partido_str else None
        vereadores.append({
            "id": p["id"],
            "nome": p["nome_parlamentar"],
            "nomeCompleto": p["nome_completo"],
            "partido": partido_sigla,
            "email": p.get("email"),
            "telefone": p.get("telefone"),
            "foto": p.get("fotografia"),
            "urlPerfil": p.get("endereco_web"),
            "biografia": limpar_html(p.get("biografia"))[:600] or None,
        })

    vereadores.sort(key=lambda v: v["nome"])
    data = {
        "cidade": "Dourados",
        "ultimaAtualizacao": hoje,
        "fonte": f"SAPL Dourados (sapl.dourados.ms.leg.br/api/) \u2014 {hoje}",
        "sistema": "SAPL/Interlegis",
        "portalOficial": "https://www.camaradourados.ms.gov.br/",
        "temDadosFinanceiros": False,
        "notaFinanceiro": "O SAPL cobre dados legislativos (vereadores, mandatos, mat\u00e9rias). Dados financeiros (subs\u00eddio, verba indenizat\u00f3ria) n\u00e3o s\u00e3o expostos por essa API \u2014 precisam ser buscados em outro sistema da pr\u00f3pria C\u00e2mara.",
        "totalVereadores": len(vereadores),
        "vereadores": vereadores,
    }
    salvar("camaras/dourados.json", _preservar_financeiro_betha(data, "camaras/dourados.json"))
    log(f"  {len(vereadores)} vereadores de Dourados salvos")
    return data


def coletar_camara_nova_andradina():
    """SAPL Nova Andradina (item 8 aprovado pelo dono em 13/12/2026): só legislativo,
    sem financeiro e sem mudar nota. Vereador só com mandato na legislatura atual E
    confirmação no TSE 2024 (eleito ou suplente); divergência de nome e duplicidade
    de cadastro ficam visíveis ("problema na fonte"), nunca corrigidas em silêncio."""
    log("Coletando Câmara Municipal de Nova Andradina (SAPL)...")
    import vereadores_tse as vtse

    BASE = "https://sapl.novaandradina.ms.leg.br/api"
    try:
        parlamentares = get_com_retry(f"{BASE}/parlamentares/parlamentar/?page_size=100").json()["results"]
        mandatos = get_com_retry(f"{BASE}/parlamentares/mandato/?page_size=100").json()["results"]
        legislaturas = get_com_retry(f"{BASE}/parlamentares/legislatura/?page_size=100").json()["results"]
        filiacoes = get_com_retry(f"{BASE}/parlamentares/filiacao/?page_size=100").json()["results"]
        def total(path):
            return get_com_retry(f"{BASE}{path}").json()["pagination"]["total_entries"]
        materias_total = total("/materia/materialegislativa/?page_size=1")
        materias_ano = total(f"/materia/materialegislativa/?page_size=1&ano={ANO}")
        materias_ano_ant = total(f"/materia/materialegislativa/?page_size=1&ano={ANO - 1}")
        sessoes_total = total("/sessao/sessaoplenaria/?page_size=1")
        sessoes_ano = total(f"/sessao/sessaoplenaria/?page_size=1&data_inicio__year={ANO}")
    except Exception as e:
        log(f"  ⚠️ SAPL Nova Andradina indisponível: {e} — mantendo dados anteriores")
        return None

    hoje_d = hoje[:10]
    atual = next((l for l in legislaturas
                  if (l.get("data_inicio") or "") <= hoje_d <= (l.get("data_fim") or "")), None)
    if not atual:
        log("  ⚠️ SAPL Nova Andradina sem legislatura atual — mantendo dados anteriores")
        return None
    por_id = {p["id"]: p for p in parlamentares}
    # filiação vigente: sem desfiliacão, a mais recente por parlamentar
    partido = {}
    for f in sorted(filiacoes, key=lambda x: x.get("data") or ""):
        if not f.get("data_desfiliacao"):
            txt = f.get("__str__", "")
            partido[f["parlamentar"]] = txt.split(" - ")[1] if " - " in txt else None

    vereadores, divergencias = [], []
    for m in mandatos:
        if m.get("legislatura") != atual["id"] or m.get("tipo_afastamento"):
            continue
        if not ((m.get("data_inicio_mandato") or "") <= hoje_d <= (m.get("data_fim_mandato") or "9999")):
            continue
        p = por_id.get(m["parlamentar"]) or {}
        situacao, cand = vtse.candidato_tse(p.get("nome_completo") or p.get("nome_parlamentar"),
                                            "Nova Andradina")
        if not situacao:  # trava: sem TSE 2024 não entra como vereador
            divergencias.append(f"Mandato atual no SAPL sem confirmação no TSE 2024: "
                                f"{p.get('nome_parlamentar')} — fora da lista de vereadores.")
            continue
        def titulo(t):
            return " ".join(w if w in ("de", "da", "do", "das", "dos", "e") else w.capitalize()
                            for w in (t or "").lower().split())
        v = {"id": p["id"], "nome": titulo(p.get("nome_parlamentar")),
             "nomeCompleto": titulo(p.get("nome_completo")),
             "partido": partido.get(p["id"]) or (cand or {}).get("partido"),
             "tse2024": situacao, "mandatoInicio": m.get("data_inicio_mandato"),
             "mandatoFim": m.get("data_fim_mandato")}
        if cand and vtse.norm(cand["nome"]) != vtse.norm(p.get("nome_completo")):
            v["divergenciaNome"] = (f"nome civil no SAPL: {p.get('nome_completo')}; no TSE 2024: "
                                    f"{cand['nome']} (nome de urna igual: {cand.get('urna')})")
            divergencias.append(f"Divergência de nome — {v['nome']}: {v['divergenciaNome']}.")
        vereadores.append(v)
    vereadores.sort(key=lambda v: v["nome"])

    # duplicidade de cadastro na fonte (mesmo nome sem preposições, ids diferentes)
    grupos = {}
    for p in parlamentares:
        chave = " ".join(w for w in vtse.norm(p.get("nome_completo")).split()
                         if w not in ("DE", "DA", "DO", "DAS", "DOS"))
        grupos.setdefault(chave, []).append(p)
    problema_fonte = [f"Problema na fonte: {ps[0].get('nome_completo')} aparece {len(ps)} vezes no "
                      f"cadastro do SAPL (ids {', '.join(str(x['id']) for x in ps)}); vale só o do mandato atual."
                      for ps in grupos.values() if len(ps) > 1]

    data = {
        "cidade": "Nova Andradina",
        "ultimaAtualizacao": hoje,
        "fonte": f"SAPL Nova Andradina (sapl.novaandradina.ms.leg.br/api/) — {hoje}",
        "sistema": "SAPL/Interlegis + Betha Cloud",
        "portalOficial": "https://www.novaandradina.ms.leg.br/",
        "temDadosFinanceiros": False,
        "notaFinanceiro": ("Financeiro não verificado: o SAPL cobre só o legislativo (vereadores, "
                           "matérias e sessões), sem subsídio, diária ou empenho. O financeiro fica "
                           "no portal Betha da câmara, ainda sem coleta confirmada — nenhum valor "
                           "financeiro é publicado aqui até a conferência na fonte."),
        "totalVereadores": len(vereadores),
        "vereadores": vereadores,
        "legislativo": {
            "legislatura": atual.get("numero"), "legislaturaInicio": atual.get("data_inicio"),
            "legislaturaFim": atual.get("data_fim"),
            "materiasTotal": materias_total, "materiasAno": materias_ano,
            "materiasAnoAnterior": materias_ano_ant, "ano": ANO,
            "sessoesTotal": sessoes_total, "sessoesAno": sessoes_ano,
            "divergencias": divergencias, "problemaNaFonte": problema_fonte,
        },
    }
    salvar("camaras/nova-andradina.json", _preservar_financeiro_betha(data, "camaras/nova-andradina.json"))
    log(f"  {len(vereadores)} vereadores de Nova Andradina salvos "
        f"({materias_total} matérias, {sessoes_total} sessões)")
    return data


def _fiorilli_parse_valor(txt):
    txt = (txt or "0").strip().replace(".", "").replace(",", ".")
    try:
        return float(txt)
    except:
        return 0.0


def _fiorilli_data_iso(txt):
    # vem como "23/04/2026 00:00:00" — formatDate() do front-end espera ISO
    try:
        data_parte = (txt or "").split(" ")[0]
        d, m, a = data_parte.split("/")
        return f"{a}-{m}-{d}"
    except:
        return None


# Elemento de despesa — classificação orçamentária padrão nacional (STN),
# usada por todos os municípios brasileiros. O Fiorilli devolve só o
# código numérico (ex.: "11"), não o nome — mapeamos os mais comuns.
_ELEMENTO_DESPESA_NOME = {
    "07": "Contribuição a Entidades Fechadas de Previdência",
    "08": "Outros Benefícios Assistenciais do Servidor",
    "11": "Vencimentos e Vantagens Fixas — Pessoal Civil",
    "13": "Obrigações Patronais",
    "14": "Diárias — Civil",
    "16": "Outras Despesas Variáveis — Pessoal Civil",
    "30": "Material de Consumo",
    "33": "Passagens e Despesas com Locomoção",
    "34": "Outras Despesas de Pessoal (Terceirização)",
    "35": "Serviços de Consultoria",
    "36": "Outros Serviços de Terceiros — Pessoa Física",
    "37": "Locação de Mão de Obra",
    "39": "Outros Serviços de Terceiros — Pessoa Jurídica",
    "40": "Serviços de Tecnologia da Informação",
    "41": "Contribuições",
    "46": "Auxílio-Alimentação",
    "47": "Obrigações Tributárias e Contributivas",
    "51": "Obras e Instalações",
    "52": "Equipamentos e Material Permanente",
    "92": "Despesas de Exercícios Anteriores",
    "93": "Indenizações e Restituições",
    "95": "Indenização pela Execução de Trabalhos de Campo",
    "97": "Aporte para Cobertura de Déficit Atuarial do RPPS",
}


def _fiorilli_categoria_nome(elemento):
    elemento = (elemento or "").strip()
    return _ELEMENTO_DESPESA_NOME.get(elemento, f"Elemento {elemento}" if elemento else "Outros")


def _slug(texto):
    import unicodedata
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return texto.lower().replace(" ", "-")


# favorecido de diária que é empresa (ex.: agência que vendeu a passagem do vereador — Amambai, 03/12/2026): o empenho vem
# com o cargo do vereador, mas o favorecido não é vereador; não entra na lista de vereadores nem nas diárias deles
# 25/12/2026 (aprovado pelo dono em 25/12/2026): "SA" solto não é "S/A" — pessoa "… DE SA" era tratada como empresa e a
# diária dela, descartada. Só "S/A" ou "S.A." contam.
_FIORILLI_PJ = _re.compile(r"\b(LTDA|EIRELI|EPP|S/A|S\.A\.?|INSTITUTO|ASSOCIA\w*|COOPERATIVA|AG[EÊ]NCIA|TURISMO|VIAGENS?|"
                          r"COM[EÉ]RCIO|SERVI[CÇ]OS|HOTEL|POSTO|EMPRESA|TRANSPORTES?|MUNIC[IÍ]PIO|PREFEITURA|FUNDO)\b", _re.I)


def _fiorilli_e_pj(nome):
    return bool(_FIORILLI_PJ.search(nome or "")) or bool(_re.search(r"\bME$", (nome or "").strip()))


def _fiorilli_chave_nome(nome):
    """Chave de comparação sem acento/case — a folha de pagamento e as diárias
    às vezes grafam o mesmo vereador de forma diferente (ex: com ou sem acento),
    o que sem isso cria dois registros pra mesma pessoa."""
    import unicodedata
    texto = unicodedata.normalize("NFKD", nome.upper()).encode("ascii", "ignore").decode()
    return " ".join(texto.split())


def _fiorilli_tem_acento(nome):
    import unicodedata
    return any(unicodedata.combining(c) for c in unicodedata.normalize("NFKD", nome))


# Câmaras que usam o sistema Fiorilli SCPI 9.0 e expõem a API pública
# "Dados Abertos" (VersaoJson/*) sem sessão — descoberta em investigação
# manual. "temServidores" indica se o endpoint de folha de pagamento
# (que traz o subsídio do vereador) responde para essa entidade; onde
# não responde (erro 500 do lado deles), usamos só Diárias.
FIORILLI_CAMARAS = [
    {
        "cidade": "Ponta Porã",
        "urlBase": "https://contabilidade.pontapora.ms.gov.br/transparenciacm",
        "empresa": "15",
        "paramAno": "Ano",
        "temServidores": True,
        "portalOficial": "https://www.camarapontapora.ms.gov.br/",
    },
    {
        "cidade": "Três Lagoas",
        "urlBase": "http://pmtreslagoas.rcmsuporte.com.br:8079/transparenciacm",
        "empresa": "18",
        "paramAno": "Ano",
        "temServidores": True,
        "portalOficial": "https://cmtls.ms.gov.br/",
    },
    {
        "cidade": "Corumbá",
        "urlBase": "http://swb.corumba.ms.gov.br:8079/transparenciacm",
        "empresa": "46",
        "paramAno": "Ano",
        "temServidores": False,
        "portalOficial": "https://camaracorumba.ms.gov.br/",
    },
    {
        "cidade": "Paranaíba",
        "urlBase": "http://45.184.83.32:8079/transparenciacm",
        "empresa": "2",
        "paramAno": "Exercicio",
        "temServidores": False,
        "portalOficial": "https://cmparanaiba.ms.gov.br/",
    },
    {
        "cidade": "Sidrolândia",
        "urlBase": "https://transparencia.camarasidrolandia.ms.gov.br",
        "empresa": "2",
        "paramAno": "Ano",
        "temServidores": True,
        "portalOficial": "https://camarasidrolandia.ms.gov.br/",
    },
    {
        "cidade": "Aquidauana",
        "urlBase": "http://pmaquidauana.rcmsuporte.com.br:8079/transparenciacm",
        "empresa": "2",
        "paramAno": "Ano",
        "temServidores": False,
        "portalOficial": "https://cmaquidauana.ms.gov.br/",
    },
    {
        "cidade": "Coxim",
        "urlBase": "http://pmcoxim.rcmsuporte.com.br:8079/transparenciacm",
        "empresa": "1",
        "paramAno": "Ano",
        "temServidores": True,
        "portalOficial": "https://www.camaracoxim.ms.gov.br/",
    },
    {
        "cidade": "Jardim",
        "urlBase": "http://200.209.160.171:8079/transparenciacm",
        "empresa": "12",
        "paramAno": "Ano",
        "temServidores": False,
        "portalOficial": "https://camaramunicipaldejardim.ms.gov.br/",
    },
    {
        "cidade": "Chapadão do Sul",
        "urlBase": "http://pmchapadao.rcmsuporte.com.br:8079/transparenciaCM",
        "empresa": "1",
        "paramAno": "Ano",
        "temServidores": True,
        "portalOficial": "https://www.camarachapadaodosul.ms.gov.br/",
    },
    {
        "cidade": "Bonito",
        "urlBase": "http://45.188.183.155:8079/TransparenciaCM",
        "empresa": "15",
        "paramAno": "Ano",
        "temServidores": True,
        "portalOficial": "https://camarabonito.ms.gov.br/",
    },
    {
        "cidade": "Sonora",
        # 25/12/2026 (erro nosso: endereço): o portal passou a responder só por https na porta 8079 (o site oficial da
        # câmara aponta https://…:8079); por http a conexão é recusada desde 27/10/2026 — por isso "fora do ar".
        # Conferido pelo Actions em 25/12/2026: https responde e devolve 468 empenhos de 2026.
        "urlBase": "https://pmsonora.rcmsuporte.com.br:8079/transparenciacm",
        "empresa": "1",
        "paramAno": "Ano",
        "temServidores": True,
        "portalOficial": "https://camarasonora.ms.gov.br/",
    },
    {
        "cidade": "Ribas do Rio Pardo",
        "urlBase": "http://45.174.220.245:8079/transparenciacm",
        "empresa": "10",
        "paramAno": "Ano",
        "temServidores": True,
        "portalOficial": "https://www.ribasdoriopardo.ms.leg.br/",
    },
    {
        "cidade": "Itaporã",
        # O endereço antigo (itaporams.ddns.net:5656) saiu do ar em jul/2026; este é o
        # link publicado no site da Câmara, que voltou a responder em 11/11/2026.
        "urlBase": "https://transparencia.itapora.ms.gov.br/Transparenciacm",
        "empresa": "9",
        "paramAno": "Ano",
        "temServidores": True,
        "portalOficial": "https://camaraitapora.ms.gov.br/",
    },
    # 02/12/2026 — câmaras novas. Código da entidade CONFIRMADO no diagnóstico (passada 8, só leitura): o nome da
    # entidade nos próprios registros é a câmara e os vereadores da folha/diárias aparecem no site da câmara.
    {"cidade": "Cassilândia", "urlBase": "http://45.189.53.3:8076/transparenciacm", "empresa": "1", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.cassilandia.ms.leg.br/", "confirmado": "Câmara Municipal de Cassilândia; 10 de 11 vereadores no site"},
    {"cidade": "Eldorado", "urlBase": "http://pmeldorado.rcmsuporte.com.br:8079/transparenciacm", "empresa": "1", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://camaraeldorado.ms.gov.br/", "confirmado": "Câmara Municipal de Eldorado; 9 de 10 vereadores no site"},
    {"cidade": "São Gabriel do Oeste", "urlBase": "https://appsaogabriel.rcmsuporte.com.br:8086/transparenciacm", "empresa": "1", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://camarasgo.ms.gov.br/", "confirmado": "Câmara Municipal de São Gabriel do Oeste; 10 de 12 vereadores no site",
     "motivoSemFolha": "a folha de pagamento da câmara não responde no portal de transparência (erro do sistema da câmara)"},
    {"cidade": "Glória de Dourados", "urlBase": "http://177.73.106.211:5656/transparenciaCM", "empresa": "8", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://camaragloriadedourados.ms.gov.br/", "confirmado": "Câmara Municipal de Glória de Dourados; 9 de 9 vereadores no site"},
    {"cidade": "Paranhos", "urlBase": "http://45.179.174.190:8079/transparenciacm", "empresa": "2", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.camaraparanhos.ms.gov.br/", "confirmado": "Câmara Municipal de Paranhos; 9 de 9 vereadores no site",
     "motivoSemFolha": "a folha de pagamento da câmara não responde no portal de transparência (erro do sistema da câmara)"},
    {"cidade": "Pedro Gomes", "urlBase": "http://45.6.108.122:5656/transparenciaCM", "empresa": "2", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://camarapedrogomes.ms.gov.br/", "confirmado": "Câmara Municipal de Pedro Gomes; 10 de 10 vereadores no site"},
    {"cidade": "Selvíria", "urlBase": "http://45.186.221.158:5656/transparenciacm", "empresa": "9", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://camaraselviria.ms.gov.br/", "confirmado": "Câmara Municipal de Selvíria; 9 de 9 vereadores no site"},
    # 02/12/2026 — confirmadas pelo TSE (candidatos de 2024): o site da câmara não lista os vereadores (Iguatemi) ou o
    # portal estava em outro endereço (Brasilândia). Nome da entidade nos registros = câmara; vereadores = eleitos/suplentes.
    {"cidade": "Iguatemi", "urlBase": "http://181.191.195.90:5656/transparenciacm", "empresa": "2", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.camaraiguatemi.ms.gov.br/",
     "confirmado": "Câmara Municipal de Iguatemi; 10 de 10 vereadores na lista do TSE de 2024 (8 eleitos e 2 suplentes)"},
    {"cidade": "Brasilândia", "urlBase": "http://portal.brasilandia.ms.gov.br:8079/transparenciacm", "empresa": "8", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.cmbras.ms.gov.br/",
     "confirmado": "Câmara Municipal de Brasilândia; 9 de 9 vereadores eleitos em 2024 (TSE)"},
    # 03/12/2026 — câmaras que estavam "em breve": código CONFIRMADO no diagnóstico das três frentes (só leitura) pelo nome da
    # entidade nos próprios registros (NOMEEMPRESA) e vereadores da folha cruzados um a um com o TSE de 2024.
    {"cidade": "Amambai", "urlBase": "http://177.67.190.178:5656/transparenciacm", "empresa": "2", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.amambai.ms.leg.br/",
     "confirmado": "Câmara Municipal de Amambai; 13 de 13 vereadores eleitos em 2024 (TSE)"},
    {"cidade": "Costa Rica", "urlBase": "http://pmcostarica.rcmsuporte.com.br:8079/transparenciacm", "empresa": "2", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://costarica.ms.leg.br/",
     "confirmado": "Câmara Municipal de Costa Rica; 12 vereadores: 11 de 11 eleitos em 2024 e 1 suplente em exercício (TSE)"},
    {"cidade": "Água Clara", "urlBase": "http://45.183.236.226:8079/transparenciacm", "empresa": "2", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.aguaclara.ms.leg.br/",
     "confirmado": "Câmara Municipal de Água Clara (nome da entidade nos registros); vereadores ainda não cruzados com o TSE",
     # a folha (Pessoal/Servidores) não responde: a lista de vereadores vem só das diárias e fica "não verificado"
     "semVereadoresOk": True,
     "motivoSemFolha": "a folha de pagamento da câmara não responde no portal de transparência (erro do sistema da câmara)",
     "motivoVereadores": "a folha de pagamento da câmara não responde, então a lista de vereadores não pôde ser conferida com o TSE de 2024"},
    # 13/12/2026 — portal achado no site oficial da câmara (cmaralmoreira.ms.gov.br linka transparenciacm no mesmo
    # servidor da prefeitura); código CONFIRMADO pelo nome da entidade nos registros (CAMARA MUNICIPAL DE ARAL MOREIRA,
    # Empresa=2) e pelos 9 vereadores nas diárias, cruzados com o TSE de 2024 na coleta. A folha (Pessoal/Servidores)
    # responde erro 500 para qualquer código: subsídio fica "não verificado" e a lista de vereadores vem das diárias.
    {"cidade": "Aral Moreira", "urlBase": "http://177.73.104.13:8079/transparenciacm", "empresa": "2", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "http://cmaralmoreira.ms.gov.br/",
     "confirmado": "Câmara Municipal de Aral Moreira (nome da entidade nos registros); 9 vereadores nas diárias de 2026",
     "semVereadoresOk": True,
     "motivoSemFolha": "a folha de pagamento da câmara não responde no portal de transparência (erro do sistema da câmara)"},
    # 14/12/2026 — expansão do interior (ordem do dono): códigos CONFIRMADOS pelo nome da entidade nos próprios
    # registros (NOMEEMPRESA) em 14/12/2026; vereadores das diárias/folha cruzados com o TSE de 2024 na coleta.
    # Guia Lopes da Laguna: folha responde erro 500 e Ivinhema: folha vazia — subsídio "não verificado", lista das diárias.
    {"cidade": "Guia Lopes da Laguna", "urlBase": "http://45.171.204.95:8079/transparenciacm", "empresa": "13", "paramAno": "Ano",
     "temServidores": False, "portalOficial": "https://camaraguialopesdalaguna.ms.gov.br/",
     "confirmado": "CAMARA MUN.GUIA LOPES DA LAGUNA (nome da entidade nos registros); 10 vereadores nas diárias de 2026 (9 vagas e suplente em exercício, TSE 2024)"},
    {"cidade": "Ivinhema", "urlBase": "https://transparencia.ivinhema.ms.gov.br/transparenciacm", "empresa": "10", "paramAno": "Ano",
     "temServidores": False, "portalOficial": "https://www.camaraivinhema.ms.gov.br/",
     "confirmado": "CAMARA MUNICIPAL DE IVINHEMA (nome da entidade nos registros); 10 dos 11 vereadores eleitos em 2024 nas diárias (TSE)"},
    {"cidade": "Coronel Sapucaia", "urlBase": "https://coronelsapucaia.rcmsuporte.com.br:8079/transparenciacm", "empresa": "10", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.camarasapucaia.ms.gov.br/",
     "confirmado": "CAMARA MUNICIPAL DE CORONEL SAPUCAIA (nome da entidade nos registros); 9 de 9 vereadores eleitos em 2024 na folha (TSE)"},
    # 14/12/2026 (expansão do interior): entidade confirmada pelo nome nos registros.
    {"cidade": "Bela Vista", "urlBase": "http://191.5.174.198:8079/transparenciacm", "empresa": "10", "paramAno": "Ano",
     "temServidores": False, "portalOficial": "https://www.camarabelavista.ms.gov.br/",
     "confirmado": "CAMARA MUNICIPAL DE BELA VISTA (nome da entidade nos registros); folha vazia no portal — subsídio não verificado"},
    {"cidade": "Paraíso das Águas", "urlBase": "http://170.81.37.45:8079/transparenciacm", "empresa": "6", "paramAno": "Ano",
     "temServidores": False, "portalOficial": "https://www.camaraparaisodasaguas.ms.gov.br/",
     "confirmado": "CÂMARA MUNICIPAL DE PARAÍSO DAS ÁGUAS (nome da entidade nos registros); folha responde erro — subsídio não verificado"},
    # 14/12/2026 à noite — correção do dono: o site da câmara está no ar e linka o Fiorilli em
    # pmjaraguari.rcmsuporte.com.br; Empresa=3 CONFIRMADO pelo nome da entidade nos registros
    # (Câmara Municipal de Jaraguari - MS, 47 empenhos em janeiro/2026). Sai da lista fora do ar.
    {"cidade": "Jaraguari", "urlBase": "http://pmjaraguari.rcmsuporte.com.br:8079/transparenciacm", "empresa": "3", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://camarajaraguari.ms.gov.br/",
     "confirmado": "Câmara Municipal de Jaraguari - MS (nome da entidade nos registros, Empresa=3)"},
    # 14/12/2026 à noite — idem Santa Rita do Pardo: site oficial no ar linka o Fiorilli em IP próprio;
    # Empresa=7 CONFIRMADO pelo nome da entidade nos registros (23 empenhos em janeiro/2026).
    {"cidade": "Santa Rita do Pardo", "urlBase": "http://177.190.74.214:8079/transparenciacm", "empresa": "7", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.santaritadopardo.ms.leg.br/",
     "confirmado": "CÂMARA MUNICIPAL DE SANTA RITA DO PARDO (nome da entidade nos registros, Empresa=7)"},
    # 14/12/2026 à noite (dono: câmaras sem gasto por vereador) — o Quality devolve 0 empenhos
    # porque o SIAFIC migrou: o link oficial no portal Quality aponta o Fiorilli. Empresa
    # CONFIRMADA pelo nome da entidade nos registros de janeiro/2026.
    {"cidade": "Aparecida do Taboado", "urlBase": "http://143.0.127.202:8079/transparenciacm", "empresa": "10", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://camaraaparecidadotaboado.ms.gov.br/",
     "confirmado": "CÂMARA MUNICIPAL DE APARECIDA DO TABOADO (nome da entidade nos registros, Empresa=10; link SIAFIC do portal Quality)"},
    {"cidade": "Dois Irmãos do Buriti", "urlBase": "http://177.85.177.163:8079/transparenciacm", "empresa": "12", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.camaradoisirmaosdoburiti.ms.gov.br/",
     "confirmado": "CÂMARA MUNICIPAL DE DOIS IRMÃOS DO BURITI (nome da entidade nos registros, Empresa=12; link SIAFIC do portal Quality)"},
    # 15/12/2026 (plano item 1) — site oficial da Câmara de Sete Quedas linka o Fiorilli
    # pmsetequedas.../transparenciaCM; Empresa=8 CONFIRMADA pelo nome nos registros (218 empenhos em 2026).
    {"cidade": "Sete Quedas", "urlBase": "https://pmsetequedas.rcmsuporte.com.br:8079/TransparenciaCM", "empresa": "8", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.camarasetequedas.ms.gov.br/",
     "confirmado": "CÂMARA MUNICIPAL DE SETE QUEDAS (nome da entidade nos registros, Empresa=8)"},
    # 15/12/2026 (plano item 1) — site oficial linka o Fiorilli em IP próprio; Empresa=9
    # CONFIRMADA pelo nome nos registros (1.318 empenhos em 2026).
    {"cidade": "Nova Alvorada do Sul", "urlBase": "http://138.255.112.243:8079/transparenciacm", "empresa": "9", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.camaranovaalvoradadosul.ms.gov.br/",
     "confirmado": "CAMARA MUNICIPAL DE NOVA ALVORADA DO SUL (nome da entidade nos registros, Empresa=9)"},
    # 15/12/2026 (plano item 1) — mesmo host Fiorilli da prefeitura, caminho /transparenciacm;
    # Empresa=7 CONFIRMADA pelo nome nos registros (271 empenhos em 2026).
    {"cidade": "Alcinópolis", "urlBase": "http://pmalcinopolis.rcmsuporte.com.br:8079/transparenciacm", "empresa": "7", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "http://www.alcinopolis.ms.gov.br/",
     "confirmado": "CÂMARA MUNICIPAL DE ALCINÓPOLIS (nome da entidade nos registros, Empresa=7)"},
    # 15/12/2026 (plano item 1, reteste) — mesmo host Fiorilli da prefeitura, caminho
    # /transparenciacm; Empresa=10 CONFIRMADA pelo nome nos registros (empenhos de
    # jan/2026 com NOMEEMPRESA = CAMARA MUNICIPAL DE JAPORA). Site oficial com bot-check.
    {"cidade": "Japorã", "urlBase": "http://181.191.195.74:5656/transparenciacm", "empresa": "10", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://www.camarajapora.ms.gov.br/",
     "confirmado": "CAMARA MUNICIPAL DE JAPORA (nome da entidade nos registros, Empresa=10)"},
    # 19/12/2026 (reconferência dos faltantes) — site oficial cmbataguassu.ms.gov.br na página
    # padrão do servidor, mas o Fiorilli responde inteiro: Empresa=9 CONFIRMADA pelo nome da
    # entidade nos empenhos (CAMARA MUNICIPAL DE BATAGUASSU, 518 em 2026), pelas diárias
    # (216 de vereador, 11 dos 11 eleitos do TSE 2024) e pela folha (12 vereadores).
    {"cidade": "Bataguassu", "urlBase": "http://45.182.157.6:8079/Transparenciacm", "empresa": "9", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://cmbataguassu.ms.gov.br/",
     "confirmado": "CAMARA MUNICIPAL DE BATAGUASSU (nome da entidade nos registros, Empresa=9; 518 empenhos em 2026)"},
    # 19/12/2026 (reconferência dos faltantes) — site oficial camarajuti.ms.gov.br no ar linkando
    # este Fiorilli; Empresa=7 CONFIRMADA pelas diárias (184 em 2026, 8 vereadores do TSE 2024)
    # e pela folha (22 pessoas, 9 com cargo LEGISLADOR). Sai da lista fora do ar.
    {"cidade": "Juti", "urlBase": "http://177.73.104.96:5656/transparenciacm", "empresa": "7", "paramAno": "Ano",
     "temServidores": True, "portalOficial": "https://camarajuti.ms.gov.br/",
     "confirmado": "diárias e folha da Empresa=7 são da Câmara de Juti (184 diárias em 2026, 8 vereadores do TSE 2024, 9 LEGISLADOR na folha de 11/2026)"},
]

# Câmaras Fiorilli encontradas mas FORA DO AR no diagnóstico de 02/12/2026: o robô só testa se o portal voltou
# (nada é coletado sem o código da câmara confirmado). Ver scripts/coletar_camaras_ms.py.
FIORILLI_FORA_DO_AR = [
    # 19/12/2026: Juti saiu daqui — portal respondeu e o código da câmara foi confirmado
    # (Empresa=7); coleta ligada em FIORILLI_CAMARAS.
]

# (02/12/2026) Texto antigo, ERRADO: o diagnóstico olhou o nome do elemento (vazio) e não o código; ver camaras_verba.py.
# Mantido só como registro; não é mais usado.
VERBA_NAO_VERIFICADA = ("não verificado: o portal de transparência desta câmara não separa verba indenizatória por vereador "
                        "(não há relatório próprio nem elemento de despesa que identifique o vereador)")


def _sem_acento_maiusc(t):
    import unicodedata
    return _re.sub(r"\s+", " ", _re.sub(r"[^A-Z ]", " ", unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper())).strip()


def _fiorilli_natureza(r):
    try:
        return f"{int(r.get('CATEGORIA'))}{int(r.get('GRUPONATUREZA'))}{int(r.get('MODALIDADE')):02d}{int(r.get('ELEMENTO')):02d}"
    except (TypeError, ValueError):
        return None


def entidade_e_camara(nome, cidade):
    """O nome da entidade nos registros é uma câmara e não outra entidade da cidade? Aceita "CÂMARA MUNICIPAL DE X",
    "CAMARA DE X - MS", "CM DE X" e também o nome sem cidade ("CAMARA MUNICIPAL", como vem em Ponta Porã e Eldorado) ou com a
    cidade grafada errado pela própria fonte ("CAMARA MUNICIPAL DE SELVIRA"): o portal transparenciacm é o da câmara e o código
    já foi confirmado pelo nome e pelos vereadores. Recusa prefeitura, município, fundo, previdência etc. e câmara de OUTRA cidade."""
    import difflib
    n, c = _sem_acento_maiusc(nome), _sem_acento_maiusc(cidade)
    if not _re.search(r"\bCAMARA\b|^CM\b", n) or _re.search(r"\b(PREFEITURA|PREF|MUNICIPIO|FUNDO|FUNDACAO|PREVID\w*|INSTITUTO|AUTARQ\w*|SECRETARIA|CONSORCIO)\b", n):
        return False
    resto = _re.sub(r"^(CAMARA|CM)( MUNICIPAL)?( DE| DO| DA| DOS)?\b", "", n).strip()
    resto = _re.sub(r"\b(MS|MATO GROSSO DO SUL|ESTADO DE)\b", "", resto).strip()
    return not resto or difflib.SequenceMatcher(None, resto, c).ratio() >= 0.8


def estimativa_folha_alems(deps, subsidio):
    """04/12/2026 (dono): a ALEMS não publica a folha dos deputados. O painel mostra uma ESTIMATIVA: cadeiras × subsídio, com as
    cadeiras = deputados na lista − suplentes em exercício (o titular licenciado continua na lista com as notas de antes da
    licença). Não afirma se o licenciado recebe ou não da Assembleia."""
    sup = [d for d in deps if _re.search(r"suplente em exerc", str(d.get("status") or ""), _re.I)]
    cadeiras = len(deps) - len(sup)
    out = {"cadeiras": cadeiras, "suplentesEmExercicio": [
        {"nome": d.get("nome"), "status": d.get("status")} for d in sup]}
    if subsidio:
        out["folhaSalarialMensalEstimada"] = round(cadeiras * float(subsidio), 2)
        out["folhaNota"] = "estimativa (cadeiras × subsídio): a ALEMS não publica a folha de pagamento dos deputados"
    return out


def coletar_camara_fiorilli(cfg):
    log(f"Coletando Câmara Municipal de {cfg['cidade']} (Fiorilli SCPI)...")
    base = cfg["urlBase"]
    empresa = cfg["empresa"]
    param_ano = cfg["paramAno"]
    conectar = f"&ConectarExercicio={ANO}" if param_ano == "Ano" else ""

    vereadores = {}

    if cfg.get("temServidores"):
        # A folha do mês corrente costuma não estar publicada ainda —
        # tenta o mês atual e recua até 3 meses se vier vazio.
        mes_ref = _agora_local_cg().month
        for tentativa in range(4):
            mes_tentado = mes_ref - tentativa
            if mes_tentado < 1:
                break
            try:
                url = (f"{base}/VersaoJson/Pessoal/?Listagem=Servidores&Empresa={empresa}"
                       f"&{param_ano}={ANO}{conectar}&MesFinalPeriodo={mes_tentado:02d}")
                registros = get_com_retry(url, tentativas=3).json()
                if registros:
                    for reg in registros:
                        if not (reg.get("CARGO") or "").strip().upper().startswith(("VEREADOR", "LEGISLADOR")):  # Juti: cargo do vereador na folha é LEGISLADOR
                            continue
                        nome = (reg.get("NOME") or "").strip()
                        if not nome:
                            continue
                        chave = _fiorilli_chave_nome(nome)
                        vereadores.setdefault(chave, {"nome": nome, "cargo": "Vereador(a)"})
                        if _fiorilli_tem_acento(nome) and not _fiorilli_tem_acento(vereadores[chave]["nome"]):
                            vereadores[chave]["nome"] = nome
                        vereadores[chave]["subsidioMensal"] = round(_fiorilli_parse_valor(reg.get("PROVENTOS")), 2)
                        vereadores[chave]["descontos"] = round(_fiorilli_parse_valor(reg.get("DESCONTOS")), 2)
                        vereadores[chave]["referenciaFolha"] = reg.get("REFERENCIA_NOME")
                    break
            except Exception as e:
                log(f"  ⚠️ Servidores ({mes_tentado:02d}/{ANO}) indisponível para {cfg['cidade']}: {e}")
                break  # erro real (ex.: 500) não adianta tentar outro mês

    try:
        url = (f"{base}/VersaoJson/Despesas/?Listagem=Diarias&DiaInicioPeriodo=01&MesInicialPeriodo=01"
               f"&DiaFinalPeriodo=31&MesFinalPeriodo=12&{param_ano}={ANO}{conectar}"
               f"&Empresa={empresa}&MostraDadosConsolidado=False")
        diarias = get_com_retry(url, tentativas=3).json()
        for d in diarias:
            nome = (d.get("FAVORECIDO") or "").strip()
            if not nome:
                continue
            if _fiorilli_e_pj(nome):
                # 25/12/2026 (erro nosso): o log do Actions é público e o nome ia junto — e a regra de empresa ainda
                # confunde pessoa "… DE SA" com "S/A". Nenhum nome no log: só o valor.
                log(f"  ℹ️ {cfg['cidade']}: diária com favorecido classificado como empresa (R$ {_fiorilli_parse_valor(d.get('VALOR')):.2f}) fora da lista de vereadores")
                continue
            chave = _fiorilli_chave_nome(nome)
            cargo_cru = (d.get("CARGO") or "").strip().upper()
            # Em algumas instalações (ex.: Itaporã) o campo CARGO vem vazio nas
            # diárias — só é confiável na folha/Servidores. Nesses casos, só
            # inclui quem já foi identificado como vereador ali.
            if not cargo_cru.startswith("VEREADOR") and chave not in vereadores:
                # cargo vazio na diária: entra só quem o TSE 2024 confirma (trava logo abaixo)
                import vereadores_tse as _vtse
                if cargo_cru or not _vtse.situacao_tse(nome, cfg["cidade"]):
                    continue
            vereadores.setdefault(chave, {"nome": nome, "cargo": "Vereador(a)"})
            if _fiorilli_tem_acento(nome) and not _fiorilli_tem_acento(vereadores[chave]["nome"]):
                vereadores[chave]["nome"] = nome
            v = vereadores[chave]
            valor = round(_fiorilli_parse_valor(d.get("VALOR")), 2)
            v.setdefault("diarias", []).append({
                # não existe campo estruturado de destino/motivo nesse sistema —
                # essa informação vem embutida em texto livre na descrição.
                "data": _fiorilli_data_iso(d.get("DATA")),
                "valor": valor,
                "descricao": (d.get("DESCRICAO") or "").strip() or None,
            })
            v[f"totalDiarias{ANO}"] = round(v.get(f"totalDiarias{ANO}", 0) + valor, 2)
            v[f"numDiarias{ANO}"] = v.get(f"numDiarias{ANO}", 0) + 1
    except Exception as e:
        log(f"  ⚠️ Diárias indisponível para {cfg['cidade']}: {e}")

    # 03/12/2026 (dono): só é "vereador" quem o TSE 2024 confirma (eleito ou suplente) e tem evidência de exercício;
    # mandato encerrado com fonte em config/vereadores_mandato_encerrado.json fica como ex-vereador (scripts/vereadores_tse.py).
    # Quem não passa (motorista que "conduz vereador", servidora em curso…) sai da lista; as diárias continuam no total
    # pago pela Câmara e aparecem só somadas (sem nome).
    import vereadores_tse as vtse
    ficam, outros = vtse.separar(vereadores.values(), cfg["cidade"], ANO)
    if outros is None:
        log(f"  ⚠️ {cfg['cidade']}: município sem lista do TSE 2024 — vereadores não conferidos")
    else:
        # 25/12/2026 (erro nosso, privacidade 2b aprovada pelo dono em 25/12/2026): o log do Actions é público —
        # nome de quem não é vereador confirmado não vai para o log, só a contagem.
        _nomes_fora = outros.pop("nomes")
        if _nomes_fora:
            log(f"  ℹ️ {cfg['cidade']}: {len(_nomes_fora)} pessoa(s) não confirmada(s) pelo TSE 2024 nem com mandato encerrado registrado — não entram como vereador (nomes fora do log)")
        for a_, b_ in outros.pop("juntados"):
            log(f"  ℹ️ {cfg['cidade']}: {a_} e {b_} são a mesma pessoa (mesmo candidato do TSE) — um registro só")
    vereadores = {_fiorilli_chave_nome(v["nome"]): v for v in ficam}

    if not vereadores and not cfg.get("semVereadoresOk"):
        log(f"  ⚠️ Nenhum dado coletado para {cfg['cidade']} — mantendo dados anteriores")
        return None

    for v in vereadores.values():
        if "diarias" in v:
            v["diarias"].sort(key=lambda x: x["data"] or "", reverse=True)

    # Despesas institucionais — gasto da Câmara como entidade (fornecedor,
    # licitação, categoria de elemento de despesa). NÃO é atribuível a um
    # vereador específico, é o gasto da instituição como um todo.
    despesas_institucionais = None
    try:
        url = (f"{base}/VersaoJson/Despesas/?Listagem=DespesasGerais&DiaInicioPeriodo=01&MesInicialPeriodo=01"
               f"&DiaFinalPeriodo=31&MesFinalPeriodo=12&{param_ano}={ANO}{conectar}"
               f"&Empresa={empresa}&MostrarFornecedor=True&MostraDadosConsolidado=False"
               f"&UFParaFiltroCOVID=&MostrarCNPJFornecedor=True&ApenasIDEmpenho=False")
        registros = get_com_retry(url, tentativas=3).json()
        # 03/12/2026: só entram empenhos cuja entidade (NOMEEMPRESA) é a própria câmara — o código da entidade muda de
        # um portal para outro e um código trocado traria gastos da prefeitura ou de um fundo
        outras = sorted({str(r.get("NOMEEMPRESA")).strip() for r in registros if r.get("NOMEEMPRESA") and not entidade_e_camara(r["NOMEEMPRESA"], cfg["cidade"])})
        if outras:
            log(f"  ⚠️ {cfg['cidade']}: empenhos de outra entidade descartados ({', '.join(outras[:3])})")
            registros = [r for r in registros if not r.get("NOMEEMPRESA") or entidade_e_camara(r["NOMEEMPRESA"], cfg["cidade"])]
            if not registros:
                raise ValueError("nenhum empenho com o nome da câmara: entidade não confirmada, despesas não coletadas")
        despesas = []
        por_categoria = {}
        total_geral = 0.0
        for r in registros:
            valor = round(_fiorilli_parse_valor(r.get("PAGO") or r.get("EMPENHADO")), 2)
            categoria = r.get("NOME_ELEMENTO") or _fiorilli_categoria_nome(r.get("ELEMENTO"))
            despesas.append({
                "data": _fiorilli_data_iso(r.get("DATAE")),
                # 13/12/2026 (Aral Moreira): nome de fornecedor MEI vem com o CPF colado no fim — CPF nunca vai
                # para arquivo público (regra do projeto); tira a sequência de 11 dígitos do nome.
                "fornecedor": _re.sub(r"\s*\b\d{11}\b\s*$", "", (r.get("NOMEFOR") or "").strip()).strip() or None,
                "cnpj": _cnpj_publico(r.get("CPFFORMATADO"), r.get("NOMEFOR")),
                "categoria": categoria,
                "valor": valor,
                "descricao": (r.get("PRODU") or "").strip()[:300] or None,
                # 02/12/2026: número do empenho, código do elemento e pago/empenhado separados (verba por vereador)
                "empenho": str(r.get("CODIGO") or "").strip() or None,
                "elemento": str(r.get("ELEMENTO") or "").strip() or None,
                # 03/12/2026: natureza com 6 dígitos (categoria, grupo, modalidade, elemento) — conferência com o SICONFI
                "natureza": _fiorilli_natureza(r),
                "pago": round(_fiorilli_parse_valor(r.get("PAGO")), 2) if r.get("PAGO") not in (None, "") else None,
                "empenhado": round(_fiorilli_parse_valor(r.get("EMPENHADO")), 2) if r.get("EMPENHADO") not in (None, "") else None,
            })
            por_categoria[categoria] = round(por_categoria.get(categoria, 0) + valor, 2)
            total_geral += valor
        despesas.sort(key=lambda x: x["valor"], reverse=True)
        despesas_institucionais = {
            "totalGeral": round(total_geral, 2),
            "totalNotas": len(despesas),
            # nome da entidade como vem em cada empenho (NOMEEMPRESA): confirma que os gastos são da câmara
            "entidadeNosRegistros": sorted({str(r.get("NOMEEMPRESA")).strip() for r in registros if r.get("NOMEEMPRESA")})[:3],
            "porCategoria": dict(sorted(por_categoria.items(), key=lambda x: -x[1])),
            "despesas": despesas,
        }
    except Exception as e:
        log(f"  ⚠️ Despesas gerais indisponível para {cfg['cidade']}: {e}")
        # 03/12/2026: a consulta falhou (ou a entidade não se confirmou pelo nome) — ficam as despesas da coleta anterior,
        # com a data delas, em vez de o arquivo da câmara ficar sem despesas
        try:
            ant = json.load(open(DADOS / "camaras" / f"{_slug(cfg['cidade'])}.json", encoding="utf-8"))
            if (ant.get("despesasInstitucionais") or {}).get("despesas"):
                despesas_institucionais = {**ant["despesasInstitucionais"],
                                           "daColetaAnterior": ant["despesasInstitucionais"].get("daColetaAnterior") or ant.get("ultimaAtualizacao")}
                log(f"  ℹ️ {cfg['cidade']}: mantidas as despesas da coleta de {str(despesas_institucionais['daColetaAnterior'])[:10]}")
        except Exception:
            pass

    if not vereadores and not (despesas_institucionais and despesas_institucionais["totalNotas"]):
        log(f"  ⚠️ Nenhum dado coletado para {cfg['cidade']} — mantendo dados anteriores")
        return None
    lista = sorted(vereadores.values(), key=lambda v: v["nome"])
    if not any("subsidioMensal" in v for v in lista):
        # folha indisponível nesta coleta: mantém subsídio já coletado (ex.: portal anterior)
        try:
            ant = json.load(open(DADOS / "camaras" / f"{_slug(cfg['cidade'])}.json", encoding="utf-8"))
            sub_ant = {_fiorilli_chave_nome(v["nome"]): v for v in ant.get("vereadores") or []
                       if v.get("subsidioMensal")}
            for v in lista:
                a = sub_ant.get(_fiorilli_chave_nome(v["nome"]))
                if a:
                    v["subsidioMensal"] = a["subsidioMensal"]
                    v["referenciaFolha"] = a.get("referenciaFolha")
        except Exception:
            pass
    tem_subsidio = any("subsidioMensal" in v for v in lista)
    host = base.split("//")[1].split("/")[0]
    data = {
        "cidade": cfg["cidade"],
        "ultimaAtualizacao": hoje,
        "fonte": f"Portal Transparência Fiorilli ({host}) — Dados Abertos — {hoje}",
        "sistema": "Fiorilli SCPI 9.0",
        "portalOficial": cfg["portalOficial"],
        "temDadosFinanceiros": True,
        "totalVereadores": len([v for v in lista if not v.get("exVereador")]),
        "vereadores": lista,
        "despesasInstitucionais": despesas_institucionais,
    }
    if outros and outros["pessoas"]:
        data["diariasNaoVereadores"] = outros
    if not tem_subsidio:
        data["notaFinanceiro"] = "O endpoint de folha de pagamento (subsídio) está indisponível nesta câmara no momento (erro do lado deles). Os valores mostrados são apenas diárias pagas."
    # verba indenizatória por vereador: pelo CÓDIGO do elemento 3.3.90.93 com o vereador como favorecido (scripts/camaras_verba.py)
    import camaras_verba as cvb
    data["naoVerificado"] = ({"notasFiscais": "não verificado: " + cvb.TEXTO_NOTAS} if cvb.verba_por_vereador(data)
                             else {"verbaIndenizatoria": cvb.TEXTO_SEM,
                                   "notasFiscais": "não verificado: " + cvb.TEXTO_NOTAS_SEM_VERBA})
    if not tem_subsidio:
        data["naoVerificado"]["subsidio"] = ("não verificado: " + (cfg.get("motivoSemFolha") or
                                             "a folha de pagamento (subsídio) não respondeu no portal de transparência da câmara")
                                             + f" (tentativa em {hoje[:10]})")
        if cfg.get("motivoVereadores"):
            data["naoVerificado"]["vereadores"] = "não verificado: " + cfg["motivoVereadores"] + f" (tentativa em {hoje[:10]})"
    if not (despesas_institucionais or {}).get("despesas"):
        # 19/12/2026 (Bataguassu/Juti): folha e diárias respondem, mas a consulta de despesas
        # gerais devolve erro do servidor (500) — publica o que há, despesas não verificadas
        data["naoVerificado"]["despesas"] = (
            "não verificado: a consulta de despesas gerais do portal de transparência da câmara "
            "devolveu erro do servidor (500) nesta coleta, embora a folha e as diárias do mesmo "
            f"portal estejam publicadas (tentativa em {hoje[:10]}); quem quiser os empenhos pode "
            "pedir à câmara pela Lei de Acesso à Informação (e-SIC)")
    if cfg.get("confirmado"):
        data["entidadeConfirmada"] = cfg["confirmado"]
    salvar(f"camaras/{_slug(cfg['cidade'])}.json", data)
    log(f"  {len(lista)} vereadores de {cfg['cidade']} salvos ({'com subsídio' if tem_subsidio else 'só diárias'})"
        + (f", {despesas_institucionais['totalNotas']} despesas institucionais" if despesas_institucionais else ""))
    return data


def coletar_camaras_fiorilli():
    for cfg in FIORILLI_CAMARAS:
        try:
            coletar_camara_fiorilli(cfg)
        except Exception as e:
            log(f"  ❌ {cfg['cidade']}: {e}")

# ============================================================
# MAIN
# ============================================================
if __name__ == "__main__":
    log("=" * 50)
    log(f"Cofre Aberto MS — Coleta automática {hoje}")
    log("=" * 50)

    erros = []
    # 09/12/2026 (aprovado pelo dono): deputados federais saem da coleta da madrugada e vão para a coleta própria do meio do
    # dia (workflow deputados-federais.yml). Às 00h37 a API da Câmara deixou de mandar as passagens aéreas em 7 de 12 noites;
    # nas coletas de dia e no fim da tarde veio completa. COLETA_PULAR=deputados-federais: a madrugada não mexe no arquivo.
    # COLETA_SO=deputados-federais: só os deputados federais (sem gerar_status: o status.json é da coleta da madrugada).
    _pular = {x.strip() for x in os.environ.get("COLETA_PULAR", "").split(",") if x.strip()}
    if os.environ.get("COLETA_SO") == "deputados-federais":
        try:
            coletar_dep_federais_ms()
        except Exception as e:
            log(f"❌ Dep. Federais MS: {e}")
            sys.exit(1)
        log("✅ deputados federais coletados (coleta do meio do dia)")
        sys.exit(0)

    if "deputados-federais" in _pular:
        log("Deputados federais de MS: coletados na coleta própria do meio do dia (deputados-federais.yml) — arquivo mantido")
    else:
        try:
            coletar_dep_federais_ms()
        except Exception as e:
            erros.append(f"Dep. Federais MS: {e}")
            log(f"❌ {e}")

    try:
        coletar_senadores_ms()
    except Exception as e:
        erros.append(f"Senadores MS: {e}")
        log(f"❌ {e}")

    try:
        coletar_dep_estaduais()
    except Exception as e:
        erros.append(f"Dep. Estaduais: {e}")
        log(f"❌ {e}")

    try:
        coletar_prefeitura()
    except Exception as e:
        erros.append(f"Prefeitura: {e}")
        log(f"❌ {e}")

    try:
        coletar_emendas_ms()
    except Exception as e:
        erros.append(f"Emendas MS: {e}")
        log(f"❌ {e}")

    try:
        coletar_camara_dourados()
    except Exception as e:
        erros.append(f"Câmara Dourados: {e}")
        log(f"❌ {e}")

    try:
        coletar_camara_nova_andradina()
    except Exception as e:
        erros.append(f"Câmara Nova Andradina: {e}")
        log(f"❌ {e}")

    # Câmaras Fiorilli: job próprio no robô (coletar_camaras_ms → scripts/coletar_camaras_ms.py), com tempo máximo por câmara

    # Coletores "pesados" (listas completas do Brasil, 500+ requisicoes) rodam
    # por ultimo -- se uma API externa estiver degradada e o timeout do job
    # estourar, as fontes de MS ja estarao salvas.
    try:
        coletar_senado_brasil()
    except Exception as e:
        erros.append(f"Senado Brasil: {e}")
        log(f"❌ {e}")

    gerar_status()

    log("=" * 50)
    if erros:
        log(f"⚠️ Concluído com {len(erros)} erro(s): {erros}")
        sys.exit(1)
    else:
        log("✅ Todos os dados coletados com sucesso!")
