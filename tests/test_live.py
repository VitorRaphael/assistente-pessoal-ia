"""Conversa ao vivo: a resposta vira áudio frase por frase e a interrupção (barge-in) corta só aquela conversa."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.main import app
from app.services import jobs as jobs_mod
from app.services.agent import agent
from app.services.live import SentenceChunker, clean_for_speech


def test_limpa_o_que_nao_se_fala():
    t = clean_for_speech("**Pronto!** Veja https://exemplo.com/x e `ls -la` 😀\n```py\nprint(1)\n```\n- item um")
    assert "http" not in t and "`" not in t and "*" not in t and "print" not in t and "😀" not in t and "o link" in t and "item um" in t


def test_primeira_frase_sai_cedo_e_as_seguintes_sao_juntadas():
    c = SentenceChunker()
    out = []
    for tok in ["Claro, ", "já faço isso. ", "Ok. ", "Agora vou explicar com calma como funciona o processo. ", "Fim"]:
        out += c.feed(tok)
    assert out[0] == "Claro, já faço isso."              # a voz começa na 1ª frase, sem esperar o texto inteiro
    assert out[1].startswith("Ok. Agora vou explicar")   # "Ok." sozinho não vira uma pausa picotada
    assert c.flush() == ["Fim"]


@pytest.fixture
def fake_voice(monkeypatch):
    async def synth(text):
        return b"RIFFfake:" + text.encode()
    monkeypatch.setattr(routes.tts, "synthesize", synth)
    jobs_mod.jobs._jobs.clear()
    yield
    jobs_mod.jobs._jobs.clear()


def _collect(ws):
    """Tudo até `speech_end`: eventos JSON e quadros de áudio, na ordem em que chegaram."""
    out = []
    while True:
        m = ws.receive()
        if m.get("bytes") is not None:
            out.append(("audio", m["bytes"]))
        else:
            ev = json.loads(m["text"])
            out.append(("json", ev))
            if ev["type"] == "speech_end":
                return out


def test_ao_vivo_a_resposta_chega_em_audio_frase_por_frase(fake_voice, monkeypatch):
    async def stream(message, session_id="default", **_):
        for part in ["Olá, tudo bem com você hoje. ", "Estou ouvindo e ", "pronto para ajudar."]:
            yield part
    monkeypatch.setattr(agent, "stream", stream)
    with TestClient(app) as c, c.websocket_connect("/ws?session_id=live1") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_text("\x01live:on")
        ws.send_text("oi")
        got = _collect(ws)
    audio = [b for k, b in got if k == "audio"]
    assert [a.split(b":", 1)[1].decode() for a in audio] == ["Olá, tudo bem com você hoje.", "Estou ouvindo e pronto para ajudar."]
    assert any(k == "json" and e["type"] == "done" for k, e in got)


def test_sem_ao_vivo_nao_manda_audio(fake_voice, monkeypatch):
    async def stream(message, session_id="default"):
        yield "Resposta só em texto."
    monkeypatch.setattr(agent, "stream", stream)
    with TestClient(app) as c, c.websocket_connect("/ws?session_id=live2") as ws:
        ws.receive_json()
        ws.send_text("oi")
        types = []
        while not types or types[-1] != "done":
            m = ws.receive()
            assert m.get("bytes") is None
            types.append(json.loads(m["text"])["type"])


def test_barge_in_para_a_resposta_desta_conversa_e_libera_a_proxima(fake_voice, monkeypatch):
    async def stream(message, session_id="default", **_):
        if message == "longa":
            yield "Começando uma resposta bem comprida. "
            await asyncio.sleep(5)
            yield "nunca chega"
        else:
            yield "Nova resposta."
    monkeypatch.setattr(agent, "stream", stream)
    with TestClient(app) as c, c.websocket_connect("/ws?session_id=live3") as ws:
        ws.receive_json()
        ws.send_text("\x01live:on")
        ws.send_text("longa")
        while True:   # espera o 1º token (a resposta está em andamento)
            m = ws.receive()
            if m.get("text") and json.loads(m["text"])["type"] == "token":
                break
        ws.send_text("\x01barge")   # o usuário falou por cima
        types = []
        while "stopped" not in types:
            m = ws.receive()
            if m.get("text"):
                types.append(json.loads(m["text"])["type"])
        ws.send_text("segunda")     # a conversa continua utilizável
        evs = [e for k, e in _collect(ws) if k == "json"]
        assert any(e["type"] == "done" and e["message"] == "Nova resposta." for e in evs)


def test_resposta_pronta_longa_e_falada_so_no_comeco():
    from app.services.live import SPOKEN_MAX, spoken_excerpt
    longa = "pc: carga 0.83 em 16 núcleos, memória 2782 MB livres de 14335 MB, disco 10% usado, temperatura 64 °C\nnotebook: carga 0.4 em 8 núcleos, memória 3000 MB livres, bateria 100%\nJARVIS: serviços e Ollama em ordem. " * 3
    out = spoken_excerpt(longa)
    assert len(out) <= SPOKEN_MAX and longa.startswith(out) and out
    assert spoken_excerpt("Pronto.") == "Pronto."


def test_saudacao_ola_jarvis():
    from datetime import datetime

    from app.services.live import greeting, is_hello

    for ok in ("Olá Jarvis", "olá, Jarvis!", "Ola jarvis.", "oi Jarvis", "Olá, o Jarvis"):
        assert is_hello(ok), ok
    for no in ("olá jarvis, abre o navegador", "bom dia", "jarvis"):
        assert not is_hello(no), no
    assert greeting(datetime(2026, 10, 29, 9)) == "Bom dia, senhor. O que deseja fazer nesta linda manhã de quinta-feira?"
    assert greeting(datetime(2026, 10, 29, 15)).startswith("Boa tarde")
    assert greeting(datetime(2026, 10, 31, 22)).endswith("noite de sábado?")
