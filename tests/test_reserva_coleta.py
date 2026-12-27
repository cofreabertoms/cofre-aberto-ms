#!/usr/bin/env python3
"""
Cofre Aberto MS — a reserva do GitHub nunca publica sem coleta (estrutura do workflow, sem rede)

25/11/2026: o cancelamento da reserva deu erro 500 na API do GitHub; o job "decidir" falhou e a etapa de publicação
rodou sem coleta nenhuma (refez conferências sobre os dados antigos). Agora: 5 tentativas de cancelamento; a saída
coletar=false pula coletas, publicação e verificação; sem cancelar, a execução termina em falha (não em sucesso vazio)
e o vigia não conta essa falha como coleta.
Uso: python3 tests/test_reserva_coleta.py   (código 1 se algum teste falhar)
"""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
oks, erros = [], []
check = lambda c, m: (oks if c else erros).append(m)
wf = yaml.safe_load(open(ROOT / ".github/workflows/atualizar.yml", encoding="utf-8"))
J = wf["jobs"]
d = J["decidir"]
check("coletar" in (d.get("outputs") or {}), "decidir publica a saída 'coletar'")
passo = next(p for p in d["steps"] if p.get("id") == "reserva")
run = passo["run"]
# 27/12/2026 (item c): a decisão está em scripts/reserva_so.py; o cancelamento continua no passo, em bash
cancel = [l for l in run.splitlines() if "gh run cancel" in l]
check("for t in 1 2 3 4 5" in run and len(cancel) == 1 and "&& {" in cancel[0] and "set -e" in run and "set +e" in run,
      "cancelamento com 5 tentativas, sem derrubar o job na 1ª falha")
check(run.count("coletar=false") >= 2 and run.rstrip().endswith("exit 1"), "sem cancelar: coletar=false e a execução termina em falha")
check('saida.write(f"coletar={\'false\' if acao == \'cancelar\' else \'true\'}\\n")' in (ROOT / "scripts/reserva_so.py").read_text(encoding="utf-8"),
      "reserva_so.py grava coletar=false quando encerra")
coletores = [n for n, j in J.items() if n.startswith("coletar_")]
check(len(coletores) == 12 and  # 03/12/2026: + coletar_prefeituras_ms
       all("needs.decidir.outputs.coletar != 'false'" in str(J[n].get("if")) for n in coletores),
      f"os {len(coletores)} coletores pulam com coletar=false")
check("decidir" in J["commit_e_push"]["needs"] and "needs.decidir.outputs.coletar != 'false'" in J["commit_e_push"]["if"],
      "a publicação pula com coletar=false")
check("needs.commit_e_push.result != 'skipped'" in J["verificar"]["if"], "a verificação pula se a publicação pulou")
vig = (ROOT / ".github/workflows/vigia-coleta.yml").read_text(encoding="utf-8")
check("def nao_coletou" in vig and "not nao_coletou(r)" in vig, "o vigia não conta como coleta a reserva que pulou as coletas")
for e in erros:
    print("❌", e)
print(f"✅ {len(oks)} checagens OK · ❌ {len(erros)} erros")
sys.exit(1 if erros else 0)
