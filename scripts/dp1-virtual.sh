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
    cat "$EDID" > "$D/edid_override" && echo on > "$D/force" && echo 1 > "$D/trigger_hotplug"
    ;;
  off)
    echo off > "$D/force"; echo reset > "$D/edid_override"; echo 1 > "$D/trigger_hotplug"
    ;;
esac
