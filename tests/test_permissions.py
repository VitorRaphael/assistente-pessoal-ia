import asyncio

from app.services import permissions as perm


def test_parse_notebook():
    assert perm.parse_notebook("keys=ok screen=falta") == {"keys": True, "screen": False}
    assert perm.parse_notebook("Ação desconhecida") is None   # script antigo do notebook


def test_check_lista_o_que_falta(monkeypatch):
    monkeypatch.setattr(perm, "local_state", lambda: {"keys": True, "screen": False})

    async def fake_nb(*parts):
        assert parts == ("perms", "status")
        return "keys=falta screen=ok"
    from app.services.skills.sexta_feira import sexta_feira
    monkeypatch.setattr(sexta_feira, "_notebook", fake_nb)
    res = asyncio.run(perm.PermissionsCheck().check())
    assert res["missing"] == ["pc:screen", "notebook:keys"]
    msg = perm.PermissionsCheck.describe(res["missing"])
    assert "captura de tela no PC" in msg and "teclado virtual no notebook" in msg


def test_notebook_fora_do_ar_nao_e_falso_alarme(monkeypatch):
    monkeypatch.setattr(perm, "local_state", lambda: {"keys": True, "screen": True})

    async def boom(*parts):
        raise RuntimeError("fora da rede")
    from app.services.skills.sexta_feira import sexta_feira
    monkeypatch.setattr(sexta_feira, "_notebook", boom)
    res = asyncio.run(perm.PermissionsCheck().check())
    assert res["missing"] == [] and res["notebook"]["reachable"] is False


def test_token_vazio_conta_como_falta(tmp_path):
    f = tmp_path / "t.json"
    f.write_text("")
    assert not perm._has(f) and not perm._has(tmp_path / "nao-existe")
    f.write_text("{}")
    assert perm._has(f)


def test_boa_noite_marca_a_manha_e_agenda_reinicio(monkeypatch, tmp_path):
    from app.core.config import settings
    from app.services import tools as t
    monkeypatch.setattr(settings, "night_flag_path", str(tmp_path / "noite.json"))
    calls = []

    async def fake_start():
        calls.append("sono")
        return {"active": True}

    async def fake_both(pc_delay, nb_delay):
        calls.append(("reboot", pc_delay, nb_delay))
    monkeypatch.setattr(t.sleep, "start", fake_start)
    monkeypatch.setattr(t, "_reboot_both", fake_both)

    async def run():
        res = await t._good_night()
        await asyncio.sleep(0.05)
        return res
    res = asyncio.run(run())
    assert res["ok"] and (tmp_path / "noite.json").exists()
    assert calls == ["sono", ("reboot", 15, 8)]


def test_windows_sem_ajudante_explica_o_que_instalar(monkeypatch):
    import pytest
    from app.services import tools as t
    from app.services.skills.base import SkillError
    monkeypatch.setattr(t, "BOOT_WINDOWS", "/nao/existe")
    with pytest.raises(SkillError, match="instalar-boot-windows"):
        asyncio.run(t._reboot_windows())
