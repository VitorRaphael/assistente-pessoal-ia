#!/bin/bash
# Liga o DP-1 virtual (tablet) em tempo de execução, DEPOIS do login do usuário.
# Forçar no boot (video=DP-1:e) deixava o monitor HDMI preto no GDM; aqui não.
# Uso: dp1-virtual.sh on|off  (root; chamado pelo jarvis-dp1.service; log no journal).
# Regra de ouro: NUNCA tirar o Acer (HDMI-1) do layout sem antes confirmar que o DP-1 está
# conectado E aparece no GNOME. Qualquer falha antes disso deixa tudo como está (Acer ligado).
set -u
EDID=/lib/firmware/edid/jarvis-tablet.bin
log() { echo "dp1-virtual: $*"; logger -t jarvis-dp1 -- "$*" 2>/dev/null; }

dp1_dir() { local c; for c in /sys/kernel/debug/dri/*/DP-1; do [ -d "$c" ] && { echo "$c"; return 0; }; done; return 1; }
dp1_status() { cat /sys/class/drm/card*-DP-1/status 2>/dev/null | head -1; }

# usuário com sessão gráfica ativa que não seja o GDM (vazio se não houver)
session_user() {
  local s u
  while read -r s _ u _; do
    [ "$u" = gdm ] && continue
    [ "$(loginctl show-session "$s" -p Active --value 2>/dev/null)" = yes ] && { echo "$u"; return 0; }
  done < <(loginctl list-sessions --no-legend 2>/dev/null)
  return 1
}

as_user() { # as_user <usuário> cmd...
  local u="$1" id; shift; id="$(id -u "$u")"
  runuser -u "$u" -- env PATH=/usr/bin:/bin XDG_RUNTIME_DIR="/run/user/$id" \
    DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$id/bus" "$@"
}

case "${1:-on}" in
  on)
    mountpoint -q /sys/kernel/debug || mount -t debugfs debugfs /sys/kernel/debug 2>/dev/null
    D=""; for _ in $(seq 30); do D="$(dp1_dir)" && break; sleep 2; done
    [ -n "$D" ] || { log "DP-1 não existe em debugfs (driver amdgpu?); Acer segue ligado"; exit 1; }
    [ -r "$EDID" ] && [ "$(wc -c < "$EDID")" -eq 128 ] || { log "EDID ausente ou inválido em $EDID"; exit 1; }

    U=""; for _ in $(seq 120); do U="$(session_user)" && break; sleep 5; done   # até 10 min
    [ -n "$U" ] || { log "nenhuma sessão de usuário em 10 min; nada feito"; exit 1; }
    sleep 5

    cat "$EDID" > "$D/edid_override" && echo on > "$D/force" || { log "falha ao escrever EDID/force"; exit 1; }
    ok=""; for _ in 1 2 3 4; do
      echo 1 > "$D/trigger_hotplug"; sleep 3
      [ "$(dp1_status)" = connected ] && { ok=1; break; }
    done
    if [ -z "$ok" ]; then
      log "DP-1 não ficou connected; desfazendo e deixando o Acer"
      echo off > "$D/force"; echo reset > "$D/edid_override"; echo 1 > "$D/trigger_hotplug"; exit 1
    fi
    log "DP-1 connected"

    # Layout só-tablet: só depois de o GNOME enxergar o DP-1 (gdctl lista o monitor).
    seen=""; for _ in $(seq 10); do
      as_user "$U" /usr/bin/gdctl show 2>/dev/null | grep -q 'Monitor DP-1' && { seen=1; break; }; sleep 2
    done
    [ -n "$seen" ] || { log "GNOME não listou o DP-1; layout intocado (Acer segue ligado)"; exit 0; }
    # Layout: Acer (HDMI-1) à esquerda, tablet (DP-1) principal ao lado; o notebook fica à direita pelo Deskflow.
    if as_user "$U" /usr/bin/xrandr 2>/dev/null | grep -q '^HDMI-1 connected'; then
      as_user "$U" /usr/bin/gdctl set --persistent --logical-monitor --monitor HDMI-1 --x 0 --y 0 \
        --logical-monitor --primary --monitor DP-1 --mode 1920x1200@59.950 --right-of HDMI-1 \
        && ok=1 || ok=""
      msg="layout Acer | tablet(principal) aplicado"
    else
      as_user "$U" /usr/bin/gdctl set --persistent --logical-monitor --primary --monitor DP-1 \
        --mode 1920x1200@59.950 --x 0 --y 0 && ok=1 || ok=""
      msg="HDMI-1 ausente; layout só-tablet aplicado"
    fi
    if [ -n "$ok" ]; then
      rm -f "$(getent passwd "$U" | cut -d: -f6)/.cache/acer-fallback"
      log "$msg"
    else
      log "gdctl falhou; layout intocado"
    fi
    ;;
  off)
    D="$(dp1_dir)" || exit 0
    echo off > "$D/force"; echo reset > "$D/edid_override"; echo 1 > "$D/trigger_hotplug"
    ;;
esac
