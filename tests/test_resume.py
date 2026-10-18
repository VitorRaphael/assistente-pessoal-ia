"""Sair do app não cancela a resposta: ela continua no servidor e volta ao reconectar (?resume=1)."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import jobs as jobs_mod
from app.services.agent import agent


@pytest.fixture
def slow_agent(monkeypatch):
    async def stream(message, session_id="default"):
        yield "Olá "
        await asyncio.sleep(0.4)
        yield "mundo"
    monkeypatch.setattr(agent, "stream", stream)
    jobs_mod.jobs._jobs.clear()
    yield
    jobs_mod.jobs._jobs.clear()


def _types(ws, until=("done", "error", "stopped")):
    out = []
    while True:
        ev = ws.receive_json()
        out.append(ev)
        if ev["type"] in until:
            return out


def test_resposta_continua_depois_que_a_conexao_cai_e_volta_inteira(slow_agent):
    with TestClient(app) as c:
        with c.websocket_connect("/ws?session_id=r1") as ws:
            assert ws.receive_json()["type"] == "ready"
            ws.send_text("oi")
            assert ws.receive_json() == {"type": "token", "message": "Olá "}
        # conexão caiu no meio da resposta; o app reconecta
        with c.websocket_connect("/ws?session_id=r1&resume=1") as ws:
            assert ws.receive_json()["type"] == "ready"
            evs = _types(ws)
        assert evs[0] == {"type": "resume", "found": True, "question": "oi"}
        assert [e["message"] for e in evs[1:-1]] == ["Olá ", "mundo"]
        assert evs[-1] == {"type": "done", "message": "Olá mundo"}


def test_resposta_ja_pronta_tambem_volta(slow_agent):
    with TestClient(app) as c:
        with c.websocket_connect("/ws?session_id=r2") as ws:
            ws.receive_json()
            ws.send_text("oi")
            _types(ws)
        with c.websocket_connect("/ws?session_id=r2&resume=1") as ws:
            ws.receive_json()
            assert _types(ws)[-1] == {"type": "done", "message": "Olá mundo"}


def test_resume_sem_pedido_avisa(slow_agent):
    with TestClient(app) as c, c.websocket_connect("/ws?session_id=r3&resume=1") as ws:
        ws.receive_json()
        assert ws.receive_json() == {"type": "resume", "found": False}


def test_nao_aceita_segundo_pedido_enquanto_responde(slow_agent):
    with TestClient(app) as c:
        with c.websocket_connect("/ws?session_id=r4") as ws:
            ws.receive_json()
            ws.send_text("um")
            ws.receive_json()
        with c.websocket_connect("/ws?session_id=r4") as ws:
            ws.receive_json()
            ws.send_text("dois")
            assert ws.receive_json()["type"] == "error"
