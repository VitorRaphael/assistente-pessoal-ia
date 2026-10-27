"""Perfis de área de trabalho do PC: `tablet` (padrão) e `vr` (Meta Quest 3). Expansão experimental: docs/Expansao-VR-Quest3.md.

O perfil `vr` muda só a resolução/escala do monitor virtual (DP-1) e deixa a tela acordada para o Sunshine; o `tablet` desfaz.
Regras (herdadas de scripts/dp1-virtual.sh): o layout atual é PRESERVADO (o Acer nunca sai nem muda de lugar); qualquer
dúvida deixa tudo como está; a mudança de resolução não é persistente, então um reboot volta ao modo tablet.
Nada de comando livre: só `gdctl`, `gsettings` e `loginctl` com argumentos montados aqui.
"""
import asyncio
import json
import logging
import re
import subprocess
from pathlib import Path

from app.core.config import settings
from app.core.jsonfile import write_json
from app.services.skills.base import SkillError, graphical_env

log = logging.getLogger(__name__)

PROFILES = ("tablet", "vr")
MONITOR = "DP-1"  # o monitor virtual do tablet/VR
_MODE_RE = re.compile(r"^(\d{3,5})x(\d{3,5})(@\d+(?:\.\d+)?)?$")


def parse_modes(text: str, monitor: str = MONITOR) -> list[str]:
    """Modos disponíveis de um monitor, a partir de `gdctl show --modes`."""
    out, inside = [], False
    for line in text.splitlines():
        m = re.match(r"^[├└]──Monitor (\S+)", line)
        if m:
            inside = m.group(1) == monitor
        elif inside and (mm := re.search(r"(\d+x\d+@[\d.]+)\s*$", line)):
            out.append(mm.group(1))
    return out


def pick_mode(wanted: str, available: list[str]) -> str:
    """`2560x1440` (ou com @taxa) -> o modo exato do monitor, o de maior taxa; erro claro se o monitor não o oferece."""
    m = _MODE_RE.match(wanted or "")
    if not m:
        raise SkillError(f"Modo inválido: {wanted!r}. Use algo como 2560x1440.")
    prefix = f"{m.group(1)}x{m.group(2)}@"
    matches = [a for a in available if a.startswith(prefix) and (not m.group(3) or a == wanted)]
    if not matches:
        raise SkillError(f"O monitor {MONITOR} não oferece {m.group(1)}x{m.group(2)} (só vai até {_best(available)}). "
                         "O EDID virtual precisa ganhar esse modo (exige sudo): nada foi alterado.")
    return max(matches, key=lambda a: float(a.split("@")[1]))


def _best(available: list[str]) -> str:
    return max(available, key=lambda a: tuple(int(x) for x in re.match(r"(\d+)x(\d+)", a).groups()), default="?")


def parse_layout(text: str) -> tuple[list[dict], dict[str, str]]:
    """`gdctl show` -> (monitores lógicos [{x,y,scale,primary,monitors}], modo atual por monitor)."""
    current: dict[str, str] = {}
    name = None
    for line in text.splitlines():
        m = re.match(r"^[├└]──Monitor (\S+)", line)
        if m:
            name = m.group(1)
        elif name and (cm := re.search(r"Current mode", line)):
            current[name] = ""
        elif name and name in current and not current[name] and (mm := re.search(r"└──(\d+x\d+@[\d.]+)\s*$", line)):
            current[name] = mm.group(1)
    logical: list[dict] = []
    for block in re.split(r"[├└]──Logical monitor #\d+", text)[1:]:
        pos = re.search(r"Position: \((-?\d+), (-?\d+)\)", block)
        scale = re.search(r"Scale: ([\d.]+)", block)
        mons = re.findall(r"[├└]──(\S+) \(", block.split("Monitors:")[-1])
        if not (pos and scale and mons):
            raise SkillError("Não consegui ler o layout atual dos monitores; nada foi alterado.")
        logical.append({"x": int(pos[1]), "y": int(pos[2]), "scale": scale[1], "primary": "Primary: yes" in block, "monitors": mons})
    if not logical:
        raise SkillError("Nenhum monitor lógico ativo; nada foi alterado.")
    return logical, current


def build_set_args(logical: list[dict], current: dict[str, str], new_mode: str, new_scale: str) -> list[str]:
    """Argumentos do `gdctl set` com o MESMO layout, trocando só o modo/escala do DP-1 (que tem de ser o mais à direita)."""
    target = next((lm for lm in logical if MONITOR in lm["monitors"]), None)
    if target is None:
        raise SkillError(f"{MONITOR} não está no layout atual; nada foi alterado.")
    if any(len(lm["monitors"]) != 1 for lm in logical):
        raise SkillError("Layout com telas espelhadas: não mexo nisso; nada foi alterado.")
    if any(lm["x"] > target["x"] for lm in logical):
        raise SkillError(f"{MONITOR} não é o monitor mais à direita; a troca de resolução sobreporia outro. Nada foi alterado.")
    args: list[str] = []
    for lm in logical:
        mon = lm["monitors"][0]
        args += ["--logical-monitor"] + (["--primary"] if lm["primary"] else [])
        args += ["--monitor", mon, "--x", str(lm["x"]), "--y", str(lm["y"])]
        if mon == MONITOR:
            args += ["--mode", new_mode, "--scale", new_scale]
        else:
            args += ["--scale", lm["scale"]] + (["--mode", current[mon]] if current.get(mon) else [])
    return args


def _run(cmd: list[str], timeout: float = 20) -> str:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=graphical_env(), check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SkillError(f"{cmd[0]} falhou: {exc}") from exc
    if p.returncode != 0:
        raise SkillError(f"{cmd[0]} recusou: {(p.stderr or p.stdout).strip()[:200]}")
    return p.stdout


class WorkspaceService:
    def __init__(self, run=_run) -> None:
        self._run = run

    def _state(self) -> dict:
        try:
            d = json.loads(Path(settings.workspace_state_path).read_text())
            return {"profile": d["profile"] if d["profile"] in PROFILES else "tablet", "idle_delay": d.get("idle_delay")}
        except (OSError, ValueError, KeyError, TypeError):
            return {"profile": "tablet", "idle_delay": None}

    def _save(self, state: dict) -> None:
        write_json(settings.workspace_state_path, state, private=False)

    # --- passos (cada um devolve {ok, ...}; falha de um não esconde os outros) -------------------------------
    def _resolution(self, mode: str, scale: str) -> dict:
        layout_text = self._run(["gdctl", "show"])
        available = parse_modes(self._run(["gdctl", "show", "--modes"]))
        picked = pick_mode(mode, available)
        logical, current = parse_layout(layout_text)
        if current.get(MONITOR) == picked and next(lm for lm in logical if MONITOR in lm["monitors"])["scale"] == scale:
            return {"ok": True, "mode": picked, "scale": scale, "changed": False}
        self._run(["gdctl", "set", *build_set_args(logical, current, picked, scale)])   # sem --persistent: reboot volta ao tablet
        return {"ok": True, "mode": picked, "scale": scale, "changed": True}

    def _session_unlocked(self) -> dict:
        out = self._run(["loginctl", "show-session", "self", "-p", "LockedHint", "--value"]).strip()
        if out == "yes":
            self._run(["loginctl", "unlock-sessions"])
            return {"ok": True, "was_locked": True}
        return {"ok": True, "was_locked": False}

    def _idle(self, enter: bool, state: dict) -> dict:
        key = ["org.gnome.desktop.session", "idle-delay"]
        if enter:
            if state["idle_delay"] is None:   # guarda o valor original uma vez só (repetir `vr` não perde o original)
                state["idle_delay"] = self._run(["gsettings", "get", *key]).strip().removeprefix("uint32 ")
            self._run(["gsettings", "set", *key, "0"])
            return {"ok": True, "idle_delay": 0}
        if state["idle_delay"] is not None:
            self._run(["gsettings", "set", *key, str(state["idle_delay"])])
            restored, state["idle_delay"] = state["idle_delay"], None
            return {"ok": True, "idle_delay": restored}
        return {"ok": True, "idle_delay": "inalterado"}

    def _daemons(self) -> dict:
        def up(name: str) -> bool:
            return subprocess.run(["pgrep", "-x", name], capture_output=True, check=False).returncode == 0
        return {"sunshine": up("sunshine"), "deskflow": up("deskflow-core"), "lan-mouse": up("lan-mouse")}

    def set_profile(self, profile: str) -> dict:
        if profile not in PROFILES:
            raise SkillError(f"Perfil desconhecido: {profile}. Use um de: {', '.join(PROFILES)}.")
        state, steps = self._state(), {}
        vr = profile == "vr"
        mode, scale = (settings.workspace_vr_mode, settings.workspace_vr_scale) if vr else (settings.workspace_tablet_mode, "1.0")
        for name, fn in (("resolucao", lambda: self._resolution(mode, scale)),
                         ("sessao", self._session_unlocked) if vr else ("sessao", lambda: {"ok": True, "skipped": True}),
                         ("tela_acordada", lambda: self._idle(vr, state))):
            try:
                steps[name] = fn()
            except SkillError as exc:
                steps[name] = {"ok": False, "error": str(exc)}
            if name == "resolucao" and not steps[name]["ok"]:
                break   # sem a resolução certa não mexo no resto: o ambiente fica como estava
        ok = all(s["ok"] for s in steps.values())
        if ok:
            state["profile"] = profile
        self._save(state)
        daemons = self._daemons()
        result = {"ok": ok, "profile": state["profile"], "steps": steps, "daemons": daemons}
        if vr and ok and not daemons["sunshine"]:
            result["aviso"] = "Sunshine não está rodando: o Moonlight do Quest não vai conectar."
        return result

    def status(self) -> dict:
        return {"profile": self._state()["profile"], "daemons": self._daemons(),
                "vr_mode": settings.workspace_vr_mode, "tablet_mode": settings.workspace_tablet_mode}


workspace = WorkspaceService()
