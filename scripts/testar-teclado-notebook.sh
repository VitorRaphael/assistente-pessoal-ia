#!/usr/bin/env bash
# Manda a tecla Escape (inofensiva) ao notebook pelo teclado virtual do portal. Rode NO PC, olhando a tela do notebook.
# Sai "OK" em segundos e sem diálogo na tela do notebook = a autorização está guardada. Diálogo = clique em "Compartilhar".
cd "$(dirname "$0")/.." || exit 1
start=$(date +%s)
timeout 70 venv/bin/python - <<'PY'
import asyncio
from app.services.skills.sexta_feira import sexta_feira
print("resposta do notebook:", asyncio.run(sexta_feira._notebook("keys", "key", "Escape")))
PY
echo "código=$? tempo=$(( $(date +%s) - start ))s"
