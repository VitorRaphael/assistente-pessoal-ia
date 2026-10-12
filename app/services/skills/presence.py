"""Protocolo "Saindo de casa" / "Voltei para casa".

Saindo: apaga as telas do PC e do notebook, apaga a luz da RAM (e a mantém apagada em qualquer estado) e avisa o tablet
(que fica preto e solta a tela ligada). Voltei: o inverso. O tablet consulta `GET /presence`.
O estado vai em disco para sobreviver a um restart do Jarvis.
"""
import asyncio
import json
import logging
import shutil
import subprocess
import time
from pathlib import Path

from app.core.config import settings
from app.services.lighting import lighting
from app.services.skills.sexta_feira import sexta_feira
from app.services.skills.sleep import sleep

log = logging.getLogger(__name__)

KEY_SLEEP, KEY_WAKEUP = "223", "224"   # KEYCODE_SLEEP / KEYCODE_WAKEUP: únicos valores enviados ao tablet
ADB_TIMEOUT = 8.0


def _adb(*args: str) -> tuple[int, str]:
    try:
        done = subprocess.run(["adb", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=ADB_TIMEOUT)
    except subprocess.TimeoutExpired:
        return 124, "tempo esgotado"
    except OSError as exc:
        return 127, str(exc)
    return done.returncode, (done.stdout + done.stderr).strip()


def _tablet_key(keycode: str) -> dict:
    """Apaga/acende a tela do tablet pelo adb do PC (Wi-Fi/Tailscale em :5555 ou cabo USB). Nunca levanta."""
    if shutil.which("adb") is None:
        return {"ok": False, "error": "adb não está instalado no PC"}
    target = f"{settings.sexta_tablet_host}:{int(settings.sexta_adb_port)}"
    _adb("connect", target)
    code, out = _adb("-s", target, "shell", "input", "keyevent", keycode)
    if code == 0:
        return {"ok": True, "via": "rede"}
    _, listing = _adb("devices")   # sem rede: tenta um aparelho ligado por cabo USB
    usb = [l.split()[0] for l in listing.splitlines()[1:] if l.strip().endswith("device") and ":" not in l.split()[0]]
    if len(usb) == 1:
        code, out = _adb("-s", usb[0], "shell", "input", "keyevent", keycode)
        if code == 0:
            return {"ok": True, "via": "usb"}
    return {"ok": False, "error": out or "tablet sem adb (ligue a depuração USB e rode adb tcpip 5555)"}


class PresenceService:
    def _path(self) -> Path:
        return Path(settings.presence_state_path)

    def _load(self) -> dict:
        try:
            data = json.loads(self._path().read_text())
            return {"away": bool(data.get("away")), "since": data.get("since")}
        except (OSError, ValueError):
            return {"away": False, "since": None}

    def _save(self, state: dict) -> None:
        path = self._path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state))
        tmp.replace(path)

    def status(self) -> dict:
        return self._load()

    async def leave(self) -> dict:
        """Apaga telas (PC e notebook) e a luz da RAM; o tablet vê `away` e apaga a dele."""
        self._save({"away": True, "since": time.strftime("%Y-%m-%dT%H:%M:%S")})  # antes: o tablet já começa a apagar
        screens = await sexta_feira.screens_off()
        lights = await lighting.sleep_mode(True)
        screens["components"]["tablet"] = await asyncio.to_thread(_tablet_key, KEY_SLEEP)
        log.info("saindo de casa: telas %s", {n: r["ok"] for n, r in screens["components"].items()})
        return {"away": True, "screens": screens["components"], "lights_off": lights}

    async def come_back(self) -> dict:
        """Acende as telas e devolve a luz da RAM (a menos que o modo sono esteja ativo)."""
        was_away = self._load()["away"]
        self._save({"away": False, "since": None})
        screens = await sexta_feira.screens_on()
        screens["components"]["tablet"] = await asyncio.to_thread(_tablet_key, KEY_WAKEUP)
        lights = None
        if not sleep.status().get("active"):  # dormindo: a luz continua apagada
            lights = await lighting.sleep_mode(False)
        log.info("voltei para casa: telas %s", {n: r["ok"] for n, r in screens["components"].items()})
        return {"away": False, "was_away": was_away, "screens": screens["components"], "lights_restored": lights}


presence = PresenceService()
