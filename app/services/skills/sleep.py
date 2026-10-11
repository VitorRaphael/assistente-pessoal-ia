"""Modo sono: apaga telas e luzes da RAM e, de noite, suspende o "tela nunca apagar" da Sexta Feira.

Regras (pedido do usuário, 2026-10-11):
- O comando apaga as telas do PC e do notebook e a luz da RAM na hora.
- Entre 20:00 e 05:00 as telas voltam a apagar sozinhas em 30 s se alguém esbarrar no mouse/teclado, mesmo com a Sexta
  Feira ativa. O modo termina pelo RELÓGIO (05:00) ou por "acordar": mexer no mouse não o encerra.
- Fora da janela noturna ("soneca" à tarde) só vale o efeito imediato e uma trava das luzes por `sleep_nap_hours`.
- Nunca suspende o sistema: o PC é o servidor do Jarvis.
"""
import asyncio
import json
import logging
from datetime import datetime, time, timedelta
from pathlib import Path

from app.core.config import settings
from app.services.lighting import lighting
from app.services.skills.sexta_feira import sexta_feira

log = logging.getLogger(__name__)

TICK_SECONDS = 30.0
GOING_TO_BED = timedelta(hours=2)  # "dormir" até 2 h antes da janela já conta como "vou dormir": a sessão cobre a noite


def _parse(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def in_window(now: datetime) -> bool:
    start, end = _parse(settings.sleep_window_start), _parse(settings.sleep_window_end)
    t = now.time()
    return t >= start or t < end if start > end else start <= t < end  # a janela atravessa a meia-noite


def _next_window_end(now: datetime) -> datetime:
    end = _parse(settings.sleep_window_end)
    candidate = now.replace(hour=end.hour, minute=end.minute, second=0, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


def _next_window_start(now: datetime) -> datetime:
    start = _parse(settings.sleep_window_start)
    candidate = now.replace(hour=start.hour, minute=start.minute, second=0, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


def session_end(now: datetime) -> datetime:
    """Até quando vale o modo sono pedido agora: o fim da noite (dentro da janela ou logo antes dela) ou uma soneca."""
    if in_window(now) or _next_window_start(now) - now <= GOING_TO_BED:
        return _next_window_end(now if in_window(now) else _next_window_start(now))
    return now + timedelta(hours=settings.sleep_nap_hours)


class SleepService:
    def __init__(self, clock=datetime.now) -> None:
        self._clock = clock

    # --- estado em disco (sobrevive a reinício do Jarvis) ---------------------------------------
    def _load(self) -> dict:
        try:
            data = json.loads(Path(settings.sleep_state_path).read_text())
            return {"active": bool(data["active"]), "until": data["until"], "night_applied": bool(data.get("night_applied"))}
        except (OSError, ValueError, KeyError, TypeError):
            return {"active": False, "until": None, "night_applied": False}

    def _save(self, state: dict) -> None:
        path = Path(settings.sleep_state_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state))

    def suspends_keepawake(self) -> bool:
        """A Sexta Feira deve deixar as telas apagarem sozinhas agora? (modo sono ativo, dentro da janela, antes do fim)"""
        state, now = self._load(), self._clock()
        return bool(state["active"] and state["until"] and now < datetime.fromisoformat(state["until"]) and in_window(now))

    def status(self) -> dict:
        state, now = self._load(), self._clock()
        return {"active": state["active"], "until": state["until"], "night_mode": state["night_applied"],
                "in_night_window": in_window(now), "window": f"{settings.sleep_window_start}-{settings.sleep_window_end}"}

    # --- efeitos --------------------------------------------------------------------------------
    @staticmethod
    async def _on_both(*parts: str) -> list[str]:
        """Roda a ação no PC e no notebook; devolve os avisos das falhas (o notebook pode estar fora do ar)."""
        notes = []
        for name, run in (("pc", sexta_feira._local), ("notebook", sexta_feira._notebook)):
            try:
                await run(*parts)
            except Exception as exc:  # noqa: BLE001 - uma máquina fora do ar não pode impedir a outra
                notes.append(f"{name}: {exc}")
        return notes

    async def _night(self, on: bool) -> list[str]:
        if on:
            return await self._on_both("screen", "night", "on")
        # voltando ao dia: se a Sexta Feira está ativa, as telas voltam a ficar sempre ligadas; senão, ao normal
        if sexta_feira.status()["active"]:
            await sexta_feira._screens_on()
            return []
        return await self._on_both("screen", "night", "off")

    async def tick(self) -> None:
        """Chamado a cada 30 s (e ao ligar/desligar): encerra no horário e entra/sai do modo noite conforme o relógio."""
        state, now = self._load(), self._clock()
        if not state["active"]:
            return
        if now >= datetime.fromisoformat(state["until"]):
            await self.stop(reason="fim do horário")
            return
        wanted = in_window(now)
        if wanted != state["night_applied"]:
            notes = await self._night(wanted)
            state["night_applied"] = wanted
            self._save(state)
            log.info("modo sono: modo noite %s %s", "ligado" if wanted else "desligado", notes or "")

    # --- comandos -------------------------------------------------------------------------------
    async def start(self) -> dict:
        now = self._clock()
        until = session_end(now)
        self._save({"active": True, "until": until.isoformat(), "night_applied": False})
        lights = await lighting.sleep_mode(True)
        screens = await sexta_feira.screens_off()
        await self.tick()  # dentro da janela já entra no modo noite
        log.info("modo sono ligado até %s", until.isoformat(timespec="minutes"))
        return {**self.status(), "lights_off": lights, "screens": screens["components"]}

    async def stop(self, reason: str = "pedido do usuário") -> dict:
        state = self._load()
        was_active = state["active"]
        self._save({"active": False, "until": None, "night_applied": False})  # antes dos efeitos: a Sexta Feira consulta isto
        await lighting.sleep_mode(False)
        notes = await self._night(False) if state["night_applied"] else []
        log.info("modo sono encerrado (%s)", reason)
        return {"active": False, "was_active": was_active, "reason": reason, "notes": notes}

    async def run_forever(self) -> None:
        """Laço de fundo do aplicativo: nunca morre por erro (só por cancelamento no desligamento)."""
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001
                log.exception("falha no tick do modo sono")
            await asyncio.sleep(TICK_SECONDS)


sleep = SleepService()
