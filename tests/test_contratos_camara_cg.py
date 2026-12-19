#!/usr/bin/env python3
"""Contratos da Câmara CG: vigentes fecham, problema na fonte fora, sem fiscal/CPF.

Sem número fixo de vigentes: contrato novo/aditivo da fonte muda a contagem
(58 até 18/12/2026; 59 em 19/12, com o 0018/26 assinado em 18/12). A trava é
a regra de vigência e o fechamento das somas, não a foto de um dia.
"""
import json
from pathlib import Path
ROOT = Path(__file__).parent.parent
d = json.load(open(ROOT / "dados" / "camara_cg_contratos.json", encoding="utf-8"))
r, contratos = d["resumo"], d["contratos"]
vig = [c for c in contratos if c["vigente"]]
assert len(vig) == r["vigentes"] and vig, r
assert len({c["codigo"] for c in contratos}) == len(contratos), "código duplicado"
ref = r["referencia"]
for c in contratos:
    esperado = bool(c["exercicioConsulta"] == int(ref[:4]) and c["vencimentoAtual"]
                    and c["vencimentoAtual"] >= ref and not c["encerramento"]
                    and not c["anulacao"] and not c["problemaNaFonte"])
    assert c["vigente"] == esperado, c["codigo"]
assert abs(sum(c["valorTotal"] for c in vig) - r["valorTotalVigentes"]) < 0.05
assert abs(sum(c["valorInicial"] or 0 for c in vig) - r["valorInicialVigentes"]) < 0.05
assert abs(sum(c["aditado"] or 0 for c in vig) - r["aditadoVigentes"]) < 0.05
assert abs(r["valorInicialVigentes"] + r["aditadoVigentes"] - r["valorTotalVigentes"]) < 0.05
assert r["comAditivoVigentes"] == sum(1 for c in vig if (c["aditado"] or 0) > 0)
disp = [c for c in vig if any("dispensa ou inexigibilidade" in a for a in c["alertas"])]
assert r["dispensaInexigibilidadeVigentes"] == len(disp)
assert abs(sum(c["valorTotal"] for c in disp) - r["dispensaInexigibilidadeValor"]) < 0.05
assert all(c["cnpj"] for c in vig), "vigente sem CNPJ"
visual = next(c for c in contratos if c["codigo"] == "1087/23")
assert visual["valorInicial"] == 2700000.0 and visual["valorTotal"] == 10381852.68 and visual["vigente"]
problema = [c for c in contratos if c["problemaNaFonte"]]
assert [c["codigo"] for c in problema] == ["1008/22"] and problema[0]["valorTotal"] is None
assert r["problemaNaFonte"] == len(problema)
txt = json.dumps(d, ensure_ascii=False)
assert "RESPON" not in txt and "CPFLEG" not in txt, "fiscal/CPF nunca no dado publicado"
assert all("não verificado" in c["termosAditivos"] for c in contratos)
html = (ROOT / "orgao" / "camara-campo-grande" / "index.html").read_text(encoding="utf-8")
assert "Contratos da Câmara" in html and "1087/23" in html and "1008/22" in html
assert f"{r['vigentes']} vigentes de fato" in html, "página diverge do dado"
print(f"✅ contratos Câmara CG: {r['vigentes']} vigentes, R$ {r['valorTotalVigentes']:,.2f}")
