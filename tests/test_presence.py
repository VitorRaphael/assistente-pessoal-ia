from pathlib import Path
import json
import asyncio

import pytest

from app.services.router import router
from app.services.skills import presence as presence_mod


@pytest.mark.parametrize("message,tool", [
    ("saindo de casa", "saindo_de_casa"), ("Jarvis, estou saindo de casa", "saindo_de_casa"), ("vou sair", "saindo_de_casa"),
    ("voltei para casa", "voltei_para_casa"), ("Voltei", "voltei_para_casa"), ("cheguei em casa", "voltei_para_casa"),
    ("jarvis voltei", "voltei_para_casa"), ("saindo da oficina", "saindo_de_casa"), ("Jarvis, estou saindo da Oficina", "saindo_de_casa"),
    ("voltei para a oficina", "voltei_para_casa"), ("Jarvis, voltei para a Oficina", "voltei_para_casa"),
])
def test_router_presence_phrases(message, tool):
    route = router.match(message)
    assert route is not None and route.tool == tool


@pytest.mark.parametrize("message", ["voltei para casa?", "não vou sair", "volte para a página inicial", "me conta como é sair de casa de manhã"])
def test_router_presence_does_not_trigger_on_questions_or_other_talk(message):
    route = router.match(message)
    assert route is None or route.tool not in ("saindo_de_casa", "voltei_para_casa")


class _Fake:
    def __init__(self, monkeypatch, tmp_path):
        self.calls = []
        mod = presence_mod
        monkeypatch.setattr(mod.settings, "presence_state_path", str(tmp_path / "presence.json"))

        async def off():
            self.calls.append("screens_off"); return {"components": {"pc": {"ok": True}, "notebook": {"ok": True}}}

        async def on():
            self.calls.append("screens_on"); return {"components": {"pc": {"ok": True}, "notebook": {"ok": False, "error": "x"}}}

        async def lights(flag):
            self.calls.append(f"lights_sleep_{flag}"); return True

        monkeypatch.setattr(mod.sexta_feira, "screens_off", off)
        monkeypatch.setattr(mod.sexta_feira, "screens_on", on)
        monkeypatch.setattr(mod.lighting, "sleep_mode", lights)
        monkeypatch.setattr(mod.sleep, "status", lambda: {"active": False})
        monkeypatch.setattr(mod, "_tablet_key", lambda key: self.calls.append(f"tablet_{key}") or {"ok": True})
        monkeypatch.setattr(mod, "_tablet_wake_and_open", lambda: self.calls.append("tablet_wake_open") or {"ok": True})


def test_leave_and_come_back(monkeypatch, tmp_path):
    asyncio.run(_leave_and_come_back(monkeypatch, tmp_path))


async def _leave_and_come_back(monkeypatch, tmp_path):
    fake = _Fake(monkeypatch, tmp_path)
    p = presence_mod.presence
    assert p.status()["away"] is False
    out = await p.leave()
    assert out["away"] is True and p.status()["away"] is True
    back = await p.come_back()
    assert back["was_away"] is True and p.status()["away"] is False
    assert fake.calls == ["screens_off", "lights_sleep_True", "tablet_223", "screens_on", "tablet_wake_open", "lights_sleep_False"]


def test_come_back_keeps_lights_off_while_sleeping(monkeypatch, tmp_path):
    asyncio.run(_keeps_lights(monkeypatch, tmp_path))


async def _keeps_lights(monkeypatch, tmp_path):
    fake = _Fake(monkeypatch, tmp_path)
    monkeypatch.setattr(presence_mod.sleep, "status", lambda: {"active": True})
    await presence_mod.presence.come_back()
    assert "lights_sleep_False" not in fake.calls


def test_presence_endpoint(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setattr(presence_mod.settings, "presence_state_path", str(tmp_path / "p.json"))
    assert TestClient(app).get("/presence").json()["away"] is False


def test_render_reports_failed_screens():
    from app.services.router import Route, render
    ok = {"ok": True, "screens": {"pc": {"ok": True}, "notebook": {"ok": True}}}
    bad = {"ok": True, "screens": {"pc": {"ok": True}, "notebook": {"ok": False}}}
    assert "Não consegui" not in render(Route("voltei_para_casa"), ok)
    assert "notebook" in render(Route("voltei_para_casa"), bad)
    assert "notebook" in render(Route("saindo_de_casa"), bad)


def test_tablet_key_uses_network_then_usb(monkeypatch):
    mod = presence_mod
    seen = []

    def fake_adb(*args):
        seen.append(args)
        if args[:1] == ("connect",):
            return 0, "failed"
        if args[:1] == ("devices",):
            return 0, "List of devices attached\nR5CX123\tdevice\n"
        if args[1] == "R5CX123":
            return 0, ""
        return 1, "device offline"

    monkeypatch.setattr(mod, "_adb", fake_adb)
    monkeypatch.setattr(mod.settings, "sexta_tablet_lan_host", "")   # sem depuração por Wi-Fi
    monkeypatch.setattr(mod.shutil, "which", lambda name: "/usr/bin/adb")
    assert mod._tablet_key("223") == {"ok": True, "via": "usb"}
    assert ("-s", "R5CX123", "shell", "input", "keyevent", "223") in seen


def test_tablet_key_without_adb(monkeypatch):
    monkeypatch.setattr(presence_mod.shutil, "which", lambda name: None)
    assert presence_mod._tablet_key("223")["ok"] is False


def test_tablet_key_wifi_debug_uses_saved_port(monkeypatch, tmp_path):
    mod = presence_mod
    state = tmp_path / "adb.json"
    state.write_text('{"port": 41234}')
    monkeypatch.setattr(mod.settings, "sexta_tablet_lan_host", "192.168.0.9")
    monkeypatch.setattr(mod.settings, "tablet_adb_state_path", str(state))
    monkeypatch.setattr(mod.shutil, "which", lambda name: "/usr/bin/adb")
    seen = []

    def fake_adb(*args):
        seen.append(args)
        return 0, "connected to 192.168.0.9:41234" if args[0] == "connect" else ""

    monkeypatch.setattr(mod, "_adb", fake_adb)
    monkeypatch.setattr(mod, "_find_wifi_debug_port", lambda host: pytest.fail("não devia varrer"))
    assert mod._tablet_key("224") == {"ok": True, "via": "wifi"}
    assert ("-s", "192.168.0.9:41234", "shell", "input", "keyevent", "224") in seen


def test_tablet_key_wifi_debug_rescans_when_port_changed(monkeypatch, tmp_path):
    mod = presence_mod
    state = tmp_path / "adb.json"
    state.write_text('{"port": 41234}')
    monkeypatch.setattr(mod.settings, "sexta_tablet_lan_host", "192.168.0.9")
    monkeypatch.setattr(mod.settings, "tablet_adb_state_path", str(state))
    monkeypatch.setattr(mod.shutil, "which", lambda name: "/usr/bin/adb")

    def fake_adb(*args):
        if args[0] == "connect":
            return (0, "connected to 192.168.0.9:45000") if args[1].endswith(":45000") else (0, "failed to connect")
        return 0, ""

    monkeypatch.setattr(mod, "_adb", fake_adb)
    monkeypatch.setattr(mod, "_find_wifi_debug_port", lambda host: 45000)
    assert mod._tablet_key("223") == {"ok": True, "via": "wifi"}
    assert json.loads(state.read_text())["port"] == 45000


def _wake_env(monkeypatch, locked=True, unlock_works=True, pin="123456"):
    mod = presence_mod
    seen = []
    state = {"locked": locked}

    def fake_adb(*args):
        seen.append(args)
        rest = args[3:]
        if rest[:2] == ("dumpsys", "window"):
            return 0, (f"mCurrentFocus=Window{{1 u0 com.limelight/com.limelight.Game}} mScreenOnFully=true "
                       f"isKeyguardShowing={'true' if state['locked'] else 'false'}")
        if rest[:1] == ("wm",):
            return 0, "Physical size: 1800x2880"
        if rest[:2] == ("input", "text") and unlock_works:
            state["locked"] = False
        return 0, ""

    monkeypatch.setattr(mod, "_adb", fake_adb)
    monkeypatch.setattr(mod, "_tablet_target", lambda: ("1.2.3.4:5", "wifi"))
    monkeypatch.setattr(mod.shutil, "which", lambda name: "/usr/bin/adb")
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    monkeypatch.setattr(mod.settings, "tablet_pin", pin)
    return seen


def test_wake_and_open_unlocks_with_pin_and_opens_moonlight(monkeypatch):
    seen = _wake_env(monkeypatch)
    out = presence_mod._tablet_wake_and_open()
    assert out == {"ok": True, "via": "wifi"}
    cmds = [a[3:] for a in seen]
    assert ("input", "keyevent", "224") in cmds and ("input", "text", "123456") in cmds
    assert ("input", "keyevent", "66") not in cmds
    assert any(c[:2] == ("am", "start") and "com.limelight/.ShortcutTrampoline" in c for c in cmds)
    assert "123456" not in repr(out)


def test_wake_and_open_without_lock_skips_pin(monkeypatch):
    seen = _wake_env(monkeypatch, locked=False)
    assert presence_mod._tablet_wake_and_open()["ok"] is True
    assert not any(a[3:5] == ("input", "text") for a in seen)


def test_wake_and_open_wrong_pin_tries_twice_and_does_not_open_moonlight(monkeypatch):
    seen = _wake_env(monkeypatch, unlock_works=False)
    out = presence_mod._tablet_wake_and_open()
    assert out["ok"] is False and "123456" not in repr(out)
    assert sum(1 for a in seen if a[3:5] == ("input", "text")) == 2   # nunca mais que 2 tentativas
    assert not any(a[3:5] == ("am", "start") for a in seen)


def test_wake_and_open_locked_without_configured_pin(monkeypatch):
    _wake_env(monkeypatch, pin="")
    out = presence_mod._tablet_wake_and_open()
    assert out["ok"] is False and "PIN" in out["error"]


def test_wifi_debug_stale_offline_session_is_not_accepted(monkeypatch, tmp_path):
    """`adb connect` diz "already connected" mas o aparelho está offline: não vale como alvo."""
    calls = []

    def fake_adb(*args):
        calls.append(args)
        if args[0] == "connect":
            return 0, "already connected to 1.2.3.4:5"
        if args[-2:] == ("shell", "true"):
            return 1, "adb: device offline"
        return 0, ""

    monkeypatch.setattr(presence_mod, "_adb", fake_adb)
    monkeypatch.setattr(presence_mod, "_find_wifi_debug_port", lambda host: None)
    monkeypatch.setattr(presence_mod.settings, "sexta_tablet_lan_host", "1.2.3.4")
    state = tmp_path / "tablet_adb.json"
    monkeypatch.setattr(presence_mod.settings, "tablet_adb_state_path", str(state))
    state.write_text('{"port": 5}')
    assert presence_mod._wifi_debug_target() is None
    assert ("disconnect", "1.2.3.4:5") in calls


def _watch(monkeypatch, target, reachable=True):
    w = presence_mod.TabletWatch()
    monkeypatch.setattr(presence_mod, "_tablet_target", lambda: target)
    monkeypatch.setattr(presence_mod.shutil, "which", lambda n: "/usr/bin/adb")
    monkeypatch.setattr(presence_mod.settings, "sexta_tablet_lan_host", "1.2.3.4")
    monkeypatch.setattr(w, "_reachable", lambda: reachable)
    return w


def test_tablet_watch_warns_once_after_two_failures_and_when_back(monkeypatch):
    w = _watch(monkeypatch, (None, ""))
    assert w.check() is None                      # 1ª falha: ainda não avisa
    text, down = w.check()                        # 2ª: avisa
    assert down and "Depuração por Wi-Fi" in text
    w.warned = True
    assert w.check() is None                      # já avisado: silêncio
    monkeypatch.setattr(presence_mod, "_tablet_target", lambda: ("1.2.3.4:5", "wifi"))
    assert w.check() == ("Tablet com adb de volta.", False)
    w.warned = False
    assert w.check() is None


def test_tablet_watch_tells_when_tablet_is_off_the_network(monkeypatch):
    w = _watch(monkeypatch, (None, ""), reachable=False)
    w.check()
    text, down = w.check()
    assert down and "fora da rede" in text
