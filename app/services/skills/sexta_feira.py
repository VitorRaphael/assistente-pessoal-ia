"""Protocolo Sexta Feira: junta os aparelhos do usuário numa "mesa" controlada a partir do NOTEBOOK.

O PC é o data center (headless, roda a IA); o notebook é a mesa de trabalho (teclado, mouse, fone, tela). Quando ativo:
- **Áudio**: o áudio do PC sai por RTP (PipeWire) pela tailnet e toca na saída de áudio do notebook (alto-falantes; se houver fone conectado, ele assume).
- **Teclado e mouse**: o notebook é o servidor do Deskflow (o pedido de permissão do portal aparece nele); o PC é o
  cliente. A ordem dos aparelhos (esquerda -> direita) define de que lado o mouse atravessa.
- **Tablet e celular (Android)**: viram janelas do scrcpy NO NOTEBOOK (adb sem fio pela tailnet), controladas pelo
  teclado/mouse do notebook; o áudio deles sai na saída de áudio do notebook.

Segurança: o LLM só escolhe entre ações fixas (ligar, desligar, ordem dos aparelhos). Nada é executado por shell;
as ações vão ao script restrito `scripts/sexta-feira` (no PC, chamado direto; no notebook, via SSH com comando
forçado), e tudo que vai nele é validado aqui antes (IP da tailnet, porta numérica).
"""
import asyncio
import ipaddress
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

from app.core.config import settings
from app.core.jsonfile import write_json
from app.services.skills.base import SkillError, graphical_env

log = logging.getLogger(__name__)

DEVICE_LABELS = {"pc": "PC", "notebook": "notebook", "tablet": "tablet", "phone": "celular"}
DEFAULT_ORDER = ["pc", "notebook", "phone"]  # tablet fora (usa Sunshine/Moonlight); o celular entra só com o áudio (2026-10-13)
ANDROID = ("tablet", "phone")
AUDIO_ONLY = ("phone",)  # o celular só empresta o áudio (scrcpy sem janela) ao fone do notebook; chamadas não passam

DESKFLOW_CORE = "deskflow-core"
INPUT_SETTLE = 2.0  # espera o cliente Deskflow conectar antes de conferir se ele continua vivo
SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "sexta-feira"
USER_STATE = Path.home() / ".cache" / "sexta-feira"  # onde o script guarda pidfiles (PC e notebook)
SSH_TIMEOUT = 20.0
# O notebook suspende (ou perde o Wi-Fi) e some da tailnet: nenhum comando o acorda de longe.
UNREACHABLE_SIGNS = ("timed out", "No route to host", "Connection refused", "Network is unreachable", "Could not resolve")
NOTEBOOK_UNREACHABLE = "notebook inacessível pela rede (suspenso, com a tampa fechada, ou sem Wi-Fi)"
RETRY_PAUSE = 3.0  # segundos antes da 2ª tentativa
SHOT_SSH_TIMEOUT = 150
ANDROID_SSH_TIMEOUT = 75.0   # achar a porta da depuração por Wi-Fi (mDNS + varredura) leva até ~40 s na 1ª vez
LOCAL_TIMEOUT = 30.0
PACKAGES = {"deskflow-core": "deskflow", "ssh": "openssh-client"}

def normalize_device(name: str) -> str:
    """'Celular', 'telefone', 'Tab' ... -> id canônico (pc/notebook/tablet/phone). Desconhecido -> SkillError."""
    from app.services.devices import devices  # import tardio: o registro importa este módulo para executar
    return devices.get(name).id


def validate_order(order) -> list[str]:
    """Ordem da esquerda para a direita. Precisa conter o notebook (é onde ficam os periféricos) e não repetir."""
    if isinstance(order, str):  # modelos pequenos mandam "pc, notebook, tablet" como texto
        order = [p for p in re.split(r"[,;]|\s+e\s+|\s+depois\s+", order) if p.strip()]
    if not isinstance(order, (list, tuple)) or not order:
        raise SkillError("Informe a ordem dos aparelhos da esquerda para a direita, ex.: PC, notebook, tablet")
    devices = [normalize_device(item) for item in order]
    if len(set(devices)) != len(devices):
        raise SkillError("Cada aparelho só pode aparecer uma vez na ordem")
    if "notebook" not in devices:
        raise SkillError("O notebook precisa estar na ordem: é nele que o teclado, o mouse e o fone estão ligados")
    return devices


def pc_side(order: list[str]) -> str | None:
    """De que lado do notebook o PC fica ("left"/"right"). None se o notebook não está na ordem.

    Android (scrcpy) são janelas no PC, não telas do Deskflow; só PC e notebook atravessam a borda.
    """
    if "notebook" not in order or "pc" not in order:
        return None
    return "left" if order.index("pc") < order.index("notebook") else "right"


def read_restore_token(ini: Path) -> str | None:
    """Token do portal (`xdpRestoreToken`) que o Deskflow grava no próprio .ini: é ele que faz o GNOME lembrar a permissão."""
    try:
        match = re.search(r"^xdpRestoreToken=([\w-]+)$", ini.read_text(), re.MULTILINE)
    except OSError:
        return None
    return match.group(1) if match else None


def deskflow_client_settings(host: str, port: int, token: str | None = None) -> str:
    """Settings (QSettings .ini) do `deskflow-core client -s` do PC: conecta no servidor do notebook pela tailnet.

    TLS desligado: o tráfego já vai dentro do WireGuard do Tailscale e o aceite de fingerprint seria interativo.
    """
    keep = f"xdpRestoreToken={token}\n" if token else ""
    return f"[core]\nscreenName=pc\n[client]\nremoteHost={host}:{port}\n{keep}[security]\ntlsEnabled=false\n"


def _check_tailnet_ip(value: str) -> str:
    try:
        ip = ipaddress.ip_address(value)
    except ValueError as exc:
        raise SkillError(f"IP inválido para o protocolo: {value!r}") from exc
    if ip.version != 4 or ip not in ipaddress.ip_network("100.64.0.0/10"):
        raise SkillError(f"{value} não é um IP da tailnet (100.64.0.0/10)")
    return str(ip)


def _check_port(value: int) -> int:
    port = int(value)
    if not 1 <= port <= 65535:
        raise SkillError(f"Porta inválida: {port}")
    return port


class _Slot:
    """Um processo de longa duração (receptor RTP, servidor Deskflow, scrcpy), controlado por pidfile.

    O pidfile deixa o protocolo sobreviver ao restart do serviço do JARVIS; `marker` confere em /proc que o PID
    ainda é o nosso processo (e não um número reaproveitado).
    """

    def __init__(self, name: str, marker: str, base: Path | None = None) -> None:
        self.name = name
        self.marker = marker
        self.base = base  # pidfile gerenciado por outro programa (o script) fica fora de sexta_run_dir
        self._proc: subprocess.Popen | None = None  # para recolher (poll) o filho que morreu e não virar zumbi

    @property
    def pidfile(self) -> Path:
        return (self.base or Path(settings.sexta_run_dir)) / f"{self.name}.pid"

    @property
    def logfile(self) -> Path:
        return (self.base or Path(settings.sexta_run_dir)) / f"{self.name}.log"

    def log_tail(self, lines: int = 5) -> str:
        try:
            return " | ".join(self.logfile.read_text(errors="replace").strip().splitlines()[-lines:])
        except OSError:
            return ""

    def pid(self) -> int | None:
        if self._proc is not None:
            self._proc.poll()
        try:
            pid = int(self.pidfile.read_text().strip())
            cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
            state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        except (OSError, ValueError, IndexError):
            return None
        return pid if self.marker in cmdline and state != "Z" else None

    def start(self, argv: list[str]) -> int:
        current = self.pid()
        if current is not None:
            return current
        self.pidfile.parent.mkdir(parents=True, exist_ok=True)
        with open(self.logfile, "wb") as out:  # saída do processo guardada: sem ela não dá para saber por que morreu
            proc = subprocess.Popen(
                argv, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=True,
                env=graphical_env(),
            )
        self._proc = proc
        self.pidfile.write_text(str(proc.pid))
        return proc.pid

    def stop(self) -> bool:
        pid = self.pid()
        self.pidfile.unlink(missing_ok=True)
        if pid is None:
            return False
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            return False
        return True


def _run_sync(argv: list[str], timeout: float) -> tuple[int, str]:
    """Executa sem shell; a saída vai a um arquivo temporário (não a um pipe), então um filho que fica rodando
    em segundo plano (pipewire, vigia) não segura a chamada. Timeout vira SkillError."""
    with tempfile.TemporaryFile() as out:
        try:
            # sessão própria: no tempo esgotado mata o GRUPO (pw-dump, gsettings, adb, find...), não só o bash. Os filhos longos
            # que o script quer manter vivos fazem o próprio setsid e não são afetados.
            proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, env=graphical_env(),
                                    start_new_session=True)
        except OSError as exc:
            raise SkillError(f"Não consegui executar {argv[0]}: {exc}") from exc
        try:
            code = proc.wait(timeout)
        except subprocess.TimeoutExpired as exc:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()
            proc.wait()
            raise SkillError(f"Tempo esgotado em {argv[0]}") from exc
        out.seek(0)
        return code, out.read().decode(errors="replace").strip()


async def _run(argv: list[str], timeout: float) -> tuple[int, str]:
    """Executa sem shell e devolve (código, stdout+stderr). Timeout vira SkillError."""
    return await asyncio.to_thread(_run_sync, argv, timeout)


def _need(exe: str) -> None:
    if shutil.which(exe) is None:
        raise SkillError(f"O programa '{exe}' não está instalado no PC. Instale com: sudo apt install {PACKAGES.get(exe, exe)}")


class SextaFeiraService:
    def __init__(self) -> None:
        self.audio_tx = _Slot("audio-tx", "rtp-sink.conf", base=USER_STATE)  # iniciado pelo script, no PC
        self.input_cli = _Slot("input-client", DESKFLOW_CORE)
        self._lock = asyncio.Lock()   # ativar/desativar/configurar um de cada vez

    # --- estado persistido -----------------------------------------------------------------------

    def _load(self) -> dict:
        try:
            data = json.loads(Path(settings.sexta_state_path).read_text())
            android = [d for d in data.get("android", []) if d in ANDROID]
            return {"active": bool(data.get("active")), "order": validate_order(data.get("order") or DEFAULT_ORDER),
                    "android": android}
        except (OSError, ValueError, SkillError):
            return {"active": False, "order": list(DEFAULT_ORDER), "android": []}

    def _save(self, state: dict) -> None:
        write_json(settings.sexta_state_path, state, private=False, indent=2)

    def _running(self, state: dict | None = None) -> dict[str, bool]:
        android = (state or self._load())["android"]
        return {
            "audio": self.audio_tx.pid() is not None,
            "input": self.input_cli.pid() is not None,
            **{DEVICE_LABELS[d]: d in android for d in ANDROID},
        }

    def _is_active(self, state: dict) -> bool:
        """Ativa de verdade = marcada no arquivo E com algo rodando (depois de um reboot o arquivo fica velho).

        Só os processos do PC são conferidos; as janelas do Android contam pelo que o arquivo diz.
        """
        local = self._running(state)
        return state["active"] and (local["audio"] or local["input"])

    def status(self) -> dict:
        state = self._load()
        return {
            "active": self._is_active(state),
            "order": [DEVICE_LABELS[d] for d in state["order"]],
            "running": self._running(state),
        }

    # --- script restrito (PC: direto; notebook: SSH com comando forçado) -------------------------

    def _ssh_argv(self, remote: str, reuse: bool = True) -> list[str]:
        host = settings.sexta_notebook_host
        target = f"{settings.sexta_notebook_user}@{host}" if settings.sexta_notebook_user else host
        mux = []
        if reuse:  # várias chamadas seguidas (supervisão) dividem uma conexão: sem refazer o handshake a cada quadro
            sock = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or "/tmp", "jarvis-ssh-%C")
            mux = ["-o", "ControlMaster=auto", "-o", f"ControlPath={sock}", "-o", "ControlPersist=120"]
        return [
            "ssh", "-i", os.path.expanduser(settings.sexta_ssh_key), "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
            "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=accept-new", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
            *mux, target, remote,
        ]

    async def _notebook(self, *parts: str) -> str:
        """Ações fixas do script restrito do notebook; os argumentos já chegam validados."""
        _need("ssh")
        slow = parts[:1] == ("android",) and parts[1:2] != ("off",)
        shot = parts[:2] == ("screen", "shot") or parts[:1] == ("keys",)  # a 1ª captura espera um clique de autorização na tela do notebook
        timeout = SHOT_SSH_TIMEOUT if shot else ANDROID_SSH_TIMEOUT if slow else SSH_TIMEOUT
        code, out = await _run(self._ssh_argv(" ".join(parts)), timeout)
        if code == 255 and not shot and any(t in out for t in UNREACHABLE_SIGNS):
            # Wi-Fi com economia de energia deixa a máquina muda por ~10 s mesmo acordada (visto em 17/10 19:29): 1 nova tentativa
            await asyncio.sleep(RETRY_PAUSE)
            code, out = await _run(self._ssh_argv(" ".join(parts)), timeout)
        if code != 0:
            if code == 255 and any(t in out for t in UNREACHABLE_SIGNS):  # o SSH nem chegou lá: a máquina está fora da rede
                raise SkillError(NOTEBOOK_UNREACHABLE)
            raise SkillError(f"Notebook não respondeu ({' '.join(parts[:3])}): {out or f'código {code}'}")
        return out or "ok"

    async def _local(self, *parts: str) -> str:
        """Mesmo script, rodando aqui no PC."""
        if not SCRIPT.exists():
            raise SkillError(f"Script {SCRIPT} não encontrado")
        code, out = await _run([str(SCRIPT), *parts], LOCAL_TIMEOUT)
        if code != 0:
            raise SkillError(f"PC ({' '.join(parts[:3])}): {out or f'código {code}'}")
        return out or "ok"

    # --- componentes -----------------------------------------------------------------------------

    async def _audio_on(self) -> str:
        """Áudio do PC -> saída de áudio do notebook (alto-falantes ou fone, o que estiver ativo): o receptor sobe no notebook antes, depois o PC passa a enviar."""
        nb_ip = _check_tailnet_ip(settings.sexta_notebook_ip)
        port = _check_port(settings.sexta_audio_port)
        await self._notebook("audio", "recv", "on", str(port))
        await self._local("audio", "send", "on", nb_ip, str(port))
        return "PC -> áudio do notebook (RTP)"

    async def _screens_on(self) -> str:
        """Telas do PC e do notebook ficam ligadas (sem apagar/bloquear/suspender) até a Sexta Feira sair ou um 'desligar telas'."""
        from app.services.skills.sleep import sleep  # import tardio: o modo sono também usa a Sexta Feira
        mode = ("night", "tela apaga sozinha (modo sono ativo)") if sleep.suspends_keepawake() else ("awake", "telas do PC e do notebook sempre ligadas")
        await self._notebook("screen", mode[0], "on")
        await self._local("screen", mode[0], "on")
        return mode[1]

    async def _screens_restore(self) -> str:
        from app.services.skills.sleep import sleep
        if sleep.suspends_keepawake():  # dormindo: não volta ao tempo normal, mantém a tela apagando em 30 s
            return "modo sono ativo: as telas seguem apagando sozinhas"
        notes = []
        for run in (self._local, self._notebook):
            try:
                await run("screen", "awake", "off")
            except SkillError as exc:
                notes.append(str(exc))
        if notes:
            raise SkillError("; ".join(notes))
        return "telas voltaram ao tempo normal"

    async def screens_off(self) -> dict:
        """Comando explícito do usuário: apaga já as telas do PC e do notebook (mexeu no mouse/teclado, acendem)."""
        names = ("pc", "notebook", "teclado")   # LED do teclado do notebook
        got = await asyncio.gather(self._guard(self._local("screen", "off")), self._guard(self._notebook("screen", "off")),
                                   self._guard(self._notebook("keyboard", "led", "off")))
        return {"components": dict(zip(names, got, strict=True))}

    async def screens_on(self) -> dict:
        """Acende já as telas do PC e do notebook (desfaz `screens_off`; "voltei para casa")."""
        names = ("pc", "notebook", "teclado")
        got = await asyncio.gather(self._guard(self._local("screen", "on")), self._guard(self._notebook("screen", "on")),
                                   self._guard(self._notebook("keyboard", "led", "on")))
        return {"components": dict(zip(names, got, strict=True))}

    async def _audio_off(self) -> str:
        notes = []
        try:
            await self._local("audio", "send", "off")
        except SkillError as exc:
            notes.append(str(exc))
        try:
            await self._notebook("audio", "recv", "off")
        except SkillError as exc:
            notes.append(f"notebook: {exc}")
        return "; ".join(notes) or "desligado"

    async def _input_on(self, order: list[str]) -> str:
        side = pc_side(order)
        if side is None:
            await self._input_off()
            return "PC ou notebook fora da ordem: nada a compartilhar"
        _need(DESKFLOW_CORE)
        nb_ip = _check_tailnet_ip(settings.sexta_notebook_ip)
        port = _check_port(settings.sexta_deskflow_port)
        run_dir = Path(settings.sexta_run_dir)
        run_dir.mkdir(parents=True, exist_ok=True)
        ini = run_dir / "deskflow-client.ini"
        # Reescrever o .ini sem o token faria o portal pedir permissão na tela do PC a cada ativação.
        ini.write_text(deskflow_client_settings(nb_ip, port, read_restore_token(ini)))
        await asyncio.to_thread(self.input_cli.stop)  # a ordem pode ter mudado: reinicia com a config nova
        await self._notebook("input", "server", "on", nb_ip, str(port), side)  # o servidor sobe primeiro
        await asyncio.to_thread(self.input_cli.start, [DESKFLOW_CORE, "client", "-s", str(ini.resolve()), "--new-instance"])
        await asyncio.sleep(INPUT_SETTLE)
        if await asyncio.to_thread(self.input_cli.pid) is None:
            raise SkillError(f"O cliente Deskflow do PC encerrou logo depois de subir: {self.input_cli.log_tail() or 'sem log'}")
        return f"PC {'à esquerda' if side == 'left' else 'à direita'} do notebook"

    async def _input_off(self) -> str:
        notes = []
        await asyncio.to_thread(self.input_cli.stop)
        try:
            await self._notebook("input", "server", "off")
        except SkillError as exc:
            notes.append(f"notebook: {exc}")
        return "; ".join(notes) or "desligado"

    def _android_host(self, device: str) -> str:
        return _check_tailnet_ip({"tablet": settings.sexta_tablet_host, "phone": settings.sexta_phone_host}[device])

    async def _android_on(self, device: str) -> str:
        """A janela do scrcpy abre no notebook (adb dele, pela tailnet): usa o teclado, o mouse e o áudio do notebook."""
        host, port = self._android_host(device), _check_port(settings.sexta_adb_port)
        if device in AUDIO_ONLY:
            await self._notebook("android", "audio", host, str(port))
            return "áudio no fone do notebook"
        await self._notebook("android", "on", host, str(port), f"Sexta-Feira-{DEVICE_LABELS[device]}")
        return "janela aberta no notebook"

    async def _android_off(self, device: str) -> str:
        host, port = self._android_host(device), _check_port(settings.sexta_adb_port)
        await self._notebook("android", "off", host, str(port))
        return "desligado"

    # --- API pública -----------------------------------------------------------------------------

    @staticmethod
    async def _guard(coro) -> dict:
        try:
            return {"ok": True, "detail": await coro}
        except SkillError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception as exc:  # um componente com bug não derruba os outros
            log.exception("falha inesperada no protocolo Sexta Feira")
            return {"ok": False, "error": f"Erro interno: {exc!r}"}

    async def activate(self) -> dict:
        async with self._lock:   # tablet, celular e voz podem pedir ao mesmo tempo: sem trava subiam 2 processos de áudio
            return await self._activate()

    async def _activate(self) -> dict:
        state = self._load()
        order = state["order"]
        both = "pc" in order  # áudio e teclado só fazem sentido com o PC na mesa
        steps: dict[str, object] = {"audio": self._audio_on() if both else None,
                                    "input": self._input_on(order) if both else None,
                                    "screens": self._screens_on()}
        for device in ANDROID:
            steps[DEVICE_LABELS[device]] = self._android_on(device) if device in order else None
        names = [n for n, coro in steps.items() if coro is not None]
        results = await asyncio.gather(*(self._guard(steps[n]) for n in names))
        components = dict(zip(names, results))
        android = [d for d in ANDROID if components.get(DEVICE_LABELS[d], {}).get("ok")]
        any_ok = any(r["ok"] for r in components.values())
        self._save({"active": any_ok or state["active"], "order": order, "android": android})
        log.info("Sexta Feira ativada: %s", {n: r["ok"] for n, r in components.items()})
        for n, r in components.items():
            if not r["ok"]:
                log.warning("Sexta Feira: componente '%s' falhou: %s", n, r.get("error"))
        return {"active": any_ok or state["active"], "order": [DEVICE_LABELS[d] for d in order], "components": components}

    async def deactivate(self) -> dict:
        async with self._lock:
            return await self._deactivate()

    async def _deactivate(self) -> dict:
        state = self._load()
        steps = {"audio": self._audio_off(), "input": self._input_off(), "screens": self._screens_restore(),
                 **{DEVICE_LABELS[d]: self._android_off(d) for d in ANDROID if d in state["android"]}}   # Android que não estava ligado: nada a desfazer (poupava 1-3 s)
        results = await asyncio.gather(*(self._guard(c) for c in steps.values()))
        self._save({"active": False, "order": state["order"], "android": []})
        log.info("Sexta Feira desativada")
        return {"active": False, "components": dict(zip(steps, results))}

    async def configure(self, order) -> dict:
        async with self._lock:
            return await self._configure(order)

    async def _configure(self, order) -> dict:
        """Define a ordem esquerda -> direita. Só com a Sexta Feira ativa (pedido do usuário); reaplica tudo."""
        state = self._load()
        if not self._is_active(state):
            raise SkillError("A Sexta Feira não está ativa. Ative primeiro ('ativar sexta feira') e depois configure.")
        new_order = validate_order(order)
        android = list(state["android"])
        result: dict = {"order": [DEVICE_LABELS[d] for d in new_order],
                        "note": "tablet e celular são janelas no notebook: a posição só vale para o PC"}
        result["input"] = await self._guard(self._input_on(new_order))
        if "pc" in new_order:
            result["audio"] = await self._guard(self._audio_on())
        else:
            await self._guard(self._audio_off())
        for device in ANDROID:
            label = DEVICE_LABELS[device]
            if device in new_order:
                result[label] = await self._guard(self._android_on(device))
                if result[label]["ok"] and device not in android:
                    android.append(device)
            else:
                await self._guard(self._android_off(device))
                android = [d for d in android if d != device]
        self._save({"active": True, "order": new_order, "android": android})
        return result


sexta_feira = SextaFeiraService()
