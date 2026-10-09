import asyncio
import io
import logging
import threading

from app.core.config import settings

log = logging.getLogger(__name__)


class STTError(Exception):
    """Falha ao carregar o modelo ou transcrever o áudio."""


class SpeechToText:
    """Transcrição local com Faster-Whisper (CPU, int8).

    O modelo é carregado na primeira chamada (baixa do cache do Hugging Face na 1ª vez)
    e a transcrição roda em thread para não bloquear o event loop.
    """

    def __init__(self) -> None:
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel

                self._model = WhisperModel(
                    settings.stt_model,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=settings.stt_cpu_threads,
                )
            except Exception as exc:
                raise STTError(f"Falha ao carregar o modelo Whisper '{settings.stt_model}': {exc}") from exc
        return self._model

    def _transcribe(self, audio: bytes) -> str:
        if not audio:
            raise STTError("Áudio vazio")
        with self._lock:
            model = self._load()
            try:
                segments, _info = model.transcribe(
                    io.BytesIO(audio),
                    language=settings.stt_language,
                    vad_filter=True,
                    beam_size=1,
                )
                return " ".join(s.text.strip() for s in segments).strip()
            except Exception as exc:
                raise STTError(f"Falha ao transcrever o áudio: {exc}") from exc

    async def transcribe(self, audio: bytes) -> str:
        return await asyncio.to_thread(self._transcribe, audio)


stt = SpeechToText()
