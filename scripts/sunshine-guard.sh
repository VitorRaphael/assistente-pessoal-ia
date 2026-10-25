#!/usr/bin/env bash
# Guardião do Sunshine (2ª tela do tablet). Roda no login gráfico (autostart).
# Sobe o Sunshine só quando o DP-1 existe e confere o log: se a captura falhar
# (portal sem streams / sem encoder), reinicia com espera crescente. Depois do
# primeiro sucesso, vigia a cada 30 s e reinicia se o processo morrer ou o
# log disser Fatal. NUNCA apaga o portal_token (um token novo abre diálogo na
# tela principal, que é o tablet): se esgotar as tentativas, avisa o usuário.
APP=dev.lizardbyte.app.Sunshine
LOG="$HOME/.var/app/$APP/config/sunshine/sunshine.log"
GUARD_LOG="$HOME/.cache/sunshine-guard.log"
mkdir -p "$(dirname "$GUARD_LOG")"
say() { echo "$(date '+%F %T') $*" >> "$GUARD_LOG"; }

# um guardião só
exec 9>"$HOME/.cache/sunshine-guard.lock"; flock -n 9 || exit 0

# O protetor de tela do GNOME ativo (tela apagou por inatividade: idle-delay normal = 300 s, volta quando a Sexta Feira sai) faz o GNOME
# recusar a sessão de captura ("Session creation inhibited"). Desativa-o antes de reiniciar o Sunshine.
shield_off() {
  local ss=(gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver --method)
  [[ "$("${ss[@]}" org.gnome.ScreenSaver.GetActive 2>/dev/null)" == *true* ]] || return 1
  "${ss[@]}" org.gnome.ScreenSaver.SetActive false >/dev/null 2>&1
  sleep 4; say "protetor de tela do GNOME desativado (bloqueava a captura)"
}
dp1_ready() { xrandr 2>/dev/null | grep -q '^DP-1 connected'; }
running()   { pgrep -x sunshine >/dev/null; }
healthy()   { running && grep -q 'Found H.264 encoder' "$LOG" 2>/dev/null \
              && ! tail -n 40 "$LOG" | grep -q 'Fatal: Unable to find display'; }
# Acer (HDMI-1) = reserva: fora do setup normal (só o tablet), entra no lugar do tablet quando a captura falha.
# Flag em ~/.cache/acer-fallback marca que FOMOS nós que ligamos; o layout volta a só-tablet quando a captura
# se mantém saudável por ~90 s E o Acer ficou ligado pelo menos 5 min (evita vai-e-volta).
FALLBACK="$HOME/.cache/acer-fallback"
gd() { env PATH=/usr/bin:/bin timeout 20 /usr/bin/gdctl "$@" >/dev/null 2>&1; }
acer_active() { xrandr 2>/dev/null | grep -qE '^HDMI-1 connected (primary )?[0-9]+x'; }
acer_on() {
  acer_active && return 0
  xrandr 2>/dev/null | grep -q '^HDMI-1 connected' || { say "reserva: HDMI-1 não está conectado; sem Acer para ligar"; return 1; }
  if dp1_ready; then
    gd set --logical-monitor --primary --monitor HDMI-1 --x 0 --y 0 --logical-monitor --monitor DP-1 --right-of HDMI-1
  else
    gd set --logical-monitor --primary --monitor HDMI-1 --x 0 --y 0
  fi && { touch "$FALLBACK"; say "reserva: monitor Acer ligado no lugar do tablet"; } \
    || say "reserva: gdctl falhou ao ligar o Acer"
}
acer_off() {
  [ -e "$FALLBACK" ] || return 0
  [ $(( $(date +%s) - $(stat -c %Y "$FALLBACK") )) -ge 300 ] || return 0
  dp1_ready || return 0   # sem tablet, o Acer continua sendo a única tela
  gd set --logical-monitor --primary --monitor DP-1 --mode 1920x1200@59.950 --x 0 --y 0 \
    && { rm -f "$FALLBACK"; say "tablet de volta: monitor Acer fora do setup"; } \
    || say "reserva: gdctl falhou ao tirar o Acer (segue ligado)"
}
start_sun() {
  flatpak kill "$APP" 2>/dev/null; sleep 3
  : > /dev/null
  nohup flatpak run "$APP" >/dev/null 2>&1 &
  for _ in $(seq 1 12); do sleep 5; healthy && return 0
    tail -n 40 "$LOG" 2>/dev/null | grep -q 'Fatal: Unable to find display' && return 1; done
  return 1
}

# espera o DP-1 (até 3 min)
for _ in $(seq 1 90); do dp1_ready && break; sleep 2; done
dp1_ready || say "DP-1 não apareceu em 3 min; tentando mesmo assim"

wait=10; tries=0; ok_streak=0
while true; do
  if healthy; then wait=10; tries=0; ok_streak=$((ok_streak+1)); [ "$ok_streak" -ge 3 ] && acer_off; sleep 30; continue; fi
  ok_streak=0
  tries=$((tries+1)); [ "$tries" -ge 4 ] && acer_on; say "Sunshine sem captura (tentativa $tries); reiniciando"; shield_off
  if start_sun; then say "Sunshine ok"; continue; fi
  if [ "$tries" -ge 6 ] && [ $((tries % 6)) -eq 0 ]; then
    notify-send -u critical "Sunshine sem captura" "Tablet sem imagem. Veja ~/.cache/sunshine-guard.log (pode precisar aprovar o portal)." 2>/dev/null
    say "esgotou $tries tentativas; avisei o usuário"
  fi
  sleep "$wait"; [ "$wait" -lt 120 ] && wait=$((wait*2))
done
