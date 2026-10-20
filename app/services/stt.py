import asyncio
import io
import logging
import re
import threading
import time
import wave

import numpy as np

from app.core.config import settings

log = logging.getLogger(__name__)

# O Whisper "alucina" frases de legenda de vídeo em ruído/silêncio. Se o áudio é curto e a transcrição é só isto, não é fala.
_HALLUCINATIONS = {"obrigado", "obrigada", "obrigado por assistir", "tchau", "tchau tchau", "ate a proxima", "e ai", "legendas pela comunidade amaraorg",
                   "inscreva se no canal", "musica", "som de musica", "silencio"}


def _norm(text: str) -> str:
    t = text.lower()
    for a, b in (("ç", "c"), ("ã", "a"), ("á", "a"), ("à", "a"), ("é", "e"), ("ê", "e"), ("í", "i"), ("ó", "o"), ("ô", "o"), ("ú", "u")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", "", t)).strip()


class STTError(Exception):
    """Falha ao carregar o modelo ou transcrever o áudio."""


class SpeechToText:
    """Transcrição local com Faster-Whisper (CPU, int8), ajustada para fala curta de comando e conversa.

    - Beam 2 + vocabulário do Jarvis (`stt_prompt`): erro de palavras caiu de 28% para ~12% sem custo de tempo (scripts/bench_voz.py).
    - WAV 16 kHz mono 16-bit (o que a conversa ao vivo envia) entra direto como vetor, sem decodificar com PyAV.
    - O modelo pode ser pré-carregado ao subir (`warm`); a transcrição roda em thread para não bloquear o event loop.
    """

    def __init__(self, clock=time.monotonic) -> None:
        self._model = None
        self._lock = threading.Lock()
        self._clock = clock
        self._last_use = clock()

    def _load(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel

                self._model = WhisperModel(settings.stt_model, device="cpu", compute_type="int8", cpu_threads=settings.stt_cpu_threads)
            except Exception as exc:
                raise STTError(f"Falha ao carregar o modelo Whisper '{settings.stt_model}': {exc}") from exc
        return self._model

    @staticmethod
    def _input(audio: bytes):
        """(entrada para o Whisper, duração em s ou None)."""
        try:
            with wave.open(io.BytesIO(audio)) as w:
                if w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2:
                    pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
                    return pcm, len(pcm) / 16000
        except (wave.Error, EOFError):
            pass
        return io.BytesIO(audio), None

    def _transcribe(self, audio: bytes) -> str:
        if not audio:
            raise STTError("Áudio vazio")
        data, seconds = self._input(audio)
        with self._lock:
            model = self._load()
            self._last_use = self._clock()
            try:
                segments, _info = model.transcribe(
                    data,
                    language=settings.stt_language,
                    vad_filter=True,
                    vad_parameters={"min_silence_duration_ms": 500, "speech_pad_ms": 300},
                    beam_size=settings.stt_beam,
                    initial_prompt=settings.stt_prompt or None,
                    condition_on_previous_text=False,
                    temperature=0,
                    no_speech_threshold=0.6,
                )
                text = " ".join(s.text.strip() for s in segments).strip()
            except Exception as exc:
                raise STTError(f"Falha ao transcrever o áudio: {exc}") from exc
        if seconds is not None and seconds < 2.5 and _norm(text) in _HALLUCINATIONS:
            return ""
        return text

    def warm(self) -> None:
        """Carrega o modelo e faz uma transcrição de teste (a 1ª chamada do CTranslate2 é bem mais lenta)."""
        with self._lock:
            self._load().transcribe(np.zeros(16000, dtype=np.float32), language=settings.stt_language, beam_size=1)
            self._last_use = self._clock()

    def loaded(self) -> bool:
        return self._model is not None

    def unload_if_idle(self) -> bool:
        """Libera o modelo (~490 MB) se ficou parado além de `stt_idle_unload_min`. True = descarregou. Não espera por uma transcrição em curso."""
        limit = settings.stt_idle_unload_min * 60
        if limit <= 0 or self._model is None or self._clock() - self._last_use < limit:
            return False
        if not self._lock.acquire(blocking=False):
            return False
        try:
            if self._model is None or self._clock() - self._last_use < limit:
                return False
            self._model = None
        finally:
            self._lock.release()
        import gc
        gc.collect()
        log.info("Whisper descarregado após %.0f min parado (a memória volta ao sistema)", settings.stt_idle_unload_min)
        return True

    async def run_forever(self) -> None:
        while True:
            await asyncio.sleep(60)
            await asyncio.to_thread(self.unload_if_idle)

    def prewarm_async(self) -> None:
        """Chamado ao ligar a conversa ao vivo: se o modelo foi descarregado, recarrega em segundo plano enquanto o usuário começa a falar."""
        if self._model is None:
            asyncio.get_running_loop().run_in_executor(None, self._safe_warm)

    def _safe_warm(self) -> None:
        try:
            self.warm()
        except Exception:
            log.warning("pré-carga do Whisper falhou", exc_info=True)

    async def transcribe(self, audio: bytes) -> str:
        return await asyncio.to_thread(self._transcribe, audio)


stt = SpeechToText()
