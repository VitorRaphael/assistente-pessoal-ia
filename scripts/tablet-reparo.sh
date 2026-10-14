#!/usr/bin/env bash
# Repara a 2ª tela do tablet (Sunshine) SEM precisar de monitor, teclado ou mouse no PC.
# Chamado pelo Jarvis ("conserta o tablet") ou à mão. Só age se algo estiver quebrado (FORCAR=1 reinicia mesmo assim).
# Sempre grava um diagnóstico em data/diagnostico/ para o Claude do PC ler depois (o Jarvis mostra o comando; nada é executado sozinho).
# Saída (chave=valor, última parte): resultado=ok|reparado|falhou  relatorio=<arquivo>  causa=<resumo>
# Nunca apaga o portal_token do Sunshine (um token novo abre diálogo na tela principal, que é o tablet) e nunca mexe em layout de tela.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP=dev.lizardbyte.app.Sunshine
SLOG="$HOME/.var/app/$APP/config/sunshine/sunshine.log"
GLOG="$HOME/.cache/sunshine-guard.log"
D="$ROOT/data/diagnostico"; mkdir -p "$D"
OUT="$D/tablet-$(date +%Y%m%d-%H%M%S).md"

# O serviço do Jarvis não tem as variáveis da sessão gráfica: completa o que faltar.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
export DBUS_SESSION_BUS_ADDRESS="${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/bus}"
export WAYLAND_DISPLAY="${WAYLAND_DISPLAY:-wayland-0}"
export DISPLAY="${DISPLAY:-:0}"
if [[ -z "${XAUTHORITY:-}" ]]; then XAUTHORITY="$(ls -t "$XDG_RUNTIME_DIR"/.mutter-Xwaylandauth.* 2>/dev/null | head -n1)"; [[ -n "$XAUTHORITY" ]] && export XAUTHORITY; fi

healthy() {
  pgrep -x sunshine >/dev/null \
    && tail -n 300 "$SLOG" 2>/dev/null | grep -q 'Found H.264 encoder' \
    && ! tail -n 6 "$SLOG" 2>/dev/null | grep -qE 'Main loop has exited|CreateSession failed|Fatal'
}
# casamento exato: só o bash que executa o guardião (um `pgrep -f` solto pegaria qualquer comando que cite o nome do script)
GUARD_RE='^(/bin/|/usr/bin/)?bash (.*/)?sunshine-guard\.sh$|^(.*/)?scripts/sunshine-guard\.sh$'
guard_up() { pgrep -f "$GUARD_RE" >/dev/null; }
inhibited() { journalctl --user --since "-3min" --no-pager 2>/dev/null | grep -q 'Session creation inhibited'; }
cause() {  # resumo curto da causa, medido ANTES de mexer em qualquer coisa (o GNOME vem primeiro: com o guardião em ciclo de reinício o processo some e mascarava a causa real)
  if inhibited; then echo "GNOME recusou a sessão de captura (Session creation inhibited)"
  elif ! pgrep -x sunshine >/dev/null; then echo "processo do Sunshine não estava rodando"
  elif tail -n 40 "$SLOG" 2>/dev/null | grep -q 'CreateSession failed'; then echo "portal de captura recusou a sessão (CreateSession failed)"
  elif ! xrandr 2>/dev/null | grep -q '^DP-1 connected'; then echo "monitor virtual DP-1 ausente"
  else echo "sem causa clara no log"; fi
}
# Causa confirmada em 14/10 (reproduzida de propósito): com o protetor de tela do GNOME ATIVO (mesmo sem senha: lock-enabled=false, LockedHint=no) ele recusa a sessão de captura; ao desativar o protetor, volta.
SS_CALL=(gdbus call --session --dest org.gnome.ScreenSaver --object-path /org/gnome/ScreenSaver --method)
shield_active() { [[ "$("${SS_CALL[@]}" org.gnome.ScreenSaver.GetActive 2>/dev/null)" == *true* ]]; }
shield_off() {
  shield_active || return 1
  "${SS_CALL[@]}" org.gnome.ScreenSaver.SetActive false >/dev/null 2>&1
  for _ in 1 2 3 4 5 6 7 8; do sleep 1; shield_active || return 0; done
  return 1
}
# O GNOME só volta a aceitar a sessão de captura depois de uma mudança na configuração das telas (hotplug; visto em 13 e 14/10).
# Sem monitor real, provoca essa mudança reaplicando o DP-1 com outra escala por um instante e voltando à original.
kick_display() {
  command -v gdctl >/dev/null || return 1
  gdctl() { env PATH=/usr/bin:/bin /usr/bin/gdctl "$@"; }   # o venv do Jarvis esconde o python3 do sistema (módulo gi)
  local info mode scale
  info="$(gdctl show 2>/dev/null)"
  mode="$(grep -A1 'Current mode' <<<"$info" | grep -oE '[0-9]+x[0-9]+@[0-9.]+' | head -n1)"
  scale="$(grep -oE 'Scale: [0-9.]+' <<<"$info" | head -n1 | cut -d' ' -f2)"
  [[ -n "$mode" && -n "$scale" ]] || return 1
  local tmp=1.0; [[ "$scale" == "1.0" || "$scale" == "1" ]] && tmp=1.25
  gdctl set --logical-monitor --primary --monitor DP-1 --mode "$mode" --scale "$tmp" >/dev/null 2>&1 || return 1
  sleep 3
  gdctl set --logical-monitor --primary --monitor DP-1 --mode "$mode" --scale "$scale" >/dev/null 2>&1
}

BEFORE=ok; healthy || BEFORE=quebrado
WHY="-"; [[ "$BEFORE" == quebrado ]] && WHY="$(cause)"
ACTION="nenhuma (já estava saudável)"
if [[ "$BEFORE" == quebrado || -n "${FORCAR:-}" ]]; then
  ACTION="guardião reiniciado (Sunshine reiniciado do zero)"
  if [[ "$WHY" == GNOME* ]]; then
    if shield_off; then ACTION="protetor de tela do GNOME desativado; $ACTION"
    elif kick_display; then ACTION="telas reaplicadas (DP-1) para destravar o GNOME; $ACTION"; else ACTION="reaplicar as telas falhou; $ACTION"; fi
    sleep 2
  fi
  pkill -f "$GUARD_RE" 2>/dev/null; sleep 1
  flatpak kill "$APP" 2>/dev/null; sleep 2
  nohup setsid "$ROOT/scripts/sunshine-guard.sh" >/dev/null 2>&1 &
  for _ in $(seq 1 30); do sleep 4; healthy && break; done   # até 2 min
fi
guard_up || { nohup setsid "$ROOT/scripts/sunshine-guard.sh" >/dev/null 2>&1 & ACTION="$ACTION; guardião religado"; }

AFTER=falhou; healthy && AFTER=ok
if [[ "$AFTER" == ok ]]; then RES=$([[ "$BEFORE" == ok ]] && echo ok || echo reparado); else RES=falhou; fi

{
  echo "# Diagnóstico do tablet — $(date '+%F %T')"
  echo "- antes: $BEFORE | depois: $AFTER | resultado: $RES"
  echo "- causa provável: $WHY"
  echo "- ação: $ACTION"
  echo; echo "## Telas (xrandr)"; xrandr 2>&1 | grep -E '^(Screen|HDMI|DP|eDP)'
  echo; echo "## Processos"; pgrep -af 'sunshine' | cut -c1-120
  echo; echo "## Protetor de tela (GetActive)"; "${SS_CALL[@]}" org.gnome.ScreenSaver.GetActive 2>&1
  echo; echo "## Sessão"; loginctl show-session "$(loginctl 2>/dev/null | awk -v u="$USER" '$0 ~ u {print $1; exit}')" -p LockedHint -p IdleHint -p Active 2>&1
  echo; echo "## Guardião (últimas 15)"; tail -n 15 "$GLOG" 2>&1
  echo; echo "## Sunshine (últimas 40)"; tail -n 40 "$SLOG" 2>&1 | cut -c1-220
  echo; echo "## Portais/GNOME (últimos 30 min)"
  journalctl --user --since "-30min" --no-pager 2>/dev/null | grep -iE 'portal|remote desktop|screen cast|inhibit|sunshine' | cut -c1-220 | tail -n 20
  echo; echo "## Boot-check (últimas 15)"; tail -n 15 "$HOME/.cache/boot-check.log" 2>&1
} > "$OUT" 2>&1

ls -1t "$D"/tablet-*.md 2>/dev/null | tail -n +21 | xargs -r rm -f   # guarda só os 20 mais recentes
echo "resultado=$RES"
echo "relatorio=$OUT"
echo "causa=$WHY"
