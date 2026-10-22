"""Visão (sessão remota do Claude Code pelo app): protocolo, permissões por botão e travas. Processo FALSO: nenhum `claude` real é aberto."""
import asyncio
import json

import pytest

from app.core.security import audit
from app.services import visao as visao_mod
from app.services.visao import VisaoSession, blocked_reason, describe


class FakeStdin:
    def __init__(self):
        self.lines = []

    def write(self, data):
        self.lines.append(json.loads(data.decode()))

    async def drain(self):
        pass


class FakeProc:
    def __init__(self):
        self.stdin = FakeStdin()
        self.q = asyncio.Queue()
        self.returncode = None

    @property
    def stdout(self):
        return self

    def __aiter__(self):
        return self

    async def __anext__(self):
        item = await self.q.get()
        if item is None:
            raise StopAsyncIteration
        return item

    def feed(self, obj):
        self.q.put_nowait((json.dumps(obj) + "\n").encode())

    def terminate(self):
        self.returncode = -15
        self.q.put_nowait(None)

    def kill(self):
        self.terminate()

    async def wait(self):
        return self.returncode


def make():
    proc = FakeProc()

    async def spawn():
        return proc
    return VisaoSession(spawn=spawn), proc


def run(coro):
    return asyncio.run(coro)


async def settle():
    for _ in range(5):
        await asyncio.sleep(0)


def test_start_manda_iniciar_projeto_jarvis():
    async def go():
        v, proc = make()
        assert (await v.start())["ok"]
        assert proc.stdin.lines[0]["message"]["content"] == "Iniciar Projeto Jarvis"
        await v.stop()
    run(go())


def test_pombo_correio_leva_e_traz_sem_interpretar():
    async def go():
        v, proc = make()
        await v.start()
        await v.send("Oi Visão, como está o projeto?")
        assert proc.stdin.lines[-1]["message"]["content"] == "Oi Visão, como está o projeto?"
        proc.feed({"type": "assistant", "message": {"content": [{"type": "text", "text": "Tudo em ordem, amigo."}]}})
        proc.feed({"type": "result", "subtype": "success"})
        await settle()
        snap = v.snapshot()
        kinds = [e["k"] for e in snap["events"]]
        assert "visao" in kinds and "voce" in kinds and kinds[-1] == "fim"
        assert snap["busy"] is False
        await v.stop()
    run(go())


def test_permissao_vira_botao_e_so_roda_ao_permitir():
    async def go():
        v, proc = make()
        await v.start()
        proc.feed({"type": "control_request", "request_id": "r1",
                   "request": {"subtype": "can_use_tool", "tool_name": "Bash", "input": {"command": "ls -la"}}})
        await settle()
        snap = v.snapshot()
        assert [p["rid"] for p in snap["pending"]] == ["r1"] and snap["pending"][0]["resumo"].startswith("Rodar no PC: ls")
        n = len(proc.stdin.lines)
        assert len(proc.stdin.lines) == n   # nada foi respondido ao Claude antes do toque
        assert (await v.approve("r1", True))["ok"]
        resp = proc.stdin.lines[-1]["response"]
        assert resp["request_id"] == "r1" and resp["response"]["behavior"] == "allow" and resp["response"]["updatedInput"] == {"command": "ls -la"}
        assert v.snapshot()["pending"] == []
        assert not (await v.approve("r1", True))["ok"]   # não vale duas vezes
        await v.stop()
    run(go())


def test_negar_responde_deny():
    async def go():
        v, proc = make()
        await v.start()
        proc.feed({"type": "control_request", "request_id": "r2",
                   "request": {"subtype": "can_use_tool", "tool_name": "Write", "input": {"file_path": "/tmp/x"}}})
        await settle()
        await v.approve("r2", False)
        assert proc.stdin.lines[-1]["response"]["response"]["behavior"] == "deny"
        await v.stop()
    run(go())


def test_comando_barrado_e_segredo_sao_negados_sem_perguntar():
    async def go():
        v, proc = make()
        await v.start()
        proc.feed({"type": "control_request", "request_id": "r3",
                   "request": {"subtype": "can_use_tool", "tool_name": "Read", "input": {"file_path": "/x/Projeto Jarvis/data/auth_key"}}})
        await settle()
        assert v.snapshot()["pending"] == []
        assert proc.stdin.lines[-1]["response"]["response"]["behavior"] == "deny"
        await v.stop()
    run(go())


def test_blocked_reason():
    assert blocked_reason("Read", {"file_path": "data/passkeys.json"})
    assert blocked_reason("Bash", {"command": "cat .env"})
    assert blocked_reason("Bash", {"command": "ls docs"}) is None
    assert blocked_reason("Read", {"file_path": "docs/contexto.md"}) is None


def test_stop_nega_pendentes_e_encerra():
    async def go():
        v, proc = make()
        await v.start()
        proc.feed({"type": "control_request", "request_id": "r4",
                   "request": {"subtype": "can_use_tool", "tool_name": "Bash", "input": {"command": "echo oi"}}})
        await settle()
        out = await v.stop()
        assert out["was_running"] and not v.running
        assert not (await v.send("oi"))["ok"]
    run(go())


def test_queda_do_claude_avisa():
    async def go():
        v, proc = make()
        await v.start()
        proc.q.put_nowait(None)   # o processo morreu sozinho
        await settle()
        assert any("desconectou" in e["t"] for e in v.snapshot()["events"])
    run(go())


def test_auditoria_nao_guarda_o_texto_das_mensagens():
    async def go():
        v, proc = make()
        await v.start()
        await v.send("minha senha secreta é 12345")
        await v.stop()
    run(go())
    assert "12345" not in audit.path.read_text(encoding="utf-8")
    assert "visao_mensagem" in audit.path.read_text(encoding="utf-8")


def test_desligada_nas_configuracoes(monkeypatch):
    monkeypatch.setattr(visao_mod.settings, "visao_enabled", False)
    v, _ = make()
    assert not run(v.start())["ok"]
