"""Supervisão: imagem da tela do PC e do notebook para o telefone/tablet.

Regras (acordadas com o usuário): o modo só liga a pedido, desliga sozinho, a imagem fica só
na memória (o arquivo temporário é apagado na hora), nunca vai ao LLM nem à nuvem, e cada
ligar/desligar/captura fica na auditoria. Só se captura o aparelho que alguém está olhando.
- PC: `scripts/screen_stream.py` (sessão do portal ScreenCast PERSISTENTE enquanto alguém olha; fecha 20 s depois do
  último pedido). Se ele falhar, cai para `scripts/screen_portal.py` (1 sessão por quadro). A 1ª vez pede um clique NA TELA DO PC.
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
STREAM_WAIT = 2.0  # s: quanto o capturador persistente espera por um quadro novo antes de responder "igual"
STREAM_RETRY = 60.0  # s: depois de uma falha do persistente, usa o capturador antigo por este tempo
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


class PcStream:
    """Processo `screen_stream.py` vivo: 1 sessão do portal para muitos quadros (ver o protocolo no script)."""

    SAME = object()

    def __init__(self) -> None:
        self.proc: asyncio.subprocess.Process | None = None
        self.seq = 0
        self.lock = asyncio.Lock()
        self.idle: asyncio.TimerHandle | None = None

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    async def _start(self, token: str) -> str:
        nice = ["nice", "-n", str(settings.screen_nice)] if settings.screen_nice else []
        self.proc = await asyncio.create_subprocess_exec(
            *nice, settings.screen_python, str(ROOT / settings.screen_stream_helper), token,
            str(settings.screen_width), str(settings.screen_stream_fps),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        self.seq = 0
        try:
            line = await asyncio.wait_for(self.proc.stdout.readline(), timeout=150)  # 1ª vez: espera o clique
            info = json.loads(line.decode().strip() or "{}")
        except (asyncio.TimeoutError, ValueError):
            info = {"ok": False, "erro": "o capturador persistente não respondeu"}
        if not info.get("ok"):
            self.close()
            return info.get("erro", "falha no capturador persistente")
        return ""

    async def grab(self, token: str, quality: int = 50):
        """(jpeg | PcStream.SAME | None, erro)."""
        async with self.lock:
            if not self.alive:
                err = await self._start(token)
                if err:
                    return None, err
            try:
                self.proc.stdin.write(f"FRAME {self.seq} {int(STREAM_WAIT * 1000)} {settings.screen_width} {quality}\n".encode())
                await self.proc.stdin.drain()
                head = (await asyncio.wait_for(self.proc.stdout.readline(), STREAM_WAIT + 10)).decode().split()
                if head and head[0] == "OK" and len(head) == 3:
                    data = await asyncio.wait_for(self.proc.stdout.readexactly(int(head[2])), 10)
                    self.seq = int(head[1])
                    return data, ""
                if head and head[0] == "SAME":
                    self.seq = int(head[1])
                    return self.SAME, ""
                err = " ".join(head[1:]) if head and head[0] == "ERR" else "resposta inesperada do capturador persistente"
            except (asyncio.TimeoutError, asyncio.IncompleteReadError, BrokenPipeError, ConnectionResetError, ValueError) as e:
                err = f"capturador persistente caiu ({type(e).__name__})"
            self.close()
            return None, err

    def close(self) -> None:
        """Fecha a sessão: EOF no stdin (o script fecha o portal e sai); se não sair em 3 s, mata."""
        if self.idle:
            self.idle.cancel()
            self.idle = None
        proc, self.proc = self.proc, None
        if proc is None or proc.returncode is not None:
            return
        try:
            proc.stdin.close()
        except (OSError, RuntimeError):
            pass
        try:
            asyncio.get_running_loop().call_later(3, lambda: proc.returncode is None and proc.kill())
        except RuntimeError:  # sem loop rodando (testes síncronos): mata já
            proc.kill()

    def touch(self) -> None:
        """Alguém pediu um quadro: adia o fechamento por inatividade (indicador do GNOME some quando ninguém olha)."""
        if self.idle:
            self.idle.cancel()
        self.idle = asyncio.get_running_loop().call_later(settings.screen_stream_idle, self.close)


class ScreenService:
    def __init__(self) -> None:
        self._until = 0.0
        self._src = {name: Source() for name in SOURCES}
        self._clock = time.monotonic
        self._stream = PcStream()
        self._stream_off_until = 0.0  # falhou há pouco: usar o capturador de 1 quadro

    # --- modo ---------------------------------------------------------
    def _active(self) -> bool:
        if self._until and self._clock() >= self._until:
            self._expire("tempo")
        return self._until > 0

    def _reset(self) -> None:
        self._stream.close()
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
        if s is self._src["pc"] and self._stream.alive:
            return base  # o persistente já espera a tela mudar (e o mutter limita os q/s): sem recuo extra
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
        if device == "pc" and settings.screen_persistent:
            self._stream.touch()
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
        if settings.screen_persistent and self._clock() >= self._stream_off_until:
            jpeg, err = await self._stream.grab(self._token_path())
            if jpeg is PcStream.SAME:
                return s.frame, ""  # tela igual: o _capture trata como quadro idêntico
            if jpeg:
                return jpeg, ""
            if "terminou" in err:  # o usuário parou o compartilhamento pelo indicador do GNOME: respeitar = desligar o modo
                asyncio.get_running_loop().call_soon(self.disable, "compartilhamento encerrado no PC")
                return None, err
            log.warning("capturador persistente falhou (%s); usando o de 1 quadro por %.0f s", err, STREAM_RETRY)
            self._stream_off_until = self._clock() + STREAM_RETRY
            if "autoriza" in err:
                return None, err
        return await self._grab_pc_once(s)

    async def _grab_pc_once(self, s: Source) -> tuple[bytes | None, str]:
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
