"""Etapa 2: registro de delegações, cota do Gemini e filtro de saída (nível A)."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app.core import dataguard
from app.core.config import settings
from app.main import app
from app.services.agent import Agent, AgentStopped
from app.services.delegation import DelegationLog, delegations
from app.services.tools import ToolRegistry
from tests.test_agent import FakeBrain
from tests.test_stop_approvals import HangingBrain


# ---------- filtro de saída ----------
@pytest.mark.parametrize("text,found", [
    ("senha = hunter2abc", "segredo atribuído"), ("Authorization: Bearer abcdef123456", "credencial Bearer"),
    ("sk-abcdefghijklmnopqrstuv", "token/chave de API"), ("AIzaSyA1234567890abcdefghijklmnopqrstu", "token/chave de API"),
    ("-----BEGIN OPENSSH PRIVATE KEY-----", "chave privada"), ("meu cpf 123.456.789-09", "CPF"),
    ("fale com ana@exemplo.com", "e-mail"), ("tailnet 100.64.0.11", "IP da tailnet"),
    ("veja /home/usuario/Documentos/banco.pdf", "pasta pessoal"),
])
def test_filtro_bloqueia_segredos_e_dados_pessoais(text, found):
    d = dataguard.check_outbound(text)
    assert not d.allowed and any(found in r for r in d.reasons)
    assert text.split()[-1] not in d.text or found == "pasta pessoal"  # o texto exibido vem mascarado


def test_filtro_deixa_passar_codigo_e_texto_publico():
    code = "def soma(a, b):\n    return a + b  # soma dois números\n"
    d = dataguard.check_outbound(code)
    assert d.allowed and d.level == "public" and d.reasons == []
    assert dataguard.check_outbound("Como funciona uma rede neural convolucional?").allowed


def test_caminhos_so_dentro_do_projeto_e_fora_das_pastas_proibidas(tmp_path):
    root = tmp_path / "proj"
    for f in ["app/main.py", ".env", ".env.example", "data/audit.jsonl", ".git/config", "docs/a.md", "venv/x.py", "chave.pem"]:
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        (root / f).write_text("x")
    ok = lambda f: dataguard.path_allowed(root / f, root)[0]
    assert ok("app/main.py") and ok("docs/a.md") and ok(".env.example")
    assert not any(ok(f) for f in [".env", "data/audit.jsonl", ".git/config", "venv/x.py", "chave.pem"])
    assert not dataguard.path_allowed("/etc/passwd", root)[0]
    assert not dataguard.path_allowed(root / ".." / "outro" / "a.py", root)[0]  # escapar com .. não funciona
    (tmp_path / "fora.txt").write_text("x")
    (root / "link").symlink_to(tmp_path / "fora.txt")
    assert not dataguard.path_allowed(root / "link", root)[0]  # symlink para fora é resolvido e barrado


def test_check_outbound_combina_caminho_e_conteudo(tmp_path):
    root = tmp_path
    (root / ".env").write_text("TOKEN=abc")
    d = dataguard.check_outbound("print('oi')", root / ".env", root)
    assert not d.allowed and "arquivo proibido" in d.reasons[0]


# ---------- registro ----------
def test_registro_ao_vivo_e_historico():
    t = [1000.0]
    log = DelegationLog(clock=lambda: t[0])
    did = log.begin("s1", "acende a ram de azul")
    log.update(did, executor="jarvis-roteador", motivo="regra X")
    assert log.active()[0]["tarefa"] == "acende a ram de azul"
    t[0] += 0.25
    rec = log.finish(did, "ok", ferramentas=["set_ram_color"])
    assert rec["ms"] == 250 and rec["saiu_do_pc"] is False and log.active() == []
    assert log.tail(5)[0]["executor"] == "jarvis-roteador"
    assert oct(log.path.stat().st_mode)[-3:] == "600"


def test_registro_mascara_segredos_e_corta_texto_longo():
    log = DelegationLog()
    did = log.begin("s", "usa o token=abc123xyz e " + "a" * 500)
    rec = log.finish(did, "ok")
    assert "abc123xyz" not in rec["tarefa"] and len(rec["tarefa"]) <= 200


def test_estatisticas_por_executor():
    t = [5000.0]
    log = DelegationLog(clock=lambda: t[0])
    for ex, st, ms in [("jarvis-roteador", "ok", 300), ("jarvis-llm", "ok", 15000), ("jarvis-llm", "erro", 2000)]:
        d = log.begin("s", "x"); log.update(d, executor=ex); t[0] += ms / 1000; log.finish(d, st)
    s = log.stats(24)
    assert s["total"] == 3 and s["por_executor"]["jarvis-llm"]["tarefas"] == 2 and s["por_executor"]["jarvis-llm"]["erros"] == 1
    assert s["lentas_10s"] == 1 and s["por_executor"]["jarvis-roteador"]["ms_medio"] == 300


def test_cota_do_gemini_janela_movel_e_reserva(monkeypatch):
    monkeypatch.setattr(settings, "gemini_quota_limit", 30)
    monkeypatch.setattr(settings, "gemini_quota_window_hours", 24.0)
    t = [0.0]
    log = DelegationLog(clock=lambda: t[0])
    log.record_cloud("gemini", "resumo", "tarefa braçal", "ok", cota=5)
    t[0] = 3600 * 25  # a primeira já saiu da janela
    assert log.quota()["usado"] == 0
    log.record_cloud("gemini", "resumo 2", "tarefa braçal", "ok", cota=8)
    q = log.quota()
    assert q["usado"] == 8 and q["restante"] == 22 and q["estimativa"] is True
    assert log.quota_ok(needed=2, reserve=20) is True      # 22 - 2 = 20 >= reserva
    assert log.quota_ok(needed=3, reserve=20) is False     # estouraria a reserva do uso manual do usuário


# ---------- integração com o agente e a API ----------
def test_agente_registra_llm_parada_e_roteador():
    brain = FakeBrain([{"role": "assistant", "content": "olá!"}])
    asyncio.run(Agent(llm=brain, tools=ToolRegistry()).run("oi", "s-reg"))
    rec = delegations.tail(1)[0]
    assert rec["executor"] == "jarvis-llm" and rec["status"] == "ok" and rec["saiu_do_pc"] is False

    async def parar():
        ag = Agent(llm=HangingBrain(), tools=ToolRegistry())
        task = asyncio.create_task(ag.run("conte tudo", "s-reg2"))
        await asyncio.sleep(0.3)
        assert delegations.active()[0]["tarefa"] == "conte tudo"  # ao vivo enquanto roda
        ag.stop_all()
        with pytest.raises(AgentStopped):
            await task

    asyncio.run(parar())
    assert delegations.tail(1)[0]["status"] == "parado" and delegations.active() == []


def test_api_delegacoes_e_filtro_de_saida():
    client = TestClient(app)
    delegations.record_cloud("gemini", "resumir doc", "braçal", "ok", cota=3, ms=900)
    data = client.get("/delegations", params={"executor": "gemini"}).json()
    assert data["items"][0]["tarefa"] == "resumir doc" and data["active"] == []
    st = client.get("/delegations/stats").json()
    assert st["quota"]["gemini"]["usado"] == 3 and st["por_executor"]["gemini"]["tarefas"] == 1
    r = client.post("/outbound/check", json={"text": "senha=abc12345"}).json()
    assert r["allowed"] is False and "abc12345" not in r["masked"]
    assert client.post("/outbound/check", json={"text": "print(1)", "path": "/etc/passwd"}).json()["allowed"] is False
    assert client.get("/painel").status_code == 200
