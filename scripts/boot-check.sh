#!/usr/bin/env bash
# Verificador de pós-boot do PC (autostart no login gráfico). Confere em ordem, conserta o que é seguro e avisa o resto:
#   ollama, openrgb e jarvis (serviços de usuário) -> API do Jarvis -> OpenRGB (6742) -> telas (DP-1 do tablet) -> Sunshine.
# Só usa `systemctl --user` (sem sudo). Nunca apaga token do portal nem mexe em layout de tela: layout só é conferido.
# Log: ~/.cache/boot-check.log. Se algo continuar errado ao fim, manda notify-send (resumo).
LOG="$HOME/.cache/boot-check.log"; mkdir -p "$(dirname "$LOG")"
say() { echo "$(date '+%F %T') $*" >> "$LOG"; }
exec 9>"$HOME/.cache/boot-check.lock"; flock -n 9 || exit 0
PROBLEMS=()

say "=== boot-check iniciado ==="
sleep 20   # deixa o login gráfico e a rede assentarem

ensure_unit() {  # $1 = unidade de usuário; sobe se estiver parada
  local u="$1"
  systemctl --user is-active --quiet "$u" && { say "ok: $u ativo"; return 0; }
  say "$u parado; iniciando"; systemctl --user start "$u"; sleep 5
  systemctl --user is-active --quiet "$u" && { say "ok: $u recuperado"; return 0; }
  PROBLEMS+=("$u não sobe"); return 1
}
ensure_unit ollama
ensure_unit openrgb
ensure_unit jarvis

# API do Jarvis (até 90 s); se não responder, reinicia uma vez
health() { curl -fsS -m 3 http://127.0.0.1:8000/health >/dev/null 2>&1; }
for _ in $(seq 1 30); do health && break; sleep 3; done
if ! health; then
  say "Jarvis não respondeu ao /health; reiniciando o serviço"
  systemctl --user restart jarvis; sleep 10
  for _ in $(seq 1 20); do health && break; sleep 3; done
fi
health && say "ok: /health responde" || PROBLEMS+=("Jarvis sem resposta em :8000")

# OpenRGB (luz da RAM): servidor em 6742; o socket antigo pode atrasar o bind após reinício
if ! timeout 3 bash -c 'echo > /dev/tcp/127.0.0.1/6742' 2>/dev/null; then
  say "OpenRGB sem porta 6742; reiniciando e esperando"
  systemctl --user restart openrgb
  for _ in $(seq 1 40); do timeout 3 bash -c 'echo > /dev/tcp/127.0.0.1/6742' 2>/dev/null && break; sleep 3; done
fi
timeout 3 bash -c 'echo > /dev/tcp/127.0.0.1/6742' 2>/dev/null && say "ok: OpenRGB em 6742" || PROBLEMS+=("OpenRGB sem porta 6742 (luz da RAM)")

# Telas: o DP-1 (tablet virtual) precisa existir e ser a principal; só confere (monitor real pode estar com outro PC)
if xrandr 2>/dev/null | grep -q '^DP-1 connected primary'; then say "ok: DP-1 principal"
else PROBLEMS+=("DP-1 (tablet) não é a tela principal: confira ~/.config/monitors.xml"); fi

# Sunshine: o guardião cuida; aqui confere que o guardião E o processo estão vivos e que há encoder.
# Se o guardião não estiver rodando, sobe (ele tem trava: só existe um).
SLOG="$HOME/.var/app/dev.lizardbyte.app.Sunshine/config/sunshine/sunshine.log"
pgrep -f 'scripts/sunshine-guard.sh' >/dev/null || {
  say "guardião do Sunshine não está rodando; iniciando"
  nohup setsid "$HOME/Projeto Jarvis/scripts/sunshine-guard.sh" >/dev/null 2>&1 &
}
sun_ok() { pgrep -x sunshine >/dev/null && tail -n 200 "$SLOG" 2>/dev/null | grep -q 'Found H.264 encoder' \
  && ! tail -n 5 "$SLOG" 2>/dev/null | grep -q 'Main loop has exited'; }
for _ in $(seq 1 30); do sun_ok && break; sleep 4; done
pgrep -f 'scripts/sunshine-guard.sh' >/dev/null || PROBLEMS+=("guardião do Sunshine não roda")
sun_ok && say "ok: Sunshine vivo com encoder" || PROBLEMS+=("Sunshine sem captura (veja ~/.cache/sunshine-guard.log)")

if ((${#PROBLEMS[@]})); then
  say "PROBLEMAS: ${PROBLEMS[*]}"
  notify-send -u critical "Jarvis: pós-boot com problemas" "$(printf '%s\n' "${PROBLEMS[@]}")" 2>/dev/null
else say "tudo certo"; fi
