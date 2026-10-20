#!/usr/bin/env bash
# Religa o Ubuntu Dock quando o monitor muda (ligar/desligar/trocar de entrada). O monitor desta máquina (DP-1) não entrega EDID ao
# ligar; o GNOME fica um instante com 0 telas e o dock volta sem a barreira de mouse da borda esquerda. Rodar como serviço de usuário.
EXT=ubuntu-dock@ubuntu.com
gdbus monitor --session --dest org.gnome.Mutter.DisplayConfig --object-path /org/gnome/Mutter/DisplayConfig |
while read -r _; do
  # junta a rajada de eventos: espera 4 s sem novidade antes de religar (a negociação do monitor leva ~15 s)
  while read -r -t 4 _; do :; done
  gnome-extensions disable "$EXT" 2>/dev/null; sleep 1; gnome-extensions enable "$EXT" 2>/dev/null
  logger -t dock-reparo "dock religado após mudança de monitor"
done
