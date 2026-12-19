#!/usr/bin/env python3
"""Pente-fino — eleitos municipais de MS (2024) para o cruzamento sócio × agente político.

Prefeitos, vices e vereadores eleitos em 2024 nas 79 cidades de MS (TSE, consulta_cand_2024). O arquivo de 2024 não
traz CPF; para separar homônimos, os 6 dígitos do meio são recuperados SÓ EM MEMÓRIA das candidaturas anteriores da
mesma pessoa (2016, 2018, 2020 e 2022 trazem CPF), casando nome civil completo + data de nascimento. Nada de CPF é
gravado: a saída pública é nome, urna, cargo, cidade, partido e ano de nascimento (para a faixa etária da Receita).

Cruzamento com a Receita (scripts/pf_receita.py socios):
  - "cpf": nome civil igual + 6 dígitos iguais (confirmado);
  - "nome": nome civil igual, nome único entre os candidatos de MS e faixa etária da Receita compatível com o ano de
    nascimento — fica marcado como NÃO confirmado por CPF (homônimo possível) e não vira caso sem conferência manual.
"""
import csv, io, json, os, re, sys, unicodedata, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIR = Path(os.environ.get("PF_TSE_DIR", ROOT / "pente_fino_tmp" / "tse"))
BASE = "https://cdn.tse.jus.br/estatistica/sead/odsele/consulta_cand/consulta_cand_{ano}.zip"
ANTERIORES = (2022, 2020, 2018, 2016)
CARGOS = {"PREFEITO": "Prefeito", "VICE-PREFEITO": "Vice-prefeito", "VEREADOR": "Vereador"}


def norm(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", s)).strip()


def _zip(ano):
    DIR.mkdir(parents=True, exist_ok=True)
    p = DIR / f"consulta_cand_{ano}.zip"
    if not p.exists():
        tmp = p.with_suffix(".tmp")
        with urllib.request.urlopen(BASE.format(ano=ano), timeout=600) as r, open(tmp, "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        tmp.replace(p)
    return p


def candidatos(ano):
    z = zipfile.ZipFile(_zip(ano))
    nome = next(n for n in z.namelist() if n.endswith(f"{ano}_MS.csv"))
    return list(csv.DictReader(io.TextIOWrapper(z.open(nome), encoding="latin-1"), delimiter=";"))


def _cpf6(c):
    d = re.sub(r"\D", "", c.get("NR_CPF_CANDIDATO") or "")
    return d[3:9] if len(d) == 11 else None


def eleitos(com_digitos=False):
    """Lista dos eleitos municipais de 2024. Com com_digitos=True, cada item leva '_cpf6' (só em memória)."""
    anteriores = {}
    for ano in ANTERIORES:
        for c in candidatos(ano):
            c6 = _cpf6(c)
            if c6 and c.get("DT_NASCIMENTO"):
                anteriores.setdefault((norm(c["NM_CANDIDATO"]), c["DT_NASCIMENTO"]), set()).add(c6)
    todos24 = candidatos(2024)
    freq = {}
    for c in todos24:
        freq[norm(c["NM_CANDIDATO"])] = freq.get(norm(c["NM_CANDIDATO"]), 0) + 1
    saida, vistos = [], set()
    for c in todos24:
        cargo = c["DS_CARGO"].upper()
        if cargo not in CARGOS or not c.get("DS_SIT_TOT_TURNO", "").upper().startswith("ELEITO"):
            continue
        if c["SQ_CANDIDATO"] in vistos:
            continue
        vistos.add(c["SQ_CANDIDATO"])
        nasc = c.get("DT_NASCIMENTO") or ""
        c6 = anteriores.get((norm(c["NM_CANDIDATO"]), nasc))
        e = {"id": f"tse2024:{c['SQ_CANDIDATO']}", "nome": c["NM_CANDIDATO"].title(), "urna": c["NM_URNA_CANDIDATO"].title(),
             "cargo": CARGOS[cargo], "cidade": c["NM_UE"].title(), "partido": c.get("SG_PARTIDO"),
             "anoNascimento": int(nasc[-4:]) if re.match(r"\d\d/\d\d/\d{4}$", nasc) else None,
             "nomeUnicoMS": freq.get(norm(c["NM_CANDIDATO"]), 0) == 1, "confirmavelPorCpf": bool(c6 and len(c6) == 1),
             "codigoUE": c.get("SG_UE"), "codigoEleicao": c.get("CD_ELEICAO"),
             "fonte": "TSE — consulta_cand_2024 (MS)"}
        if com_digitos and c6 and len(c6) == 1:
            e["_cpf6"] = next(iter(c6))
        saida.append(e)
    return saida


# faixa etária da Receita (dicionário de dados do CNPJ): 1 = 0–12, 2 = 13–20, 3 = 21–30, ..., 8 = 71–80, 9 = mais de 80
def faixa_compativel(faixa, ano_nasc, ano_ref=2026):
    if not faixa or not faixa.isdigit() or not ano_nasc or faixa == "0":
        return True  # Receita não informa: não descarta
    idade = ano_ref - ano_nasc
    f = int(faixa)
    lim = {1: (0, 12), 2: (13, 20), 3: (21, 30), 4: (31, 40), 5: (41, 50), 6: (51, 60), 7: (61, 70), 8: (71, 80), 9: (81, 200)}
    a, b = lim.get(f, (0, 200))
    return a - 1 <= idade <= b + 1  # 1 ano de folga: a Receita calcula na data da base


def indices():
    """({(nome, cpf6): [id]}, {nome: [(id, anoNascimento)]}) — só em memória."""
    por_cpf, por_nome = {}, {}
    for e in eleitos(com_digitos=True):
        n = norm(e["nome"])
        if e.get("_cpf6"):
            por_cpf.setdefault((n, e["_cpf6"]), []).append(e["id"])
        if e["nomeUnicoMS"]:
            por_nome.setdefault(n, []).append((e["id"], e["anoNascimento"]))
    return por_cpf, por_nome


RECEITAS_2024 = "https://cdn.tse.jus.br/estatistica/sead/odsele/prestacao_contas/prestacao_de_contas_eleitorais_candidatos_2024.zip"


def doadores_2024():
    """{(nome do doador, cpf6): {id do eleito: valor doado}} — doações de pessoas físicas às campanhas dos ELEITOS
    municipais de 2024 em MS. Lê só o CSV de MS dentro do zip nacional (Range); dígitos só em memória."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import pf_zip_remoto
    ids = {e["id"].split(":")[1] for e in eleitos()}
    f = pf_zip_remoto.abrir_membro(RECEITAS_2024, "receitas_candidatos_2024_MS.csv")
    idx = {}
    for r in csv.DictReader(io.TextIOWrapper(f, encoding="latin-1"), delimiter=";"):
        sq = r.get("SQ_CANDIDATO")
        d = re.sub(r"\D", "", r.get("NR_CPF_CNPJ_DOADOR") or "")
        if sq not in ids or len(d) != 11:
            continue
        try:
            v = float((r.get("VR_RECEITA") or "0").replace(".", "").replace(",", "."))
        except ValueError:
            v = 0.0
        for nome in {norm(r.get("NM_DOADOR_RFB")), norm(r.get("NM_DOADOR"))} - {""}:
            x = idx.setdefault((nome, d[3:9]), {})
            x[f"tse2024:{sq}"] = round(x.get(f"tse2024:{sq}", 0) + v, 2)
    return idx


def main(a):
    out = Path(a[0]) if a else DIR / "eleitos_2024_ms.json"
    lst = eleitos()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"fonte": "TSE — consulta_cand_2024 (MS); dígitos de CPF só em memória", "eleitos": lst},
                              ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"✅ {len(lst)} eleitos municipais de 2024 em MS; {sum(e['confirmavelPorCpf'] for e in lst)} confirmáveis por CPF "
          f"(candidatura anterior), {sum(e['nomeUnicoMS'] for e in lst)} com nome único entre os candidatos de MS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
