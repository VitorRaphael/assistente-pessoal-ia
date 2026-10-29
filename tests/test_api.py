import asyncio

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.agent import agent
from app.services.assistant import assistant

client = TestClient(app)


@pytest.fixture(autouse=True)
def fake_llm(monkeypatch):
    async def fake_respond(message: str, session_id: str = "default") -> str:
        return f"Recebi: {message}"

    async def fake_stream(message: str, session_id: str = "default"):
        for piece in ("Recebi", ": ", message):
            yield piece

    async def fake_run(message: str, session_id: str = "default") -> str:
        return f"Recebi: {message}"

    monkeypatch.setattr(assistant, "respond", fake_respond)
    monkeypatch.setattr(assistant, "respond_stream", fake_stream)
    async def fake_agent_stream(message: str, session_id: str = "default"):
        for piece in ("Recebi", ": ", message):
            yield piece

    monkeypatch.setattr(agent, "run", fake_run)  # /chat e /voice/chat usam o agente
    monkeypatch.setattr(agent, "stream", fake_agent_stream)  # /ws usa o agente em streaming


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_chat():
    r = client.post("/chat", json={"message": "oi"})
    assert r.json()["response"] == "Recebi: oi"


def test_websocket():
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_text("oi")
        assert [ws.receive_json() for _ in range(3)] == [
            {"type": "token", "message": "Recebi"},
            {"type": "token", "message": ": "},
            {"type": "token", "message": "oi"},
        ]
        assert ws.receive_json() == {"type": "done", "message": "Recebi: oi"}


def test_chat_ollama_offline(monkeypatch, tmp_path):
    monkeypatch.undo()  # remove o fake_llm
    from app.core.config import settings

    # o undo() também desfez o isolamento do conftest: sem isto o teste gravava na auditoria e no painel REAIS
    monkeypatch.setattr(settings, "audit_path", str(tmp_path / "audit.jsonl"))
    monkeypatch.setattr(settings, "delegation_path", str(tmp_path / "delegations.jsonl"))

    monkeypatch.setattr(settings, "ollama_url", "http://127.0.0.1:1")
    monkeypatch.setattr(settings, "auth_enforce", False)  # o undo() acima também desfez o isolamento do conftest
    r = client.post("/chat", json={"message": "oi"})
    assert r.status_code == 503


@pytest.fixture(autouse=True)
def isolated_lighting(monkeypatch):
    """Nunca toca em um OpenRGB real: começa em modo mock; testes de RGB religam com fake_rgb."""
    import time

    from app.services.lighting import State, lighting

    monkeypatch.setattr(lighting, "_client", None)
    monkeypatch.setattr(lighting, "_mock_until", time.monotonic() + 3600)
    monkeypatch.setattr(lighting, "state", State.IDLE)
    monkeypatch.setattr(lighting, "_custom", None)


@pytest.fixture
def tmp_history(monkeypatch, tmp_path):
    from app.core.config import settings

    monkeypatch.setattr(settings, "history_db_path", str(tmp_path / "history.db"))


def test_history_store(tmp_history):
    from app.services.history import history

    history.add("a", ("user", "oi"), ("assistant", "olá"))
    history.add("b", ("user", "outra sessão"))
    assert history.recent("a") == [{"role": "user", "content": "oi"}, {"role": "assistant", "content": "olá"}]
    assert history.recent("a", limit=1) == [{"role": "assistant", "content": "olá"}]
    assert history.clear("a") == 2
    assert history.recent("a") == []
    assert len(history.recent("b")) == 1


def test_assistant_sends_and_saves_history(tmp_history, monkeypatch):
    import httpx

    from app.services import assistant as assistant_module
    from app.services.history import history

    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        sent.append(json.loads(request.content)["messages"])
        return httpx.Response(200, json={"message": {"content": f"resp{len(sent)}"}})

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        assistant_module.httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    brain = assistant_module.Assistant()  # instância nova: não é afetada pelo fake_llm

    async def conversa():
        await brain.respond("primeira", "s1")
        await brain.respond("segunda", "s1")

    asyncio.run(conversa())

    assert [m["content"] for m in sent[1]] == [sent[1][0]["content"], "primeira", "resp1", "segunda"]
    assert len(history.recent("s1")) == 4
    assert history.recent("outra") == []


def test_history_endpoints(tmp_history):
    from app.services.history import history

    history.add("x", ("user", "oi"), ("assistant", "olá"))
    assert len(client.get("/chat/x/history").json()["messages"]) == 2
    assert client.delete("/chat/x/history").json()["deleted"] == 2
    assert client.get("/chat/x/history").json()["messages"] == []


def test_assistant_stream_saves_history(tmp_history, monkeypatch):
    import json

    import httpx

    from app.services import assistant as assistant_module
    from app.services.history import history

    def handler(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["stream"] is True
        lines = [{"message": {"content": c}, "done": False} for c in ("Olá", ", ", "mundo")]
        lines.append({"message": {"content": ""}, "done": True})
        return httpx.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        assistant_module.httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    brain = assistant_module.Assistant()

    async def coletar():
        return [p async for p in brain.respond_stream("oi", "st")]

    assert asyncio.run(coletar()) == ["Olá", ", ", "mundo"]
    assert history.recent("st")[-1] == {"role": "assistant", "content": "Olá, mundo"}


def test_websocket_stream_error(monkeypatch):
    from app.services.agent import AgentUnavailableError

    async def broken(message, session_id="default"):
        raise AgentUnavailableError("off")
        yield  # pragma: no cover

    monkeypatch.setattr(agent, "stream", broken)
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_text("oi")
        assert ws.receive_json() == {"type": "error", "message": "off"}


def _llm_mock(monkeypatch, handler):
    import httpx

    from app.services import assistant as assistant_module

    real_client = httpx.AsyncClient
    monkeypatch.setattr(
        assistant_module.httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    return assistant_module


def test_summarization_folds_old_messages(tmp_history, monkeypatch):
    import json

    import httpx

    from app.core.config import settings
    from app.services.history import history

    monkeypatch.setattr(settings, "history_summary_trigger", 6)
    monkeypatch.setattr(settings, "history_keep_recent", 2)
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        msgs = json.loads(request.content)["messages"]
        sent.append(msgs)
        is_summary = msgs[0]["content"].startswith("Você mantém a memória")
        return httpx.Response(200, json={"message": {"content": "RESUMO" if is_summary else "ok"}})

    brain = _llm_mock(monkeypatch, handler).Assistant()

    async def conversa():
        for i in range(3):  # 6 mensagens -> dispara o resumo
            await brain.respond(f"pergunta {i}", "r")
        await asyncio.gather(*brain._tasks)
        await brain.respond("depois", "r")

    asyncio.run(conversa())

    text, upto = history.summary("r")
    assert text == "RESUMO"
    assert len(history.pending("r")) == 2 + 2  # 2 recentes mantidas + par novo
    assert len(history.recent("r", limit=100)) == 8  # nada foi apagado
    final = sent[-1]
    assert final[1] == {"role": "system", "content": "Memória de conversas anteriores com este usuário (fatos verdadeiros): RESUMO"}
    assert [m["content"] for m in final[2:]] == ["pergunta 2", "ok", "depois"]


def test_summarization_failure_keeps_working(tmp_history, monkeypatch):
    import httpx

    from app.core.config import settings
    from app.services.history import history

    monkeypatch.setattr(settings, "history_summary_trigger", 2)
    monkeypatch.setattr(settings, "history_keep_recent", 0)

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        if json.loads(request.content)["messages"][0]["content"].startswith("Você mantém a memória"):
            return httpx.Response(500)
        return httpx.Response(200, json={"message": {"content": "ok"}})

    brain = _llm_mock(monkeypatch, handler).Assistant()

    async def conversa():
        await brain.respond("oi", "f")
        await asyncio.gather(*brain._tasks)

    asyncio.run(conversa())
    assert history.summary("f") is None
    assert len(history.pending("f")) == 2


def test_clear_removes_summary(tmp_history):
    from app.services.history import history

    history.add("c", ("user", "a"), ("assistant", "b"))
    history.set_summary("c", "resumo", 2)
    history.clear("c")
    assert history.summary("c") is None


def test_prompt_respects_token_budget_and_sets_num_ctx(tmp_history, monkeypatch):
    import json

    import httpx

    from app.core.config import settings
    from app.services.history import history

    monkeypatch.setattr(settings, "ollama_num_ctx", 400)
    monkeypatch.setattr(settings, "reply_reserve_tokens", 100)
    monkeypatch.setattr(settings, "history_summary_trigger", 999)
    monkeypatch.setattr(settings, "history_summary_token_trigger", 99999)
    for i in range(10):
        history.add("s", ("user", f"pergunta {i} " + "x" * 200), ("assistant", f"resposta {i} " + "y" * 200))
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": "ok"}, "prompt_eval_count": 10, "eval_count": 2})

    brain = _llm_mock(monkeypatch, handler).Assistant()
    asyncio.run(brain.respond("nova", "s"))
    assert seen["options"] == {"num_ctx": 400}
    msgs = seen["messages"]
    assert msgs[-1]["content"] == "nova"
    assert 1 < len(msgs) < 12  # parte do histórico ficou de fora
    assert "resposta 9" in msgs[-2]["content"]  # mas as mais recentes foram mantidas


def test_token_trigger_starts_summary(tmp_history, monkeypatch):
    from app.core.config import settings
    from app.services.assistant import Assistant
    from app.services.history import history

    monkeypatch.setattr(settings, "history_summary_trigger", 999)
    monkeypatch.setattr(settings, "history_summary_token_trigger", 100)
    history.add("t", ("user", "a" * 600))
    assert Assistant._needs_summary("t") is True


# --- iluminação da RAM (OpenRGB mockado) ---


class FakeMode:
    def __init__(self, name):
        self.name = name


class FakeRam:
    name = "G.Skill Trident Z RGB"
    leds = [object()] * 5
    modes = [FakeMode("Direct"), FakeMode("Rainbow Wave")]

    def __init__(self):
        self.calls = []

    def set_mode(self, mode):
        self.calls.append(("mode", mode))

    def set_color(self, color):
        self.calls.append(("color", (color.red, color.green, color.blue)))

    def off(self):
        self.calls.append(("off",))


class FakeClient:
    def __init__(self, devices):
        self.devices = devices

    def get_devices_by_type(self, _type):
        return self.devices

    def disconnect(self):
        pass


@pytest.fixture
def fake_rgb(monkeypatch):
    from app.services.lighting import lighting

    ram = FakeRam()
    monkeypatch.setattr(lighting, "_mock_until", 0.0)
    monkeypatch.setattr(lighting, "_client", FakeClient([ram]))
    yield ram


def test_lighting_status(fake_rgb):
    r = client.get("/lighting/ram")
    assert r.status_code == 200
    dev = r.json()["devices"][0]
    assert dev["name"] == "G.Skill Trident Z RGB"
    assert dev["modes"] == ["Direct", "Rainbow Wave"]


def test_lighting_color(fake_rgb):
    r = client.post("/lighting/ram/color", json={"r": 255, "g": 0, "b": 10})
    assert r.status_code == 200 and r.json() == {"devices": 1}
    assert fake_rgb.calls == [("mode", "Direct"), ("color", (255, 0, 10))]


def test_lighting_color_invalid(fake_rgb):
    assert client.post("/lighting/ram/color", json={"r": 300, "g": 0, "b": 0}).status_code == 422


def test_lighting_mode_and_off(fake_rgb):
    assert client.post("/lighting/ram/mode", json={"mode": "rainbow wave"}).status_code == 200
    assert client.post("/lighting/ram/off").status_code == 200
    assert fake_rgb.calls == [("mode", "Rainbow Wave"), ("off",)]


def test_lighting_mode_unsupported(fake_rgb):
    r = client.post("/lighting/ram/mode", json={"mode": "Disco"})
    assert r.status_code == 503 and "não suportado" in r.json()["detail"]


def test_lighting_no_ram_found(monkeypatch):
    from app.services.lighting import lighting

    monkeypatch.setattr(lighting, "_client", FakeClient([]))
    assert client.get("/lighting/ram").status_code == 503
    monkeypatch.setattr(lighting, "_client", None)


def test_lighting_server_offline(monkeypatch):
    from app.core.config import settings
    from app.services.lighting import lighting

    monkeypatch.setattr(lighting, "_client", None)
    monkeypatch.setattr(lighting, "_mock_until", 0.0)
    monkeypatch.setattr(settings, "openrgb_port", 1)
    for call in (lambda: client.get("/lighting/ram"), lambda: client.post("/lighting/ram/off")):
        r = call()
        assert r.status_code == 503 and "OpenRGB" in r.json()["detail"]


# --- voz (STT/TTS mockados) ---


@pytest.fixture
def fake_voice(monkeypatch):
    from app.services.stt import stt
    from app.services.tts import tts

    async def fake_transcribe(audio: bytes) -> str:
        return "que horas são" if audio else ""

    async def fake_synth(text: str) -> bytes:
        return b"RIFFfake:" + text.encode()

    monkeypatch.setattr(stt, "transcribe", fake_transcribe)
    monkeypatch.setattr(tts, "synthesize", fake_synth)


def test_voice_transcribe(fake_voice):
    r = client.post("/voice/transcribe", files={"audio": ("a.wav", b"abc", "audio/wav")})
    assert r.status_code == 200 and r.json() == {"text": "que horas são"}


def test_voice_speak(fake_voice):
    r = client.post("/voice/speak", json={"text": "olá"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/wav"
    assert r.content == "RIFFfake:olá".encode()


def test_voice_chat_pipeline(fake_voice):
    from urllib.parse import unquote

    r = client.post("/voice/chat", files={"audio": ("a.wav", b"abc", "audio/wav")})
    assert r.status_code == 200
    assert unquote(r.headers["x-transcript"]) == "que horas são"
    assert unquote(r.headers["x-response"]) == "Recebi: que horas são"
    assert r.content == "RIFFfake:Recebi: que horas são".encode()


def test_voice_chat_no_speech(fake_voice):
    r = client.post("/voice/chat", files={"audio": ("a.wav", b"", "audio/wav")})
    assert r.status_code == 422


def test_voice_chat_llm_offline(fake_voice, monkeypatch):
    from app.services.agent import AgentUnavailableError

    async def boom(message, session_id="default"):
        raise AgentUnavailableError("Ollama indisponível")

    monkeypatch.setattr(agent, "run", boom)
    r = client.post("/voice/chat", files={"audio": ("a.wav", b"abc", "audio/wav")})
    assert r.status_code == 503


def test_voice_stt_failure(monkeypatch):
    from app.services.stt import STTError, stt

    def boom(audio):
        raise STTError("modelo indisponível")

    monkeypatch.setattr(stt, "_transcribe", boom)
    r = client.post("/voice/transcribe", files={"audio": ("a.wav", b"abc", "audio/wav")})
    assert r.status_code == 503


def test_voice_tts_missing_voice(monkeypatch):
    from app.core.config import settings
    from app.services.tts import tts

    monkeypatch.setattr(tts, "_voice", None)
    monkeypatch.setattr(settings, "tts_voice", "xx_YY-inexistente-medium")
    monkeypatch.setattr(settings, "tts_voices_dir", "/nao/existe")

    def fail_download(name, directory):
        raise RuntimeError("sem rede")

    monkeypatch.setattr("piper.download_voices.download_voice", fail_download)
    r = client.post("/voice/speak", json={"text": "oi"})
    assert r.status_code == 503 and "Voz do Piper" in r.json()["detail"]


def test_tts_auto_downloads_missing_voice(monkeypatch, tmp_path):
    from app.core.config import settings
    from app.services.tts import TextToSpeech

    monkeypatch.setattr(settings, "tts_voices_dir", str(tmp_path))
    calls = []
    monkeypatch.setattr("piper.download_voices.download_voice", lambda name, d: calls.append((name, d)))
    model = TextToSpeech()._ensure_files()
    assert calls == [(settings.tts_voice, tmp_path)]
    assert model == tmp_path / f"{settings.tts_voice}.onnx"


def test_tts_default_voice_is_brazilian_portuguese():
    from app.core.config import settings

    assert settings.tts_voice.startswith("pt_BR-")


def test_tts_real_piper_wav():
    """Síntese real com a voz baixada (pulado se a voz não estiver em data/voices)."""
    import io
    import wave
    from pathlib import Path

    from app.core.config import settings
    from app.services.tts import TextToSpeech

    if not (Path(settings.tts_voices_dir) / f"{settings.tts_voice}.onnx").exists():
        pytest.skip("voz do Piper não baixada")
    data = TextToSpeech()._synthesize("Good evening, sir. How may I assist you?")
    with wave.open(io.BytesIO(data)) as w:
        assert w.getnframes() > 0


# --- iluminação por estados ---


class FakeRamModes(FakeRam):
    modes = [FakeMode("Direct"), FakeMode("Breathing")]


def test_state_styles_match_spec():
    from app.services.lighting import STATE_STYLES, State

    assert STATE_STYLES[State.IDLE][0][2] == 255 and STATE_STYLES[State.IDLE][0][0] == 0  # azul
    assert STATE_STYLES[State.LISTENING][0] == (255, 160, 0)  # laranja
    assert STATE_STYLES[State.THINKING][1] == "Breathing" and STATE_STYLES[State.THINKING][0][0] > 100  # roxo pulsando
    assert STATE_STYLES[State.SPEAKING][0][1] > 200 and STATE_STYLES[State.SPEAKING][0][0] == 0  # verde
    assert STATE_STYLES[State.ERROR][0] == (255, 0, 0)  # vermelho


def test_set_state_applies_mode_and_color(monkeypatch, fake_rgb):
    from app.services.lighting import State, lighting

    fake_rgb.modes = FakeRamModes.modes
    assert asyncio.run(lighting.set_state(State.THINKING)) is True
    assert fake_rgb.calls == [("mode", "Breathing"), ("color", (150, 0, 255))]
    assert lighting.state is State.THINKING


def test_set_state_falls_back_to_direct_without_breathing(fake_rgb):
    from app.services.lighting import State, lighting

    assert asyncio.run(lighting.set_state(State.IDLE)) is True  # FakeRam só tem Direct/Rainbow Wave
    assert fake_rgb.calls == [("mode", "Direct"), ("color", (0, 80, 255))]


def test_set_state_mock_when_openrgb_offline(monkeypatch):
    from app.core.config import settings
    from app.services.lighting import State, lighting

    monkeypatch.setattr(lighting, "_mock_until", 0.0)
    monkeypatch.setattr(settings, "openrgb_port", 1)
    assert asyncio.run(lighting.set_state(State.SPEAKING)) is False  # não levanta
    assert lighting.state is State.SPEAKING
    assert lighting._mock_until > 0  # não retenta a conexão a cada chamada


def test_activity_returns_to_idle(fake_rgb):
    from app.services.lighting import State, lighting

    async def run():
        async with lighting.activity(State.LISTENING):
            assert lighting.state is State.LISTENING
        await lighting.flush()  # o hardware é atualizado em segundo plano (o pedido não espera o OpenRGB)

    asyncio.run(run())
    assert lighting.state is State.IDLE
    colors = [c[1] for c in fake_rgb.calls if c[0] == "color"]
    assert colors[-1] == (0, 80, 255) and set(colors) <= {(255, 160, 0), (0, 80, 255)}  # estados seguidos podem virar só o último


def test_activity_error_sets_red(fake_rgb):
    from app.services.lighting import State, lighting

    async def run():
        with pytest.raises(ValueError):
            async with lighting.activity(State.THINKING):
                raise ValueError("boom")
        assert lighting.state is State.ERROR
        await lighting.flush()

    asyncio.run(run())
    assert fake_rgb.calls[-1] == ("color", (255, 0, 0))


def test_voice_chat_walks_through_states(fake_voice, monkeypatch):
    from app.services.lighting import lighting

    seen = []
    real = lighting._want

    def spy(state):
        seen.append(state.value)
        return real(state)

    monkeypatch.setattr(lighting, "_want", spy)
    assert client.post("/voice/chat", files={"audio": ("a.wav", b"abc", "audio/wav")}).status_code == 200
    assert seen == ["listening", "idle", "thinking", "idle", "speaking", "idle"]


def test_chat_llm_failure_sets_error_state(monkeypatch):
    from app.services.agent import AgentUnavailableError
    from app.services.lighting import lighting

    async def boom(message, session_id="default"):
        raise AgentUnavailableError("off")

    monkeypatch.setattr(agent, "run", boom)
    assert client.post("/chat", json={"message": "oi"}).status_code == 503
    assert lighting.state.value in ("error", "idle")  # volta ao repouso após o tempo de erro


def test_lighting_state_endpoints():
    assert client.get("/lighting/state").json()["state"] == "idle"
    r = client.post("/lighting/state/thinking")
    assert r.status_code == 200 and r.json() == {"state": "thinking", "applied": False}  # mock: sem hardware
    assert client.get("/lighting/state").json()["state"] == "thinking"
    assert client.post("/lighting/state/dancando").status_code == 422


# --- cliente de microfone ---


def test_mic_client_wav_roundtrip():
    import numpy as np

    from client.mic_client import SAMPLE_RATE, from_wav_bytes, to_wav_bytes

    samples = np.array([0, 1000, -1000, 32767], dtype=np.int16)
    out, rate = from_wav_bytes(to_wav_bytes(samples))
    assert rate == SAMPLE_RATE and out.tolist() == samples.tolist()


def test_mic_client_send_audio_via_api(fake_voice, monkeypatch):
    """send_audio usa httpx.post; aponta para o app em memória (TestClient)."""
    import httpx

    from client import mic_client

    def post(url, params=None, files=None, timeout=None):
        assert url == "http://jarvis/voice/chat" and params == {"session_id": "s1"}
        name, data, ctype = files["audio"]
        assert ctype == "audio/wav"
        return client.post("/voice/chat", params=params, files={"audio": (name, data, ctype)})

    monkeypatch.setattr(httpx, "post", post)
    heard, answer, wav = mic_client.send_audio(b"abc", "http://jarvis", "s1")
    assert heard == "que horas são" and answer == "Recebi: que horas são"
    assert wav == "RIFFfake:Recebi: que horas são".encode()


def test_mic_client_send_audio_no_speech(fake_voice, monkeypatch):
    import httpx

    from client import mic_client

    monkeypatch.setattr(
        httpx, "post", lambda url, params=None, files=None, timeout=None: client.post("/voice/chat", params=params, files={"audio": ("a", b"", "audio/wav")})
    )
    assert mic_client.send_audio(b"", "http://jarvis") == ("", "", b"")


def test_mic_client_talk_once_plays_answer(monkeypatch):
    import numpy as np

    from client import mic_client

    played = []
    monkeypatch.setattr(mic_client, "record", lambda seconds=None: np.ones(160, dtype=np.int16))
    monkeypatch.setattr(mic_client, "send_audio", lambda wav, url, sid: ("oi", "olá", b"WAVDATA"))
    monkeypatch.setattr(mic_client, "play", played.append)
    assert mic_client.talk_once("http://x", "default", 1) is True
    assert played == [b"WAVDATA"]


def test_mic_client_talk_once_empty_recording(monkeypatch):
    import numpy as np

    from client import mic_client

    monkeypatch.setattr(mic_client, "record", lambda seconds=None: np.zeros(0, dtype=np.int16))
    assert mic_client.talk_once("http://x", "default", None) is False


# --- agente nas rotas ---


def test_chat_agent_loop_failure_is_502(monkeypatch):
    from app.services.agent import AgentError

    async def boom(message, session_id="default"):
        raise AgentError("Limite de rodadas")

    monkeypatch.setattr(agent, "run", boom)
    r = client.post("/chat", json={"message": "oi"})
    assert r.status_code == 502 and "Limite" in r.json()["detail"]


def test_chat_and_ws_pass_session_to_agent(monkeypatch):
    seen = []

    async def spy(message, session_id="default"):
        seen.append(session_id)
        return "ok"

    async def spy_stream(message, session_id="default"):
        seen.append(session_id)
        yield "ok"

    monkeypatch.setattr(agent, "run", spy)
    monkeypatch.setattr(agent, "stream", spy_stream)
    client.post("/chat", json={"message": "oi", "session_id": "s1"})
    with client.websocket_connect("/ws?session_id=s3") as ws:
        ws.receive_json()
        ws.send_text("oi")
        ws.receive_json()
    assert seen == ["s1", "s3"]


def test_user_color_survives_return_to_idle(fake_rgb):
    """Cor pedida pelo agente/usuário vira o repouso: o fim de uma atividade não a troca pelo azul."""
    from app.services.lighting import State, lighting

    async def run():
        await lighting.set_color(255, 0, 0)
        async with lighting.activity(State.THINKING):
            pass

    try:
        asyncio.run(run())
        assert fake_rgb.calls[-1] == ("color", (255, 0, 0))
        client.post("/lighting/state/idle")  # pedido explícito de repouso descarta a escolha
        assert fake_rgb.calls[-1] == ("color", (0, 80, 255))
    finally:
        lighting.clear_custom()


def test_websocket_audio_frame_transcribes_then_streams(fake_voice):
    with client.websocket_connect("/ws") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(b"abc")
        assert ws.receive_json() == {"type": "transcript", "message": "que horas são"}
        types = []
        while (m := ws.receive_json())["type"] != "done":
            types.append(m["type"])
        assert types and set(types) == {"token"}
        assert m["message"] == "Recebi: que horas são"


def test_websocket_audio_without_speech_keeps_connection(fake_voice):
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_bytes(b"")
        assert ws.receive_json()["code"] == "no_speech"
        ws.send_text("oi")  # a conexão continua útil
        assert ws.receive_json()["type"] == "token"


def test_websocket_stt_failure(monkeypatch):
    from app.services.stt import STTError, stt

    async def boom(audio):
        raise STTError("modelo ausente")

    monkeypatch.setattr(stt, "transcribe", boom)
    with client.websocket_connect("/ws") as ws:
        ws.receive_json()
        ws.send_bytes(b"abc")
        assert ws.receive_json() == {"type": "error", "code": "stt", "message": "modelo ausente"}


def test_cors_aceita_rede_local_e_rejeita_internet():
    ok = ["http://localhost:3000", "http://192.168.50.20:5173", "http://10.0.0.5", "http://172.20.1.1:8080", "http://tablet.local"]
    for origin in ok:
        r = client.get("/health", headers={"Origin": origin})
        assert r.headers.get("access-control-allow-origin") == origin, origin
    for origin in ["https://evil.com", "http://192.168.1.1.evil.com", "http://172.32.0.1", "http://11.0.0.1"]:
        r = client.get("/health", headers={"Origin": origin})
        assert "access-control-allow-origin" not in r.headers, origin


def test_cors_preflight_e_cabecalhos_expostos():
    r = client.options("/chat", headers={
        "Origin": "http://192.168.0.9", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type"})
    assert r.status_code == 200 and "POST" in r.headers["access-control-allow-methods"]
    assert "access-control-allow-credentials" not in r.headers


def test_websocket_rejeita_origem_externa():
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers={"Origin": "https://evil.com"}):
            pass
    with client.websocket_connect("/ws", headers={"Origin": "http://192.168.50.7:3000"}) as ws:
        assert ws.receive_json()["type"] == "ready"


def test_ui_servida_na_raiz_e_em_ui():
    for path in ("/", "/ui"):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
        assert "<title>JARVIS</title>" in r.text and "/pwa/app.js" in r.text and "/pwa/orb.js" in r.text and "/pwa/app.css" in r.text
        assert "<script>" not in r.text and "onclick=" not in r.text   # sem script embutido: permite a política de conteúdo forte
        assert "script-src 'self'" in r.headers["content-security-policy"] and "frame-ancestors 'none'" in r.headers["content-security-policy"]
    assert client.get("/ui").headers["cache-control"] == "no-cache"
    app_js = client.get("/pwa/app.js")
    assert app_js.status_code == 200 and "/ws?session_id=" in app_js.text and "javascript" in app_js.headers["content-type"]
    assert client.get("/pwa/orb.js").status_code == 200 and client.get("/pwa/app.css").headers["content-type"].startswith("text/css")


def test_pwa_manifesto_service_worker_e_icones():
    m = client.get("/manifest.webmanifest")
    assert m.status_code == 200 and m.json()["display"] == "standalone" and m.json()["start_url"] == "/"
    sw = client.get("/sw.js")
    assert sw.status_code == 200 and "javascript" in sw.headers["content-type"] and sw.headers["cache-control"] == "no-cache"
    for icon in m.json()["icons"]:
        r = client.get(icon["src"])
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert client.get("/pwa/../main.py").status_code in (404, 307)
    assert client.get("/pwa/qualquer.png").status_code == 404
    assert 'rel="manifest"' in client.get("/").text


def test_cors_tailscale_so_com_ip_cgnat_e_dominio_configurado(monkeypatch):
    from app.core import config

    for origin in ["http://100.64.0.1:8000", "http://100.101.5.9:8000", "http://100.127.255.254"]:
        assert config.origin_allowed(origin), origin
    for origin in ["http://100.63.0.1", "http://100.128.0.1", "https://jarvis-machine.tail1a2b.ts.net", "https://site-publico.ts.net"]:
        assert not config.origin_allowed(origin), origin  # sem tailnet_domain, nem MagicDNS nem Funnel entram
    monkeypatch.setattr(config.settings, "tailnet_domain", "tail1a2b.ts.net")
    assert config.origin_allowed("https://jarvis-machine.tail1a2b.ts.net")
    assert config.origin_allowed("https://tablet.tail1a2b.ts.net:443")
    for origin in ["https://jarvis-machine.outra.ts.net", "https://tail1a2b.ts.net.evil.com", "https://x.tail1a2bxts.net"]:
        assert not config.origin_allowed(origin), origin


# --- token opcional da API ---------------------------------------------------------------------------

def test_sem_token_configurado_a_api_continua_aberta(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "")
    assert client.get("/lighting/state").status_code == 200


def test_com_token_a_api_exige_e_o_painel_continua_publico(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "segredo")
    assert client.get("/").status_code == 200 and client.get("/health").status_code == 200
    assert client.get("/manifest.webmanifest").status_code == 200
    r = client.get("/lighting/state")
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert client.get("/lighting/state", headers={"X-Jarvis-Token": "errado"}).status_code == 401
    assert client.get("/lighting/state", headers={"X-Jarvis-Token": "segredo"}).status_code == 200
    assert client.get("/lighting/state", headers={"Authorization": "Bearer segredo"}).status_code == 200


def test_websocket_com_token(monkeypatch):
    from starlette.websockets import WebSocketDisconnect
    monkeypatch.setattr(settings, "api_token", "segredo")
    with client.websocket_connect("/ws") as ws:  # aceita e fecha com 4401: é o que o navegador consegue enxergar
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 4401
    with client.websocket_connect("/ws", subprotocols=["jarvis", "tk.segredo"]) as ws:
        assert ws.receive_json()["type"] == "ready"


def test_token_nao_ascii_nao_causa_erro_500(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "segredo")
    r = client.get("/lighting/state", headers={"X-Jarvis-Token": "é".encode("latin-1")})
    assert r.status_code == 401


def test_resposta_401_leva_cabecalhos_cors(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "segredo")
    r = client.get("/lighting/state", headers={"Origin": "http://localhost:8000"})
    assert r.status_code == 401 and r.headers.get("access-control-allow-origin") == "http://localhost:8000"


def test_paginas_vao_comprimidas_com_etag_304_e_cabecalhos_de_seguranca():
    r = client.get("/", headers={"Accept-Encoding": "gzip"})
    assert r.status_code == 200 and r.headers["content-encoding"] == "gzip" and r.headers["etag"]
    assert r.headers["x-content-type-options"] == "nosniff" and "frame-ancestors 'none'" in r.headers["content-security-policy"]
    again = client.get("/", headers={"If-None-Match": r.headers["etag"]})
    assert again.status_code == 304 and not again.content
    assert client.get("/pwa/auth.js").status_code == 200 and client.get("/pwa/inexistente.png").status_code == 404
    assert client.get("/sw.js").headers["content-type"].startswith("text/javascript")


def test_app_novo_pagina_manifesto_e_scripts():
    """App novo (`/novo`): página com CSP forte, sem script embutido, manifesto próprio e os arquivos que ela carrega."""
    r = client.get("/novo")
    assert r.status_code == 200 and "script-src 'self'" in r.headers["content-security-policy"]
    import re
    assert not re.search(r"<script(?![^>]*\bsrc=)", r.text) and " onclick=" not in r.text
    m = client.get("/novo.webmanifest").json()
    assert m["start_url"] == "/novo" and m["display"] == "standalone"
    for url in re.findall(r'(?:src|href)="(/pwa/[^"?]+)', r.text):
        assert client.get(url).status_code == 200, url
