"""scripts/vr_sandbox.sh com um `adb` falso (estado em arquivo): o rollback só remove o que o deploy instalou."""
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "vr_sandbox.sh"

FAKE_ADB = r"""#!/bin/bash
S="$FAKE_STATE"; touch "$S/pkgs"
case "$1" in
  devices) echo "List of devices attached"; [ -f "$S/off" ] || echo "QUEST123	${FAKE_DEV_STATE:-device}";;
  shell) sed 's/^/package:/' "$S/pkgs";;
  install) n=$(basename "$2" .apk)
    [ "$n" = "ruim" ] && { echo Failure; exit 1; }
    grep -qx "com.$n" "$S/pkgs" && { echo "Failure [ALREADY_EXISTS]"; exit 1; }
    echo "com.$n" >> "$S/pkgs"; echo Success;;
  uninstall) grep -vx "$2" "$S/pkgs" > "$S/p2"; mv "$S/p2" "$S/pkgs"; echo Success;;
esac
"""


@pytest.fixture
def env(tmp_path):
    (tmp_path / "bin").mkdir()
    adb = tmp_path / "bin" / "adb"
    adb.write_text(FAKE_ADB)
    adb.chmod(0o755)
    (tmp_path / "apks").mkdir()
    (tmp_path / "pkgs").write_text("com.dono.jogo\n")
    e = dict(os.environ, ADB=str(adb), FAKE_STATE=str(tmp_path), VR_APK_DIR=str(tmp_path / "apks"),
             VR_STATE_DIR=str(tmp_path / "estado"))
    return tmp_path, e


def run(e, *args):
    return subprocess.run([str(SCRIPT), *args], env=e, capture_output=True, text=True)


def apk(tmp, *nomes):
    for n in nomes:
        (tmp / "apks" / f"{n}.apk").write_text("x")


def test_deploy_e_rollback_deixam_o_visor_igual(env):
    tmp, e = env
    apk(tmp, "moonlight", "artemis")
    r = run(e, "deploy")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "com.moonlight" in (tmp / "pkgs").read_text()
    r = run(e, "rollback")
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp / "pkgs").read_text() == "com.dono.jogo\n"
    assert not (tmp / "estado" / "instalados.txt").exists()


def test_nao_sobrescreve_nem_remove_app_do_dono(env):
    tmp, e = env
    (tmp / "pkgs").write_text("com.dono.jogo\ncom.moonlight\n")
    apk(tmp, "moonlight", "artemis")
    r = run(e, "deploy")
    assert r.returncode == 1  # moonlight recusado
    assert run(e, "rollback").returncode == 0
    assert "com.moonlight" in (tmp / "pkgs").read_text()
    assert "com.artemis" not in (tmp / "pkgs").read_text()


def test_recusa_sem_aparelho_unauthorized_e_sem_apk(env):
    tmp, e = env
    apk(tmp, "moonlight")
    (tmp / "off").write_text("")
    assert "nenhum aparelho" in run(e, "deploy").stderr
    (tmp / "off").unlink()
    assert "unauthorized" in run(dict(e, FAKE_DEV_STATE="unauthorized"), "deploy").stderr
    (tmp / "apks" / "moonlight.apk").unlink()
    assert "nenhum .apk" in run(e, "deploy").stderr


def test_rollback_sem_registro_nao_remove_nada(env):
    tmp, e = env
    r = run(e, "rollback")
    assert r.returncode == 1 and "nada a desfazer" in r.stderr
    assert (tmp / "pkgs").read_text() == "com.dono.jogo\n"


def test_segundo_deploy_exige_rollback(env):
    tmp, e = env
    apk(tmp, "moonlight")
    assert run(e, "deploy").returncode == 0
    assert "rollback" in run(e, "deploy").stderr
