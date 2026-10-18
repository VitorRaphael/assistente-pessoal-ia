#!/usr/bin/env bash
# Aplica a correção dos hubs raiz USB do controlador A520 (0000:01:00.0): usb1 e usb2 passam a ficar sempre ativos
# (power/control=on), o que acaba com o laço de "tentar suspender / ser interrompido" (~380 mil trocas de contexto/s).
#
#   sudo bash usb_fix_apply.sh            -> aplica AGORA (vale até o próximo boot) e mede
#   sudo bash usb_fix_apply.sh --persist  -> além disso, grava /etc/udev/rules.d/99-jarvis-usb-roothub.rules (vale em todo boot)
#   sudo bash usb_fix_apply.sh --undo     -> volta tudo ao normal (power/control=auto e apaga a regra)
#
# Efeito colateral: nenhum relevante num desktop (os hubs raiz deixam de economizar uma fração de watt).
set -u
RULE=/etc/udev/rules.d/99-jarvis-usb-roothub.rules
MEAS="$(dirname "$(readlink -f "$0")")/medir-trocas.py"
HUBS="usb1 usb2"
verify() {  # confirma que o PCI 01:00.0 é mesmo o pai desses hubs (não mexe em outro controlador por engano)
  for u in $HUBS; do readlink -f /sys/bus/usb/devices/$u | grep -q "0000:01:00.0" || { echo "ERRO: $u não é do controlador 0000:01:00.0; nada alterado"; exit 1; }; done
}

if [ "${1:-}" = "--undo" ]; then
  rm -f "$RULE"; udevadm control --reload 2>/dev/null
  for u in $HUBS; do echo auto > /sys/bus/usb/devices/$u/power/control; done
  echo "desfeito: regra removida e hubs em 'auto'"; exit 0
fi

verify
echo "antes:  $(python3 "$MEAS")   (usb1=$(cat /sys/bus/usb/devices/usb1/power/control) usb2=$(cat /sys/bus/usb/devices/usb2/power/control))"
for u in $HUBS; do echo on > /sys/bus/usb/devices/$u/power/control; done
sleep 4
echo "depois: $(python3 "$MEAS")   (usb1=$(cat /sys/bus/usb/devices/usb1/power/control) usb2=$(cat /sys/bus/usb/devices/usb2/power/control))"

if [ "${1:-}" = "--persist" ]; then
  cat > "$RULE" <<'EOF'
# Jarvis: hubs raiz do controlador USB A520 (0000:01:00.0) ficavam tentando suspender em laço (~380 mil trocas de contexto/s).
# Mantê-los sempre ativos elimina o laço. Para desfazer: apague este arquivo (ou: sudo bash usb_fix_apply.sh --undo).
ACTION=="add", SUBSYSTEM=="usb", ATTR{idVendor}=="1d6b", KERNELS=="0000:01:00.0", ATTR{power/control}="on"
EOF
  udevadm control --reload 2>/dev/null
  echo "regra gravada em $RULE (vale a partir do próximo boot)"
fi
