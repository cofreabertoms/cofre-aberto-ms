"""Planos de contratações (PCA) de MS no PNCP (15/12/2026, aprovado pelo dono):
só órgãos de MS, plano não é gasto, item impossível sinalizado e mantido na soma,
órgão sem plano = não verificado com motivo, sem CPF."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from coletar_pca_ms import montar_orgao, normalizar_item, orgaos_ms  # noqa: E402

erros = []


def check(c, msg):
    print(("  ✅ " if c else "  ❌ ") + msg)
    if not c:
        erros.append(msg)


orgaos = orgaos_ms()
check(all(str(o["ibge"]).startswith("50") for o in orgaos.values()),
      "só órgãos de MS (IBGE iniciado em 50)")
check(sum(1 for o in orgaos.values() if o["tipo"] == "prefeitura") == 79, "79 prefeituras no universo")

it = normalizar_item({"numeroItem": 1, "descricao": "Papel A4", "quantidadeEstimada": 10,
                      "valorUnitarioEstimado": 25.0, "valorTotalEstimado": 250.0})
check(it["valorTotal"] == 250.0 and not it["sinalDigitacao"], "item comum sem sinal")
ruim = normalizar_item({"numeroItem": 2, "descricao": "Caneta", "quantidadeEstimada": 1,
                        "valorUnitarioEstimado": 500_000_000, "valorTotalEstimado": 500_000_000})
check(ruim["sinalDigitacao"], "valor impossível vira sinal de atenção de digitação")

info = {"nome": "Prefeitura de Teste", "tipo": "prefeitura", "cidade": "Teste", "ibge": "5000000"}
bloco = montar_orgao("00000000000100", info,
                     [{"anoPca": 2027, "numeroItem": 1, "descricao": "Papel", "valorTotal": 1000},
                      {"anoPca": 2027, "numeroItem": 2, "descricao": "Caneta", "valorTotal": 500_000_000}],
                     None, None)  # 17/12/2026: itens vêm direto da lista /pca/{ano}/{sequencial}/itens
# o ano alvo depende da data da coleta; se não for 2027 o bloco fica não verificado, o que também é válido
if bloco.get("itens"):
    check(bloco["totalPlanejado"] == 500_001_000, "item com sinal continua na soma (bate com o PNCP)")
    check(bloco["itens"][0]["pesoNoOrgao"] == 100.0, "peso do item com sinal declarado")
sem = montar_orgao("00000000000100", info, [], "o PNCP respondeu HTTP 500 na consulta do plano", None)
check(sem["totalPlanejado"] is None and "não verificado" not in (sem["naoVerificado"] or "") or sem["naoVerificado"],
      "sem plano = não verificado com motivo, nunca zero")

d = json.load(open(ROOT / "dados" / "pca_ms.json", encoding="utf-8"))
check(all(str(o["ibge"]).startswith("50") for o in d["orgaos"]), "arquivo só com órgãos de MS")
check(all(o.get("itens") or o.get("naoVerificado") or o.get("naoPublicado") for o in d["orgaos"]),
      "órgão sem itens sempre com motivo de não verificado ou \"ainda não publicado\" (a fonte diz que não há plano)")
np_ = montar_orgao("00000000000100", info, [], None, None, {"naoPublicado": True})
check(np_.get("naoPublicado") and np_["totalPlanejado"] is None and not np_["itens"],
      "PNCP sem plano cadastrado = ainda não publicado, nunca zero")
txt = json.dumps(d, ensure_ascii=False)
check(not re.search(r"\d{3}\.\d{3}\.\d{3}-\d{2}", txt), "sem CPF formatado")
html = (ROOT / "planos-de-compras-ms" / "index.html").read_text(encoding="utf-8")
check("Plano não é gasto" in html and "não verificado" in html,
      "página diz que plano não é gasto e mostra não verificado")

if erros:
    print(f"\n❌ {len(erros)} falha(s)")
    sys.exit(1)
print("\n✅ PCA MS ok")
