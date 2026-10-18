"""`network powersave` e `power report` do script restrito, com nmcli/iw falsos (nada toca o Wi-Fi real)."""
import os
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sexta-feira"

NMCLI = """#!/usr/bin/env bash
db="$FAKE_NM"
args="$*"
case "$args" in
  "-t -f NAME,TYPE connection show --active") echo "CasaWiFi:802-11-wireless"; echo "Cabo:802-3-ethernet" ;;
  "-t -f DEVICE,TYPE dev") echo "wlan0:wifi"; echo "enx1:ethernet" ;;
  "-g 802-11-wireless.powersave connection show CasaWiFi") cat "$db" ;;
  "connection modify CasaWiFi 802-11-wireless.powersave "*) echo "${args##* }" > "$db" ;;
  "device reapply wlan0") exit 0 ;;
  *) echo "nmcli falso: comando inesperado: $args" >&2; exit 9 ;;
esac
"""
IW = """#!/usr/bin/env bash
echo "Power save: on"
"""


@pytest.fixture
def run(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("nmcli", NMCLI), ("iw", IW)):
        f = bin_dir / name
        f.write_text(body)
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
    db = tmp_path / "nm"
    db.write_text("0\n")
    (tmp_path / "run").mkdir()
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_NM": str(db), "XDG_CACHE_HOME": str(tmp_path / "c"),
           "HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path / "run")}

    def go(*args):
        r = subprocess.run([str(SCRIPT), *args], capture_output=True, text=True, env=env, timeout=30)
        return r.returncode, (r.stdout + r.stderr).strip()
    go.db = db
    return go


def test_status_mostra_conexao_e_valor(run):
    code, out = run("network", "powersave", "status")
    assert code == 0 and "CasaWiFi" in out and "wlan0" in out and "powersave(nm)=0" in out


def test_off_grava_2_e_on_grava_3_e_default_volta_a_0(run):
    assert run("network", "powersave", "off")[0] == 0 and run.db.read_text().strip() == "2"
    assert run("network", "powersave", "on")[0] == 0 and run.db.read_text().strip() == "3"
    code, out = run("network", "powersave", "default")
    assert code == 0 and run.db.read_text().strip() == "0" and "reconectar" in out


def test_argumento_invalido_e_recusado(run):
    code, out = run("network", "powersave", "talvez")
    assert code == 2 and "não permitida" in out  # a lista fixa de ações barra qualquer subação desconhecida


def test_power_report_nao_aborta_sem_tampa(run):
    code, out = run("power", "report")
    assert code == 0 and "tampa=" in out and "logind" in out
