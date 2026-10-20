#!/usr/bin/env bash
# Laço diário de evolução (evolucao/README.md). Roda o Claude Haiku numa CÓPIA DE TRABALHO (git worktree) em um ramo próprio:
# o ramo principal, o .env, o data/ e o Ollama vivo NÃO são tocados. Nada de push/merge: você revisa o ramo evolucao/AAAA-MM-DD.
# Uso: scripts/evolucao_diaria.sh [--dry-run]     (--dry-run: prepara tudo e mostra o comando, sem chamar o Claude)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
DATE="$(date +%F)"
BRANCH="evolucao/$DATE"
WORK="${XDG_CACHE_HOME:-$HOME/.cache}/jarvis-evolucao/$DATE"
BUDGET="${EVOLUCAO_ORCAMENTO_USD:-2}"
DRY=0; [ "${1:-}" = "--dry-run" ] && DRY=1
PY="$ROOT/venv/bin/python"

[ -e data/treino_em_andamento ] && { echo "treino em andamento: não rodei"; exit 0; }
mkdir -p data/evolucao
exec 9>data/evolucao/lock; flock -n 9 || { echo "já existe uma execução em andamento"; exit 0; }
git show-ref --verify --quiet "refs/heads/$BRANCH" && { echo "já existe o ramo $BRANCH (rodou hoje): não repeti"; exit 0; }
AVAIL_MB=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
[ "$AVAIL_MB" -lt 2500 ] && { echo "pouca memória livre ($AVAIL_MB MB): não rodei"; exit 0; }

git worktree add -q "$WORK" -b "$BRANCH" HEAD
trap 'git worktree remove --force "$WORK" >/dev/null 2>&1 || true' EXIT
cd "$WORK"
"$PY" "$ROOT/scripts/evolucao/coletar_metricas.py" "evolucao/metricas/$DATE.json"
PROMPT="$(sed "s/{DATA}/$DATE/g" evolucao/prompt-diario.md)"

TOOLS=(Read Grep Glob Edit Write
  "Bash($ROOT/venv/bin/python -m pytest:*)"
  "Bash($ROOT/venv/bin/python $ROOT/scripts/evolucao/delegar_gemini.py:*)"
  "Bash(git status:*)" "Bash(git diff:*)" "Bash(git add:*)" "Bash(git commit:*)" "Bash(git log:*)"
  "Bash(ls:*)" "Bash(date:*)")
CMD=(claude -p "$PROMPT" --model haiku --permission-mode dontAsk --allowedTools "${TOOLS[@]}"
  --max-budget-usd "$BUDGET" --output-format json --no-session-persistence)

if [ "$DRY" = 1 ]; then
  echo "[dry-run] cópia: $WORK ramo: $BRANCH orçamento: US\$ $BUDGET"; printf '[dry-run] %q ' "${CMD[@]:0:5}"; echo "... (prompt de ${#PROMPT} caracteres)"
  ls evolucao docs/evolucao >/dev/null; exit 0
fi

mkdir -p docs/evolucao
"${CMD[@]}" > "docs/evolucao/$DATE-log.json" 2> "docs/evolucao/$DATE-erro.txt" || echo "o Claude terminou com erro (ver docs/evolucao/$DATE-erro.txt)"
SUITE="$("$PY" -m pytest -q 2>&1 | tail -1 || true)"
{ echo; echo "## Verificação final (feita pelo script, não pelo agente)"; echo "- Suíte no ramo: $SUITE"; } >> "docs/evolucao/$DATE.md"
git add evolucao docs/evolucao app tests scripts .claude 2>/dev/null || true
git commit -qm "evolucao $DATE: relatório e mudanças do laço diário (revisar antes de aceitar)" || echo "nada para commitar"
cd "$ROOT"
echo "{\"data\":\"$DATE\",\"ramo\":\"$BRANCH\",\"suite\":\"$SUITE\"}" > data/evolucao/ultimo.json
echo "Pronto: ramo $BRANCH. Revise: git log $BRANCH -3 ; git diff docs/baseline-etapa-a...$BRANCH --stat"

# --- Para ligar todo dia (systemd de usuário, SEM sudo; NÃO está ligado): ---
#   mkdir -p ~/.config/systemd/user && cp scripts/evolucao/jarvis-evolucao.* ~/.config/systemd/user/
#   systemctl --user daemon-reload && systemctl --user enable --now jarvis-evolucao.timer
# Desligar: systemctl --user disable --now jarvis-evolucao.timer
