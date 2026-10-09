import asyncio
import io
import logging
import threading
import wave
from pathlib import Path

from app.core.config import settings

log = logging.getLogger(__name__)


class TTSError(Exception):
    """Voz do Piper indisponível ou falha na síntese."""


class TextToSpeech:
    """Síntese de voz local com Piper; devolve bytes de um WAV (mono, 16-bit).

    A voz (`settings.tts_voice`, ex.: `en_GB-alan-medium`) é baixada para
    `settings.tts_voices_dir` na primeira vez e carregada sob demanda.
    A síntese roda em thread para não bloquear o event loop.
    """

    def __init__(self) -> None:
        self._voice = None
        self._voice_name: str | None = None
        self._lock = threading.Lock()

    def _ensure_files(self) -> Path:
        name = settings.tts_voice
        directory = Path(settings.tts_voices_dir)
        model = directory / f"{name}.onnx"
        if not model.exists():
            log.info("baixando voz Piper %s", name)
            try:
                from piper.download_voices import download_voice

                directory.mkdir(parents=True, exist_ok=True)
                download_voice(name, directory)
            except Exception as exc:
                raise TTSError(f"Voz do Piper '{name}' ausente e o download falhou: {exc}") from exc
        return model

    def _load(self):
        if self._voice is None or self._voice_name != settings.tts_voice:
            model = self._ensure_files()
            try:
                from piper import PiperVoice

                self._voice = PiperVoice.load(model)
                self._voice_name = settings.tts_voice
            except Exception as exc:
                raise TTSError(f"Falha ao carregar a voz do Piper: {exc}") from exc
        return self._voice

    def _synthesize(self, text: str) -> bytes:
        if not text.strip():
            raise TTSError("Texto vazio")
        with self._lock:
            voice = self._load()
            try:
                buf = io.BytesIO()
                with wave.open(buf, "wb") as wav:
                    voice.synthesize_wav(text, wav)
                return buf.getvalue()
            except Exception as exc:
                raise TTSError(f"Falha ao sintetizar a voz: {exc}") from exc

    async def synthesize(self, text: str) -> bytes:
        return await asyncio.to_thread(self._synthesize, text)

    async def save(self, text: str, path: str | Path) -> Path:
        """Sintetiza e grava o WAV em `path` (cria as pastas)."""
        data = await self.synthesize(text)
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(out.write_bytes, data)
        return out


tts = TextToSpeech()
