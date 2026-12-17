#!/usr/bin/env bash
# Cofre dos dígitos de CPF usados nos cruzamentos (scripts/cpf_privado.py) e, desde 16/12/2026, dos nomes de servidores
# que os cruzamentos usam (parte "nomes", scripts/anonimizar_servidores.py). Nunca imprime o conteúdo.
#   scripts/cofre_cpf.sh abrir           decifra cifrado/cpf6-*.tar.gpg em privado/cpf6/ (fora do Git) e marca o estado
#   scripts/cofre_cpf.sh fechar PARTE    se a parte mudou, cifra de novo em cofre_novo/cpf6-PARTE.tar.gpg (vira artefato do
#                                        job ou é copiada para cifrado/ no job que faz o commit)
# A senha vem do secret ARTEFATO_CHAVE (variável de ambiente). Sem a chave, o cofre fica fechado e os cruzamentos que
# dependem dele mantêm os dados anteriores.
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-}" in
  abrir)
    for p in tse socios nomes; do
      f="cifrado/cpf6-$p.tar.gpg"
      rm -rf "privado/cpf6/$p"
      if [ -f "$f" ] && [ -n "${ARTEFATO_CHAVE:-}" ]; then
        scripts/decifrar_artefato.sh "$f" "privado/cpf6/$p" || { echo "⚠️ não foi possível decifrar $f"; rm -rf "privado/cpf6/$p"; }
      fi
    done
    python3 scripts/cpf_privado.py --marcar ;;
  fechar)
    p="${2:?parte: tse, socios ou nomes}"
    if python3 scripts/cpf_privado.py --mudou "$p"; then
      rm -rf artefato_cpf6
      scripts/cifrar_artefato.sh "privado/cpf6/$p" "artefato_cpf6/cpf6-$p.tar.gpg"
      mkdir -p cofre_novo && mv "artefato_cpf6/cpf6-$p.tar.gpg" cofre_novo/ && rm -rf artefato_cpf6
      echo "🔐 cofre $p mudou: cifrado de novo"
    else
      echo "ℹ️ cofre $p sem mudança"
    fi ;;
  *) echo "uso: scripts/cofre_cpf.sh abrir | fechar tse|socios|nomes"; exit 1 ;;
esac
