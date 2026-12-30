#!/bin/bash
# Cofre Aberto MS — só faz pull + push se nenhuma coleta "Atualizar dados diariamente" estiver rodando ou na fila.
# Uso (na raiz do repositório):
#   bash scripts/push_seguro.sh                     push (código 2 = coleta rodando, push NÃO feito; 1 = push falhou)
#   bash scripts/push_seguro.sh --disparar-coleta   push e, SÓ se o push foi confirmado no GitHub, dispara uma coleta manual
#   bash scripts/push_seguro.sh --disparar-coleta --so coletar_x[,coletar_y]   idem, só esses jobs de coleta (30/12/2026)
# 17/12/2026 (regra do dono de 17/12/2026): o disparo de coleta nunca roda se o push falhar. Não encadeie o disparo com
# "| tail" ou ";" depois deste script: use a opção --disparar-coleta (ou "&&" sem pipe).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

DISPARAR=0
SO=""
[ "${1:-}" = "--disparar-coleta" ] && DISPARAR=1
[ "${2:-}" = "--so" ] && SO="${3:-}"

if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; then
  echo "❌ há um rebase em andamento — resolva antes; push NÃO feito, coleta NÃO disparada"; exit 1
fi

n=$(gh run list --workflow atualizar.yml --limit 10 --json databaseId,status --jq '[.[]|select((.status=="in_progress" or .status=="queued" or .status=="waiting") and .databaseId!=43097980293)]|length')
if [ "$n" != "0" ]; then echo "⛔ coleta rodando ($n) — push NÃO feito, coleta NÃO disparada"; exit 2; fi

if ! git pull -q --rebase --autostash origin main; then
  echo "❌ pull/rebase falhou (conflito?) — push NÃO feito, coleta NÃO disparada"; exit 1
fi
if ! bash scripts/conferir_commits_proibidos.sh HEAD; then
  echo "❌ histórico com commit proibido (config/commits_proibidos.txt) — push NÃO feito, coleta NÃO disparada"; exit 1
fi
if ! git push -q origin main; then
  echo "❌ push falhou — coleta NÃO disparada"; exit 1
fi
git fetch -q origin main
if [ "$(git rev-parse HEAD)" != "$(git rev-parse origin/main)" ]; then
  echo "❌ o main do GitHub não ficou igual ao local depois do push — coleta NÃO disparada"; exit 1
fi
echo "✅ push feito: $(git log --oneline -1)"

if [ "$DISPARAR" = "1" ]; then
  gh api -X POST repos/cofreabertoms/cofre-aberto-ms/actions/workflows/atualizar.yml/dispatches -f ref=main -f 'inputs[origem]=manual' -f "inputs[so]=$SO"
  echo "🔁 coleta manual disparada sobre $(git rev-parse --short HEAD)${SO:+ (só: $SO)}"
fi
