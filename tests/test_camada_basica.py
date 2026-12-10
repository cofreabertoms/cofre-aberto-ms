"""Camada básica (10/12/2026): fontes nacionais para todas as câmaras e prefeituras — TSE, SICONFI, limites e PNCP."""
import json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


cb = json.load(open(ROOT / "dados" / "camada_basica.json", encoding="utf-8"))["municipios"]
check(len(cb) == 79, f"camada básica: os 79 municípios ({len(cb)})")
txt = json.dumps(cb, ensure_ascii=False)
check(not re.search(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b", txt), "sem CPF na camada básica")
check(all((v.get("tse") or {}).get("prefeito") for v in cb.values()), "prefeito eleito (TSE) em todos os municípios")
check(sum(1 for v in cb.values() if (v.get("tse") or {}).get("vagas")) >= 78, "vereadores eleitos (TSE) em todas as câmaras")
check(sum(1 for v in cb.values() if (v.get("siconfi") or {}).get("ano2025")) >= 75, "despesa de 2025 (SICONFI) na maioria dos municípios")
cams = [d for d in (ROOT / "camara-municipal").iterdir() if d.is_dir()]
sem = [d.name for d in cams if "Dados básicos (fontes nacionais)" not in (d / "index.html").read_text(encoding="utf-8")]
check(not sem, f"toda página de câmara tem a camada básica; sem: {sem[:3]}")
idx = (ROOT / "camara-municipal" / "index.html").read_text(encoding="utf-8")
check(re.search(r"\d+ câmaras com dados básicos .*; \d+ com dados detalhados", idx) is not None, "índice das câmaras: 'X com dados básicos; Y com dados detalhados'")
prefs = [d for d in (ROOT / "prefeitura-municipal").iterdir() if d.is_dir()]
check(len(prefs) >= 78, f"uma página por prefeitura do interior ({len(prefs)})")
check("prefeitura-municipal" in (ROOT / ".github" / "site.txt").read_text(encoding="utf-8").split(), "páginas de prefeitura na lista do site publicado")
for d in prefs:
    h = (d / "index.html").read_text(encoding="utf-8")
    if "Dados básicos (fontes nacionais)" not in h:
        check(False, f"{d.name}: sem a camada básica")
    if "fraude" in h.lower():
        check(False, f"{d.name}: palavra proibida")
print(f"\n{'✅' if not erros else '❌'} camada básica: {len(erros)} erro(s)")
sys.exit(1 if erros else 0)
