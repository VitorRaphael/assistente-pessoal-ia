#!/usr/bin/env bash
# Cria o "app" Jarvis Bancada no menu de aplicativos e na Área de Trabalho (sem sudo).
# Uso: scripts/instalar-atalho-bancada.sh [pasta-do-projeto]   (padrão: a pasta pessoal ~)
set -euo pipefail
RAIZ="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
PROJETO="$(cd "${1:-$HOME}" && pwd)"
ICONE="$RAIZ/app/static/pwa/icon-192.png"

# Paleta de fundo preto para o terminal (acaba com a margem roxa do tema). Depois: Ptyxis > Preferências > Paleta > "Jarvis Preto".
if command -v ptyxis >/dev/null && [ -f "$RAIZ/scripts/jarvis-preto.palette" ]; then
  ptyxis --import-palette "$RAIZ/scripts/jarvis-preto.palette" >/dev/null 2>&1 || true
fi

# Terminal disponível nesta máquina (Ubuntu 25+ usa o Ptyxis; o 24.04 usa o GNOME Terminal).
if command -v ptyxis >/dev/null; then
  EXEC="ptyxis -s --maximize -d \"$PROJETO\" -- \"$RAIZ/scripts/bancada\" abrir --nova \"$PROJETO\""
elif command -v gnome-terminal >/dev/null; then
  EXEC="gnome-terminal --maximize --working-directory=\"$PROJETO\" -- \"$RAIZ/scripts/bancada\" abrir --nova \"$PROJETO\""
else
  EXEC="x-terminal-emulator -e \"$RAIZ/scripts/bancada\" abrir --nova \"$PROJETO\""
fi

ARQ="$HOME/.local/share/applications/jarvis-bancada.desktop"
mkdir -p "$(dirname "$ARQ")"
cat > "$ARQ" <<DESK
[Desktop Entry]
Type=Application
Name=Jarvis Bancada
Comment=Mesa de trabalho com 4 IAs em terminais
Exec=$EXEC
Icon=$ICONE
Terminal=false
Categories=Development;
DESK
chmod +x "$ARQ"

DESKTOP="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
if [ -d "$DESKTOP" ]; then
  cp "$ARQ" "$DESKTOP/Jarvis Bancada.desktop"
  chmod +x "$DESKTOP/Jarvis Bancada.desktop"
  gio set "$DESKTOP/Jarvis Bancada.desktop" metadata::trusted true 2>/dev/null || true
fi
update-desktop-database "$(dirname "$ARQ")" 2>/dev/null || true
echo "Pronto: procure 'Jarvis Bancada' no menu de aplicativos (e na Área de Trabalho, se existir)."
echo "Projeto aberto pelo atalho: $PROJETO"
echo "Para tirar a margem roxa: Ptyxis > Preferências > Paleta > Jarvis Preto"
