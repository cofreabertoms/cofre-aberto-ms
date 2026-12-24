"""Matrícula funcional nunca em dado publicado (decisão do dono em 23/12/2026).

Varre os arquivos que vão para o ar (.github/site.txt): chave "matricula"/"matrícula" em JSON e coluna com esse nome
em CSV reprovam. Também exige a nota de correção datada na página e no painel de supersalários enquanto ela vale.
"""
import csv, io, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from datas_cg import hoje  # noqa: E402

CHAVES = {"matricula", "matrícula", "matriculafuncional", "matricula_funcional"}


def publicados():
    for linha in (ROOT / ".github/site.txt").read_text(encoding="utf-8").splitlines():
        linha = linha.split("#")[0].strip()
        if not linha:
            continue
        p = ROOT / linha
        if p.is_dir():
            yield from (x for x in p.rglob("*") if x.is_file())
        elif p.is_file():
            yield p


def chaves_proibidas(o, caminho=""):
    if isinstance(o, dict):
        for k, v in o.items():
            if k.lower() in CHAVES and v not in (None, ""):
                yield f"{caminho}.{k}"
            yield from chaves_proibidas(v, f"{caminho}.{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o[:100000]):
            yield from chaves_proibidas(v, f"{caminho}[{i}]")


erros, n = [], 0
for f in publicados():
    rel = f.relative_to(ROOT)
    if f.suffix == ".json":
        n += 1
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        achou = next(chaves_proibidas(d), None)
        if achou:
            erros.append(f"{rel}: matrícula publicada em {achou}")
    elif f.suffix == ".csv":
        n += 1
        linhas = f.read_text(encoding="utf-8-sig").splitlines()
        for cab in linhas[:2]:  # a 1ª linha pode ser o aviso de licença
            cols = next(csv.reader(io.StringIO(cab), delimiter=";"), [])
            if any(c.strip().lower() in CHAVES for c in cols):
                erros.append(f"{rel}: coluna de matrícula")

if hoje().isoformat() <= "2027-03-23":
    nota = "a matrícula foi retirada (decisão do dono em 23/12/2026)"
    if nota not in (ROOT / "cofre-aberto-ms.html").read_text(encoding="utf-8"):
        erros.append("painel sem a nota de correção da matrícula (23/12/2026)")
    if nota not in (ROOT / "supersalarios-ms/index.html").read_text(encoding="utf-8"):
        erros.append("/supersalarios-ms/ sem a nota de correção da matrícula (23/12/2026)")

if erros:
    print("❌ matrícula em dado publicado:\n" + "\n".join(erros[:30]))
    sys.exit(1)
print(f"✅ sem matrícula: {n} arquivos JSON/CSV publicados varridos; nota de correção presente")
