"""Primeiro uso real do tier SENSITIVE: criar/apagar arquivo, notificar, abrir app. Script real em HOME temporário."""
import asyncio

import pytest

from app.services.skills import files as files_mod
from app.services.skills.base import SkillError
from app.services.skills.files import b64url, files
from app.services.tools import build_default_registry
from tests.test_files import SCRIPT, run  # noqa: F401  (run usa o script real)


def sf(home, *args):
    import subprocess
    return subprocess.run([str(SCRIPT), *args], capture_output=True, text=True, env={"HOME": str(home), "PATH": "/usr/bin:/bin"})


def test_script_cria_na_caixa_e_nunca_sobrescreve(tmp_path):
    r = sf(tmp_path, "files", "write", b64url("nota.txt"), b64url("olá"))
    assert r.returncode == 0 and (tmp_path / "Jarvis" / "nota.txt").read_text() == "olá\n"
    again = sf(tmp_path, "files", "write", b64url("nota.txt"), b64url("outro"))
    assert again.returncode != 0 and "não sobrescrevo" in again.stderr
    assert (tmp_path / "Jarvis" / "nota.txt").read_text() == "olá\n"


@pytest.mark.parametrize("name", ["../fora.txt", "a/b.txt", "/etc/passwd", ".env", "senha.txt", "x..y", ".oculto", ""])
def test_script_recusa_nomes_perigosos(tmp_path, name):
    r = sf(tmp_path, "files", "write", b64url(name or "x") if name else "", b64url("x"))
    assert r.returncode != 0
    assert not (tmp_path / "fora.txt").exists() and not list(tmp_path.glob("**/passwd"))


def test_script_apaga_so_na_caixa(tmp_path):
    (tmp_path / "Jarvis").mkdir()
    (tmp_path / "Jarvis" / "a.txt").write_text("x")
    (tmp_path / "importante.txt").write_text("não mexe")
    assert sf(tmp_path, "files", "delete", b64url("a.txt")).returncode == 0
    assert not (tmp_path / "Jarvis" / "a.txt").exists()
    assert sf(tmp_path, "files", "delete", b64url("../importante.txt")).returncode != 0
    assert sf(tmp_path, "files", "delete", b64url("importante.txt")).returncode != 0
    assert (tmp_path / "importante.txt").exists()


def test_script_recusa_app_fora_da_lista_e_notificacao_invalida(tmp_path):
    assert "não permitido" in sf(tmp_path, "open", "app", "bash").stderr
    assert sf(tmp_path, "notify", "send", "!!!").returncode != 0


def test_python_valida_antes_de_chamar(monkeypatch):
    calls = []

    async def fake(device, *parts):
        calls.append(parts)
        return "ok"

    monkeypatch.setattr(files_mod.devices, "run", fake)
    for bad in (("../x", "a"), ("ok.txt", ""), ("ok.txt", "x" * 201)):
        with pytest.raises(SkillError):
            asyncio.run(files.write("notebook", *bad))
    with pytest.raises(SkillError, match="não permitido"):
        asyncio.run(files.open_app("notebook", "terminal"))
    with pytest.raises(SkillError):
        asyncio.run(files.write("celular", "a.txt", "x"))
    assert calls == []
    asyncio.run(files.write("notebook", "a.txt", "oi"))
    assert calls == [("files", "write", b64url("a.txt"), b64url("oi"))]


@pytest.mark.parametrize("tool,args", [
    ("criar_arquivo", {"nome": "a.txt", "conteudo": "oi"}), ("apagar_arquivo", {"nome": "a.txt"}),
    ("notificar", {"texto": "oi"}), ("abrir_app_no_aparelho", {"app": "calculadora"})])
def test_ferramenta_sensivel_pede_confirmacao_e_so_roda_depois(monkeypatch, tool, args):
    ran = []

    async def fake(device, *parts):
        ran.append(parts)
        return "ok"

    monkeypatch.setattr(files_mod.devices, "run", fake)
    reg = build_default_registry()
    first = asyncio.run(reg.execute(tool, args, "s-sens"))
    assert first.get("needs_confirmation") and ran == []
    assert reg.has_pending("s-sens")
    done = asyncio.run(reg.confirm("s-sens"))
    assert done and done["result"].get("ok") and len(ran) == 1
