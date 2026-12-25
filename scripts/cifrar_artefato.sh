#!/usr/bin/env bash
# Cifra uma pasta para virar artefato do Actions (artefato de repositório público é baixável por qualquer usuário
# logado no GitHub). Uso: scripts/cifrar_artefato.sh <pasta de origem> <saída .gpg>
#                    ou: scripts/cifrar_artefato.sh --conferir <arquivo .gpg>   (só a conferência, usada nos testes)
# A senha vem do secret ARTEFATO_CHAVE (variável de ambiente) e entra no gpg pelo descritor 3 — nunca na linha de
# comando nem no log. Depois de cifrar, confere que a pasta de saída só tem o .gpg e que ele está de fato cifrado;
# se não, apaga a saída e falha — nada é enviado.
# 25/12/2026 (correção de erro nosso, aprovada pelo dono em 25/12/2026): a conferência era feita pelo utilitário "file", que
# às vezes confunde o texto cifrado (bytes aleatórios) com outro formato (setor de boot DOS, HFS+...) e apagou um
# artefato bom das prefeituras na coleta de 25/12/2026. Agora a conferência é do próprio GPG (--list-packets com a
# chave): o primeiro pacote tem de ser simétrico (tag 3), seguido do pacote cifrado com integridade, que decifra com a
# chave sem aviso de adulteração. A saída só é apagada se essa conferência falhar (ou se sobrar arquivo não cifrado,
# ou se aparecer um marcador longo de conteúdo legível — marcadores curtos como "%PDF" aparecem por acaso no texto
# cifrado e foram trocados por "%PDF-1." / "%PDF-2.").
set -euo pipefail
[ -n "${ARTEFATO_CHAVE:-}" ] || { echo "❌ secret ARTEFATO_CHAVE vazio: nada é cifrado nem enviado"; exit 1; }

conferir_gpg() {  # 0 = pacote OpenPGP simétrico que decifra com a chave e passa na integridade (MDC/AEAD)
  local f="$1" pk
  [ -s "$f" ] || return 1
  pk=$(gpg --batch --no-tty --quiet --pinentry-mode loopback --passphrase-fd 3 --list-packets "$f" \
         3< <(printf '%s' "$ARTEFATO_CHAVE") 2>/dev/null) || return 1
  head -n 1 <<<"$pk" | grep -qE '^# off=0 .*tag=3 ' || return 1
  grep -q '^:symkey enc packet:' <<<"$pk" || return 1
  grep -qE '^:(encrypted data packet|aead encrypted packet):' <<<"$pk" || return 1
  grep -q '^:literal data packet:' <<<"$pk" || return 1
}

conferir_saida() {  # conferências da saída; em falha apaga a pasta da saída e sai com erro
  local saida="$1" dir
  dir=$(dirname "$saida")
  falha() { echo "❌ $1 — saída apagada, nada é enviado"; rm -rf "$dir"; exit 1; }
  [ "$(find "$dir" -type f ! -name '*.gpg' | wc -l)" -eq 0 ] || falha "há arquivo não cifrado em $dir"
  conferir_gpg "$saida" || falha "$saida não passou na conferência do GPG (pacote simétrico que decifra com a chave)"
  ! grep -qaE '%PDF-[12]\.|"nome"|"remuneracao' "$saida" || falha "conteúdo legível dentro de $saida"
}

if [ "${1:-}" = "--conferir" ]; then
  conferir_saida "$2"
  echo "🔒 $(basename "$2"): conferido pelo GPG"
  exit 0
fi

origem="$1"; saida="$2"
[ -d "$origem" ] && [ -n "$(ls -A "$origem")" ] || { echo "ℹ️ $origem vazio: nada a enviar"; exit 0; }
case "$saida" in *.gpg) ;; *) echo "❌ a saída precisa terminar em .gpg"; exit 1;; esac
dir=$(dirname "$saida"); mkdir -p "$dir"
tar -C "$origem" -cf - . | gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-fd 3 \
  --symmetric --cipher-algo AES256 -o "$saida" 3< <(printf '%s' "$ARTEFATO_CHAVE")
conferir_saida "$saida"
echo "🔒 $(basename "$saida"): $(du -h "$saida" | cut -f1) cifrado (AES-256), conferido pelo GPG"
