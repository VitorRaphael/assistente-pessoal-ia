"""Honestidade do agente (2026-10-22): o que o Jarvis diz tem de bater com o que o código executou.

Cada teste reproduz uma falha real de 21/10 (conversa web-796f/web-c4dc no history.db e no audit.jsonl)."""
import asyncio

import pytest

from app.core.security import Tier, audit
from app.services import agent as agent_mod, honesty
from app.services.agent import Agent
from app.services.history import history
from app.services.tools import Tool, ToolRegistry
from tests.test_agent import FakeBrain, tool_call


@pytest.fixture
def session():
    sid = "honestidade-test"
    history.clear(sid)
    yield sid
    history.clear(sid)


def registry(**handlers):
    """Registro só com ferramentas falsas (nada toca o PC)."""
    reg = ToolRegistry()
    for name, (tier, result) in handlers.items():
        async def handler(_r=result, **_kw):
            return dict(_r)
        reg.register(Tool(name=name, description=name, parameters={"type": "object", "properties": {}}, handler=handler, tier=tier))
    return reg


def run(agent, message, session):
    return asyncio.run(agent.run(message, session))


# --- 1. narrou a ação sem chamar ferramenta ("Executando status_sistema.") -----------------------------------------------------
def test_narracao_sem_ferramenta_e_substituida(session):
    brain = FakeBrain([{"role": "assistant", "content": "Executando status_sistema."}])
    answer = run(Agent(brain, registry(status_sistema=(Tier.READ, {"ok": True}))), "Pode ser", session)
    assert answer == agent_mod.FALLBACK_NO_TOOL


def test_concluida_sem_ferramenta_tambem(session):
    brain = FakeBrain([{"role": "assistant", "content": "A execução da sequência de ações foi concluída."}])
    assert run(Agent(brain, registry()), "Qual foi o resultado", session) == agent_mod.FALLBACK_NO_TOOL


# --- 2. "Ok, faça isso então": a continuação herda as ferramentas do pedido anterior --------------------------------------------
def test_continuacao_herda_ferramentas(session):
    history.add(session, ("user", "como está o status do sistema?"), ("assistant", "Não tenho essa ferramenta."))
    brain = FakeBrain([tool_call("status_sistema"), {"role": "assistant", "content": "CPU 10%."}])
    answer = run(Agent(brain, registry(status_sistema=(Tier.READ, {"ok": True, "cpu": 10}))), "Ok, faça isso então", session)
    assert answer == "CPU 10%."
    assert any(t["function"]["name"] == "status_sistema" for t in brain.tools_seen)


# --- 3. "Não posso consertar o tablet" com a ferramenta existindo ---------------------------------------------------------------
def test_nao_posso_reenvia_com_todas_as_ferramentas(session):
    brain = FakeBrain([
        {"role": "assistant", "content": "Não posso consertar o tablet."},
        tool_call("reparar_tablet"),
        {"role": "assistant", "content": "Tablet consertado."},
    ])
    reg = registry(reparar_tablet=(Tier.ACTION, {"ok": True}))
    answer = run(Agent(brain, reg), "Conserte o tablet", session)
    assert answer == "Tablet consertado."
    assert len(brain.calls) == 3


def test_topico_tablet_existe():
    assert "reparar_tablet" in agent_mod.select_tools("Conserte o tablet", {"reparar_tablet", "status_sistema"})


# --- 4. a ferramenta falhou e o modelo disse "pronto" ----------------------------------------------------------------------------
def test_falha_nao_vira_sucesso(session):
    brain = FakeBrain([tool_call("abrir_terminal"), {"role": "assistant", "content": "Pronto, abri o terminal no PC."}])
    reg = registry(abrir_terminal=(Tier.ACTION, {"ok": False, "error": "Timeout was reached (24)"}))
    answer = run(Agent(brain, reg), "Abra um terminal no PC", session)
    assert "Não consegui" in answer and "Timeout was reached" in answer
    assert "Pronto" not in answer


def test_falha_admitida_pelo_modelo_passa(session):
    brain = FakeBrain([tool_call("abrir_terminal"), {"role": "assistant", "content": "Não consegui abrir: deu timeout."}])
    reg = registry(abrir_terminal=(Tier.ACTION, {"ok": False, "error": "timeout"}))
    assert run(Agent(brain, reg), "Abra um terminal no PC", session) == "Não consegui abrir: deu timeout."


# --- 5. conflito entre o pedido e a ferramenta -----------------------------------------------------------------------------------
def test_claude_nao_vira_gemini(session):
    brain = FakeBrain([tool_call("abrir_gemini_no_terminal", prompt="claude"),
                       {"role": "assistant", "content": "O Claude foi iniciado no terminal."}])
    reg = registry(abrir_gemini_no_terminal=(Tier.ACTION, {"ok": True}), abrir_terminal=(Tier.ACTION, {"ok": True}))
    answer = run(Agent(brain, reg), "Inicie o claude no terminal", session)
    assert "Gemini" in answer and "O Claude foi iniciado" not in answer


def test_eu_reiniciei_nao_reinicia(session):
    brain = FakeBrain([tool_call("energia", dispositivo="pc", acao="reiniciar"),
                       {"role": "assistant", "content": "O PC foi reiniciado."}])
    reg = registry(energia=(Tier.ACTION, {"ok": True}))
    answer = run(Agent(brain, reg), "Eu reiniciei o PC, tenta abrir um terminal novamente", session)
    assert "não reiniciei" in answer.lower() and "foi reiniciado" not in answer


def test_pedido_de_reiniciar_continua_valendo():
    assert honesty.intent_conflict("energia", "reinicia o notebook") is None
    assert honesty.intent_conflict("energia", "eu reiniciei o pc") is not None


# --- 6. recibo ----------------------------------------------------------------------------------------------------------------
def test_recibo_mostra_o_que_rodou(session, monkeypatch):
    monkeypatch.setattr(agent_mod, "SHOW_RECEIPT", True)
    brain = FakeBrain([tool_call("abrir_terminal"), {"role": "assistant", "content": "Terminal aberto."}])
    answer = run(Agent(brain, registry(abrir_terminal=(Tier.ACTION, {"ok": True}))), "Abra um terminal novo", session)
    assert answer.startswith("Terminal aberto.") and "↳ Executado: abrir_terminal ok" in answer
    assert "Executado" not in " ".join(m["content"] for m in history.recent(session))   # o modelo não aprende a imitar o recibo


def test_recibo_nao_lista_consulta(session, monkeypatch):
    monkeypatch.setattr(agent_mod, "SHOW_RECEIPT", True)
    brain = FakeBrain([tool_call("status_sistema"), {"role": "assistant", "content": "Tudo certo."}])
    assert "Executado" not in run(Agent(brain, registry(status_sistema=(Tier.READ, {"ok": True}))), "status do sistema", session)


# --- 7. "você errou / está mentindo": responde pela auditoria ---------------------------------------------------------------------
def test_cobranca_responde_pela_auditoria(session):
    audit.record(session=session, tool="atalho_janela", tier="action", ok=True)
    audit.record(session=session, tool="digitar_texto", tier="sensitive", ok=False, error="Timeout was reached (24)")
    audit.record(session="outra", tool="energia", tier="sensitive", ok=True)
    brain = FakeBrain([])   # o modelo nem é chamado
    answer = run(Agent(brain, registry(), router=agent_mod.default_router), "Você mentiu para mim", session)
    assert "atalho_janela: ok" in answer and "digitar_texto: FALHOU" in answer and "energia" not in answer
    assert brain.calls == []


def test_cobranca_sem_ferramenta_executada(session):
    answer = run(Agent(FakeBrain([]), registry(), router=agent_mod.default_router), "pare de mentir", session)
    assert "não executei nenhuma ferramenta" in answer


# --- sanidade: conversa comum segue fluindo sem ser retida nem substituída ---------------------------------------------------------
def test_conversa_comum_intacta(session):
    brain = FakeBrain([{"role": "assistant", "content": "Uma IA local roda no seu hardware, sem depender da nuvem."}])
    assert run(Agent(brain, registry()), "o que uma IA local faz?", session) == "Uma IA local roda no seu hardware, sem depender da nuvem."
