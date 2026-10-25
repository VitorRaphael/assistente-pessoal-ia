#!/bin/bash
# Liga o DP-1 virtual (tablet) em tempo de execução, DEPOIS do login do usuário.
# Forçar no boot (video=DP-1:e) deixava o monitor HDMI preto no GDM; aqui não.
# Uso: dp1-virtual.sh on|off  (precisa de root; chamado pelo jarvis-dp1.service)
set -u
EDID=/lib/firmware/edid/jarvis-tablet.bin
D=""
for c in /sys/kernel/debug/dri/*/DP-1; do [ -d "$c" ] && D="$c" && break; done
[ -n "$D" ] || { echo "DP-1 não encontrado em debugfs"; exit 1; }
case "${1:-on}" in
  on)
    # espera uma sessão gráfica de usuário (não a do GDM) por até 10 min
    for _ in $(seq 120); do
      loginctl list-sessions --no-legend | awk '$3!="gdm"{print $1}' | while read -r s; do
        [ "$(loginctl show-session "$s" -p Active --value)" = yes ] && exit 7
      done
      [ $? -eq 7 ] && break
      sleep 5
    done
    sleep 5
    cat "$EDID" > "$D/edid_override" && echo on > "$D/force" && echo 1 > "$D/trigger_hotplug" || exit 1
    # Layout do setup: só o tablet (DP-1), principal, sem o monitor Acer (pedido de 2026-10-25).
    # O gdctl precisa da sessão do usuário; se falhar, o layout gravado em monitors.xml continua valendo.
    U="$(loginctl list-sessions --no-legend | awk '$3!="gdm"{print $3; exit}')"
    if [ -n "$U" ]; then
      sleep 4
      runuser -u "$U" -- env PATH=/usr/bin:/bin XDG_RUNTIME_DIR="/run/user/$(id -u "$U")" \
        DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$(id -u "$U")/bus" \
        gdctl set --persistent --logical-monitor --primary --monitor DP-1 --mode 1920x1200@59.950 --x 0 --y 0 || true
    fi
    ;;
  off)
    echo off > "$D/force"; echo reset > "$D/edid_override"; echo 1 > "$D/trigger_hotplug"
    ;;
esac
