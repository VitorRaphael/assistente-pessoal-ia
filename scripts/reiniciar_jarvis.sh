#!/usr/bin/env bash
# Reinicia o serviço do JARVIS com segurança para DUAS sessões do Claude trabalhando ao mesmo tempo.
# - flock: só uma sessão reinicia por vez.
# - recusa se há um teste do treino em andamento (marca criada por scripts/treino_marca.sh, válida por 15 min) — use FORCE=1 para ignorar.
# - confere saúde e o estado da Sexta Feira depois (o KillMode=process deve mantê-la ativa).
set -euo pipefail
cd "$(dirname "$0")/.."
MARK=data/treino_em_andamento
exec 9>/tmp/jarvis-restart.lock
flock -w 30 9 || { echo "outra sessão está reiniciando; tente de novo"; exit 1; }
if [[ -f "$MARK" && -z "${FORCE:-}" ]] && (( $(date +%s) - $(stat -c %Y "$MARK") < 900 )); then
  echo "RECUSADO: treino em andamento ($(cat "$MARK")). Espere terminar ou use FORCE=1."; exit 1
fi
# segredo local do PC (data/local_token, 0600): vale mesmo com a exigência de acesso por aparelho ligada
TK=""; [[ -f data/local_token ]] && TK=$(cat data/local_token)
before=$(curl -s -m 20 -X POST localhost:8000/chat -H "X-Jarvis-Token: $TK" -H 'Content-Type: application/json' -d '{"message":"status da sexta feira"}' || true)
systemctl --user restart jarvis
for _ in $(seq 1 30); do curl -sf -m 2 localhost:8000/health >/dev/null && break; sleep 1; done
curl -sf -m 5 localhost:8000/health >/dev/null || { echo "ERRO: o Jarvis não subiu (journalctl --user -u jarvis -n 30)"; exit 1; }
after=$(curl -s -m 20 -X POST localhost:8000/chat -H "X-Jarvis-Token: $TK" -H 'Content-Type: application/json' -d '{"message":"status da sexta feira"}' || true)
echo "Jarvis reiniciado. Sexta Feira antes: $before | depois: $after"
