"""Protocolo "Saindo de casa" / "Voltei para casa".

Saindo: apaga as telas do PC e do notebook, apaga a luz da RAM (e a mantém apagada em qualquer estado) e avisa o tablet
(que fica preto e solta a tela ligada). Voltei: o inverso. O tablet consulta `GET /presence`.
O estado vai em disco para sobreviver a um restart do Jarvis.
"""
import asyncio
import json
import logging
import re
import shutil
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.core.config import settings
from app.core.jsonfile import write_json
from app.services.lighting import lighting
from app.services.skills.files import files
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


def _find_wifi_debug_port(host: str) -> int | None:
    """Depuração por Wi-Fi (Android 11+) usa uma porta que muda a cada ativação/reinício (faixa 30000-50000).
    Sem mDNS funcionando no PC, varre a faixa no IP da LAN do tablet e confirma com `adb connect`."""
    def probe(port: int) -> int | None:
        with socket.socket() as sock:
            sock.settimeout(0.4)
            return port if sock.connect_ex((host, port)) == 0 else None
    with ThreadPoolExecutor(max_workers=256) as pool:
        abertas = [p for p in pool.map(probe, range(30000, 50001)) if p]
    for port in abertas:
        code, out = _adb("connect", f"{host}:{port}")
        if code == 0 and out.startswith(("connected", "already connected")):
            if _adb("-s", f"{host}:{port}", "shell", "true")[0] == 0:
                return port
            _adb("disconnect", f"{host}:{port}")
    return None


def _wifi_debug_target() -> str | None:
    """Conecta ao tablet pela depuração por Wi-Fi: última porta conhecida, depois a varredura da LAN."""
    host = settings.sexta_tablet_lan_host
    if not host:
        return None
    state = Path(settings.tablet_adb_state_path)
    try:
        port = int(json.loads(state.read_text()).get("port", 0))
    except (OSError, ValueError, AttributeError):
        port = 0
    if port:
        target = f"{host}:{port}"
        code, out = _adb("connect", target)
        if code == 0 and out.startswith(("connected", "already connected")):
            if _adb("-s", target, "shell", "true")[0] == 0:
                return target
            _adb("disconnect", target)   # "already connected" mas offline: sessão velha; derruba para a varredura recomeçar limpa
    port = _find_wifi_debug_port(host)
    if port is None:
        return None
    try:
        state.parent.mkdir(parents=True, exist_ok=True)
        state.write_text(json.dumps({"port": port}))
    except OSError:
        log.warning("não consegui gravar %s", state)
    return f"{host}:{port}"


def _log_failures(what: str, components: dict) -> None:
    """O resumo 'ok=False' não diz por quê; o motivo vai ao log (era a peça que faltava para diagnosticar)."""
    for name, r in components.items():
        if not r.get("ok"):
            log.warning("%s: %s falhou: %s", what, name, r.get("error"))


def _tablet_target() -> tuple[str | None, str]:
    """Acha por onde falar com o tablet: depuração por Wi-Fi na LAN, Tailscale :5555 ou cabo USB. Devolve (alvo, via)."""
    target = _wifi_debug_target()
    if target and _adb("-s", target, "shell", "true")[0] == 0:
        return target, "wifi"
    target = f"{settings.sexta_tablet_host}:{int(settings.sexta_adb_port)}"
    _adb("connect", target)
    if _adb("-s", target, "shell", "true")[0] == 0:
        return target, "rede"
    _, listing = _adb("devices")   # sem rede: tenta um aparelho ligado por cabo USB
    usb = [l.split()[0] for l in listing.splitlines()[1:] if l.strip().endswith("device") and ":" not in l.split()[0]]
    if len(usb) == 1:
        return usb[0], "usb"
    return None, ""


NO_TABLET = ("tablet sem adb (no tablet: Opções do desenvolvedor > Depuração por Wi-Fi, desligar e ligar de novo; "
             "se não resolver, pareie com `adb pair`)")


def _tablet_key(keycode: str) -> dict:
    """Apaga/acende a tela do tablet pelo adb do PC. Nunca levanta."""
    if shutil.which("adb") is None:
        return {"ok": False, "error": "adb não está instalado no PC"}
    target, via = _tablet_target()
    if target is None:
        return {"ok": False, "error": NO_TABLET}
    code, out = _adb("-s", target, "shell", "input", "keyevent", keycode)
    return {"ok": True, "via": via} if code == 0 else {"ok": False, "error": out or NO_TABLET}


def _tablet_wake_and_open() -> dict:
    """"Voltei para a Oficina": acorda o tablet, destrava com o PIN (se houver trava) e abre o Moonlight na sessão do PC.
    O PIN vem de `JARVIS_TABLET_PIN` (.env, fora do Git), só dígitos; nunca é logado nem devolvido. Nunca levanta."""
    if shutil.which("adb") is None:
        return {"ok": False, "error": "adb não está instalado no PC"}
    target, via = _tablet_target()
    if target is None:
        return {"ok": False, "error": NO_TABLET}

    def sh(*args: str) -> tuple[int, str]:
        return _adb("-s", target, "shell", *args)

    code, out = sh("input", "keyevent", KEY_WAKEUP)
    if code != 0:
        return {"ok": False, "error": out or NO_TABLET}
    def keyguard() -> bool:
        return "isKeyguardShowing=true" in sh("dumpsys", "window")[1]

    for _ in range(10):   # espera a tela ligar de verdade (até ~5 s) antes de mexer nela
        if "mScreenOnFully=true" in sh("dumpsys", "window")[1]:
            break
        time.sleep(0.5)
    time.sleep(1.0)
    pin = settings.tablet_pin
    locked = keyguard()
    if locked and not (pin and re.fullmatch(r"\d{4,16}", pin)):
        return {"ok": False, "error": "tablet travado e JARVIS_TABLET_PIN não está configurado"}
    if locked:
        _, size = sh("wm", "size")
        m = re.search(r"(\d+)x(\d+)", size)
        side = min(int(m.group(1)), int(m.group(2))) if m else 1600   # lado menor: o deslize cabe em retrato e paisagem
        for _attempt in range(2):   # no máximo 2 tentativas: PIN errado repetido bloquearia o tablet
            sh("input", "swipe", str(side // 2), str(int(side * 0.83)), str(side // 2), str(int(side * 0.28)), "250")
            time.sleep(1.2)
            sh("input", "text", pin)
            time.sleep(0.6)
            if keyguard():
                sh("input", "keyevent", "66")   # OK/ENTER (só se ainda travado: se a One UI já confirmou, o ENTER iria ao app)
            for _ in range(8):
                time.sleep(0.5)
                if not keyguard():
                    break
            if not keyguard():
                break
        else:
            return {"ok": False, "error": "não consegui destravar o tablet (PIN errado?)"}
    code, out = sh("am", "start", "-n", "com.limelight/.ShortcutTrampoline", "--es", "UUID", settings.tablet_moonlight_uuid,
                   "--es", "Name", settings.tablet_moonlight_name)
    if code != 0:
        return {"ok": False, "error": "tablet acordou, mas não abri o Moonlight"}
    # O atalho abre a lista de apps do PC; um toque no tile (sessão ativa ou "Desktop") entra na transmissão.
    time.sleep(4.0)
    x, y = settings.tablet_moonlight_tap
    sh("input", "tap", str(x), str(y))
    time.sleep(2.0)
    if "com.limelight" not in sh("dumpsys", "window")[1].split("mCurrentFocus=")[-1][:120]:
        return {"ok": False, "error": "abri o Moonlight, mas não consegui entrar na sessão do PC"}
    return {"ok": True, "via": via}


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
        write_json(self._path(), state, private=False)

    def status(self) -> dict:
        return self._load()

    async def leave(self) -> dict:
        """Apaga telas (PC e notebook) e a luz da RAM; o tablet vê `away` e apaga a dele."""
        self._save({"away": True, "since": time.strftime("%Y-%m-%dT%H:%M:%S")})  # antes: o tablet já começa a apagar
        screens = await sexta_feira.screens_off()
        lights = await lighting.sleep_mode(True)
        screens["components"]["tablet"] = await asyncio.to_thread(_tablet_key, KEY_SLEEP)
        log.info("saindo de casa: telas %s", {n: r["ok"] for n, r in screens["components"].items()})
        _log_failures("saindo de casa", screens["components"])
        return {"away": True, "screens": screens["components"], "lights_off": lights}

    async def come_back(self) -> dict:
        """Acende as telas e devolve a luz da RAM (a menos que o modo sono esteja ativo)."""
        was_away = self._load()["away"]
        self._save({"away": False, "since": None})
        screens = await sexta_feira.screens_on()
        screens["components"]["tablet"] = await asyncio.to_thread(_tablet_wake_and_open)
        lights = None
        if not sleep.status().get("active"):  # dormindo: a luz continua apagada
            lights = await lighting.sleep_mode(False)
        woke = None
        flag = Path(settings.night_flag_path)
        if flag.exists():   # amanheceu depois do "boa noite": o setup foi reiniciado, então reativa tudo como estava
            try:
                await sleep.stop()
                lights = await lighting.sleep_mode(False)
                woke = await sexta_feira.activate()
            except Exception as exc:  # noqa: BLE001
                log.warning("cheguei: reativação da manhã falhou: %s", exc)
            if woke and woke.get("active"):   # notebook ainda na tela de senha: mantém a marca e o próximo 'cheguei' tenta de novo
                flag.unlink(missing_ok=True)
        log.info("voltei para casa: telas %s", {n: r["ok"] for n, r in screens["components"].items()})
        _log_failures("voltei para casa", screens["components"])
        return {"away": False, "was_away": was_away, "screens": screens["components"], "lights_restored": lights, "sexta_feira": woke}


WATCH_SECONDS = 300
WATCH_FAILS = 2   # falhas seguidas antes de avisar (evita alarme por soluço de rede)


class TabletWatch:
    """Vigia o `adb` do tablet: se a Depuração por Wi-Fi cair (reinício do Android, sessão travada), avisa o usuário no
    notebook uma vez e avisa de novo quando voltar. Só lê e notifica; nunca mexe no tablet."""

    def __init__(self) -> None:
        self.fails = 0
        self.warned = False

    def _reachable(self) -> bool:
        host = settings.sexta_tablet_lan_host
        return bool(host) and subprocess.run(["ping", "-c1", "-W1", host], capture_output=True).returncode == 0

    def check(self) -> tuple[str, bool] | None:
        """Devolve (texto, caiu) a notificar, ou None. Roda em thread (adb e varredura são bloqueantes)."""
        if shutil.which("adb") is None or not settings.sexta_tablet_lan_host:
            return None
        target, _ = _tablet_target()
        if target is not None:
            self.fails = 0
            return ("Tablet com adb de volta.", False) if self.warned else None
        self.fails += 1
        if self.fails < WATCH_FAILS or self.warned:
            return None
        if self._reachable():
            return ("Tablet sem adb: no tablet, Opções do desenvolvedor > Depuração por Wi-Fi, desligue e ligue de novo.", True)
        return ("Tablet fora da rede (desligado ou sem Wi-Fi): o Jarvis não consegue apagá-lo nem acordá-lo.", True)

    async def run_forever(self) -> None:
        while True:
            try:
                found = await asyncio.to_thread(self.check)
                if found:
                    text, down = found
                    try:
                        if settings.tablet_watch_notify:
                            await files.notify("notebook", text)
                    except Exception as exc:  # noqa: BLE001  notebook desligado: tenta de novo no próximo ciclo
                        log.warning("tablet watch: não consegui avisar (%s): %s", exc, text)
                    else:
                        self.warned = down
                        log.warning("tablet watch: %s", text)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("falha na vigia do tablet")
            await asyncio.sleep(WATCH_SECONDS)


presence = PresenceService()
tablet_watch = TabletWatch()
