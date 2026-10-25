#!/bin/bash
# Instala o serviço que liga o DP-1 virtual após o login. Rodar como usuário (usa sudo).
set -e
cd "$(dirname "$0")"
sudo install -m 755 dp1-virtual.sh /usr/local/sbin/dp1-virtual.sh
sudo install -m 644 jarvis-dp1.service /etc/systemd/system/jarvis-dp1.service
sudo systemctl daemon-reload
sudo systemctl enable jarvis-dp1.service
echo "Instalado. Teste sem reiniciar: sudo systemctl restart jarvis-dp1 && xrandr | grep DP-1"
echo "--- backup e verificação:"
bash "$(dirname "$0")/tablet-backup.sh"
bash "$(dirname "$0")/tablet-verificar.sh" || echo "(itens com FALHA acima; o DP-1 só aparece depois de: sudo systemctl restart jarvis-dp1)"
