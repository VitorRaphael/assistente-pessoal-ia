"""Teclas/janelas do desktop: lista fixa de ações, combinação validada, copia embutida no script do notebook idêntica."""
import asyncio
import base64
import importlib.util
from pathlib import Path

import pytest

from app.services.skills import desktop as dk
from app.services.skills.base import SkillError

ROOT = Path(__file__).resolve().parents[1]


def _helper():
    spec = importlib.util.spec_from_file_location("input_portal", ROOT / "scripts" / "input_portal.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_acoes_conhecidas_e_combinacao_livre_validada():
    assert dk.combo_for("minimizar") == "super+h"
    assert dk.combo_for(teclas="ctrl + shift + t") == "ctrl+shift+t"
    for bad in ("", "a+b+c", "ctrl+alt+shift+super+x", "rm+x"):
        with pytest.raises(SkillError):
            dk.combo_for(teclas=bad)
    with pytest.raises(SkillError):
        dk.combo_for("formatar_disco")


def test_texto_limitado():
    assert dk.clean_text("oi") == "oi"
    for bad in ("", "x" * (dk.TYPE_MAX + 1)):
        with pytest.raises(SkillError):
            dk.clean_text(bad)


def test_ajudante_traduz_teclas():
    h = _helper()
    assert h.parse_combo("super+h") == ([0xffeb], ord("h"))
    assert h.parse_combo("alt+F10") == ([0xffe9], 0xffc7)
    assert h.parse_combo("ctrl+shift+Tab") == ([0xffe3, 0xffe1], 0xff09)
    assert h.keysym("ç") == ord("ç")
    assert h.keysym("€") == 0x01000000 + ord("€")
    with pytest.raises(ValueError):
        h.parse_combo("ctrl+naoexiste")
    with pytest.raises(ValueError):
        h.parse_combo("banana+a")


def test_todas_as_acoes_existem_no_ajudante():
    h = _helper()
    for combo in dk.ACTIONS.values():
        h.parse_combo(combo)


def test_ajudante_embutido_no_script_e_identico_ao_arquivo():
    script = (ROOT / "scripts" / "sexta-feira").read_text()
    ini = script.index("<<'INPUTPY'\n") + len("<<'INPUTPY'\n")
    assert script[ini:script.index("INPUTPY\n  chmod", ini)] == (ROOT / "scripts" / "input_portal.py").read_text()


def test_pc_envia_ao_socket_sem_tocar_o_teclado(monkeypatch):
    sent = []
    svc = dk.DesktopService()
    monkeypatch.setattr(svc, "_do", lambda line: sent.append(line))
    assert asyncio.run(svc.key("pc", "minimizar"))["combinacao"] == "super+h"
    asyncio.run(svc.type("pc", "olá"))
    assert sent[0] == "KEY super+h"
    verb, arg = sent[1].split(" ")
    assert verb == "TYPE" and base64.urlsafe_b64decode(arg + "==").decode() == "olá"
    with pytest.raises(SkillError):
        asyncio.run(svc.key("tablet", "minimizar"))


def test_enter_nao_e_automatico():
    from app.services.tools import _keys_auto
    assert _keys_auto({"acao": "minimizar"})
    assert _keys_auto({"teclas": "ctrl+t"})
    assert not _keys_auto({"acao": "enter"})
    assert not _keys_auto({"teclas": "ctrl+Return"})


def test_apagar_texto_no_terminal_tem_ferramenta_e_acoes():
    from app.services.agent import select_tools
    for frase in ("apaga o que eu escrevi no terminal", "apague a última palavra do terminal", "escreve oi no terminal", "limpa a linha que digitei"):
        assert {"atalho_janela", "digitar_texto"} <= set(select_tools(frase, {"atalho_janela", "digitar_texto", "abrir_terminal"})), frase
    assert dk.ACTIONS["apagar_caractere"] == "BackSpace" and dk.ACTIONS["apagar_linha_terminal"] == "ctrl+u"


def test_teclas_ao_notebook_trazem_o_foco_do_deskflow_de_volta():
    script = (ROOT / "scripts" / "sexta-feira").read_text()
    assert "keystroke(Control+Alt+Shift+F12) = switchToScreen(notebook)" in script
    assert 'send "KEY ctrl+alt+shift+F12"' in script
