"""Conversa por voz em streaming via WebSocket `/ws`.

Fluxo (tudo assíncrono, sem bloquear o event loop):
    áudio (WAV) --> /ws --> `transcript` --> `token`... --> `done`
    cada frase completa dos tokens vai para a fila do `Speaker`, que sintetiza (Piper) a próxima frase
    enquanto a anterior toca: o JARVIS começa a falar antes de a resposta terminar.

Falhas de conexão: `VoiceClient` reconecta com recuo exponencial. Se a conexão cai ANTES de qualquer token,
o áudio é reenviado numa conexão nova; se cai DEPOIS, não reenvia (evitaria repetir ações de ferramentas) e
devolve a resposta parcial marcada como interrompida.
"""

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus, InvalidURI, WebSocketException

log = logging.getLogger(__name__)

_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+|\n+")
MIN_SENTENCE = 20  # frases menores são juntadas à seguinte (evita sintetizar "1." ou "Ok.")
MAX_SENTENCE = 200  # sem pontuação por tanto tempo: corta no último espaço


class VoiceConnectionError(Exception):
    """Não foi possível (re)conectar ou completar o pedido depois de todas as tentativas."""


class ServerError(Exception):
    """O servidor respondeu `{type: "error"}`."""

    def __init__(self, message: str, code: str | None = None) -> None:
        super().__init__(message)
        self.code = code


class SentenceChunker:
    """Junta tokens e devolve frases completas assim que ficam prontas."""

    def __init__(self) -> None:
        self._buf = ""

    def feed(self, token: str) -> list[str]:
        self._buf += token
        out: list[str] = []
        while True:
            m = next((m for m in _SENTENCE_END.finditer(self._buf) if m.start() >= MIN_SENTENCE), None)
            if m:
                out.append(self._buf[: m.start()].strip())
                self._buf = self._buf[m.end():]
            elif len(self._buf) > MAX_SENTENCE:
                cut = self._buf.rfind(" ", 0, MAX_SENTENCE)
                cut = cut if cut > 0 else MAX_SENTENCE
                out.append(self._buf[:cut].strip())
                self._buf = self._buf[cut:].lstrip()
            else:
                return [s for s in out if s]

    def flush(self) -> list[str]:
        rest, self._buf = self._buf.strip(), ""
        return [rest] if rest else []


class Speaker:
    """Pipeline frase -> síntese -> reprodução, com duas tarefas encadeadas por filas."""

    def __init__(self, synth: Callable[[str], Awaitable[bytes]], play: Callable[[bytes], None]) -> None:
        self._synth, self._play = synth, play
        self._sentences: asyncio.Queue[str | None] = asyncio.Queue()
        self._wavs: asyncio.Queue[bytes | None] = asyncio.Queue(maxsize=2)  # no máximo 2 frases à frente
        self._tasks = [asyncio.create_task(self._synth_loop()), asyncio.create_task(self._play_loop())]

    def say(self, sentence: str) -> None:
        self._sentences.put_nowait(sentence)

    async def finish(self) -> None:
        """Espera tudo o que foi enfileirado terminar de tocar."""
        self._sentences.put_nowait(None)
        await asyncio.gather(*self._tasks)

    def cancel(self) -> None:
        for t in self._tasks:
            t.cancel()

    async def _synth_loop(self) -> None:
        try:
            while (sentence := await self._sentences.get()) is not None:
                try:
                    await self._wavs.put(await self._synth(sentence))
                except Exception as exc:  # uma frase sem voz não derruba o resto
                    log.warning("falha ao sintetizar %r: %s", sentence[:30], exc)
        finally:
            await self._wavs.put(None)

    async def _play_loop(self) -> None:
        while (wav := await self._wavs.get()) is not None:
            try:
                await asyncio.to_thread(self._play, wav)  # sounddevice bloqueia: fora do event loop
            except (Exception, SystemExit) as exc:  # `_sd()` usa sys.exit se o PortAudio faltar
                log.warning("falha ao tocar áudio: %s", exc)


@dataclass
class Turn:
    transcript: str = ""
    answer: str = ""
    interrupted: bool = False  # a conexão caiu depois de a resposta começar


def _default_speaker() -> Speaker:
    from app.services.tts import tts  # Piper local (mesmo venv); importado só quando há voz
    from client.mic_client import play

    return Speaker(tts.synthesize, play)


class VoiceClient:
    def __init__(
        self,
        url: str = "ws://127.0.0.1:8000",
        session_id: str = "default",
        speaker_factory: Callable[[], Speaker] | None = _default_speaker,
        on_token: Callable[[str], None] | None = None,
        retries: int = 5,
        response_timeout: float = 120.0,
        base_delay: float = 0.5,
        max_delay: float = 8.0,
        connect_fn=connect,
        sleep=asyncio.sleep,
    ) -> None:
        self.uri = f"{url.rstrip('/')}/ws?session_id={session_id}"
        self._speaker_factory, self._on_token = speaker_factory, on_token
        self._retries, self._base, self._max = retries, base_delay, max_delay
        self._response_timeout = response_timeout  # máximo sem receber nada do servidor (STT/LLM frios demoram)
        self._connect, self._sleep = connect_fn, sleep
        self._ws = None

    async def _ensure(self):
        """Devolve a conexão aberta; senão reconecta com recuo exponencial (0,5 s, 1 s, 2 s... até `max_delay`)."""
        if self._ws is not None:
            return self._ws
        for attempt in range(self._retries):
            try:
                ws = await self._connect(self.uri, open_timeout=5, max_size=None)
                ready = await asyncio.wait_for(ws.recv(), timeout=5)
                if '"ready"' not in ready:
                    raise WebSocketException(f"handshake inesperado: {ready!r}")
                self._ws = ws
                return ws
            except InvalidURI as exc:
                raise VoiceConnectionError(f"URL inválida ({self.uri}): {exc}") from exc
            except InvalidStatus as exc:
                status = exc.response.status_code
                if status in (401, 403, 404):  # repetir não adianta: origem recusada, rota errada ou não é o JARVIS
                    raise VoiceConnectionError(
                        f"{self.uri} recusou a conexão (HTTP {status}). Confira o endereço e se o servidor é o JARVIS"
                    ) from exc
                log.warning("conexão falhou (HTTP %s); tentativa %d/%d", status, attempt + 1, self._retries)
                if attempt + 1 < self._retries:
                    await self._sleep(min(self._base * 2**attempt, self._max))
            except (OSError, TimeoutError, WebSocketException) as exc:
                delay = min(self._base * 2**attempt, self._max)
                log.warning("conexão falhou (%s); tentativa %d/%d", exc, attempt + 1, self._retries)
                if attempt + 1 < self._retries:
                    await self._sleep(delay)
        raise VoiceConnectionError(
            f"Sem conexão com {self.uri} após {self._retries} tentativas. O servidor está ligado e o IP mudou? "
            "No servidor: `hostname -I`; depois use --url/--host (ou JARVIS_SERVER_URL) com o IP novo"
        )

    async def _drop(self, ws) -> None:
        """Descarta uma conexão quebrada ou sem resposta, para a próxima tentativa abrir outra."""
        self._ws = None
        try:
            await ws.close()
        except Exception:  # já morta: nada a fazer
            pass

    async def close(self) -> None:
        ws, self._ws = self._ws, None
        if ws is not None:
            await ws.close()

    async def turn(self, wav: bytes) -> Turn:
        """Envia o áudio e processa a resposta em streaming. Uma reconexão com reenvio se cair antes dos tokens."""
        for attempt in range(2):
            ws = await self._ensure()
            turn = Turn()
            speaker = self._speaker_factory() if self._speaker_factory else None
            try:
                await ws.send(wav)
                await self._receive(ws, turn, speaker)
                return turn
            except TimeoutError as exc:  # servidor mudo: não reenvia (ele pode ter executado ferramentas)
                await self._drop(ws)
                if speaker:
                    await speaker.finish() if turn.answer else speaker.cancel()
                if turn.answer:
                    turn.interrupted = True
                    return turn
                raise VoiceConnectionError(f"{exc}. O servidor está sobrecarregado ou inacessível?") from exc
            except (OSError, WebSocketException) as exc:  # ConnectionClosed é WebSocketException
                await self._drop(ws)
                if speaker:
                    if turn.answer:  # deixa falar o que já chegou
                        await speaker.finish()
                    else:
                        speaker.cancel()
                if turn.answer:
                    turn.interrupted = True
                    return turn
                log.warning("conexão caiu antes da resposta (%s); %s", exc, "reenviando" if attempt == 0 else "desistindo")
            except BaseException:
                if speaker:
                    speaker.cancel()
                raise
        raise VoiceConnectionError("A conexão caiu duas vezes antes de a resposta começar")

    async def _receive(self, ws, turn: Turn, speaker: Speaker | None) -> None:
        import json

        chunker = SentenceChunker()
        incoming = ws.__aiter__()
        while True:
            try:
                raw = await asyncio.wait_for(incoming.__anext__(), self._response_timeout)
            except StopAsyncIteration:
                break
            except TimeoutError:
                raise TimeoutError(f"o servidor não respondeu em {self._response_timeout:g} s") from None
            msg = json.loads(raw)
            kind = msg.get("type")
            if kind == "transcript":
                turn.transcript = msg["message"]
            elif kind == "token":
                turn.answer += msg["message"]
                if self._on_token:
                    self._on_token(msg["message"])
                if speaker:
                    for sentence in chunker.feed(msg["message"]):
                        speaker.say(sentence)
            elif kind == "done":
                if speaker:
                    for sentence in chunker.flush():
                        speaker.say(sentence)
                    await speaker.finish()
                return
            elif kind == "error":
                if speaker:
                    speaker.cancel()
                raise ServerError(msg.get("message", "erro"), msg.get("code"))
        raise WebSocketException("conexão encerrada antes do `done`")
