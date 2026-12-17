#!/usr/bin/env python3
"""17/12/2026 (dono): piloto DIOGRANDE — atos com link para a página exata do
PDF oficial, sem CPF, nomeação/exoneração agregadas sem nome de servidor
comum, base no ICP (peso 1, teto de teste interno) e no monitoramento."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
falhas = []
d = json.loads((ROOT / "dados" / "diogrande.json").read_text(encoding="utf-8"))
atos, edicoes = d.get("atos") or [], d.get("edicoes") or []
if not atos or not edicoes:
    falhas.append("diogrande.json sem atos/edições")
for e in edicoes:
    if not re.fullmatch(r"[0-9a-f]{64}", e.get("sha256") or ""):
        falhas.append(f"edição {e.get('numero')} sem SHA-256")
    if not (e.get("url") or "").startswith("https://diogrande.campogrande.ms.gov.br/download_edicao/"):
        falhas.append(f"edição {e.get('numero')} sem URL oficial")
for a in atos:
    if not a["link"].endswith(f"#page={a['pagina']}"):
        falhas.append(f"{a['id']}: link sem página exata")
    if a["tipo"] in ("nomeacao", "exoneracao") and a.get("resumo"):
        falhas.append(f"{a['id']}: ato de pessoal com resumo (risco de nome de servidor)")
    if a.get("valor") is not None and a["valor"] < 100:
        falhas.append(f"{a['id']}: valor {a['valor']} parece preço unitário, não valor do ato")
texto = json.dumps(d, ensure_ascii=False)
if re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", texto):
    falhas.append("CPF formatado em diogrande.json")
pagina = ROOT / "diario-oficial-campo-grande" / "index.html"
if not pagina.exists() or "busca-diogrande" not in pagina.read_text(encoding="utf-8"):
    falhas.append("página /diario-oficial-campo-grande/ sem busca")
import gerar_icp as gi  # noqa: E402
import gerar_monitoramento as gm  # noqa: E402
import mapa_site  # noqa: E402
if gi.EXTRA.get("diogrande", (None, None))[1] != 1:
    falhas.append("base diogrande fora do ICP ou peso != 1")
if "diogrande" not in gm.FONTES:
    falhas.append("base diogrande fora do monitoramento")
itens = [n for _, _, lista in mapa_site.GRUPOS for n, _ in lista]
if itens.count("Diário Oficial CG") != 1 or not mapa_site.ICONES.get("Diário Oficial CG"):
    falhas.append("menu: Diário Oficial CG ausente, duplicado ou sem figura")
print("❌ " + "; ".join(falhas[:12]) if falhas else
      f"✅ diogrande: {len(atos)} atos, {len(edicoes)} edições, sem CPF, base ICP peso 1")
sys.exit(1 if falhas else 0)
