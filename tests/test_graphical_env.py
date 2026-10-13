from app.services.skills import base


def test_pega_so_variaveis_graficas_do_systemd(monkeypatch):
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    env = base.graphical_env()
    assert env["WAYLAND_DISPLAY"] == "wayland-teste"
    assert "IGNORADA" not in env


def test_sem_systemd_devolve_ambiente_atual(monkeypatch):
    monkeypatch.setattr(base, "_systemd_environment", lambda: "")
    monkeypatch.setenv("DISPLAY", ":7")
    assert base.graphical_env()["DISPLAY"] == ":7"
