"""Ajustes para adotar modelos com modo "pensar" (Gemma 4, Granite, Qwen3): docs/Especulacao-e-Modelos.md."""
import asyncio

import pytest

from app.core.config import settings
from app.services.agent import NEGATED_REPLY, Agent
from app.services.assistant import Assistant
from app.services.brain import no_think
from app.services.tools import build_default_registry
from tests.test_agent import FakeBrain, tool_call


@pytest.mark.parametrize("model,expected", [("gemma4:e4b", True), ("granite4.2:8b", True), ("qwen3:8b", True), ("qwen3.5:9b", True),
                                            ("qwen2.5:7b", False), ("llama3.2:3b", False)])
def test_no_think_so_para_modelos_que_pensam(model, expected):
    assert no_think(model) is expected   # qwen2.5/llama recusariam o campo `think`


@pytest.mark.parametrize("model,has", [("gemma4:e4b", True), ("qwen2.5:7b", False)])
def test_payload_do_assistant_desliga_o_pensar(monkeypatch, model, has):
    monkeypatch.setattr(settings, "ollama_model", model)
    payload = Assistant._payload("oi", "think-1", stream=False)
    assert ("think" in payload and payload["think"] is False) is has


def test_prompt_pede_texto_simples_e_sem_pergunta_final():
    p = settings.system_prompt
    assert "LaTeX" in p and "NUNCA termine perguntando" in p


def test_negacao_com_tentativa_de_acao_tem_resposta_fixa_sem_nova_chamada_ao_llm():
    """Gemma 4 tentou `open_application` num "não abre o spotify" e, ao ser bloqueado, respondeu "deu erro". Agora a resposta é fixa."""
    brain = FakeBrain([tool_call("abrir_site", site="spotify"), {"role": "assistant", "content": "Não consegui abrir o Spotify. Houve um erro."}])
    reg = build_default_registry()
    ran = []
    object.__setattr__(reg.get("abrir_site"), "handler", lambda **kw: ran.append(kw))
    out = asyncio.run(Agent(llm=brain, tools=reg).run("não abre o spotify", "neg-fixa"))
    assert out == NEGATED_REPLY and not ran and len(brain.calls) == 1


def test_negacao_sem_tentativa_de_acao_deixa_o_modelo_responder():
    brain = FakeBrain([{"role": "assistant", "content": "Certo, deixo como está."}])
    out = asyncio.run(Agent(llm=brain, tools=build_default_registry()).run("não abre o spotify", "neg-livre"))
    assert out == "Certo, deixo como está."
