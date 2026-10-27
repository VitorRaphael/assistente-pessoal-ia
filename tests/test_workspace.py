"""Perfis tablet/vr (app/services/skills/workspace.py) com gdctl/gsettings/loginctl falsos."""
import pytest

from app.core.config import settings
from app.services.skills.base import SkillError
from app.services.skills.workspace import WorkspaceService, build_set_args, parse_layout, parse_modes, pick_mode

SHOW = """Monitors:
├──Monitor DP-1 (JRV 16")
│  ├──Current mode
│  │   └──1920x1200@59.950
└──Monitor HDMI-1 (Acer Technologies 27")
   ├──Current mode
   │   └──1920x1080@60.000

Logical monitors:
├──Logical monitor #1
│  ├──Position: (0, 0)
│  ├──Scale: 1.0
│  ├──Primary: no
│  └──Monitors: (1)
│      └──HDMI-1 (Acer Technologies 27")
└──Logical monitor #2
   ├──Position: (1920, 0)
   ├──Scale: 1.0
   ├──Primary: yes
   └──Monitors: (1)
       └──DP-1 (JRV 16")
"""
MODES = """Monitors:
├──Monitor DP-1 (JRV 16")
│  └──Modes (3)
│      ├──1920x1200@59.950
│      ├──1920x1080@59.934
│      └──800x600@59.837
└──Monitor HDMI-1 (Acer 27")
   └──Modes (2)
       ├──2560x1440@59.951
       └──1920x1080@60.000
"""
MODES_VR = MODES.replace("├──1920x1080@59.934", "├──2560x1440@59.951\n│      ├──2560x1440@143.9")


class Fake:
    def __init__(self, modes=MODES, locked="no", idle="uint32 300"):
        self.modes, self.locked, self.idle, self.calls = modes, locked, idle, []

    def __call__(self, cmd, timeout=20):
        self.calls.append(cmd)
        if cmd[:2] == ["gdctl", "show"]:
            return self.modes if "--modes" in cmd else SHOW
        if cmd[0] == "loginctl":
            return self.locked + "\n" if "show-session" in cmd else ""
        if cmd[:2] == ["gsettings", "get"]:
            return self.idle + "\n"
        return ""

    def ran(self, *prefix):
        return [c for c in self.calls if c[:len(prefix)] == list(prefix)]


@pytest.fixture
def svc(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "workspace_state_path", str(tmp_path / "ws.json"))
    monkeypatch.setattr("app.services.skills.workspace.WorkspaceService._daemons",
                        lambda self: {"sunshine": True, "deskflow": True, "lan-mouse": False})
    return tmp_path


def test_parsers():
    assert parse_modes(MODES) == ["1920x1200@59.950", "1920x1080@59.934", "800x600@59.837"]
    logical, current = parse_layout(SHOW)
    assert [lm["monitors"] for lm in logical] == [["HDMI-1"], ["DP-1"]] and current == {"DP-1": "1920x1200@59.950", "HDMI-1": "1920x1080@60.000"}
    assert pick_mode("2560x1440", ["2560x1440@59.951", "2560x1440@143.9"]) == "2560x1440@143.9"


def test_recusa_resolucao_que_o_monitor_nao_oferece_e_nao_muda_nada(svc):
    f = Fake()
    r = WorkspaceService(run=f).set_profile("vr")
    assert not r["ok"] and "não oferece" in r["steps"]["resolucao"]["error"] and list(r["steps"]) == ["resolucao"]
    assert not f.ran("gdctl", "set") and not f.ran("gsettings") and not f.ran("loginctl")
    assert r["profile"] == "tablet"


def test_vr_preserva_o_layout_do_acer_e_troca_so_o_dp1(svc):
    f = Fake(modes=MODES_VR)
    r = WorkspaceService(run=f).set_profile("vr")
    assert r["ok"] and r["profile"] == "vr"
    (cmd,) = f.ran("gdctl", "set")
    assert cmd == ["gdctl", "set", "--logical-monitor", "--monitor", "HDMI-1", "--x", "0", "--y", "0", "--scale", "1.0", "--mode", "1920x1080@60.000",
                   "--logical-monitor", "--primary", "--monitor", "DP-1", "--x", "1920", "--y", "0", "--mode", "2560x1440@143.9", "--scale", "1.25"]
    assert "--persistent" not in cmd
    assert f.ran("gsettings", "set", "org.gnome.desktop.session", "idle-delay", "0")


def test_vr_depois_tablet_restaura_o_idle_original(svc):
    f = Fake(modes=MODES_VR)
    s = WorkspaceService(run=f)
    s.set_profile("vr")
    s.set_profile("vr")   # repetir não pode perder o valor original
    f.idle = "uint32 0"
    r = s.set_profile("tablet")
    assert r["ok"] and r["steps"]["tela_acordada"]["idle_delay"] == "300"
    assert f.ran("gsettings", "set", "org.gnome.desktop.session", "idle-delay", "300")


def test_sessao_bloqueada_e_destravada_so_no_vr(svc):
    f = Fake(modes=MODES_VR, locked="yes")
    WorkspaceService(run=f).set_profile("vr")
    assert f.ran("loginctl", "unlock-sessions")
    f2 = Fake(modes=MODES_VR, locked="yes")
    WorkspaceService(run=f2).set_profile("tablet")
    assert not f2.ran("loginctl", "unlock-sessions")


def test_recusa_dp1_que_nao_e_o_mais_a_direita_e_perfil_invalido(svc):
    logical, current = parse_layout(SHOW)
    logical[0]["monitors"], logical[1]["monitors"] = ["DP-1"], ["HDMI-1"]
    with pytest.raises(SkillError, match="mais à direita"):
        build_set_args(logical, current, "2560x1440@60.000", "1.0")
    with pytest.raises(SkillError):
        WorkspaceService(run=Fake()).set_profile("hacker")
