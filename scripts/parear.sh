#!/usr/bin/env bash
# Pareia um aparelho com o Jarvis (rodar NO PC). Uso: scripts/parear.sh celular | tablet | notebook | --listar | --revogar ID | --digital ID
cd "$(dirname "$0")/.." || exit 1
if [[ $# -eq 0 ]]; then echo "Uso: scripts/parear.sh <nome do aparelho> | --listar | --revogar ID | --digital ID"; exit 1; fi
case "$1" in
  --listar|--revogar|--digital) exec venv/bin/python -m app.pair "$@" ;;
  *) exec venv/bin/python -m app.pair --nome "$*" ;;
esac
