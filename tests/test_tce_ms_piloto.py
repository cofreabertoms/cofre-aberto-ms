"""Piloto TCE-MS (13/12/2026, item 12 aprovado pelo dono): 30 dias sem publicar,
filtro de CPF/nome antes de gravar, só metadados de contas municipais."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import coletar_tce_ms_piloto as tce  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


TEXTO = """
ACÓRDÃO AC01 - 123/2026
PROCESSO TC/1234/2024
ÓRGÃO: CÂMARA MUNICIPAL DE ITAPORÃ
RESPONSÁVEL: FULANO DE TAL, CPF 123.456.789-00
EMENTA: PRESTAÇÃO DE CONTAS DE GESTÃO, exercício financeiro de 2023. Julgar regulares.
PARECER PRÉVIO PAR02 - 45/2026
PROCESSO TC/5678/2025
ÓRGÃO: MUNICÍPIO DE SIDROLÂNDIA
RESPONSÁVEL: BELTRANA DE TAL, CPF 987.654.321-00
EMENTA: CONTAS DE GOVERNO, exercício de 2024.
DECISÃO SINGULAR DS01 - 9/2026
PROCESSO TC/9999/2026
ÓRGÃO: CÂMARA MUNICIPAL DE BONITO
EMENTA: AUDITORIA.
"""
atos, filtrados = tce.extrair_atos(TEXTO, 4595, "2026-12-11", "https://www.tce.ms.gov.br/x.pdf")
check(len(atos) == 2, "só parecer prévio e acórdão de contas municipais (decisão singular fora)")
check(atos[0]["processo"] == "TC/1234/2024" and "Itaporã" in atos[0]["orgao"]
      and atos[0]["exercicio"] == 2023, "metadados do acórdão extraídos")
check(atos[1]["tipo"].startswith("parecer prévio") and atos[1]["exercicio"] == 2024,
      "parecer prévio com exercício separado da data da decisão")
txt = json.dumps(atos, ensure_ascii=False)
check("FULANO" not in txt and "BELTRANA" not in txt, "nome de pessoa nunca gravado")
check(not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", txt), "CPF nunca gravado")
check(tce.limpo("123.456.789-00") is None and tce.limpo("TC/1234/2024") == "TC/1234/2024",
      "filtro descarta CPF e preserva processo")
check(tce.INICIO.isoformat() == "2026-12-14" and tce.FIM.isoformat() == "2027-01-12",
      "piloto de 30 dias com início e fim registrados")
site = (ROOT / ".github" / "site.txt").read_text(encoding="utf-8")
check("piloto-tce-ms" not in site, "área do piloto fora da lista de publicação do site")
estado = json.loads((ROOT / "piloto-tce-ms" / "estado.json").read_text(encoding="utf-8"))
check(estado["inicio"] == "2026-12-14" and estado["fim"] == "2027-01-12", "estado inicial do piloto")
atos_p = ROOT / "piloto-tce-ms" / "atos.jsonl"
if atos_p.exists():
    gravado = atos_p.read_text(encoding="utf-8")
    check(not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", gravado), "atos gravados sem CPF")

if erros:
    print(f"\n❌ {len(erros)} falha(s)")
    sys.exit(1)
print("\n✅ piloto TCE-MS ok")
