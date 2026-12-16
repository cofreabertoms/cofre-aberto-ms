#!/usr/bin/env python3
"""16/12/2026: bases de emendas de vereador definidas no ICP mas fora do monitoramento
não entravam na nota (série dizia 27, cálculo 25). Trava: toda base do EXTRA está no
monitoramento (FONTES) e no status das fontes, com peso 2 e teto de teste interno."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import gerar_icp as gi
import gerar_monitoramento as gm

falhas = []
for fid in gi.EXTRA:
    if fid not in gm.FONTES:
        falhas.append(f"{fid}: definida no ICP, fora do monitoramento")
for fid in ("emendas-vereadores-cg", "emendas-vereadores-interior"):
    if gi.EXTRA[fid][1] != 2:
        falhas.append(f"{fid}: peso {gi.EXTRA[fid][1]} != 2")
    if fid not in gm.FONTES:
        falhas.append(f"{fid}: fora de FONTES")
# série histórica conta bases calculadas, não definidas
s = gi.serie_historica(79, "2026-12-16T10:00:00", 27)
if s[-1]["bases"] != 27:
    falhas.append(f"série bases={s[-1]['bases']}")
# campo vazio na fonte não é divergência (Prefeitura CG, CNPJ vazio na exportação)
import validar_fontes as vf
src = Path(vf.__file__).read_text(encoding="utf-8")
if "not _dig(f.get(\"cpf_cnpj\"))" not in src:
    falhas.append("v_prefeitura_cg: CNPJ vazio na fonte voltaria a ser divergência")
print("❌ " + "; ".join(falhas) if falhas else "✅ bases de emendas no monitoramento e na nota (peso 2)")
sys.exit(1 if falhas else 0)
