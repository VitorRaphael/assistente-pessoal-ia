"""Protocolo Sexta Feira: junta os aparelhos do usuário numa "mesa" só, ligada/desligada sob demanda.

Quando ativo:
- **Áudio unificado**: o notebook manda o áudio dele por RTP (PipeWire) pela tailnet; o PC recebe e toca no fone
  ligado ao PC. O áudio do tablet/celular chega pelo scrcpy (que já traz o som do Android).
- **Teclado e mouse**: o PC (com os periféricos) é o servidor do Deskflow; o notebook é o cliente. A ordem dos
  aparelhos (esquerda -> direita) define de que lado de cada tela o mouse atravessa.
- **Tablet e celular (Android)**: viram janelas do scrcpy no PC, controladas pelo mouse/teclado do PC (adb via Tailscale).

Segurança: o LLM só escolhe entre ações fixas (ligar, desligar, ordem dos aparelhos). Nada é executado por shell;
no notebook só roda o script restrito `scripts/notebook/sexta-feira` (SSH com comando forçado), e tudo que vai
nele é validado aqui antes (IP da tailnet, porta numérica).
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
import unicodedata
from pathlib import Path

from app.core.config import settings
from app.services.skills.base import SkillError

log = logging.getLogger(__name__)

DEVICES = ("pc", "notebook", "tablet", "phone")
DEVICE_LABELS = {"pc": "PC", "notebook": "notebook", "tablet": "tablet", "phone": "celular"}
ALIASES: dict[str, str] = {
    "pc": "pc", "computador": "pc", "desktop": "pc", "maquina": "pc", "servidor": "pc", "jarvis": "pc",
    "computador principal": "pc", "torre": "pc",
    "notebook": "notebook", "laptop": "notebook", "note": "notebook", "portatil": "notebook",
    "tablet": "tablet", "tab": "tablet", "tab s10": "tablet", "galaxy tab": "tablet",
    "celular": "phone", "telefone": "phone", "phone": "phone", "smartphone": "phone", "s24": "phone",
    "galaxy": "phone", "cel": "phone",
}
DEFAULT_ORDER = ["pc", "notebook", "tablet", "phone"]
ANDROID = ("tablet", "phone")

DESKFLOW_CORE = "deskflow-core"
PIPEWIRE = "pipewire"
SSH_TIMEOUT = 20.0
ADB_TIMEOUT = 10.0
INSTALL_HINT = "Instale com: sudo apt install scrcpy adb deskflow"

# `source.ip` com um IP específico faz o PipeWire conectar o socket UDP a ele e descartar pacotes de qualquer outro
# remetente (o notebook, que tem outro IP e porta de origem aleatória, ficava mudo). 0.0.0.0 aceita o notebook; a
# exposição na rede local é barrada pelo firewall do PC (ufw nega entrada por padrão; o Tailscale libera tailscale0).
_RTP_SOURCE_CONF = """context.modules = [
  {{ name = libpipewire-module-protocol-native }}
  {{ name = libpipewire-module-client-node }}
  {{ name = libpipewire-module-adapter }}
  {{ name = libpipewire-module-rtp-source
    args = {{
      local.ifname = tailscale0
      source.ip = 0.0.0.0
      source.port = {port}
      sess.latency.msec = 80
      node.name = sexta-feira-rtp-in
      node.description = "Sexta Feira (audio do notebook)"
      stream.props = {{ media.class = Stream/Output/Audio }}
    }}
  }}
]
"""


def normalize_device(name: str) -> str:
    """'Celular', 'telefone', 'Tab' ... -> id canônico (pc/notebook/tablet/phone). Desconhecido -> SkillError."""
    text = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode().lower()
    key = " ".join(re.sub(r"[^a-z0-9 ]", " ", text).split())
    device = ALIASES.get(key)
    if device is None:
        raise SkillError(f"Aparelho desconhecido: {name!r}. Use: PC, notebook, tablet, celular")
    return device


def validate_order(order) -> list[str]:
    """Ordem da esquerda para a direita. Precisa conter o PC (ele é o centro da mesa) e não repetir aparelhos."""
    if isinstance(order, str):  # modelos pequenos mandam "pc, notebook, tablet" como texto
        order = [p for p in re.split(r"[,;]|\s+e\s+|\s+depois\s+", order) if p.strip()]
    if not isinstance(order, (list, tuple)) or not order:
        raise SkillError("Informe a ordem dos aparelhos da esquerda para a direita, ex.: PC, notebook, tablet")
    devices = [normalize_device(item) for item in order]
    if len(set(devices)) != len(devices):
        raise SkillError("Cada aparelho só pode aparecer uma vez na ordem")
    if "pc" not in devices:
        raise SkillError("O PC precisa estar na ordem: é nele que o teclado e o mouse estão ligados")
    return devices


def deskflow_config(order: list[str]) -> str | None:
    """Config do servidor Deskflow para as telas que atravessam a borda (só PC e notebook).

    Android (scrcpy) são janelas no PC, não telas do Deskflow. Devolve None se o notebook não está na ordem.
    """
    if "notebook" not in order:
        return None
    pc_left = order.index("pc") < order.index("notebook")
    pc_side, nb_side = ("right", "left") if pc_left else ("left", "right")
    return (
        "section: screens\n\tpc:\n\tnotebook:\nend\n"
        f"section: links\n\tpc:\n\t\t{pc_side} = notebook\n\tnotebook:\n\t\t{nb_side} = pc\nend\n"
    )


def deskflow_server_settings(ip: str, port: int, layout: Path) -> str:
    """Settings (QSettings .ini) do `deskflow-core server -s` na 1.26: escuta só no IP da tailnet, layout externo.

    TLS desligado: o tráfego já vai dentro do WireGuard do Tailscale e o aceite de fingerprint seria interativo.
    """
    return (
        f"[core]\nscreenName=pc\nport={port}\ninterface={ip}\n"
        f"[server]\nexternalConfig=true\nexternalConfigFile={layout}\n"
        "[security]\ntlsEnabled=false\n"
    )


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

    def __init__(self, name: str, marker: str) -> None:
        self.name = name
        self.marker = marker

    @property
    def pidfile(self) -> Path:
        return Path(settings.sexta_run_dir) / f"{self.name}.pid"

    def pid(self) -> int | None:
        try:
            pid = int(self.pidfile.read_text().strip())
            cmdline = Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace")
        except (OSError, ValueError):
            return None
        return pid if self.marker in cmdline else None

    def start(self, argv: list[str]) -> int:
        current = self.pid()
        if current is not None:
            return current
        self.pidfile.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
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


async def _run(argv: list[str], timeout: float) -> tuple[int, str]:
    """Executa sem shell e devolve (código, stdout+stderr). Timeout vira SkillError."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError as exc:
        proc.kill()
        raise SkillError(f"Tempo esgotado em {argv[0]}") from exc
    except OSError as exc:
        raise SkillError(f"Não consegui executar {argv[0]}: {exc}") from exc
    return proc.returncode or 0, out.decode(errors="replace").strip()


def _need(exe: str) -> None:
    if shutil.which(exe) is None:
        raise SkillError(f"O programa '{exe}' não está instalado no PC. {INSTALL_HINT}")


class SextaFeiraService:
    def __init__(self) -> None:
        self.audio_rx = _Slot("audio-rx", "rtp-source.conf")
        self.input_srv = _Slot("input-server", DESKFLOW_CORE)
        self.android = {d: _Slot(f"scrcpy-{d}", "scrcpy") for d in ANDROID}
        self._adb_lock = asyncio.Lock()

    # --- estado persistido -----------------------------------------------------------------------

    def _load(self) -> dict:
        try:
            data = json.loads(Path(settings.sexta_state_path).read_text())
            return {"active": bool(data.get("active")), "order": validate_order(data.get("order") or DEFAULT_ORDER)}
        except (OSError, ValueError, SkillError):
            return {"active": False, "order": list(DEFAULT_ORDER)}

    def _save(self, state: dict) -> None:
        path = Path(settings.sexta_state_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
        tmp.replace(path)

    def _running(self) -> dict[str, bool]:
        return {
            "audio": self.audio_rx.pid() is not None,
            "input": self.input_srv.pid() is not None,
            **{DEVICE_LABELS[d]: slot.pid() is not None for d, slot in self.android.items()},
        }

    def _is_active(self, state: dict) -> bool:
        """Ativa de verdade = marcada no arquivo E com algo rodando (depois de um reboot o arquivo fica velho)."""
        return state["active"] and any(self._running().values())

    def status(self) -> dict:
        state = self._load()
        return {
            "active": self._is_active(state),
            "order": [DEVICE_LABELS[d] for d in state["order"]],
            "running": self._running(),
        }

    # --- notebook (SSH, comando forçado) ---------------------------------------------------------

    def _ssh_argv(self, remote: str) -> list[str]:
        host = settings.sexta_notebook_host
        target = f"{settings.sexta_notebook_user}@{host}" if settings.sexta_notebook_user else host
        return [
            "ssh", "-i", os.path.expanduser(settings.sexta_ssh_key), "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
            "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=accept-new", target, remote,
        ]

    async def _notebook(self, *parts: str) -> str:
        """Ações fixas do script restrito do notebook; os argumentos já chegam validados."""
        _need("ssh")
        code, out = await _run(self._ssh_argv(" ".join(parts)), SSH_TIMEOUT)
        if code != 0:
            raise SkillError(f"Notebook não respondeu ({parts[0]} {parts[1]}): {out or f'código {code}'}")
        return out or "ok"

    # --- componentes -----------------------------------------------------------------------------

    async def _audio_on(self) -> str:
        _need(PIPEWIRE)
        port = _check_port(settings.sexta_audio_port)
        ip = _check_tailnet_ip(settings.sexta_pc_ip)
        conf = Path(settings.sexta_run_dir) / "rtp-source.conf"
        conf.parent.mkdir(parents=True, exist_ok=True)
        conf.write_text(_RTP_SOURCE_CONF.format(port=port))
        await asyncio.to_thread(self.audio_rx.start, [PIPEWIRE, "-c", str(conf.resolve())])
        await self._notebook("audio", "on", ip, str(port))
        return "notebook -> PC (RTP)"

    async def _audio_off(self) -> str:
        notes = []
        try:
            await self._notebook("audio", "off")
        except SkillError as exc:
            notes.append(f"notebook: {exc}")
        await asyncio.to_thread(self.audio_rx.stop)
        return "; ".join(notes) or "desligado"

    async def _input_on(self, order: list[str]) -> str:
        config = deskflow_config(order)
        if config is None:
            await self._input_off()
            return "notebook fora da ordem: nada a compartilhar"
        _need(DESKFLOW_CORE)
        ip = _check_tailnet_ip(settings.sexta_pc_ip)
        port = _check_port(settings.sexta_deskflow_port)
        run_dir = Path(settings.sexta_run_dir)
        run_dir.mkdir(parents=True, exist_ok=True)
        layout = run_dir / "deskflow-layout.conf"
        layout.write_text(config)
        ini = run_dir / "deskflow-server.ini"
        ini.write_text(deskflow_server_settings(ip, port, layout.resolve()))
        await asyncio.to_thread(self.input_srv.stop)  # a ordem pode ter mudado: reinicia com a config nova
        await asyncio.to_thread(self.input_srv.start, [DESKFLOW_CORE, "server", "-s", str(ini.resolve()), "--new-instance"])
        await self._notebook("input", "on", ip, str(port))
        return f"PC {'à esquerda' if order.index('pc') < order.index('notebook') else 'à direita'} do notebook"

    async def _input_off(self) -> str:
        notes = []
        try:
            await self._notebook("input", "off")
        except SkillError as exc:
            notes.append(f"notebook: {exc}")
        await asyncio.to_thread(self.input_srv.stop)
        return "; ".join(notes) or "desligado"

    async def _android_on(self, device: str) -> str:
        _need("adb")
        _need("scrcpy")
        host = {"tablet": settings.sexta_tablet_host, "phone": settings.sexta_phone_host}[device]
        serial = f"{host}:{_check_port(settings.sexta_adb_port)}"
        async with self._adb_lock:  # dois `adb connect` ao mesmo tempo brigam para subir o daemon
            await _run(["adb", "start-server"], ADB_TIMEOUT)
            code, out = await _run(["adb", "connect", serial], ADB_TIMEOUT)
        if code != 0 or "connected to" not in out or "cannot" in out or "failed" in out:
            reason = next((ln for ln in reversed(out.splitlines()) if ln.strip()), "sem resposta")
            raise SkillError(
                f"{DEVICE_LABELS[device]} inacessível por adb ({reason}). Com o cabo USB, rode uma vez: "
                f"adb tcpip {settings.sexta_adb_port} (zera quando o aparelho reinicia)"
            )
        argv = ["scrcpy", "--serial", serial, "--window-title", f"Sexta Feira - {DEVICE_LABELS[device]}"]
        await asyncio.to_thread(self.android[device].start, argv)
        return "janela aberta"

    async def _android_off(self, device: str) -> str:
        await asyncio.to_thread(self.android[device].stop)
        host = {"tablet": settings.sexta_tablet_host, "phone": settings.sexta_phone_host}[device]
        if shutil.which("adb"):
            try:
                await _run(["adb", "disconnect", f"{host}:{settings.sexta_adb_port}"], ADB_TIMEOUT)
            except SkillError:
                pass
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
        state = self._load()
        order = state["order"]
        steps: dict[str, object] = {"audio": self._audio_on() if "notebook" in order else None,
                                    "input": self._input_on(order)}
        for device in ANDROID:
            steps[DEVICE_LABELS[device]] = self._android_on(device) if device in order else None
        names = [n for n, coro in steps.items() if coro is not None]
        results = await asyncio.gather(*(self._guard(steps[n]) for n in names))
        components = dict(zip(names, results))
        any_ok = any(r["ok"] for r in components.values())
        self._save({"active": any_ok or state["active"], "order": order})
        log.info("Sexta Feira ativada: %s", {n: r["ok"] for n, r in components.items()})
        return {"active": any_ok or state["active"], "order": [DEVICE_LABELS[d] for d in order], "components": components}

    async def deactivate(self) -> dict:
        state = self._load()
        steps = {"audio": self._audio_off(), "input": self._input_off(),
                 **{DEVICE_LABELS[d]: self._android_off(d) for d in ANDROID}}
        results = await asyncio.gather(*(self._guard(c) for c in steps.values()))
        self._save({"active": False, "order": state["order"]})
        log.info("Sexta Feira desativada")
        return {"active": False, "components": dict(zip(steps, results))}

    async def configure(self, order) -> dict:
        """Define a ordem esquerda -> direita. Só com a Sexta Feira ativa (pedido do usuário); reaplica o teclado/mouse."""
        state = self._load()
        if not self._is_active(state):
            raise SkillError("A Sexta Feira não está ativa. Ative primeiro ('ativar sexta feira') e depois configure.")
        new_order = validate_order(order)
        self._save({"active": True, "order": new_order})
        result: dict = {"order": [DEVICE_LABELS[d] for d in new_order],
                        "note": "tablet e celular são janelas no PC: a posição só vale para o notebook"}
        result["input"] = await self._guard(self._input_on(new_order))
        # tablet/celular que entraram/saíram da ordem
        for device in ANDROID:
            if device in new_order:
                result[DEVICE_LABELS[device]] = await self._guard(self._android_on(device))
            else:
                await self._guard(self._android_off(device))
        if "notebook" not in new_order:
            await self._guard(self._audio_off())
        else:
            result["audio"] = await self._guard(self._audio_on())
        return result


sexta_feira = SextaFeiraService()
