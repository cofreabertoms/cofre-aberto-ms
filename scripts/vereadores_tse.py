#!/usr/bin/env python3
"""
Cofre Aberto MS — "este nome é vereador?" pela lista do TSE de 2024 (eleitos e suplentes), por município.

Regra do dono (03/12/2026): só fica como vereador quem o TSE 2024 confirma (eleito ou suplente) E tem evidência de
exercício (está na folha ou nas diárias da câmara como vereador, ou na lista de parlamentares do sistema da câmara).
  - subsídio R$ 0,00 na folha com o TSE confirmando: fica, com "não verificado: subsídio R$ 0,00 na folha de <mês>,
    motivo não informado pela fonte";
  - mandato encerrado (cassação, renúncia…) registrado em config/vereadores_mandato_encerrado.json com data, motivo e
    fonte: fica no histórico do ano como "Ex-vereador(a)", com o motivo e a fonte;
  - os demais saem da lista de vereadores; as diárias deles continuam no total da câmara e aparecem só somadas.
A mesma pessoa vinda da folha e das diárias com grafias diferentes (mesmo candidato do TSE) vira um registro só.

  situacao_tse(nome, cidade)  "eleito" | "suplente" | None
  e_vereador(v, cidade)       a regra acima, para um registro já separado (usado pelo teste)
  separar(vereadores, cidade, ano)

Comparação de nomes sem acento e sem diferença de caixa; aceita o nome de urna e grafias próximas (a folha e as
diárias às vezes abreviam, cortam ou acrescentam o último sobrenome ou erram uma letra): mesmo primeiro nome e as
palavras do nome mais curto em ordem dentro do mais longo (inicial "F." vale pela palavra; até 2 palavras a mais; com
nome curto de 2 palavras, só 1 a mais no fim), ou semelhança ≥ 0,92 sem os espaços.
Lista em config/vereadores_tse_2024_ms.json (scripts/gerar_vereadores_tse_2024.py).
"""
import difflib, json, re, unicodedata
from pathlib import Path

ARQ = Path(__file__).parent.parent / "config" / "vereadores_tse_2024_ms.json"
ARQ_ENCERRADOS = Path(__file__).parent.parent / "config" / "vereadores_mandato_encerrado.json"
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
_CACHE = {}


def norm(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ", t)).strip()


def _lista(cidade):
    if "m" not in _CACHE:
        try:
            _CACHE["m"] = {norm(k): v for k, v in json.load(open(ARQ, encoding="utf-8"))["municipios"].items()}
        except Exception:
            _CACHE["m"] = {}
    return _CACHE["m"].get(norm(cidade))


def _palavra(a, b):
    """Palavra igual, ou inicial abreviada ("F" de "FERREIRA")."""
    return a == b or (len(a) == 1 and b.startswith(a)) or (len(b) == 1 and a.startswith(b))


def _parecido(a, b, estrito=False):
    if not a or not b:
        return False
    if a == b or a.replace(" ", "") == b.replace(" ", ""):
        return True
    pa, pb = a.split(), b.split()
    if len(pa) >= 2 and len(pb) >= 2 and pa[0] == pb[0]:
        curto, longo = (pa, pb) if len(pa) <= len(pb) else (pb, pa)
        i = 0
        for p in curto:  # palavras do nome mais curto, na mesma ordem, dentro do mais longo
            while i < len(longo) and not _palavra(p, longo[i]):
                i += 1
            if i == len(longo):
                break
            i += 1
        else:
            extra = len(longo) - len(curto)
            # 16/12/2026 (erro nosso): nome de URNA curto de 2 palavras só casa se a 2ª for
            # o último sobrenome do nome longo; "ANA PAULA" + outro sobrenome é outra
            # pessoa. Contra o nome civil, sobrenome a mais no fim continua valendo
            # (Rozenir Pereira -> Rozenir Pereira Lins na folha).
            if extra <= 2 and (len(curto) >= 3 or _palavra(curto[-1], longo[-1])
                               or (not estrito and extra == 1 and i == len(longo) - 1)):
                return True
    return difflib.SequenceMatcher(None, a.replace(" ", ""), b.replace(" ", "")).ratio() >= 0.92


def candidato_tse(nome, cidade):
    """(situação, candidato) do TSE 2024 no município, ou (None, None)."""
    lst = _lista(cidade)
    if not lst:
        return None, None
    n = norm(nome)
    for grupo, rot in (("eleitos", "eleito"), ("suplentes", "suplente")):
        for c in lst[grupo]:
            if _parecido(n, norm(c["nome"])) or _parecido(n, norm(c.get("urna")), estrito=True):
                return rot, c
    return None, None


def situacao_tse(nome, cidade):
    return candidato_tse(nome, cidade)[0]


def tem_lista(cidade):
    return bool(_lista(cidade))


def encerrados(cidade=None):
    """Registros de mandato encerrado com data, motivo e fonte (os incompletos não valem)."""
    try:
        regs = json.load(open(ARQ_ENCERRADOS, encoding="utf-8")).get("registros") or []
    except Exception:
        regs = []
    return [r for r in regs if r.get("data") and r.get("motivo") and str(r.get("fonte") or "").startswith("http")
            and (cidade is None or norm(r.get("cidade")) == norm(cidade))]


def _encerrado(nome, cidade):
    for r in encerrados(cidade):
        if _parecido(norm(nome), norm(r["nome"])):
            return r
    return None


def _exercicio(v):
    """Evidência de exercício: folha ou diárias como vereador, parlamentar no sistema da câmara ou
    empenho de CEAP/verba pago no ano (14/12/2026, Dourados: eleito fora da folha do mês, com CEAP)."""
    return bool("subsidioMensal" in v or v.get("referenciaFolha") or v.get("diarias") or v.get("id")
                or v.get("urlPerfil") or v.get("ceap"))


def e_vereador(v, cidade):
    if v.get("exVereador"):
        return _encerrado(v.get("nome"), cidade) is not None
    # nome parlamentar ou nome civil (SAPL traz os dois; ex.: "Professor Luciano Leal" ×
    # nome civil LUCIANO LEAL DE SOUSA no TSE) — qualquer um confirmado vale
    return (situacao_tse(v.get("nome"), cidade) is not None
            or situacao_tse(v.get("nomeCompleto"), cidade) is not None) and _exercicio(v)


def _juntar(a, b, ano):
    """Mesma pessoa em dois registros: fica o nome da folha; diárias somadas."""
    base, outro = (a, b) if "subsidioMensal" in a or not ("subsidioMensal" in b) else (b, a)
    r = {**outro, **base}
    diarias = (a.get("diarias") or []) + (b.get("diarias") or [])
    if diarias:
        r["diarias"] = sorted(diarias, key=lambda x: x.get("data") or "", reverse=True)
        r[f"totalDiarias{ano}"] = round((a.get(f"totalDiarias{ano}") or 0) + (b.get(f"totalDiarias{ano}") or 0), 2)
        r[f"numDiarias{ano}"] = (a.get(f"numDiarias{ano}") or 0) + (b.get(f"numDiarias{ano}") or 0)
    return r


def separar(vereadores, cidade, ano):
    """Aplica a regra. Devolve (registros que ficam — vereadores e ex-vereadores —, resumo somado dos demais:
    pessoas, diárias, total, nomes; e "juntados": nomes que eram a mesma pessoa). Sem lista do TSE: não separa (None)."""
    vereadores = [dict(v) for v in vereadores]
    if not tem_lista(cidade):
        return vereadores, None
    por_cand, sem = {}, []
    juntados = []
    for v in vereadores:
        sit, cand = candidato_tse(v.get("nome"), cidade)
        if cand is None:
            sem.append(v)
            continue
        k = norm(cand["nome"])
        if k in por_cand:
            juntados.append([por_cand[k]["nome"], v["nome"]])
            por_cand[k] = _juntar(por_cand[k], v, ano)
        else:
            por_cand[k] = v
        por_cand[k]["_sit"] = sit
    ficam, outros = [], {"pessoas": 0, "diarias": 0, "total": 0.0, "nomes": [], "juntados": juntados}
    for v in por_cand.values():
        sit = v.pop("_sit")
        if not _exercicio(v):
            sem.append(v)
            continue
        v["fonteVereador"] = f"TSE 2024: {sit}"
        if v.get("ceap") and "subsidioMensal" not in v:
            v["naoVerificadoSubsidio"] = ("não verificado: não está na folha do mês mais recente publicado; "
                                          "o exercício no ano consta dos empenhos de CEAP/verba pagos")
        if "subsidioMensal" in v and not v.get("subsidioMensal"):
            ref = str(v.get("referenciaFolha") or "")
            mes = next((m for m in MESES if m in ref.lower()), None)
            v["naoVerificadoSubsidio"] = ("não verificado: subsídio R$ 0,00 na folha" + (f" de {mes}" if mes else "")
                                          + ", motivo não informado pela fonte")
        ficam.append(v)
    for v in sem:
        r = _encerrado(v.get("nome"), cidade)
        if r:
            ficam.append({**v, "cargo": "Ex-vereador(a)", "fonteVereador": "mandato encerrado (registro com fonte)",
                          "exVereador": {"motivo": r["motivo"], "data": r["data"], "fonte": r["fonte"]}})
            continue
        outros["pessoas"] += 1
        outros["diarias"] += v.get(f"numDiarias{ano}") or 0
        outros["total"] = round(outros["total"] + (v.get(f"totalDiarias{ano}") or 0), 2)
        outros["nomes"].append(v.get("nome"))
    return sorted(ficam, key=lambda v: v["nome"]), outros
