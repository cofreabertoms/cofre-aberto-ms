#!/usr/bin/env python3
"""Emendas: CGU download × API com nota e protocolo = problema na fonte (aprovado pelo dono em 27/12/2026). Sem rede."""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import validar_fontes as v  # noqa: E402

erros, oks = [], 0


def ok(c, m):
    global oks
    oks += 1 if c else 0
    if not c:
        erros.append(m)


notas = [{"emenda": "A", "doc": "1", "mes": "04/2026", "valorDownload": 100.0, "valorApi": 50.0, "protocolo": "P1", "nota": "dobro"},
         {"emenda": "B", "doc": "2", "mes": "11/2026", "valorDownload": 300.0, "valorApi": 0.0, "protocolo": "P2", "nota": "sem doc"},
         {"emenda": "C", "doc": "3", "mes": "12/2026", "valorDownload": 700.0, "valorApi": 0.0, "protocolo": None, "nota": "sem pedido"},
         {"emenda": "D", "doc": "4", "mes": "05/2026", "valorDownload": 90.0, "valorApi": 40.0, "protocolo": "P3", "nota": "nem dobro nem zero"}]
div = [{"item": "A|1|04/2026", "site": 100.0, "fonte": 50.0}, {"item": "B|2|11/2026", "site": 300.0, "fonte": 0.0},
       {"item": "C|3|12/2026", "site": 700.0, "fonte": 0.0}, {"item": "D|4|05/2026", "site": 90.0, "fonte": 40.0},
       {"item": "A|1|04/2026x", "site": 1.0, "fonte": 2.0}, {"item": "B|2|11/2026", "site": 310.0, "fonte": 0.0}]
restam, prob = v.problemas_na_fonte_emendas(div, notas)
ids = [p["item"] for p in prob]
ok(ids == ["A|1|04/2026", "B|2|11/2026"], f"problemas na fonte: {ids}")
ok({d["item"] for d in restam} == {"C|3|12/2026", "D|4|05/2026", "A|1|04/2026x", "B|2|11/2026"} and len(restam) == 4,
   "sem protocolo, fora do padrão ou com valor diferente do anotado deveria continuar divergência")
ok(all(p.get("protocolo") and "problema na fonte" in p.get("texto", "") for p in prob), "problema na fonte sem protocolo ou texto visível")
real = json.loads((ROOT / "config/notas_fonte_emendas.json").read_text(encoding="utf-8"))["notas"]
sem_prot = [n for n in real if not str(n.get("protocolo") or "").strip()]
r2, p2 = v.problemas_na_fonte_emendas([{"item": f"{n['emenda']}|{n['doc']}|{n['mes']}", "site": n["valorDownload"], "fonte": n["valorApi"]} for n in sem_prot], real)
ok(not p2, "caso sem protocolo virou problema na fonte")
src = (ROOT / "scripts/gerar_icp.py").read_text(encoding="utf-8")
ok('pr.get("texto")' in src and "problema na fonte: \" + pr[\"texto\"]" in src, "ICP não mostra o problema na fonte de Emendas")
doc = (ROOT / "ICP_DOCUMENTACAO.md").read_text(encoding="utf-8")
ok("aprovado pelo dono em 27/12/2026; extensão da regra de 13/12/2026" in doc, "regra fora da seção 3.0")
ok(v.SIG_CATEGORIA_PUBLICIDADE == "33903988" and 'categoria="88"' not in (ROOT / "scripts/validar_fontes.py").read_text(encoding="utf-8"),
   "conferência da Publicidade com o filtro errado do SIG (deve ser o código da natureza 33903988)")
if erros:
    print("\n".join("❌ " + e for e in erros)); print(f"❌ problema na fonte (Emendas): {oks} OK · {len(erros)} erro(s)"); sys.exit(1)
print(f"✅ problema na fonte (Emendas): {oks} checagens OK")
