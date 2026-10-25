"""Rede de proteção do setup do tablet: scripts com sintaxe válida e a regra de ouro do DP-1 (nunca tirar o Acer sem confirmar)."""
import subprocess
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
NAMES = ["dp1-virtual.sh", "dp1-virtual-instalar.sh", "sunshine-guard.sh", "tablet-backup.sh", "tablet-verificar.sh"]


def test_sintaxe_bash():
    for name in NAMES:
        r = subprocess.run(["bash", "-n", str(SCRIPTS / name)], capture_output=True, text=True)
        assert r.returncode == 0, f"{name}: {r.stderr}"


def test_layout_so_tablet_depois_de_confirmar_dp1():
    s = (SCRIPTS / "dp1-virtual.sh").read_text()
    assert s.index('"$(dp1_status)" = connected') < s.index("gdctl set --persistent")
    assert "Monitor DP-1" in s  # espera o GNOME listar o DP-1 antes do gdctl
    assert "desfazendo e deixando o Acer" in s  # falha => reverte e não apaga o Acer


def test_guardiao_mantem_acer_a_esquerda_do_tablet():
    s = (SCRIPTS / "sunshine-guard.sh").read_text()
    assert "acer_on" in s and "acer_off() { return 0; }" in s and "--right-of HDMI-1" in s


def test_servico_tem_limite_de_tentativas():
    s = (SCRIPTS / "jarvis-dp1.service").read_text()
    assert "StartLimitBurst" in s and "Restart=on-failure" in s
