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
    assert fake.calls == ["screens_off", "lights_sleep_True", "tablet_223", "screens_on", "tablet_224", "lights_sleep_False"]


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
