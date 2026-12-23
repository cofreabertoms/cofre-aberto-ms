"""Link para site externo abre em nova aba; link interno para página fica na mesma aba (pedido do dono, 23/12/2026).

Bug de 23/12/2026: na página de atividade dos vereadores de CG os links das atas, do Diário do Legislativo e da Câmara
abriam no lugar do nosso site. Reprova:
- <a href="http(s)://outro-site"> sem target="_blank" ou sem rel com noopener e noreferrer, em qualquer página publicada;
- link interno para página (não arquivo) com target="_blank";
- painel ou embutido.js sem a regra para os links montados por JavaScript.
"""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "scripts"))
import links_externos as le  # noqa: E402

itens = [l.strip() for l in (RAIZ / ".github/site.txt").read_text(encoding="utf-8").splitlines()
         if l.strip() and not l.lstrip().startswith("#")]
paginas = []
for i in itens:
    p = RAIZ / i
    if p.is_dir():
        paginas += [x for x in p.rglob("*.html")]
    elif p.suffix == ".html" and p.exists():
        paginas.append(p)

erros, externos = [], 0
for f in paginas:
    html = re.sub(r"<script\b.*?</script>", "", f.read_text(encoding="utf-8", errors="ignore"), flags=re.S | re.I)
    for m in re.finditer(r"<a\b[^>]*>", html, re.I):
        tag = m.group(0)
        h = re.search(r"""\bhref\s*=\s*(["']?)([^"'\s>]*)\1""", tag, re.I)
        if not h or "${" in h.group(2):
            continue
        url = h.group(2)
        alvo = re.search(r"""\btarget\s*=\s*["']?_blank""", tag, re.I)
        if le.externo(url):
            externos += 1
            rel = re.search(r"""\brel\s*=\s*(["'])(.*?)\1|\brel\s*=\s*([^\s>]+)""", tag, re.I)
            vals = set(((rel.group(2) if rel.group(2) is not None else rel.group(3)) if rel else "").split())
            if not alvo or not {"noopener", "noreferrer"} <= vals:
                erros.append(f"{f.relative_to(RAIZ)}: link externo sem nova aba ou sem rel: {tag[:140]}")
        elif alvo and not re.match(r"(mailto|tel):", url) and not le.ARQUIVO.search(url):
            erros.append(f"{f.relative_to(RAIZ)}: link interno para página abre em nova aba: {tag[:140]}")

for arq in ("embutido.js", "cofre-aberto-ms.html"):
    if "__extLinks" not in (RAIZ / arq).read_text(encoding="utf-8"):
        erros.append(f"{arq}: sem a regra de links externos para links montados por JavaScript")

# o próprio ajuste: externo ganha nova aba e rel; dentro de <script> nada muda; interno perde a nova aba
casos = {
    '<a href="https://www.camara.ms.gov.br/atas/1">Ata</a>':
        '<a href="https://www.camara.ms.gov.br/atas/1" rel="noopener noreferrer" target="_blank" class="ext">Ata</a>',
    '<a href="apoie/" target="_blank" rel="noopener">Apoie</a>': '<a href="apoie/" rel="noopener">Apoie</a>',
    '<script>x="<a href=\'https://a.b\'>"</script>': '<script>x="<a href=\'https://a.b\'>"</script>',
}
for antes, depois in casos.items():
    if le.ajustar(antes) != depois:
        erros.append(f"ajustar({antes!r}) = {le.ajustar(antes)!r}, esperado {depois!r}")

# roda a cada coleta: página já ajustada não pode mudar de novo (senão milhares de páginas mudam todo dia)
for f in paginas[:400]:
    h = f.read_text(encoding="utf-8", errors="ignore")
    if le.ajustar(h) != h:
        erros.append(f"{f.relative_to(RAIZ)}: o ajuste dos links não é estável (mudaria a página de novo)")
        break

assert not erros, f"{len(erros)} problema(s):\n" + "\n".join(erros[:30])
print(f"✅ links externos: {externos} links em {len(paginas)} páginas abrem em nova aba; internos na mesma aba")
