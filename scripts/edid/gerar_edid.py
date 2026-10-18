#!/usr/bin/env python3
"""Gera o EDID do "monitor virtual" do tablet (DP-1, 1920x1200@60 + 1920x1080@60).

Sem EDID, o amdgpu perde ~100 s tentando ler o conector DP-1 forçado no boot
(`No EDID found on connector: DP-1`), travando o udev da GPU. Com este arquivo
carregado via `drm.edid_firmware=DP-1:edid/tablet-1920x1200.bin` a leitura é instantânea.
Uso: gerar_edid.py [saida.bin]
"""
import sys


def dtd(clk10k, ha, hb, hfp, hsw, va, vb, vfp, vsw, wmm, hmm, flags):
    d = bytearray(18)
    d[0], d[1] = clk10k & 0xFF, clk10k >> 8
    d[2], d[3] = ha & 0xFF, hb & 0xFF
    d[4] = ((ha >> 8) << 4) | (hb >> 8)
    d[5], d[6] = va & 0xFF, vb & 0xFF
    d[7] = ((va >> 8) << 4) | (vb >> 8)
    d[8], d[9] = hfp & 0xFF, hsw & 0xFF
    d[10] = ((vfp & 0xF) << 4) | (vsw & 0xF)
    d[11] = ((hfp >> 8) << 6) | ((hsw >> 8) << 4) | ((vfp >> 4) << 2) | (vsw >> 4)
    d[12], d[13] = wmm & 0xFF, hmm & 0xFF
    d[14] = ((wmm >> 8) << 4) | (hmm >> 8)
    d[17] = flags
    return bytes(d)


def text(tag, s):
    return bytes([0, 0, 0, tag, 0]) + (s + chr(10)).encode().ljust(13, b" ")[:13]


def build():
    e = bytearray(128)
    e[0:8] = bytes([0, 255, 255, 255, 255, 255, 255, 0])
    m = ("J".encode()[0] - 64, "R".encode()[0] - 64, "V".encode()[0] - 64)
    word = (m[0] << 10) | (m[1] << 5) | m[2]
    e[8], e[9] = word >> 8, word & 0xFF
    e[10], e[11] = 0x01, 0x00
    e[12:16] = bytes([1, 0, 0, 0])
    e[16], e[17] = 1, 36
    e[18], e[19] = 1, 4
    e[20], e[21], e[22], e[23], e[24] = 0xA5, 52, 32, 120, 0x06
    e[25:35] = bytes([0xEE, 0x91, 0xA3, 0x54, 0x4C, 0x99, 0x26, 0x0F, 0x50, 0x54])
    e[35:38] = bytes(3)
    for i in range(8):
        e[38 + 2 * i], e[39 + 2 * i] = 1, 1
    e[54:72] = dtd(15400, 1920, 160, 48, 32, 1200, 35, 3, 6, 520, 325, 0x1A)  # CVT-RB
    e[72:90] = dtd(14850, 1920, 280, 88, 44, 1080, 45, 4, 5, 520, 325, 0x1E)  # CEA 1080p60
    e[90:108] = text(0xFC, "Tablet Jarvis")
    rng = bytearray([0, 0, 0, 0xFD, 0, 50, 75, 30, 80, 16, 0, 0x0A] + [0x20] * 6)
    e[108:126] = rng
    e[126] = 0
    e[127] = (-sum(e[:127])) & 0xFF
    return bytes(e)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "tablet-1920x1200.bin"
    data = build()
    assert len(data) == 128 and sum(data) % 256 == 0
    open(out, "wb").write(data)
    print(f"{out}: {len(data)} bytes, checksum ok")
