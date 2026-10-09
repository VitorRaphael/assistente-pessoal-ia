"""Endereço do servidor nos clientes (--url/--host/env) e falhas de rede/timeout do VoiceClient."""
import asyncio
import json

import pytest
from websockets.exceptions import InvalidStatus

from client.config import (
    ServerAddressError, normalize_base_url, pick_server, resolve_server_url, resolve_server_urls, resolve_timeout, to_ws_url,
)
from client.voice_stream import VoiceClient, VoiceConnectionError
from tests.test_voice_stream import READY, FakeWS, Recorder, connector, good_script, make_client, msgs


@pytest.mark.parametrize("raw,expected", [
    ("ws://192.168.50.8:8000/ws", "http://192.168.50.8:8000"),
    ("wss://jarvis.local/ws", "https://jarvis.local:443"),
    ("https://jarvis-machine.tail1a2b.ts.net", "https://jarvis-machine.tail1a2b.ts.net:443"),
    ("http://10.0.0.5:9000", "http://10.0.0.5:9000"),
    ("192.168.1.9", "http://192.168.1.9:8000"),
    ("jarvis.local:8123", "http://jarvis.local:8123"),
    ("http://[::1]:8000", "http://[::1]:8000"),
])
def test_normaliza_enderecos(raw, expected):
    assert normalize_base_url(raw) == expected


@pytest.mark.parametrize("bad", ["", "  ", "ftp://x", "http://", "http://x:99999", "http://x:abc"])
def test_enderecos_invalidos(bad):
    with pytest.raises(ServerAddressError):
        normalize_base_url(bad)


def test_prioridade_url_host_env():
    env = {"JARVIS_SERVER_URL": "http://env-url:8000", "JARVIS_SERVER_HOST": "env-host", "JARVIS_SERVER_PORT": "9001"}
    assert resolve_server_url("ws://flag:8000/ws", "h", None, env) == "http://flag:8000"
    assert resolve_server_url(None, "h", 7000, env) == "http://h:7000"
    assert resolve_server_url(None, None, None, env) == "http://env-host:9001"  # host do env + porta do env
    assert resolve_server_url(None, None, None, {"JARVIS_SERVER_URL": "10.0.0.2"}) == "http://10.0.0.2:8000"
    assert resolve_server_url(None, None, None, {}) == "http://127.0.0.1:8000"
    with pytest.raises(ServerAddressError):
        resolve_server_url(None, None, None, {"JARVIS_SERVER_PORT": "x"})


def test_to_ws_url_e_timeout():
    assert to_ws_url("http://a:1") == "ws://a:1" and to_ws_url("https://a:1") == "wss://a:1"
    assert resolve_timeout(None, {}) == 120.0 and resolve_timeout(None, {"JARVIS_CLIENT_TIMEOUT": "30"}) == 30.0
    for bad in (0, -1):
        with pytest.raises(ServerAddressError):
            resolve_timeout(bad, {})
    with pytest.raises(ServerAddressError):
        resolve_timeout(None, {"JARVIS_CLIENT_TIMEOUT": "abc"})


def test_mensagem_de_conexao_sugere_ip_novo():
    c = make_client(Recorder(), OSError("fora"), retries=2)
    with pytest.raises(VoiceConnectionError, match="hostname -I"):
        asyncio.run(c.turn(b"WAV"))


def test_status_403_nao_repete():
    class Resp:
        status_code = 403

    c = make_client(Recorder(), InvalidStatus(Resp()), retries=5)
    with pytest.raises(VoiceConnectionError, match="HTTP 403"):
        asyncio.run(c.turn(b"WAV"))
    assert len(c._connect.calls) == 1 and c.delays == []


def test_uri_invalida_vira_erro_claro():
    from websockets.exceptions import InvalidURI

    c = make_client(Recorder(), InvalidURI("ws://", "esquema"), retries=5)
    with pytest.raises(VoiceConnectionError, match="URL inválida"):
        asyncio.run(c.turn(b"WAV"))
    assert len(c._connect.calls) == 1


class SilentWS(FakeWS):
    """Aceita o áudio e depois não diz mais nada."""

    async def __anext__(self):
        await asyncio.sleep(3600)


def test_servidor_mudo_estoura_timeout_sem_reenviar():
    ws = SilentWS([])
    c = make_client(Recorder(), ws, response_timeout=0.05)
    with pytest.raises(VoiceConnectionError, match="não respondeu"):
        asyncio.run(c.turn(b"WAV"))
    assert ws.sent == [b"WAV"] and ws.closed  # não reenviou; conexão descartada
    assert c._ws is None


def test_timeout_depois_dos_tokens_devolve_parcial():
    class StallAfterTokens(FakeWS):
        async def __anext__(self):
            if not self.script:
                await asyncio.sleep(3600)
            return await super().__anext__()

    rec = Recorder()
    ws = StallAfterTokens(msgs({"type": "transcript", "message": "oi"}, ) + msgs({"type": "token", "message": "Olá, tudo bem por aí hoje."}))
    turn = asyncio.run(make_client(rec, ws, response_timeout=0.05).turn(b"WAV"))
    assert turn.interrupted and turn.answer.startswith("Olá") and ws.closed


LAN, TS = "http://192.168.50.8:8000", "https://jarvis-machine.tail1a2b.ts.net:443"


def test_varios_candidatos_por_flag_e_env():
    assert resolve_server_urls(["192.168.50.8", "https://jarvis-machine.tail1a2b.ts.net"], env={}) == [LAN, TS]
    env = {"JARVIS_SERVER_URLS": "192.168.50.8, https://jarvis-machine.tail1a2b.ts.net  192.168.50.8"}
    assert resolve_server_urls(env=env) == [LAN, TS]  # sem repetições, ordem preservada
    assert resolve_server_urls(["10.0.0.1"], env=env) == ["http://10.0.0.1:8000"]  # flag vence o env
    assert resolve_server_urls(env={}) == ["http://127.0.0.1:8000"]


def test_pick_server_prefere_a_ordem_e_cai_para_o_proximo():
    up = {LAN: True, TS: True}
    probe = lambda u, t: up[u]
    assert pick_server([LAN, TS], probe) == LAN  # em casa: LAN
    up[LAN] = False
    assert pick_server([LAN, TS], probe) == TS  # fora de casa: Tailscale
    up[TS] = False
    assert pick_server([LAN, TS], probe) is None
    assert pick_server([LAN], lambda u, t: False) is None
