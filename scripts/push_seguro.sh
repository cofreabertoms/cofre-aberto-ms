#!/bin/bash
# Cofre Aberto MS — só faz pull + push se nenhuma coleta "Atualizar dados diariamente" estiver rodando ou na fila.
# Uso (na raiz do repositório): bash scripts/push_seguro.sh   (código 2 = coleta rodando, push NÃO feito)
cd "$(git rev-parse --show-toplevel)" || exit 1
n=$(gh run list --workflow atualizar.yml --limit 10 --json databaseId,status --jq '[.[]|select((.status=="in_progress" or .status=="queued" or .status=="waiting") and .databaseId!=43097980293)]|length')
if [ "$n" != "0" ]; then echo "⛔ coleta rodando ($n) — push NÃO feito"; exit 2; fi
git pull -q --rebase --autostash origin main && git push -q origin main && echo "✅ push feito: $(git log --oneline -1)"
