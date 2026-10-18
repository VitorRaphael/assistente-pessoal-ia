"""Supervisão: imagem da tela do PC para o telefone/tablet.

Regras (acordadas com o usuário): o modo só liga a pedido, desliga sozinho, a imagem fica só
na memória (o arquivo temporário é apagado na hora), nunca vai ao LLM nem à nuvem, e cada
ligar/desligar/captura fica na auditoria. A captura em si é feita por `scripts/screen_portal.py`
(portal ScreenCast; a 1ª vez pede um clique NA TELA DO PC).
"""
import asyncio
import json
import logging
import os
import tempfile
import time
from pathlib import Path

from app.core.config import settings
from app.core.security import audit

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]


class ScreenService:
    def __init__(self) -> None:
        self._until = 0.0
        self._frame: bytes | None = None
        self._frame_ts = 0.0
        self._seq = 0
        self._state = "desligado"  # desligado | ocioso | capturando | autorizando | erro
        self._error = ""
        self._task: asyncio.Task | None = None
        self._clock = time.monotonic

    # --- modo ---------------------------------------------------------
    def _active(self) -> bool:
        if self._until and self._clock() >= self._until:
            self._expire("tempo")
        return self._until > 0

    def _expire(self, why: str) -> None:
        self._until = 0.0
        self._frame = None
        self._state = "desligado"
        audit.record(session="*", tool="supervisao_desligada", tier="action", ok=True, motivo=why)

    def enable(self, minutes: float | None = None) -> dict:
        m = min(max(minutes or settings.screen_default_minutes, 0.5), settings.screen_max_minutes)
        was = self._active()
        self._until = self._clock() + m * 60
        if not was:
            self._state, self._error = "ocioso", ""
        audit.record(session="*", tool="supervisao_ligada", tier="action", ok=True, minutos=m)
        return self.status()

    def disable(self, why: str = "usuario") -> dict:
        if self._until:
            if self._task and not self._task.done():
                self._task.cancel()
            self._expire(why)
        return self.status()

    def status(self) -> dict:
        active = self._active()
        return {
            "ligado": active,
            "expira_em": max(0, int(self._until - self._clock())) if active else 0,
            "pc": {
                "estado": self._state,
                "tem_imagem": self._frame is not None,
                "idade": round(self._clock() - self._frame_ts, 1) if self._frame else None,
                "erro": self._error,
            },
        }

    # --- captura ------------------------------------------------------
    @property
    def seq(self) -> int:
        return self._seq

    async def fresh(self, after: int | None = None) -> bytes | None:
        """Quadro mais novo que o `after` (número do último quadro que o cliente já tem). Se o cliente já está
        em dia, espera uma captura nova em vez de reenviar a mesma imagem."""
        if not self._active():
            return None
        if self._frame is not None and after is not None and after != self._seq:
            return self._frame  # já existe um quadro mais novo que o do cliente
        if self._task is None or self._task.done():
            wait = settings.screen_min_interval - (self._clock() - self._frame_ts)
            if wait > 0 and self._frame is not None:
                await asyncio.sleep(wait)
            if self._task is None or self._task.done():
                self._task = asyncio.create_task(self._capture())
        await asyncio.wait([self._task], timeout=160)
        return self._frame

    def latest(self) -> bytes | None:
        """Devolve o último quadro e, se estiver velho, dispara uma captura nova em segundo plano."""
        if not self._active():
            return None
        busy = self._task is not None and not self._task.done()
        stale = self._clock() - self._frame_ts >= settings.screen_min_interval
        if not busy and stale:
            self._task = asyncio.create_task(self._capture())
        return self._frame

    async def _capture(self) -> None:
        # sem permissão guardada, a 1ª captura espera um clique na tela do PC
        self._state = "capturando" if Path(self._token_path()).exists() else "autorizando"
        fd, tmp = tempfile.mkstemp(prefix="jarvis-tela-", suffix=".jpg", dir=os.environ.get("XDG_RUNTIME_DIR"))
        os.close(fd)
        os.unlink(tmp)
        try:
            proc = await asyncio.create_subprocess_exec(
                settings.screen_python, str(ROOT / settings.screen_helper), tmp, self._token_path(), str(settings.screen_width),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=150)
            except asyncio.TimeoutError:
                proc.kill()
                raise
            try:
                info = json.loads(stdout.decode().strip().splitlines()[-1])
            except (ValueError, IndexError):
                info = {"ok": False, "erro": "resposta inesperada do capturador"}
            if info.get("ok") and Path(tmp).exists():
                self._frame = Path(tmp).read_bytes()
                self._frame_ts = self._clock()
                self._seq += 1
                self._state, self._error = "ocioso", ""
                audit.record(session="*", tool="captura_tela_pc", tier="read", ok=True, bytes=len(self._frame))
            else:
                self._state = "erro"
                self._error = info.get("erro", "falha na captura")
                audit.record(session="*", tool="captura_tela_pc", tier="read", ok=False, erro=self._error)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - a captura nunca derruba a API
            log.exception("falha ao capturar a tela")
            self._state, self._error = "erro", type(e).__name__
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    @staticmethod
    def _token_path() -> str:
        p = Path(settings.screen_token_path)
        return str(p if p.is_absolute() else ROOT / p)


screen = ScreenService()
