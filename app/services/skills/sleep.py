"""Modo sono: apaga telas e luzes da RAM e, de noite, suspende o "tela nunca apagar" da Sexta Feira.

Regras (pedido do usuário, 2026-10-11):
- O modo NUNCA entra sozinho: só quando o usuário pede ("dormir", "soneca", "iniciar modo sono"...).
- O comando sempre apaga as telas do PC e do notebook e a luz da RAM na hora.
- O horário 20:00-05:00 é o limite de validade do modo noite: pedido DENTRO da janela, as telas voltam a apagar sozinhas em
  30 s se alguém esbarrar no mouse/teclado (mesmo com a Sexta Feira ativa) até as 05:00 ou até "acordar"; mexer no mouse não
  o encerra. Pedido FORA da janela só tem o efeito imediato: nada fica agendado para depois.
- Nunca suspende o sistema: o PC é o servidor do Jarvis.
"""
import asyncio
import json
import logging
from datetime import datetime, time, timedelta
from pathlib import Path

from app.core.config import settings
from app.core.jsonfile import write_json
from app.services.devices import SCREENS, devices
from app.services.lighting import lighting
from app.services.skills.sexta_feira import sexta_feira

log = logging.getLogger(__name__)

TICK_SECONDS = 30.0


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
        write_json(settings.sleep_state_path, state, private=False)   # atômico: um corte no meio não apaga o modo noite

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
        for name in devices.with_capability(SCREENS):
            try:
                await devices.run(devices.get(name), *parts)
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
        """A cada 30 s: encerra o modo no horário (05:00). Nunca liga nada sozinho."""
        state = self._load()
        if state["active"] and self._clock() >= datetime.fromisoformat(state["until"]):
            await self.stop(reason="fim do horário")

    # --- comandos -------------------------------------------------------------------------------
    async def start(self) -> dict:
        """Pedido do usuário. Dentro da janela noturna liga o modo noite até as 05:00; fora dela só apaga telas e luzes."""
        now = self._clock()
        screens = await sexta_feira.screens_off()
        if not in_window(now):
            self._save({"active": False, "until": None, "night_applied": False})
            lights = await lighting.sleep_mode(False)  # sem trava: só "apaga agora" (volta a reagir se você conversar)
            await lighting.off()
            log.info("modo sono pedido fora da janela: só efeito imediato")
            return {**self.status(), "lights_off": lights, "screens": screens["components"], "outside_window": True}
        until = _next_window_end(now)
        notes = await self._night(True)
        self._save({"active": True, "until": until.isoformat(), "night_applied": True})
        lights = await lighting.sleep_mode(True)
        log.info("modo sono ligado até %s %s", until.isoformat(timespec="minutes"), notes or "")
        return {**self.status(), "lights_off": lights, "screens": screens["components"], "notes": notes}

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
