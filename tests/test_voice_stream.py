"""Cliente de voz em streaming: frases, pipeline de fala, reconexão e falhas (WebSocket falso, sem rede)."""
import asyncio
import json

import pytest
from websockets.exceptions import ConnectionClosedError

from client.voice_stream import (
    SentenceChunker, ServerError, Speaker, VoiceClient, VoiceConnectionError,
)


def msgs(*items):
    return [json.dumps(i) for i in items]


READY = {"type": "ready", "message": "JARVIS online"}


class FakeWS:
    """Entrega `script` (str = mensagem; Exception = erro levantado nessa posição) depois do `ready`."""

    def __init__(self, script):
        self.script = [json.dumps(READY)] + list(script)
        self.sent, self.closed = [], False

    async def recv(self):
        return self.script.pop(0)

    async def send(self, data):
        self.sent.append(data)

    def __aiter__(self):
        return self

    async def __anext__(self):
        if not self.script:
            raise StopAsyncIteration
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def close(self):
        self.closed = True


def connector(*behaviors):
    """Cada chamada consome um comportamento: Exception (falha ao conectar) ou FakeWS."""
    calls = []

    async def connect(uri, **kw):
        calls.append(uri)
        b = behaviors[min(len(calls) - 1, len(behaviors) - 1)]
        if isinstance(b, Exception):
            raise b
        return b

    connect.calls = calls
    return connect


class Recorder:
    def __init__(self):
        self.spoken, self.played = [], []

    def factory(self):
        async def synth(sentence):
            self.spoken.append(sentence)
            return sentence.encode()

        return Speaker(synth, self.played.append)


def make_client(rec, *behaviors, **kw):
    delays = []

    async def sleep(d):
        delays.append(d)

    c = VoiceClient("ws://x", "s1", rec.factory, connect_fn=connector(*behaviors), sleep=sleep, **kw)
    c.delays = delays
    return c


LONG1 = "Claro, a capital do Brasil é Brasília."
LONG2 = "Ela foi inaugurada em 1960."


def good_script():
    return msgs(
        {"type": "transcript", "message": "capital?"},
        {"type": "token", "message": LONG1[:15]}, {"type": "token", "message": LONG1[15:] + " "},
        {"type": "token", "message": LONG2},
        {"type": "done", "message": f"{LONG1} {LONG2}"},
    )


def test_chunker_junta_frases_curtas_e_emite_na_pontuacao():
    c = SentenceChunker()
    assert c.feed("Ok. ") == []  # curta demais: espera a próxima
    assert c.feed("Agora a frase longa termina aqui. E começa outra") == ["Ok. Agora a frase longa termina aqui."]
    assert c.flush() == ["E começa outra"] and c.flush() == []


def test_chunker_corta_texto_sem_pontuacao():
    out = SentenceChunker().feed("palavra " * 40)
    assert out and all(len(s) <= 200 for s in out)


def test_turno_completo_fala_frase_a_frase():
    rec = Recorder()
    c = make_client(rec, FakeWS(good_script()))
    turn = asyncio.run(c.turn(b"WAV"))
    assert turn.transcript == "capital?" and turn.answer == f"{LONG1} {LONG2}" and not turn.interrupted
    assert rec.spoken == [LONG1, LONG2]  # duas frases, na ordem
    assert rec.played == [LONG1.encode(), LONG2.encode()]


def test_envia_audio_e_session_na_uri():
    rec, ws = Recorder(), FakeWS(good_script())
    c = make_client(rec, ws)
    asyncio.run(c.turn(b"WAV"))
    assert ws.sent == [b"WAV"] and c._connect.calls == ["ws://x/ws?session_id=s1"]


def test_reconecta_com_recuo_exponencial():
    rec = Recorder()
    c = make_client(rec, OSError("recusada"), OSError("recusada"), OSError("x"), FakeWS(good_script()))
    asyncio.run(c.turn(b"WAV"))
    assert c.delays == [0.5, 1.0, 2.0]


def test_desiste_depois_das_tentativas():
    c = make_client(Recorder(), OSError("fora"), retries=3)
    with pytest.raises(VoiceConnectionError):
        asyncio.run(c.turn(b"WAV"))
    assert c.delays == [0.5, 1.0]  # sem espera depois da última


def test_queda_antes_dos_tokens_reenvia_numa_conexao_nova():
    rec = Recorder()
    caiu = FakeWS([ConnectionClosedError(None, None)])
    ok = FakeWS(good_script())
    c = make_client(rec, caiu, ok)
    turn = asyncio.run(c.turn(b"WAV"))
    assert turn.answer and ok.sent == [b"WAV"] and caiu.sent == [b"WAV"]


def test_queda_no_meio_nao_reenvia_e_fala_o_parcial():
    rec = Recorder()
    parcial = FakeWS(msgs({"type": "transcript", "message": "oi"}, {"type": "token", "message": LONG1 + " "})
                     + [ConnectionClosedError(None, None)])
    c = make_client(rec, parcial, FakeWS(good_script()))
    turn = asyncio.run(c.turn(b"WAV"))
    assert turn.interrupted and turn.answer.startswith("Claro")
    assert parcial.sent == [b"WAV"] and len(c._connect.calls) == 1  # nada de reenvio (evita repetir ações)
    assert rec.spoken == [LONG1]  # o que chegou foi falado
    assert c._ws is None  # próxima rodada reconecta


def test_duas_quedas_seguidas_levantam_erro():
    c = make_client(Recorder(), FakeWS([ConnectionClosedError(None, None)]), FakeWS([ConnectionClosedError(None, None)]))
    with pytest.raises(VoiceConnectionError):
        asyncio.run(c.turn(b"WAV"))


def test_erro_do_servidor_com_codigo():
    rec = Recorder()
    c = make_client(rec, FakeWS(msgs({"type": "error", "code": "no_speech", "message": "Nenhuma fala"})))
    with pytest.raises(ServerError) as exc:
        asyncio.run(c.turn(b"WAV"))
    assert exc.value.code == "no_speech" and rec.spoken == []


def test_handshake_invalido_conta_como_falha():
    bad = FakeWS([])
    bad.script[0] = json.dumps({"type": "outra-coisa"})
    c = make_client(Recorder(), bad, FakeWS(good_script()))
    asyncio.run(c.turn(b"WAV"))
    assert c.delays == [0.5]


def test_falha_de_sintese_nao_derruba_as_outras_frases():
    played = []

    async def synth(s):
        if "Brasília" in s:
            raise RuntimeError("piper")
        return s.encode()

    c = VoiceClient("ws://x", "s", lambda: Speaker(synth, played.append), connect_fn=connector(FakeWS(good_script())))
    asyncio.run(c.turn(b"WAV"))
    assert played == [LONG2.encode()]


def test_falha_ao_tocar_nao_trava_o_pipeline():
    def play(wav):
        raise SystemExit("PortAudio ausente")  # como `_sd()`

    async def synth(s):
        return b"x"

    c = VoiceClient("ws://x", "s", lambda: Speaker(synth, play), connect_fn=connector(FakeWS(good_script())))
    assert asyncio.run(c.turn(b"WAV")).answer  # terminou, sem exceção


def test_nao_bloqueia_o_event_loop_durante_a_reproducao():
    """Reprodução lenta (thread) não impede outras tarefas de rodar."""
    import time

    ticks = []

    async def main():
        async def ticker():
            for _ in range(5):
                ticks.append(1)
                await asyncio.sleep(0.01)

        async def synth(s):
            return b"x"

        c = VoiceClient("ws://x", "s", lambda: Speaker(synth, lambda w: time.sleep(0.1)),
                        connect_fn=connector(FakeWS(good_script())))
        await asyncio.gather(c.turn(b"WAV"), ticker())

    asyncio.run(main())
    assert len(ticks) == 5


def test_whisper_e_descarregado_so_apos_ociosidade_e_recarregado_sob_demanda(monkeypatch):
    from app.core.config import settings
    from app.services.stt import SpeechToText
    t = [1000.0]
    s = SpeechToText(clock=lambda: t[0])
    monkeypatch.setattr(settings, "stt_idle_unload_min", 30.0)
    s._model = object()
    s._last_use = t[0]
    t[0] += 29 * 60
    assert not s.unload_if_idle() and s.loaded()          # 29 min: ainda vale manter
    t[0] += 2 * 60
    assert s.unload_if_idle() and not s.loaded()          # passou de 30 min: libera
    assert not s.unload_if_idle()                          # já descarregado: nada a fazer
    monkeypatch.setattr(settings, "stt_idle_unload_min", 0.0)
    s._model, s._last_use = object(), t[0] - 10 ** 6
    assert not s.unload_if_idle() and s.loaded()          # 0 = nunca descarrega


def test_whisper_nao_descarrega_durante_uma_transcricao(monkeypatch):
    from app.core.config import settings
    from app.services.stt import SpeechToText
    t = [0.0]
    s = SpeechToText(clock=lambda: t[0])
    monkeypatch.setattr(settings, "stt_idle_unload_min", 1.0)
    s._model, s._last_use = object(), 0.0
    t[0] = 10_000.0
    with s._lock:                                          # transcrição em curso segura o lock
        assert not s.unload_if_idle() and s.loaded()
