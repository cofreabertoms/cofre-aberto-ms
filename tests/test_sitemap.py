#!/usr/bin/env python3
"""
Cofre Aberto MS — o sitemap.xml não pode perder endereços sem explicação (desde 02/12/2026).

Compara o sitemap.xml atual com o de uma versão anterior (padrão: o commit anterior, HEAD~1; ou --antes <ref>).
Cada endereço que saiu precisa de um motivo verificável:
  - a página não existe mais (arquivo removido);
  - a página agora tem noindex ou redirecionamento (meta refresh);
  - a /apoie/ com o interruptor desligado em apoie-config.js.
Falha se algum endereço saiu sem motivo, se algum endereço do sitemap aponta para página com noindex ou
redirecionamento, ou se o sitemap tem menos endereços que o anterior e a diferença não está toda explicada.
Uso: python3 tests/test_sitemap.py [--antes HEAD~1]
"""

import re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://cofreabertoms.com.br"
NOINDEX = re.compile(r"<meta[^>]+name=[\"']robots[\"'][^>]+content=[\"'][^\"']*noindex", re.I)
REFRESH = re.compile(r"<meta[^>]+http-equiv=[\"']refresh[\"']", re.I)
erros, ok = [], 0


def check(cond, msg):
    global ok
    if cond:
        ok += 1
    else:
        erros.append(msg)
        print("❌ " + msg)


def urls(txt):
    return re.findall(r"<loc>" + re.escape(SITE) + r"([^<]*)</loc>", txt or "")


def arquivo(u):
    p = u.split("#")[0].lstrip("/")
    return ROOT / p / "index.html" if (p == "" or p.endswith("/")) else ROOT / p


try:  # páginas leves de fornecedor: geradas na publicação, fora do repositório (scripts/gerar_fornecedores_leves.py)
    sys.path.insert(0, str(ROOT / "scripts"))
    from gerar_fornecedores_leves import urls_leves
    LEVES = {u for u, _ in urls_leves()}
except Exception:
    LEVES = set()


def motivo(u):
    if u in LEVES:
        return None
    a = arquivo(u)
    if not a.exists():
        return "arquivo removido"
    h = a.read_text(encoding="utf-8", errors="ignore")[:20000]
    if NOINDEX.search(h):
        return "noindex"
    if REFRESH.search(h):
        return "redirecionamento"
    if u == "/apoie/" and not re.search(r"apoie:\s*true", (ROOT / "apoie-config.js").read_text(encoding="utf-8")):
        return "Apoie desligado"
    return None


ref = sys.argv[sys.argv.index("--antes") + 1] if "--antes" in sys.argv else "HEAD~1"
atual = (ROOT / "sitemap.xml").read_text(encoding="utf-8")
r = subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:sitemap.xml"], capture_output=True, text=True)
antes = r.stdout if r.returncode == 0 else ""
A, B = urls(antes), set(urls(atual))
check(len(B) == len(urls(atual)), "sitemap sem endereço repetido")
for u in sorted(B):
    m = motivo(u)
    check(m is None, f"{u} está no sitemap mas a página tem: {m}")
sairam = [u for u in A if u not in B]
sem = [u for u in sairam if not motivo(u)]
check(not sem, f"{len(sem)} endereço(s) saíram do sitemap sem motivo (ex.: {sem[:5]})")
if len(B) < len(A):
    check(not sem, f"sitemap encolheu de {len(A)} para {len(B)} endereços sem explicação")
print(f"{'✅' if not erros else '❌'} sitemap: {len(B)} endereços (antes, em {ref}: {len(A)}); saíram {len(sairam)}, "
      f"todos com motivo: {not sem} · {ok} checagens OK · {len(erros)} erros")
sys.exit(1 if erros else 0)
