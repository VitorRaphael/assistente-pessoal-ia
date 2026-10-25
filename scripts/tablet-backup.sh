#!/bin/bash
# Copia as configurações críticas do tablet para ~/.local/share/jarvis-backup-tablet/<data>/ (fora do git: tem token).
# Guarda as 8 últimas. Restaurar = copiar de volta. Seguro de rodar a qualquer hora.
set -u
S="$HOME/.var/app/dev.lizardbyte.app.Sunshine/config/sunshine"
B="$HOME/.local/share/jarvis-backup-tablet"; N="$B/$(date +%Y%m%d-%H%M%S)"
umask 077; mkdir -p "$N"
for f in "$S/sunshine.conf" "$S/portal_token" "$S/apps.json" "$S/sunshine_state.json" "$HOME/.config/monitors.xml" \
         /lib/firmware/edid/jarvis-tablet.bin /etc/systemd/system/jarvis-dp1.service /usr/local/sbin/dp1-virtual.sh; do
  [ -r "$f" ] && cp -p "$f" "$N/" || echo "pulou (não lido): $f"
done
ls -1dt "$B"/*/ | tail -n +9 | xargs -r rm -rf
echo "backup em $N"
