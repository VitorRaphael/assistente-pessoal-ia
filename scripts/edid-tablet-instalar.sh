#!/bin/bash
# Instala o EDID virtual do DP-1 (tablet) em /lib/firmware/edid e no initramfs.
# NAO muda o GRUB: o teste é feito pela tecla 'e' no menu (temporário).
set -e
cd "$(dirname "$0")/.."
sudo install -D -m 644 data/edid/jarvis-tablet-1920x1200.bin /lib/firmware/edid/jarvis-tablet.bin
# Este sistema usa dracut (initramfs-tools é ignorado).
sudo rm -f /etc/initramfs-tools/hooks/jarvis-edid
echo 'install_items+=" /lib/firmware/edid/jarvis-tablet.bin "' | sudo tee /etc/dracut.conf.d/jarvis-edid.conf >/dev/null
sudo dracut -f --kver "$(uname -r)" 2>&1 | tail -5
echo "--- conferindo:"
sudo lsinitrd /boot/initrd.img-"$(uname -r)" | grep -i edid || echo "NAO ENTROU NO INITRAMFS"
