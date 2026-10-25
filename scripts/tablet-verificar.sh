#!/bin/bash
# Confere em segundos se o setup do tablet está inteiro. Só leitura. Saída: OK/FALHA por item; exit 1 se algo falhou.
S="$HOME/.var/app/dev.lizardbyte.app.Sunshine/config/sunshine"; bad=0
chk() { if eval "$2" >/dev/null 2>&1; then echo "OK     $1"; else echo "FALHA  $1"; bad=1; fi; }
chk "EDID do tablet em /lib/firmware (128 bytes, checksum 0)" '[ "$(wc -c < /lib/firmware/edid/jarvis-tablet.bin)" = 128 ] && [ "$(python3 -c "print(sum(open(\"/lib/firmware/edid/jarvis-tablet.bin\",\"rb\").read())%256)")" = 0 ]'
chk "serviço jarvis-dp1 habilitado" 'systemctl is-enabled jarvis-dp1'
chk "serviço jarvis-dp1 sem falha" '! systemctl is-failed jarvis-dp1'
chk "script instalado igual ao do repositório" 'cmp -s /usr/local/sbin/dp1-virtual.sh "$(dirname "$0")/dp1-virtual.sh"'
chk "GRUB sem video=DP-1 forçado" '! grep -q "video=DP-1" /proc/cmdline && ! grep -q "video=DP-1" /etc/default/grub'
chk "DP-1 conectado" '[ "$(cat /sys/class/drm/card*-DP-1/status)" = connected ]'
chk "DP-1 é a tela principal (1920x1200)" 'xrandr | grep -q "^DP-1 connected primary 1920x1200"'
chk "Sunshine rodando" 'pgrep -x sunshine'
chk "Sunshine com encoder e sem Fatal recente" 'grep -q "Found H.264 encoder" "$S/sunshine.log" && ! tail -n 40 "$S/sunshine.log" | grep -q "Fatal: Unable to find display"'
chk "áudio: audio_sink no sunshine.conf" 'grep -q "^audio_sink = sink-sunshine-stereo" "$S/sunshine.conf"'
chk "portal_token presente" '[ -s "$S/portal_token" ]'
chk "guardião do Sunshine rodando" 'pgrep -f "scripts/sunshine-guard.sh"'
chk "Jarvis no ar" 'curl -s -m3 localhost:8000/health | grep -q ok'
if [ -e "$HOME/.cache/acer-fallback" ]; then echo "AVISO  Acer está em modo reserva (tablet falhou); volta sozinho quando o tablet normalizar"; fi
chk "backup do tablet existe" 'ls "$HOME"/.local/share/jarvis-backup-tablet/*/sunshine.conf'
exit $bad
