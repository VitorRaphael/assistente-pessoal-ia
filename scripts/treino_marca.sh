#!/usr/bin/env bash
# Marca que há teste de treino em andamento (a sessão de desenvolvimento não reinicia o Jarvis nesse intervalo).
# Uso: scripts/treino_marca.sh start "descrição curta"   |   scripts/treino_marca.sh stop
cd "$(dirname "$0")/.."
case "${1:-}" in
  start) mkdir -p data; echo "${2:-treino} desde $(date +%H:%M)" > data/treino_em_andamento ;;
  stop) rm -f data/treino_em_andamento ;;
  *) echo "uso: $0 start \"descrição\" | stop"; exit 2 ;;
esac
