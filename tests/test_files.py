import os
import asyncio
import base64
import subprocess
from pathlib import Path

import pytest

from app.services.skills.base import SkillError
from app.services.skills.files import b64url, device_name, files

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "sexta-feira"


def run(*args, home):
    return subprocess.run([str(SCRIPT), "files", *args], capture_output=True, text=True, env={"HOME": str(home), "PATH": "/usr/bin:/bin"})


@pytest.fixture
def home(tmp_path):
    (tmp_path / "Documentos").mkdir()
    (tmp_path / "Documentos" / "notas.txt").write_text("olá mundo\n")
    (tmp_path / "Documentos" / "foto.bin").write_bytes(b"\x00\x01\x02")
    (tmp_path / ".ssh").mkdir()
    (tmp_path / ".ssh" / "id_ed25519").write_text("SEGREDO")
    (tmp_path / "Documentos" / ".env").write_text("TOKEN=1")
    (tmp_path / "Documentos" / "senhas.txt").write_text("x")
    return tmp_path


def test_b64url_ida_e_volta():
    raw = "~/Documentos/ação café.txt"
    assert base64.urlsafe_b64decode(b64url(raw) + "==").decode() == raw
    assert "=" not in b64url(raw) and " " not in b64url(raw)


def test_device_name():
    assert device_name("Notebook") == "notebook" and device_name("computador") == "pc"
    with pytest.raises(SkillError):
        device_name("geladeira")


def test_lista_le_e_busca(home):
    assert "f " in run("list", b64url("~/Documentos"), home=home).stdout
    assert run("read", b64url("~/Documentos/notas.txt"), home=home).stdout.strip() == "olá mundo"
    assert "notas.txt" in run("search", b64url("~"), b64url("notas"), home=home).stdout


@pytest.mark.parametrize("path", ["/etc/passwd", "~/.ssh/id_ed25519", "~/../../etc/passwd", "~/Documentos/.env", "~/Documentos/senhas.txt"])
def test_nunca_le_fora_de_home_nem_segredos(home, path):
    r = run("read", b64url(path), home=home)
    assert r.returncode != 0 and "SEGREDO" not in r.stdout + r.stderr and "TOKEN" not in r.stdout


def test_lista_esconde_segredos(home):
    out = run("list", b64url("~/Documentos"), home=home).stdout
    assert "notas.txt" in out and ".env" not in out and "senhas" not in out


def test_binario_e_argumento_malformado(home):
    assert run("read", b64url("~/Documentos/foto.bin"), home=home).returncode != 0
    assert run("read", "a;id", home=home).returncode != 0
    assert run("read", "$(id)", home=home).returncode != 0


def test_busca_nao_executa_o_termo(home):
    marca = Path(f"/tmp/pwn_jarvis_{os.getpid()}")   # nome único: um arquivo antigo não causa falso negativo (o termo tem limite de tamanho)
    marca.unlink(missing_ok=True)
    r = run("search", b64url("~"), b64url(f"$(touch {marca})"), home=home)
    assert not marca.exists() and "nada encontrado" in r.stdout


def test_servico_valida_entradas():
    for bad in ("", "a\nb", "x" * 500):
        with pytest.raises(SkillError):
            asyncio.run(files.read("pc", bad))
