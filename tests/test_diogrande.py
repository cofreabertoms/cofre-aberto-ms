#!/usr/bin/env python3
"""17/12/2026 (dono): piloto DIOGRANDE — atos com link para a página exata do
PDF oficial, sem CPF, nomeação/exoneração com nome/cargo do ato oficial
(aprovado pelo dono em 17/12/2026), base no ICP (peso 1, teto de teste interno) e no monitoramento."""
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
    if a["tipo"] in ("nomeacao", "exoneracao"):
        if a.get("resumo"):
            falhas.append(f"{a['id']}: ato de pessoal com resumo livre")
        if a.get("sinais"):
            falhas.append(f"{a['id']}: nomeação/exoneração com sinal só pelo ato")
        for x in a.get("pessoas") or []:
            if not isinstance(x, dict) or not x.get("nome") or "matricula" in x or "cpf" in x:
                falhas.append(f"{a['id']}: pessoa sem nome ou com matrícula/CPF")
    if a.get("valor") is not None and a["valor"] < 100:
        falhas.append(f"{a['id']}: valor {a['valor']} parece preço unitário, não valor do ato")
texto = json.dumps(d, ensure_ascii=False)
if re.search(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b", texto):
    falhas.append("CPF formatado em diogrande.json")
pagina = ROOT / "diario-oficial-campo-grande" / "index.html"
html = pagina.read_text(encoding="utf-8") if pagina.exists() else ""
if "busca-diogrande" not in html:
    falhas.append("página /diario-oficial-campo-grande/ sem busca")
nomes = [x["nome"] for a in atos for x in a.get("pessoas") or [] if isinstance(x, dict)]
if len(nomes) < 50:
    falhas.append(f"só {len(nomes)} nomes de nomeação/exoneração extraídos")
if nomes and nomes[0] not in html:
    falhas.append("nome de nomeação fora da página/busca")
if "nome de servidor comum não publicado" in texto or "agregado" in texto:
    falhas.append("texto antigo de ato agregado ainda nos dados")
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
