"""Supervisão: imagem da tela do PC e do notebook para o telefone/tablet.

Regras (acordadas com o usuário): o modo só liga a pedido, desliga sozinho, a imagem fica só
na memória (o arquivo temporário é apagado na hora), nunca vai ao LLM nem à nuvem, e cada
ligar/desligar/captura fica na auditoria. Só se captura o aparelho que alguém está olhando.
- PC: `scripts/screen_portal.py` (portal ScreenCast; a 1ª vez pede um clique NA TELA DO PC).
- Notebook: ação `screen shot` do script restrito, por SSH (idem, 1 clique na tela do notebook).
"""
import asyncio
import base64
import binascii
import json
import logging
import os
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.core.security import audit

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
SOURCES = ("pc", "notebook")
ERROR_BACKOFF = 3.0  # segundos antes de tentar de novo depois de um erro (não martelar o SSH)
AUTH_HINT_AFTER = 4.0  # captura demorando mais que isso = provavelmente esperando o clique de autorização
LONG_POLL = 8.0  # s: com a tela parada, o pedido espera até isto por um quadro DIFERENTE e então responde 204 (sem bytes)
STATIC_GAP_MAX = 1.0  # s: quadros idênticos seguidos espaçam as capturas (0,15 -> 0,3 -> 0,6 -> 1,0): menos CPU no PC/notebook


@dataclass
class Source:
    frame: bytes | None = None
    ts: float = 0.0
    seq: int = 0
    state: str = "desligado"  # desligado | ocioso | capturando | autorizando | erro
    error: str = ""
    task: asyncio.Task | None = None
    error_ts: float = 0.0
    same: int = 0  # capturas seguidas idênticas ao quadro atual (tela parada)


class ScreenService:
    def __init__(self) -> None:
        self._until = 0.0
        self._src = {name: Source() for name in SOURCES}
        self._clock = time.monotonic

    # --- modo ---------------------------------------------------------
    def _active(self) -> bool:
        if self._until and self._clock() >= self._until:
            self._expire("tempo")
        return self._until > 0

    def _reset(self) -> None:
        for s in self._src.values():
            if s.task and not s.task.done():
                s.task.cancel()
        self._src = {name: Source() for name in SOURCES}

    def _expire(self, why: str) -> None:
        self._until = 0.0
        self._reset()
        audit.record(session="*", tool="supervisao_desligada", tier="action", ok=True, motivo=why)

    def enable(self, minutes: float | None = None) -> dict:
        m = min(max(minutes or settings.screen_default_minutes, 0.5), settings.screen_max_minutes)
        was = self._active()
        self._until = self._clock() + m * 60
        if not was:
            for s in self._src.values():
                s.state = "ocioso"
        audit.record(session="*", tool="supervisao_ligada", tier="action", ok=True, minutos=m)
        return self.status()

    def disable(self, why: str = "usuario") -> dict:
        if self._until:
            self._expire(why)
        return self.status()

    def status(self) -> dict:
        active = self._active()
        out = {"ligado": active, "expira_em": max(0, int(self._until - self._clock())) if active else 0}
        for name, s in self._src.items():
            out[name] = {
                "estado": s.state,
                "tem_imagem": s.frame is not None,
                "idade": round(self._clock() - s.ts, 1) if s.frame else None,
                "erro": s.error,
            }
        return out

    # --- captura ------------------------------------------------------
    def seq_of(self, device: str = "pc") -> int:
        return self._src[device].seq

    @property
    def seq(self) -> int:
        return self._src["pc"].seq

    def _gap(self, s: Source) -> float:
        if s.state == "erro":
            return ERROR_BACKOFF
        base = settings.screen_min_interval
        return min(max(base, STATIC_GAP_MAX), base * (2 ** min(s.same, 4))) if s.same else base

    async def fresh(self, after: int | None = None, device: str = "pc", wait: float = LONG_POLL) -> bytes | None:
        """Quadro mais novo que o `after` (número do último quadro que o cliente já tem). Se o cliente já está
        em dia, espera uma captura DIFERENTE (até `wait` s; quadro idêntico não conta) em vez de reenviar a mesma
        imagem; se a tela não mudou, devolve o quadro atual e a rota responde 204 (o seq não mudou)."""
        if not self._active():
            return None
        s = self._src[device]
        loop = asyncio.get_running_loop()
        deadline = loop.time() + wait
        while True:
            if s.frame is not None and after is not None and after != s.seq:
                return s.frame  # já existe um quadro mais novo que o do cliente
            if s.task is None or s.task.done():
                last = s.error_ts if s.state == "erro" else s.ts
                pause = self._gap(s) - (self._clock() - last)
                if pause > 0 and (s.frame is not None or s.state == "erro"):
                    await asyncio.sleep(min(pause, max(0.0, deadline - loop.time())))
                if (s.task is None or s.task.done()) and self._active():
                    s.task = asyncio.create_task(self._capture(device))
            task = s.task
            if task is not None and not task.done():
                await asyncio.wait([task], timeout=160)
            if after is None or s.seq != after or s.state == "erro" or not self._active() or loop.time() >= deadline:
                return s.frame

    def latest(self, device: str = "pc") -> bytes | None:
        """Devolve o último quadro e, se estiver velho, dispara uma captura nova em segundo plano."""
        if not self._active():
            return None
        s = self._src[device]
        busy = s.task is not None and not s.task.done()
        if not busy and self._clock() - s.ts >= settings.screen_min_interval:
            s.task = asyncio.create_task(self._capture(device))
        return s.frame

    async def _capture(self, device: str) -> None:
        s = self._src[device]
        s.state = "capturando"
        hint = None
        if device == "notebook":
            hint = asyncio.get_running_loop().call_later(AUTH_HINT_AFTER, lambda: setattr(s, "state", "autorizando") if s.state == "capturando" else None)
        try:
            grab = self._grab_pc if device == "pc" else self._grab_notebook
            jpeg, error = await grab(s)
            if jpeg and jpeg == s.frame:  # tela parada: mesmo quadro -> não reenvia, não audita de novo, espaça a próxima
                s.ts, s.state, s.error = self._clock(), "ocioso", ""
                s.same += 1
            elif jpeg:
                s.frame, s.ts, s.state, s.error = jpeg, self._clock(), "ocioso", ""
                s.seq += 1
                s.same = 0
                # sem auditoria por quadro (eram ~11 mil linhas/hora, 77% do audit.jsonl): ligar/desligar a Supervisão já é auditado
            else:
                s.state, s.error, s.error_ts = "erro", error or "falha na captura", self._clock()
                audit.record(session="*", tool=f"captura_tela_{device}", tier="read", ok=False, erro=s.error)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - a captura nunca derruba a API
            log.exception("falha ao capturar a tela (%s)", device)
            s.state, s.error, s.error_ts = "erro", type(e).__name__, self._clock()
        finally:
            if hint:
                hint.cancel()

    async def _grab_pc(self, s: Source) -> tuple[bytes | None, str]:
        # sem permissão guardada, a 1ª captura espera um clique na tela do PC
        if not Path(self._token_path()).exists():
            s.state = "autorizando"
        fd, tmp = tempfile.mkstemp(prefix="jarvis-tela-", suffix=".jpg", dir=os.environ.get("XDG_RUNTIME_DIR"))
        os.close(fd)
        os.unlink(tmp)
        try:
            nice = ["nice", "-n", str(settings.screen_nice)] if settings.screen_nice else []  # não disputar CPU com Ollama/Sunshine
            proc = await asyncio.create_subprocess_exec(
                *nice, settings.screen_python, str(ROOT / settings.screen_helper), tmp, self._token_path(), str(settings.screen_width),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=150)
            except TimeoutError:
                proc.kill()
                raise
            try:
                info = json.loads(stdout.decode().strip().splitlines()[-1])
            except (ValueError, IndexError):
                info = {"ok": False, "erro": "resposta inesperada do capturador"}
            if info.get("ok") and Path(tmp).exists():
                return Path(tmp).read_bytes(), ""
            return None, info.get("erro", "falha na captura")
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    async def _grab_notebook(self, s: Source) -> tuple[bytes | None, str]:
        """Ação `screen shot` do script restrito do notebook: devolve uma linha `JPEG <base64>`."""
        from app.services.skills.base import SkillError  # import tardio: evita ciclo
        from app.services.skills.sexta_feira import sexta_feira

        try:
            out = await sexta_feira._notebook("screen", "shot", str(settings.screen_width))
        except SkillError as e:
            return None, str(e)
        for line in reversed(out.splitlines()):
            if line.startswith("JPEG "):
                try:
                    return base64.b64decode(line[5:], validate=True), ""
                except (binascii.Error, ValueError):
                    return None, "imagem do notebook veio corrompida"
        return None, out.strip()[-200:] or "o notebook não devolveu imagem"

    @staticmethod
    def _token_path() -> str:
        p = Path(settings.screen_token_path)
        return str(p if p.is_absolute() else ROOT / p)


screen = ScreenService()
