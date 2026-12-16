"""Menu lateral igual em todas as páginas (bug de 15/12/2026).

A aba lateral das páginas soltas é montada pelo embutido.js a partir de
mapa-site.json, arquivo único gerado da fonte única (scripts/mapa_site.py).
Assim uma mudança de menu vale para todas as páginas sem reescrever as
~3.100 cópias do mapa embutidas no rodapé — subir essas cópias pela API do
GitHub estoura o limite de chamadas (blobs + árvores > 5.000). Se o JSON
falhar, o embutido.js usa a cópia do rodapé da própria página (reserva).
As cópias do rodapé são sincronizadas na coleta diária dentro do Actions
(python3 scripts/mapa_site.py); divergência de rodapé é só informativa aqui,
porque a lateral — o que o visitante vê como menu — vem do JSON.

Este teste falha se o JSON divergir da fonte única, se o embutido.js não
buscar o JSON com reserva, ou se capa/painel/fiscalização perderem os itens.
Correção: python3 scripts/mapa_site.py (gera o JSON e sincroniza os rodapés).
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from mapa_site import MAPA_HTML, dados_json  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


# JSON publicado = fonte única
caminho_json = ROOT / "mapa-site.json"
check(caminho_json.exists(), "mapa-site.json existe na raiz")
dados = json.loads(caminho_json.read_text(encoding="utf-8")) if caminho_json.exists() else {}
check(dados == dados_json(), "mapa-site.json igual à fonte única (scripts/mapa_site.py)")
nomes = [it[0] for g in dados.get("grupos", []) for it in g.get("itens", [])]
check("Todas as notas MS" in nomes, "item 'Todas as notas MS' no mapa-site.json")
check("Fiscalização do interior" in nomes, "item 'Fiscalização do interior' no mapa-site.json")
check("Todas as notas da cota" not in nomes, "rótulo antigo fora do mapa-site.json")
check(">Todas as notas MS<" in MAPA_HTML, "item 'Todas as notas MS' na fonte única")

# embutido.js busca o JSON e cai para a cópia do rodapé se falhar
js = (ROOT / "embutido.js").read_text(encoding="utf-8")
check('fetch("/mapa-site.json"' in js, "embutido.js busca /mapa-site.json")
check("dadosDoMapa" in js and ".catch(" in js, "embutido.js tem reserva (cópia do rodapé) se o JSON falhar")
check("mapa-site.json" in (ROOT / ".github" / "site.txt").read_text(encoding="utf-8").split(),
      "mapa-site.json na lista do site publicado (.github/site.txt)")

# capa, painel e fiscalização com os itens novos
for pagina in ("index.html", "cofre-aberto-ms.html", "fiscalizacao-do-interior-ms/index.html"):
    h = (ROOT / pagina).read_text(encoding="utf-8")
    check("Todas as notas MS" in h and "Fiscalização do interior" in h,
          f"{pagina} com os itens novos da lateral")

# rodapés: contagem informativa (sincroniza na coleta diária no Actions)
BLOCO = re.compile(r"<style>\.mapa-wrap.*?</nav></div>", re.S)
divergentes, com_mapa = 0, 0
for p in sorted(ROOT.rglob("*.html")):
    if ".git" in p.parts:
        continue
    m = BLOCO.search(p.read_text(encoding="utf-8", errors="ignore"))
    if not m:
        continue
    com_mapa += 1
    if m.group(0) != MAPA_HTML:
        divergentes += 1
check(com_mapa > 3000, f"{com_mapa} páginas com mapa do site no rodapé")
print(f"  ℹ️ rodapés ainda divergentes da fonte única: {divergentes} "
      "(a lateral já vem do mapa-site.json; o rodapé sincroniza na coleta diária)")

sys.exit(1 if erros else 0)
