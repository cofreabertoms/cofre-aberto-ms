#!/usr/bin/env python3
"""Contratos da Câmara CG: vigentes fecham, problema na fonte fora, sem fiscal/CPF."""
import json
from pathlib import Path
ROOT = Path(__file__).parent.parent
d = json.load(open(ROOT / "dados" / "camara_cg_contratos.json", encoding="utf-8"))
r, contratos = d["resumo"], d["contratos"]
vig = [c for c in contratos if c["vigente"]]
assert len(vig) == r["vigentes"] == 58, r
assert abs(sum(c["valorTotal"] for c in vig) - r["valorTotalVigentes"]) < 0.05
assert abs(r["valorInicialVigentes"] + r["aditadoVigentes"] - r["valorTotalVigentes"]) < 0.05
assert all(c["cnpj"] for c in vig), "vigente sem CNPJ"
visual = next(c for c in contratos if c["codigo"] == "1087/23")
assert visual["valorInicial"] == 2700000.0 and visual["valorTotal"] == 10381852.68 and visual["vigente"]
problema = [c for c in contratos if c["problemaNaFonte"]]
assert [c["codigo"] for c in problema] == ["1008/22"] and problema[0]["valorTotal"] is None
txt = json.dumps(d, ensure_ascii=False)
assert "RESPON" not in txt and "CPFLEG" not in txt, "fiscal/CPF nunca no dado publicado"
assert all("não verificado" in c["termosAditivos"] for c in contratos)
html = (ROOT / "orgao" / "camara-campo-grande" / "index.html").read_text(encoding="utf-8")
assert "Contratos da Câmara" in html and "1087/23" in html and "1008/22" in html
print(f"✅ contratos Câmara CG: {r['vigentes']} vigentes, R$ {r['valorTotalVigentes']:,.2f}")
