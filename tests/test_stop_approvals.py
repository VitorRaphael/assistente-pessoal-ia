"""Etapa 1 do app: botão de parar e tela de aprovação (explicação montada em código)."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.core.security import confirmations
from app.main import app
from app.services import tools as tools_mod
from app.services.agent import Agent, AgentStopped, agent
from app.services.history import history
from app.services.tools import Tool, ToolRegistry, build_default_registry
from app.core.security import Tier
from tests.test_agent import FakeBrain, tool_call


@pytest.fixture(autouse=True)
def _limpa():
    confirmations.cancel_all()
    yield
    confirmations.cancel_all()


@pytest.fixture
def ran(monkeypatch):
    calls = []

    async def fake(device, *parts):
        calls.append((device, parts))
        return "ok"

    monkeypatch.setattr(tools_mod.devices, "run", fake)
    return calls


def test_pedido_pendente_traz_explicacao_em_portugues(ran):
    reg = build_default_registry()
    asyncio.run(reg.execute("apagar_arquivo", {"nome": "velho.txt", "dispositivo": "notebook"}, "s-exp"))
    [item] = confirmations.listing()
    info = item["info"]
    assert item["session"] == "s-exp" and item["tool"] == "apagar_arquivo"
    assert info["titulo"] == "Apagar arquivo" and "velho.txt" in info["efeito"]
    assert info["onde"] == "notebook" and info["sai_do_pc"] is False and info["origem"] == "s-exp"
    assert 0 < item["seconds_left"] <= 300 and ran == []


def test_explicacao_mascara_segredos_e_nao_quebra_com_chaves_estranhas():
    async def h(**kw):
        return {"ok": True}

    t = Tool("x", "desc", {}, h, tier=Tier.SENSITIVE, title="X", effect="Faz {nome} e {inexistente} e {", reversible=False)
    info = t.explain({"nome": "a", "token": "segredo"}, "s")
    assert info["efeito"] == t.description and info["reversivel"] is False  # formato inválido: cai na descrição


def test_api_lista_aprova_e_nega(ran):
    client = TestClient(app)
    asyncio.run(agent._tools.execute("notificar", {"texto": "oi"}, "s-api"))
    asyncio.run(agent._tools.execute("criar_arquivo", {"nome": "b.txt", "conteudo": "x"}, "s-api2"))
    lst = client.get("/approvals").json()["approvals"]
    assert {i["session"] for i in lst} == {"s-api", "s-api2"}
    r = client.post("/approvals/s-api/approve")
    assert r.status_code == 200 and r.json()["ok"] is True and len(ran) == 1
    assert client.post("/approvals/s-api/approve").status_code == 404  # uso único
    assert client.post("/approvals/s-api2/deny").json() == {"denied": True}
    assert client.get("/approvals").json()["approvals"] == [] and len(ran) == 1  # negar não executa
    assert client.post("/approvals/s-api2/deny").status_code == 404


def test_parar_endpoint_descarta_pendentes(ran):
    client = TestClient(app)
    asyncio.run(agent._tools.execute("notificar", {"texto": "oi"}, "s-stop"))
    out = client.post("/stop").json()
    assert out["cancelled_pending"] == 1 and out["stopped"] == 0
    assert client.get("/approvals").json()["approvals"] == []


class HangingBrain:
    """O Ollama no prefill: nenhum pedaço chega por muito tempo."""

    cancelled = False

    async def chat_stream(self, messages, tools=None):
        try:
            await asyncio.sleep(30)
            yield {"content": "tarde demais"}
        except asyncio.CancelledError:
            HangingBrain.cancelled = True
            raise


def test_parar_interrompe_o_llm_antes_do_primeiro_pedaco():
    async def main():
        ag = Agent(llm=HangingBrain(), tools=ToolRegistry())
        task = asyncio.create_task(ag.run("conte uma história longa", "s-par1"))
        await asyncio.sleep(0.3)
        assert ag.stop_all()["stopped"] == 1
        with pytest.raises(AgentStopped):
            await asyncio.wait_for(task, 3)
        return ag

    ag = asyncio.run(main())
    assert HangingBrain.cancelled and ag._active == 0
    assert not any(m.get("role") == "assistant" and "Concluído" in m["content"] for m in history.recent("s-par1", limit=50))  # sem resposta; só o registro de pedido não concluído
    assert "NÃO foi concluído" in history.recent("s-par1", limit=50)[-1]["content"]


def test_parar_cancela_a_ferramenta_em_andamento():
    state = {"started": False, "finished": False}

    async def lenta():
        state["started"] = True
        await asyncio.sleep(30)
        state["finished"] = True
        return {"ok": True}

    reg = ToolRegistry()
    reg.register(Tool("lenta", "demora", {"type": "object", "properties": {}}, lenta))
    brain = FakeBrain([tool_call("lenta"), {"role": "assistant", "content": "pronto"}])

    async def main():
        ag = Agent(llm=brain, tools=reg)
        task = asyncio.create_task(ag.run("faça a coisa lenta", "s-par2"))
        await asyncio.sleep(0.5)
        assert state["started"]
        ag.stop_all()
        with pytest.raises(AgentStopped):
            await asyncio.wait_for(task, 3)

    asyncio.run(main())
    assert not state["finished"] and len(brain.replies) == 1  # a 2ª rodada do LLM nunca aconteceu


def test_pedido_novo_depois_de_parar_funciona():
    brain = FakeBrain([{"role": "assistant", "content": "olá, tudo bem?"}])
    ag = Agent(llm=brain, tools=ToolRegistry())
    ag.stop_all()  # parar antes não "envenena" os pedidos seguintes
    assert asyncio.run(ag.run("oi", "s-par3")) == "olá, tudo bem?"
