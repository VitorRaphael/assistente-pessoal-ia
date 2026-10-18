"""Política "na tomada o notebook nunca suspende" (scripts/sexta-feira): precisa sobreviver ao ciclo ativar/desativar da
Sexta Feira, que salva e restaura as mesmas chaves do GNOME. Usa um `gsettings` falso (arquivo de chave=valor)."""
import os
import stat
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "sexta-feira"
AC = "sleep-inactive-ac-type"

FAKE = """#!/usr/bin/env bash
db="$FAKE_DB"
case "$1" in
  get) grep -F "$2 $3 " "$db" | head -1 | sed "s|^$2 $3 ||" ;;
  set) grep -v -F "$2 $3 " "$db" > "$db.new" || true; echo "$2 $3 $4" >> "$db.new"; mv "$db.new" "$db" ;;
esac
"""


@pytest.fixture
def env(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "gsettings"
    fake.write_text(FAKE)
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    db = tmp_path / "db"
    db.write_text(
        "org.gnome.desktop.session idle-delay uint32 300\n"
        "org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type 'suspend'\n"
        "org.gnome.settings-daemon.plugins.power sleep-inactive-battery-type 'suspend'\n"
    )
    e = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_DB": str(db), "XDG_CACHE_HOME": str(tmp_path / "cache"),
         "XDG_CONFIG_HOME": str(tmp_path / "cfg"), "HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path / "run")}
    (tmp_path / "run").mkdir()

    def run(*args):
        r = subprocess.run([str(SCRIPT), *args], capture_output=True, text=True, env=e, timeout=30)
        return r.returncode, (r.stdout + r.stderr).strip()

    def value(key):
        for line in db.read_text().splitlines():
            if f" {key} " in line:
                return line.split(" ", 2)[2]
    return run, value


def test_politica_sobrevive_ao_ciclo_da_sexta_feira(env):
    run, value = env
    assert run("screen", "awake", "on")[0] == 0           # Sexta Feira guarda 'suspend' e põe 'nothing'
    code, out = run("screen", "policy", "on")
    assert code == 0 and "nunca suspende" in out
    assert run("screen", "awake", "off")[0] == 0          # sem a política, voltaria para 'suspend'
    assert value(AC) == "'nothing'"
    assert value("sleep-inactive-battery-type") == "'suspend'"   # bateria não muda
    assert value("idle-delay") == "uint32 300"


def test_desligar_a_politica_devolve_o_valor_original(env):
    run, value = env
    run("screen", "policy", "on")
    assert value(AC) == "'nothing'"
    code, out = run("screen", "policy", "off")
    assert code == 0 and "'suspend'" in out
    assert value(AC) == "'suspend'"


def test_desligar_com_a_sexta_feira_ativa_so_devolve_na_desativacao(env):
    run, value = env
    run("screen", "awake", "on")
    run("screen", "policy", "on")
    run("screen", "policy", "off")
    assert value(AC) == "'nothing'"                       # ainda ativa: continua sem suspender
    run("screen", "awake", "off")
    assert value(AC) == "'suspend'"                       # ao desativar volta ao original


def test_status_e_argumento_invalido(env):
    run, _ = env
    assert "desligada" in run("screen", "policy", "status")[1]
    run("screen", "policy", "on")
    assert "ligada" in run("screen", "policy", "status")[1]
    assert run("screen", "policy", "xyz")[0] != 0
