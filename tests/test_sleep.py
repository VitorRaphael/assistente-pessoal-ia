import asyncio
from datetime import datetime

import pytest

from app.services.lighting import LightingService
from app.services.skills import sleep as sleep_mod
from app.services.skills.sleep import SleepService, in_window


def at(hhmm, day=11):
    h, m = hhmm.split(":")
    return datetime(2026, 10, day, int(h), int(m))


def run(coro):
    return asyncio.run(coro)


@pytest.mark.parametrize("hhmm,expected", [
    ("19:59", False), ("20:00", True), ("23:30", True), ("00:00", True), ("04:59", True), ("05:00", False), ("12:00", False),
])
def test_janela_noturna_atravessa_a_meia_noite(hhmm, expected):
    assert in_window(at(hhmm)) is expected


class Fakes:
    def __init__(self, monkeypatch, sexta_active=False):
        self.calls, self.lights, self.screens_off = [], [], 0
        outer = self

        async def local(*parts):
            outer.calls.append(("pc", " ".join(parts)))
            return "ok"

        async def notebook(*parts):
            outer.calls.append(("notebook", " ".join(parts)))
            return "ok"

        async def lights(on):
            outer.lights.append(on)
            return True

        async def lights_off():
            outer.lights.append("off")
            return 1

        async def screens_off():
            outer.screens_off += 1
            return {"components": {"pc": {"ok": True}, "notebook": {"ok": True}}}

        async def screens_on():
            outer.calls.append(("sexta", "_screens_on"))

        monkeypatch.setattr(sleep_mod.sexta_feira, "_local", local)
        monkeypatch.setattr(sleep_mod.sexta_feira, "_notebook", notebook)
        monkeypatch.setattr(sleep_mod.sexta_feira, "screens_off", screens_off)
        monkeypatch.setattr(sleep_mod.sexta_feira, "_screens_on", screens_on)
        monkeypatch.setattr(sleep_mod.sexta_feira, "status", lambda: {"active": sexta_active})
        monkeypatch.setattr(sleep_mod.lighting, "sleep_mode", lights)
        monkeypatch.setattr(sleep_mod.lighting, "off", lights_off)


def test_pedido_dentro_da_janela_apaga_tudo_e_liga_o_modo_noite_ate_as_5h(monkeypatch):
    f = Fakes(monkeypatch)
    svc = SleepService(clock=lambda: at("22:00"))
    out = run(svc.start())
    assert f.lights == [True] and f.screens_off == 1
    assert ("pc", "screen night on") in f.calls and ("notebook", "screen night on") in f.calls
    assert out["active"] and out["night_mode"] and out["until"].startswith("2026-10-12T05:00")
    assert svc.suspends_keepawake() is True


def test_pedido_fora_da_janela_so_apaga_agora_e_nao_agenda_nada(monkeypatch):
    f = Fakes(monkeypatch)
    now = [at("19:16")]
    svc = SleepService(clock=lambda: now[0])
    out = run(svc.start())
    assert out["outside_window"] is True and f.screens_off == 1 and f.lights == [False, "off"]
    assert not f.calls and svc.status()["active"] is False
    now[0] = at("20:30")                  # o modo NUNCA entra sozinho, nem quando a janela começa
    run(svc.tick())
    assert not f.calls and svc.suspends_keepawake() is False


def test_o_modo_termina_pelo_relogio_e_nao_pelo_uso_do_mouse(monkeypatch):
    f = Fakes(monkeypatch)
    now = [at("23:00")]
    svc = SleepService(clock=lambda: now[0])
    run(svc.start())
    now[0] = at("03:00", day=12)
    run(svc.tick())                       # "esbarrou no mouse" de madrugada: nada muda
    assert svc.status()["active"] is True and f.lights == [True]
    now[0] = at("05:00", day=12)
    run(svc.tick())                       # 05:00: encerra sozinho
    assert svc.status()["active"] is False and f.lights == [True, False]
    assert ("pc", "screen night off") in f.calls and ("notebook", "screen night off") in f.calls


def test_ao_acordar_com_a_sexta_feira_ativa_as_telas_voltam_a_ficar_ligadas(monkeypatch):
    f = Fakes(monkeypatch, sexta_active=True)
    svc = SleepService(clock=lambda: at("22:00"))
    run(svc.start())
    f.calls.clear()
    out = run(svc.stop())
    assert out["was_active"] is True and f.calls == [("sexta", "_screens_on")]
    assert svc.suspends_keepawake() is False


def test_notebook_fora_do_ar_nao_impede_o_pc(monkeypatch):
    f = Fakes(monkeypatch)

    async def notebook(*parts):
        raise RuntimeError("sem rota")

    monkeypatch.setattr(sleep_mod.sexta_feira, "_notebook", notebook)
    svc = SleepService(clock=lambda: at("22:00"))
    out = run(svc.start())
    assert ("pc", "screen night on") in f.calls and out["night_mode"] is True


def test_estado_sobrevive_a_reinicio_e_arquivo_corrompido_e_inativo(monkeypatch, tmp_path):
    Fakes(monkeypatch)
    run(SleepService(clock=lambda: at("22:00")).start())
    assert SleepService(clock=lambda: at("23:00")).status()["active"] is True  # "novo processo" lê do disco
    sleep_mod.Path(sleep_mod.settings.sleep_state_path).write_text("{lixo")
    assert SleepService().status()["active"] is False


def test_luz_da_ram_fica_apagada_em_qualquer_estado_e_volta_ao_acordar():
    svc = LightingService()
    svc._custom = ("color", (1, 2, 3))
    svc._set_sleeping(True)
    assert svc._sleeping is True
    svc._set_sleeping(True)                       # repetir não perde a cor original
    svc._set_sleeping(False)
    assert svc._custom == ("color", (1, 2, 3)) and svc._sleeping is False


def test_sexta_feira_durante_o_sono_nao_acende_a_tela(monkeypatch):
    from app.services.skills import sexta_feira as sf
    ran = []

    async def local(*parts):
        ran.append(" ".join(parts))

    async def notebook(*parts):
        ran.append("nb " + " ".join(parts))

    svc = sf.SextaFeiraService()
    monkeypatch.setattr(svc, "_local", local)
    monkeypatch.setattr(svc, "_notebook", notebook)
    monkeypatch.setattr(sleep_mod.sleep, "suspends_keepawake", lambda: True)
    assert "modo sono" in run(svc._screens_on())
    assert ran == ["nb screen night on", "screen night on"]  # nunca "awake on"
    ran.clear()
    assert "modo sono" in run(svc._screens_restore()) and ran == []
