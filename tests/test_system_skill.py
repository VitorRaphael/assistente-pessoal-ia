import asyncio

import pytest

from app.services.agent import claims_action, looks_like_action_request
from app.services.skills import system as system_mod
from app.services.skills.base import SkillError
from app.services.skills.system import SystemService, validate_url
from app.services.tools import build_default_registry


@pytest.fixture
def spawned(monkeypatch):
    """Intercepta o Popen: nada é aberto de verdade nos testes."""
    calls = []
    monkeypatch.setattr(system_mod.subprocess, "Popen", lambda argv, **kw: calls.append((argv, kw)))
    monkeypatch.setattr(system_mod.shutil, "which", lambda exe: f"/usr/bin/{exe}")
    return calls


def run(coro):
    return asyncio.run(coro)


def test_abre_app_da_allowlist_sem_shell(spawned):
    assert run(SystemService().open_application("Calculadora")) == "calculadora"
    argv, kw = spawned[0]
    assert argv == ["gnome-calculator"]
    assert kw["start_new_session"] is True and not kw.get("shell")


def test_apelido_resolve_para_o_app(spawned):
    assert run(SystemService().open_application("  Firefox ")) == "navegador"
    assert spawned[0][0] == ["firefox"]


@pytest.mark.parametrize("name", ["rm -rf /", "bash", "firefox; reboot", ""])
def test_app_fora_da_allowlist_e_recusado(spawned, name):
    with pytest.raises(SkillError):
        run(SystemService().open_application(name))
    assert spawned == []


def test_app_nao_instalado(spawned, monkeypatch):
    monkeypatch.setattr(system_mod.shutil, "which", lambda exe: None)
    with pytest.raises(SkillError, match="não está instalado"):
        run(SystemService().open_application("calculadora"))


@pytest.mark.parametrize("raw,expected", [
    ("https://gemini.google.com", "https://gemini.google.com"),
    ("claude.ai/new", "https://claude.ai/new"),
    ("  http://example.com/a?b=1 ", "http://example.com/a?b=1"),
])
def test_url_valida(raw, expected):
    assert validate_url(raw) == expected


@pytest.mark.parametrize("raw", ["file:///etc/passwd", "javascript:alert(1)", "ftp://x.com", "https://", "", "data:text/html,hi"])
def test_url_invalida(raw):
    with pytest.raises(SkillError):
        validate_url(raw)


def test_open_url_usa_o_navegador_pedido_e_cai_no_xdg_open(spawned):
    assert run(SystemService().open_url("gemini.google.com", "padrao")) == "https://gemini.google.com"
    assert spawned[0][0] == ["xdg-open", "https://gemini.google.com"]
    run(SystemService().open_url("gemini.google.com", "firefox"))   # o `which` do teste devolve caminho para tudo
    assert spawned[1][0] == ["firefox", "https://gemini.google.com"]
    run(SystemService().open_url("gemini.google.com"))              # sem pedido: o padrão do Jarvis é o Firefox (browser_preferido)
    assert spawned[2][0][0] == "firefox"


def test_ferramentas_via_registry_nunca_levantam(spawned):
    reg = build_default_registry()
    ok = run(reg.execute("open_url", {"url": "https://claude.ai/new"}))
    assert ok == {"ok": True, "opened": "https://claude.ai/new"}
    bad = run(reg.execute("open_application", {"name": "bash"}))
    assert bad["ok"] is False and "não permitido" in bad["error"]
    bad = run(reg.execute("open_url", {"url": "file:///etc/passwd"}))
    assert bad["ok"] is False
    assert len(spawned) == 1


@pytest.mark.parametrize("msg", ["abre o navegador", "Abra o Gemini pra mim", "abre a calculadora", "entra no youtube.com"])
def test_verificador_reconhece_pedidos_de_abrir(msg):
    assert looks_like_action_request(msg)


@pytest.mark.parametrize("msg", ["o que é um navegador?", "qual a capital do Brasil", "bom dia"])
def test_verificador_ignora_conversa(msg):
    assert not looks_like_action_request(msg)


def test_claim_abri():
    assert claims_action("Abri o Gemini no navegador.")
