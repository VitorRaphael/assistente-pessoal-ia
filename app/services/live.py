"""Conversa ao vivo: transforma a resposta que está sendo escrita em áudio, frase por frase.

Em vez de esperar o texto inteiro para só então sintetizar (e o celular baixar um WAV grande), cada frase completa vira um WAV pequeno que
segue pelo mesmo WebSocket (quadro binário) e o app toca em sequência, sem pausa. A voz começa enquanto o resto ainda está sendo gerado.
`cancel()` é a interrupção (barge-in): descarta o que falta falar.
"""
import asyncio
import logging
import re
from datetime import datetime
from collections.abc import Awaitable, Callable

from fastapi import WebSocket

from app.services.tts import TTSError

log = logging.getLogger(__name__)

_SENT_END = re.compile(r"(?<=[.!?…])\s+|\n+")
FIRST_MIN = 14   # a 1ª frase pode ser curta: é ela que decide quando a voz começa
MIN_SENTENCE = 28  # as seguintes são juntadas até aqui (evita sintetizar "Ok." sozinho e pausas picotadas)
MAX_SENTENCE = 220  # sem pontuação por tanto tempo: corta no último espaço

_CODE = re.compile(r"```.*?```", re.S)
_URL = re.compile(r"https?://\S+")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0000FE0F\U0000200D]")
_MARKDOWN = re.compile(r"[*_`#>|~]+|^\s*[-•]\s+", re.M)


def clean_for_speech(text: str) -> str:
    """Tira o que não se fala: blocos de código, endereços, emojis e símbolos de formatação."""
    t = _CODE.sub(" ", text)
    t = _URL.sub("o link", t)
    t = _EMOJI.sub("", t)
    t = _MARKDOWN.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


SPOKEN_MAX = 260   # resposta pronta (sem tokens), como o status do sistema: fala só o começo; o texto completo fica na tela


def spoken_excerpt(text: str, limit: int = SPOKEN_MAX) -> str:
    """Começo da resposta, cortado no fim de uma frase ou linha. Evita ler em voz alta uma tabela de números de 15 segundos."""
    t = text.strip()
    if len(t) <= limit:
        return t
    cut = max(t.rfind(". ", 0, limit), t.rfind("\n", 0, limit), t.rfind("; ", 0, limit))
    return t[: cut + 1].strip() if cut > 40 else t[: t.rfind(" ", 0, limit)].strip()


class SentenceChunker:
    """Junta tokens e devolve frases completas assim que ficam prontas."""

    def __init__(self) -> None:
        self._buf = ""
        self._first = True

    def feed(self, token: str) -> list[str]:
        self._buf += token
        out: list[str] = []
        while True:
            floor = FIRST_MIN if self._first else MIN_SENTENCE
            m = next((m for m in _SENT_END.finditer(self._buf) if m.start() >= floor), None)
            if m:
                out.append(self._buf[: m.start()].strip())
                self._buf = self._buf[m.end():]
            elif len(self._buf) > MAX_SENTENCE:
                cut = self._buf.rfind(" ", 0, MAX_SENTENCE)
                cut = cut if cut > 0 else MAX_SENTENCE
                out.append(self._buf[:cut].strip())
                self._buf = self._buf[cut:].lstrip()
            else:
                break
            self._first = False
        return [s for s in out if s]

    def flush(self) -> list[str]:
        rest, self._buf = self._buf.strip(), ""
        return [rest] if rest else []


class LiveSpeaker:
    """Consome os eventos da resposta (`token`/`done`) e manda ao app um WAV por frase, em ordem."""

    def __init__(self, ws: WebSocket, synth: Callable[[str], Awaitable[bytes]]) -> None:
        self._ws, self._synth = ws, synth
        self._q: asyncio.Queue[str | None] = asyncio.Queue()
        self._chunker = SentenceChunker()
        self._streamed = False
        self._ended = False
        self._task = asyncio.create_task(self._run())

    def feed(self, ev: dict) -> None:
        kind = ev.get("type")
        if kind == "token":
            self._streamed = True
            for s in self._chunker.feed(ev.get("message", "")):
                self._q.put_nowait(s)
        elif kind == "done" and not self._ended:
            # resposta do roteador chega inteira no `done`, sem tokens: fala tudo
            for s in (self._chunker.flush() if self._streamed else [spoken_excerpt(ev.get("message", ""))]):
                self._q.put_nowait(s)
            self._end()
        elif kind in ("error", "stopped"):
            self._end()

    def _end(self) -> None:
        if not self._ended:
            self._ended = True
            self._q.put_nowait(None)

    async def _run(self) -> None:
        try:
            while (sentence := await self._q.get()) is not None:
                text = clean_for_speech(sentence)
                if len(text) < 2:
                    continue
                try:
                    wav = await self._synth(text)
                except TTSError:
                    log.warning("voz ao vivo: falha ao sintetizar uma frase", exc_info=True)
                    continue
                await self._ws.send_bytes(wav)
            await self._ws.send_json({"type": "speech_end"})
        except Exception:  # conexão fechada no meio: a fala simplesmente para
            log.debug("voz ao vivo interrompida", exc_info=True)

    async def wait(self) -> None:
        await asyncio.wait({self._task})

    def cancel(self) -> None:
        """Interrupção: descarta a fila e para a síntese em andamento."""
        self._ended = True
        self._task.cancel()


# --- Saudação "Olá Jarvis" (pedido do usuário, 2026-10-29): resposta fixa, sem modelo, só quando a fala é essa saudação ---
_HELLO = re.compile(r"^\W*(?:ol[aá]|oi|e\s+a[ií]),?\s+(?:o\s+)?j[aá]rvis\W*$", re.IGNORECASE)
_DIAS = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")


def is_hello(text: str) -> bool:
    return bool(_HELLO.match(text or ""))


def greeting(now: "datetime | None" = None) -> str:
    now = now or datetime.now()
    oi, periodo = ("Bom dia", "manhã") if 5 <= now.hour < 12 else ("Boa tarde", "tarde") if 12 <= now.hour < 18 else ("Boa noite", "noite")
    return f"{oi}, senhor. O que deseja fazer nesta linda {periodo} de {_DIAS[now.weekday()]}?"
