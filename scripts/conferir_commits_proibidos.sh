#!/bin/bash
# Cofre Aberto MS — recusa enviar ao GitHub um histórico que contenha commit proibido (histórico antigo já removido).
# Uso: bash scripts/conferir_commits_proibidos.sh [ref]   (padrão: HEAD) → código 0 = ok; 1 = commit proibido no histórico
# Lista em config/commits_proibidos.txt (um SHA por linha; "#" comenta). Ordem do dono de 16/12/2026 (44a5a67982 não
# pode voltar ao main) e plano da reescrita de 26/12/2026: depois dela, nenhuma cópia antiga pode trazer o histórico
# velho de volta (um "git pull" de clone antigo junta as duas histórias). Chamado pelo scripts/push_seguro.sh.
set -uo pipefail
cd "$(git rev-parse --show-toplevel)"
ref="${1:-HEAD}"
lista="config/commits_proibidos.txt"
[ -f "$lista" ] || exit 0
achou=0
while read -r sha _; do
  case "$sha" in ''|\#*) continue ;; esac
  if git cat-file -e "${sha}^{commit}" 2>/dev/null && git merge-base --is-ancestor "$sha" "$ref" 2>/dev/null; then
    echo "❌ o commit proibido ${sha:0:10} está no histórico de $ref (histórico antigo/removido) — nada é enviado"
    achou=1
  fi
done < "$lista"
exit $achou
