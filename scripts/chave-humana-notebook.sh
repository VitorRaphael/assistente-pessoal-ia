#!/usr/bin/env bash
# Cria a chave SÓ SUA (com senha) para um terminal normal PC -> notebook. Rodar uma vez NO PC, em terminal interativo.
# É diferente da chave do Jarvis (jarvis_notebook), que continua presa ao script restrito. Pede a senha do notebook uma vez.
set -e
HOST="${JARVIS_NOTEBOOK_HOST:-notebook-vitor}"; K="$HOME/.ssh/notebook_humano"
[[ -f "$K" ]] || ssh-keygen -t ed25519 -a 100 -f "$K" -C "vitor-humano-pc"   # a passphrase é pedida aqui: NÃO deixe em branco
ssh-copy-id -i "$K.pub" -o PubkeyAuthentication=no "$HOST"
echo "Pronto. Use:  ssh -i $K $HOST   (o Jarvis não usa esta chave)"
