#!/usr/bin/env python3
"""Licitações do Governo (PNCP): vencedor pessoa física sem nome e sem documento — "Pessoa física (nome não publicado)",
com valor, objeto e data mantidos; empresa (CNPJ) continua com nome (decisão do dono de 31/12/2026). Confere a regra no
coletor (linhas simuladas), os dados publicados, a cópia do painel e a planilha CSV."""
import csv, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import coletar_licitacoes_governo as clg  # noqa: E402

oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
R = clg.PF_ROTULO
# regra no coletor
res = clg.limpar_res({"vencedores": [
    {"cnpj": "12345678000199", "nome": "EMPRESA X LTDA", "valor": 10.0, "itens": 1},
    {"cnpj": "***.***.***-**", "nome": "FULANO DE TAL", "valor": 5.0, "itens": 1},
    {"cnpj": "***.***.***-**", "nome": "BELTRANO DE TAL", "valor": 7.5, "itens": 2},
    {"cnpj": "PAH123456", "nome": "JOHN DOE", "valor": 1.0, "itens": 1},
    {"cnpj": "EX1234567", "nome": "ACME INC", "valor": 2.0, "itens": 1},
    {"cnpj": "11222333000144", "nome": "CICRANO DA SILVA ***.***.***-**", "valor": 3.0, "itens": 1},
    {"cnpj": "11222333000155", "nome": "FULANA 12345678901", "valor": 3.0, "itens": 1}],
    "acimaEstimado": [{"cnpj": "***.***.***-**", "fornecedor": "FULANO DE TAL", "estimado": 1, "homologado": 2}]})
v = {x["nome"]: x for x in res["vencedores"]}
check(set(v) == {"EMPRESA X LTDA", R, "ACME INC", "CICRANO DA SILVA", "FULANA"}, "empresa (CNPJ) e estrangeira com nome de empresa ficam; pessoa física e passaporte viram o rótulo; MEI sem o CPF no nome")
check(v[R]["valor"] == 13.5 and v[R]["itens"] == 4 and v[R]["cnpj"] == "", "pessoas físicas da compra somadas numa linha, sem documento, valor mantido")
check(res["acimaEstimado"][0]["fornecedor"] == R and res["acimaEstimado"][0]["cnpj"] == "", "item acima do estimado com o rótulo, sem documento")
check(clg.limpar_res(clg.limpar_res({"vencedores": [{"cnpj": "", "nome": R, "valor": 1.0, "itens": 1}]}))["vencedores"][0]["valor"] == 1.0,
      "regra pode rodar de novo sem mudar o valor")


def ok_doc(doc, nome):
    return nome == R and not doc or not clg.eh_pf(doc, nome)


for f in ("dados/governo_ms_licitacoes.json", "dados/painel/governo_ms_licitacoes.json"):
    p = ROOT / f
    if not p.exists():
        continue
    d = json.loads(p.read_text(encoding="utf-8"))
    venc = [x for c in d.get("compras", []) for x in c.get("vencedores") or []] + (d.get("fornecedores") or [])
    check(all(ok_doc(x.get("cnpj"), x.get("nome")) for x in venc), f"{f}: vencedor sem CNPJ só aparece como '{R}'")
    itens = (d.get("acimaEstimado") or []) + (d.get("provaveisErros") or [])
    check(all(ok_doc(x.get("cnpj"), x.get("fornecedor")) for x in itens), f"{f}: itens acima do estimado sem nome de pessoa física")
    check("***.***.***-**" not in p.read_text(encoding="utf-8"), f"{f}: nenhum CPF mascarado")
p = ROOT / "dados/licitacoes_governo_cache.json"
if p.exists():
    d = json.loads(p.read_text(encoding="utf-8"))
    venc = [x for c in d.get("compras", {}).values() for x in (c.get("res") or {}).get("vencedores") or []]
    check(all(ok_doc(x.get("cnpj"), x.get("nome")) for x in venc), "cache: vencedor sem CNPJ só aparece como o rótulo")
p = ROOT / "dados/csv/governo_ms_licitacoes.csv"
if p.exists():
    t = p.read_text(encoding="utf-8-sig")
    check("***.***.***-**" not in t, "planilha CSV: nenhum CPF mascarado")
    linhas = list(csv.DictReader(t.splitlines()[1:], delimiter=";"))   # 1ª linha é o aviso da fonte
    check(linhas and "vencedores" in linhas[0], "planilha CSV: coluna de vencedores lida")
    ruins = [l for l in linhas for parte in (l.get("vencedores") or "").split(" | ") if parte
             and (m := re.match(r"(.*) \(([^()]*)\): ", parte)) and not ok_doc(m[2], m[1])]
    check(not ruins, "planilha CSV: vencedor sem CNPJ só aparece como o rótulo")
for x in oks:
    print("✓", x)
for x in erros:
    print("✗", x)
print(f"{len(oks)} ok, {len(erros)} falha(s)")
sys.exit(1 if erros else 0)
