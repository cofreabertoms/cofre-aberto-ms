"""Coluna trocada não vai ao ar: tabela da página × fonte estruturada.

Bug de 23/12/2026: requerimentos das atas entraram nas colunas
"Vetos a projetos seus" e "Diárias" (Luiza Ribeiro com 17 diárias, falso).
Este teste compara requerimentos, vetos e diárias da página com
dados/atividade_vereadores_cg.json, nome a nome.
"""
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
fonte = json.loads((RAIZ / "dados/atividade_vereadores_cg.json").read_text())
html = (RAIZ / "atividade-vereadores-campo-grande/index.html").read_text()

linhas = []
for m in re.finditer(r"<tr><td class='l'>([^<]+)</td>((?:<td[^>]*>[^<]*</td>)+)</tr>", html):
    celulas = re.findall(r"<td[^>]*>([^<]*)</td>", m.group(2))
    linhas.append((m.group(1), celulas))

erros = []
principal = {n: c for n, c in linhas if len(c) == 11}
custo = {n: c for n, c in linhas if len(c) == 7}
assert len(principal) == 29, f"tabela principal com {len(principal)} vereadores"
assert len(custo) == 29, f"tabela de custo com {len(custo)} vereadores"
for nome in fonte["requerimentos"]:
    c = principal[nome]  # proj, leis, req, vetos, mantido, derrubado, nv, moções x4
    v = fonte["vetos"][nome]
    esperado = [str(fonte["requerimentos"][nome]), str(v.get("total", 0)),
                str(v.get("mantido", 0)), str(v.get("derrubado", 0)),
                str(v.get("não verificado", 0))]
    if c[2:7] != esperado:
        erros.append(f"{nome}: página req/vetos {c[2:7]} != fonte {esperado}")
    if custo[nome][3] != fonte["diarias"][nome]:
        erros.append(f"{nome}: diárias na página {custo[nome][3]!r} != fonte")
assert not erros, "\n".join(erros)
print("OK atividade colunas: requerimentos, vetos e diárias batem com a fonte, 29/29")
