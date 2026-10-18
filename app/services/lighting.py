import asyncio
import logging
import contextlib
import enum
import threading
import time

from openrgb import OpenRGBClient
from openrgb.utils import DeviceType, RGBColor

from app.core.config import settings

log = logging.getLogger(__name__)


class LightingError(Exception):
    """Servidor OpenRGB indisponível ou módulo de RAM não encontrado."""


class State(str, enum.Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    ERROR = "error"


# estado -> (cor RGB, modo preferido). Se o modo não existir no dispositivo, cai em cor fixa.
STATE_STYLES: dict[State, tuple[tuple[int, int, int], str]] = {
    State.IDLE: ((0, 80, 255), "Breathing"),  # azul, pulsação suave
    State.LISTENING: ((255, 160, 0), "Direct"),  # laranja
    State.THINKING: ((150, 0, 255), "Breathing"),  # roxo pulsando
    State.SPEAKING: ((0, 220, 60), "Direct"),  # verde
    State.ERROR: ((255, 0, 0), "Direct"),  # vermelho
}
ERROR_HOLD_SECONDS = 3.0  # quanto o vermelho fica antes de voltar ao repouso
RETRY_SECONDS = 30.0  # intervalo entre novas tentativas de conexão quando o OpenRGB está fora


class LightingService:
    """Controla a iluminação dos módulos de RAM (DRAM) via servidor OpenRGB.

    A biblioteca é síncrona, então as chamadas públicas rodam em thread.
    A conexão é aberta sob demanda e descartada quando falha.
    """

    def __init__(self) -> None:
        self._client: OpenRGBClient | None = None
        self._lock = threading.Lock()
        self.state = State.IDLE  # último estado pedido (vale também no modo mock)
        self._mock_until = 0.0  # enquanto time.monotonic() < isto, não tenta conectar (modo mock)
        # Aparência escolhida pelo usuário (cor/modo/desligado): vira o "repouso" no lugar do azul padrão.
        self._custom: tuple | None = None
        # Modo sono: a RAM fica apagada em QUALQUER estado (conversar com o Jarvis não pode acender a luz de madrugada).
        self._sleeping = False
        self._custom_before_sleep: tuple | None = None
        self._worker: asyncio.Task | None = None  # aplica no hardware o último estado pedido por activity()
        self._applied: State | None = None
        self._busy = 0  # pedidos ativos agora (o repouso só volta quando chega a 0)

    def _connect(self) -> OpenRGBClient:
        if self._client is None:
            try:
                self._client = OpenRGBClient(
                    address=settings.openrgb_host,
                    port=settings.openrgb_port,
                    name=settings.app_name,
                )
            except Exception as exc:
                raise LightingError(
                    f"Servidor OpenRGB indisponível em {settings.openrgb_host}:{settings.openrgb_port}: {exc}"
                ) from exc
        return self._client

    def _reset(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                client.disconnect()
            except Exception:
                pass

    def _ram_devices(self) -> list:
        client = self._connect()
        try:
            devices = client.get_devices_by_type(DeviceType.DRAM)
        except Exception as exc:
            self._reset()
            raise LightingError(f"Falha ao consultar o OpenRGB: {exc}") from exc
        if not devices:
            raise LightingError("Nenhum módulo de RAM encontrado no OpenRGB")
        return devices

    def _status(self) -> dict:
        with self._lock:
            return {
                "connected": True,
                "devices": [
                    {"name": d.name, "leds": len(d.leds), "modes": [m.name for m in d.modes]}
                    for d in self._ram_devices()
                ],
            }

    def _set_color(self, r: int, g: int, b: int) -> int:
        with self._lock:
            devices = self._ram_devices()
            try:
                for d in devices:
                    # modo estático para a cor fixa valer (se existir)
                    if any(m.name == "Direct" for m in d.modes):
                        d.set_mode("Direct")
                    d.set_color(RGBColor(r, g, b))
            except Exception as exc:
                self._reset()
                raise LightingError(f"Falha ao definir a cor: {exc}") from exc
            self._custom = ("color", (r, g, b))
            return len(devices)

    def _set_mode(self, mode: str) -> int:
        with self._lock:
            devices = self._ram_devices()
            wanted = mode.lower()
            for d in devices:
                names = {m.name.lower() for m in d.modes}
                if wanted not in names:
                    raise LightingError(
                        f"Modo '{mode}' não suportado por {d.name}. Disponíveis: {sorted(m.name for m in d.modes)}"
                    )
            try:
                for d in devices:
                    d.set_mode(next(m.name for m in d.modes if m.name.lower() == wanted))
            except Exception as exc:
                self._reset()
                raise LightingError(f"Falha ao definir o modo: {exc}") from exc
            self._custom = ("mode", wanted)
            return len(devices)

    def _off(self) -> int:
        with self._lock:
            devices = self._ram_devices()
            try:
                for d in devices:
                    d.off()
            except Exception as exc:
                self._reset()
                raise LightingError(f"Falha ao desligar a iluminação: {exc}") from exc
            self._custom = ("off",)
            return len(devices)

    def _apply_state(self, state: State) -> bool:
        """Aplica o estilo no hardware. Nunca levanta: sem OpenRGB vira modo mock."""
        if time.monotonic() < self._mock_until:
            return False
        color, mode = STATE_STYLES[state]
        custom = ("off",) if self._sleeping else (self._custom if state is State.IDLE else None)
        try:
            with self._lock:
                devices = self._ram_devices()
                for d in devices:
                    names = {m.name.lower(): m.name for m in d.modes}
                    if custom:
                        self._apply_custom(d, names, custom)
                        continue
                    d.set_mode(names.get(mode.lower()) or names.get("direct") or d.modes[0].name)
                    d.set_color(RGBColor(*color))
            return True
        except Exception as exc:
            if not isinstance(exc, LightingError):
                self._reset()
            self._mock_until = time.monotonic() + RETRY_SECONDS
            log.warning("iluminação em modo mock (estado=%s): %s", state.value, exc)
            return False

    @staticmethod
    def _apply_custom(device, names: dict[str, str], custom: tuple) -> None:
        kind = custom[0]
        if kind == "off":
            device.off()
        elif kind == "mode":
            device.set_mode(names.get(custom[1]) or names.get("direct") or device.modes[0].name)
        else:  # cor fixa
            if "direct" in names:
                device.set_mode(names["direct"])
            device.set_color(RGBColor(*custom[1]))

    def _set_sleeping(self, on: bool) -> None:
        if on and not self._sleeping:
            self._custom_before_sleep, self._sleeping = self._custom, True
        elif not on and self._sleeping:
            self._sleeping, self._custom = False, self._custom_before_sleep  # volta à cor/modo que o usuário tinha

    async def sleep_mode(self, on: bool) -> bool:
        """Liga/desliga o modo sono da iluminação e aplica já. True se o hardware respondeu."""
        self._set_sleeping(on)
        return await self.set_state(State.IDLE)

    def clear_custom(self) -> None:
        """Descarta a aparência escolhida pelo usuário; o repouso volta a ser o azul padrão."""
        self._custom = None

    async def set_state(self, state: State) -> bool:
        """Registra o estado e tenta refletir na RAM. True se aplicado no hardware."""
        self.state = state
        ok = await asyncio.to_thread(self._apply_state, state)
        self._applied = state
        return ok

    def _want(self, state: State) -> None:
        """Registra o estado desejado e deixa UM trabalhador de fundo levá-lo ao hardware: o pedido do usuário não espera o OpenRGB
        (ida e volta ~0,3 s por troca; era ~98% do tempo de um pedido do roteador). Estados seguidos viram só o último."""
        self.state = state
        if self._worker is None or self._worker.done():
            self._worker = asyncio.get_running_loop().create_task(self._drain())

    async def _drain(self) -> None:
        while self._applied is not self.state:
            target = self.state
            await asyncio.to_thread(self._apply_state, target)
            self._applied = target

    async def flush(self) -> None:
        """Espera o hardware alcançar o estado pedido (usado em testes e no desligamento)."""
        while self._worker is not None and not self._worker.done():
            await asyncio.shield(self._worker)

    @contextlib.asynccontextmanager
    async def activity(self, state: State):
        """Marca `state` durante o bloco (sem esperar o hardware); volta ao repouso quando o ÚLTIMO pedido ativo termina, ou pisca erro."""
        self._busy += 1
        self._want(state)
        try:
            yield
        except BaseException:
            self._busy -= 1
            self._want(State.ERROR)
            asyncio.get_running_loop().call_later(ERROR_HOLD_SECONDS, self._back_to_idle)
            raise
        else:
            self._busy -= 1
            if self._busy == 0:  # com 2 pedidos ao mesmo tempo, o primeiro a terminar não põe "repouso" enquanto o outro pensa
                self._want(State.IDLE)

    def _back_to_idle(self) -> None:
        if self.state is State.ERROR and self._busy == 0:
            self._want(State.IDLE)

    async def status(self) -> dict:
        return await asyncio.to_thread(self._status)

    async def set_color(self, r: int, g: int, b: int) -> int:
        return await asyncio.to_thread(self._set_color, r, g, b)

    async def set_mode(self, mode: str) -> int:
        return await asyncio.to_thread(self._set_mode, mode)

    async def off(self) -> int:
        return await asyncio.to_thread(self._off)


lighting = LightingService()
