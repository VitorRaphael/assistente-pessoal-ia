#!/usr/bin/env bash
# Instala NO NOTEBOOK o segredo que valida os comandos vindos do telefone (rodar NO PC, terminal interativo: pede a passphrase da
# chave humana). O segredo (data/exec_secret) é criado aqui se não existir e fica em ~/.config/sexta-feira/exec-secret (0600) lá.
# Sem ele, o notebook recusa qualquer comando (`exec run`). Para trocar o segredo: apague data/exec_secret, rode de novo.
set -e
cd "$(dirname "$0")/.."
HOST="${JARVIS_NOTEBOOK_HOST:-notebook-vitor}"; K="$HOME/.ssh/notebook_humano"
[[ -t 0 ]] || { echo "Rode num terminal interativo (a passphrase é pedida)."; exit 1; }
venv/bin/python -c "from app.services.skills.shell import exec_secret; print(exec_secret().decode())" \
  | ssh -i "$K" "$HOST" 'umask 077; mkdir -p ~/.config/sexta-feira && cat > ~/.config/sexta-feira/exec-secret && chmod 600 ~/.config/sexta-feira/exec-secret && echo "segredo instalado"'
