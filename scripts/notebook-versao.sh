#!/usr/bin/env bash
# Compara o script sexta-feira do PC com o do notebook (rodar NO PC). Uso: scripts/notebook-versao.sh [--atualizar]
# --atualizar: pede ao notebook que se atualize; ele só instala o arquivo cujo sha256 este PC atesta (precisa de git push antes).
cd "$(dirname "$0")/.." || exit 1
HOST="${JARVIS_NOTEBOOK_HOST:-notebook-vitor}"
KEY="${JARVIS_SSH_KEY:-$HOME/.ssh/jarvis_notebook}"
ssh_nb() { ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=6 "$HOST" "$@"; }
pc="$(scripts/sexta-feira script version | sed -n 's/^sha256=\([0-9a-f]*\) .*/\1/p')"
[[ -n "$pc" ]] || { echo "não consegui calcular a versão do PC"; exit 1; }
if [[ "${1:-}" == "--atualizar" ]]; then
  git fetch -q origin docs/baseline-etapa-a && [[ "$(git show FETCH_HEAD:scripts/sexta-feira | sha256sum | cut -d' ' -f1)" == "$pc" ]] \
    || { echo "o ramo remoto não tem esta versão do script: faça commit e push antes"; exit 1; }
  ssh_nb "script update $pc"
fi
nb="$(ssh_nb "script version" | sed -n 's/^sha256=\([0-9a-f]*\) .*/\1/p')"
echo "PC       $pc"; echo "notebook ${nb:-?}"
[[ "$pc" == "$nb" ]] && echo "IGUAIS" || { echo "DIFERENTES (rode com --atualizar)"; exit 1; }
