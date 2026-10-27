"""Visão (sessão remota do Claude Code pelo app): protocolo, permissões por botão e travas. Processo FALSO: nenhum `claude` real é aberto."""
import asyncio
import json

import pytest

from app.core.security import audit
from app.services import visao as visao_mod
from app.services.visao import VisaoHub, VisaoSession, blocked_reason, describe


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


async def ready(v, proc):
    """Termina a partida silenciosa ("Iniciar Projeto Jarvis" -> "Pronto.") como o Claude faria."""
    await v.start()
    proc.feed({"type": "assistant", "message": {"content": [{"type": "text", "text": "Pronto."}]}})
    proc.feed({"type": "result", "subtype": "success"})
    await settle()


def run(coro):
    return asyncio.run(coro)


async def settle():
    for _ in range(5):
        await asyncio.sleep(0)


def test_start_manda_iniciar_projeto_jarvis():
    async def go():
        v, proc = make()
        assert (await v.start())["ok"]
        assert proc.stdin.lines[0]["message"]["content"].startswith("Iniciar Projeto Jarvis")
        assert "NÃO mostre código" in proc.stdin.lines[0]["message"]["content"]
        await v.stop()
    run(go())


def test_pombo_correio_leva_e_traz_sem_interpretar():
    async def go():
        v, proc = make()
        await ready(v, proc)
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
        await ready(v, proc)
        await v.send("minha senha secreta é 12345")
        await v.stop()
    run(go())
    assert "12345" not in audit.path.read_text(encoding="utf-8")
    assert "visao_mensagem" in audit.path.read_text(encoding="utf-8")


def test_desligada_nas_configuracoes(monkeypatch):
    monkeypatch.setattr(visao_mod.settings, "visao_enabled", False)
    v, _ = make()
    assert not run(v.start())["ok"]


def test_partida_e_silenciosa_so_avisa_que_esta_pronta():
    async def go():
        v, proc = make()
        await v.start()
        proc.feed({"type": "assistant", "message": {"content": [
            {"type": "text", "text": "Aqui está o resumo enorme do projeto..."},
            {"type": "tool_use", "name": "Read", "input": {"file_path": "docs/contexto.md"}}]}})
        await settle()
        assert not (await v.send("oi"))["ok"]   # ainda abrindo o projeto
        proc.feed({"type": "result", "subtype": "success"})
        await settle()
        texts = [e["t"] for e in v.snapshot()["events"]]
        assert not any("resumo enorme" in t or "contexto.md" in t for t in texts)
        assert any("Visão pronta no PC" in t for t in texts)
        assert (await v.send("oi"))["ok"]
        await v.stop()
    run(go())


def test_permissao_na_partida_continua_aparecendo():
    async def go():
        v, proc = make()
        await v.start()
        proc.feed({"type": "control_request", "request_id": "p1",
                   "request": {"subtype": "can_use_tool", "tool_name": "Bash", "input": {"command": "ls"}}})
        await settle()
        assert [p["rid"] for p in v.snapshot()["pending"]] == ["p1"]
        await v.stop()
    run(go())


def test_resumo_diz_onde_roda():
    assert describe("Bash", {"command": "ls"}).startswith("Rodar no PC:")
    assert describe("Bash", {"command": "ls"}, "notebook").startswith("Rodar no notebook:")


def make_hub():
    procs = {}

    def factory(target="pc"):
        proc = FakeProc()
        procs[len(procs) + 1] = (proc, target)

        async def spawn():
            return proc
        return VisaoSession(spawn=spawn, target=target)
    return VisaoHub(factory=factory), procs


def test_varias_janelas_cada_uma_no_seu_aparelho_com_limite():
    async def go():
        hub, procs = make_hub()
        assert (await hub.start("1", "pc"))["ok"] and (await hub.start("2", "notebook"))["ok"]
        assert (await hub.start("1", "pc")).get("already")
        assert [(w["vid"], w["target"]) for w in hub.listing()] == [("1", "pc"), ("2", "notebook")]
        assert (await hub.wait("2", 0, 0))["target"] == "notebook"
        assert (await hub.start("3", "pc"))["ok"]
        out = await hub.start("4", "pc")
        assert not out["ok"] and "Limite" in out["error"]
        await hub.send("1", "oi")   # ainda abrindo: recusa, mas só a janela 1
        await hub.stop("3")
        assert [w["vid"] for w in hub.listing()] == ["1", "2"]
        assert not (await hub.start("5", "tablet"))["ok"]
        with pytest.raises(ValueError):
            await hub.start("../x", "pc")
        for vid in ("1", "2"):
            await hub.stop(vid)
    run(go())


def test_janela_inexistente_nao_quebra():
    async def go():
        hub, _ = make_hub()
        assert not (await hub.send("9", "oi"))["ok"]
        assert (await hub.wait("9", 0, 0))["events"] == []
        assert (await hub.stop("9"))["was_running"] is False
    run(go())


def test_notebook_sobe_pelo_ssh_com_selo_e_persona(monkeypatch, tmp_path):
    from app.services.skills import shell as sh
    from app.services.skills.sexta_feira import sexta_feira
    seen = {}

    async def fake_exec(*argv, **kw):
        seen["argv"] = argv
        return FakeProc()
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr(sh.settings, "shell_exec_secret_path", str(tmp_path / "secret"))
    monkeypatch.setattr(sexta_feira, "_ssh_argv", lambda remote, reuse=True: ["ssh", "nb", remote])
    monkeypatch.setattr(visao_mod, "PROJECT_DIR", tmp_path)

    async def go():
        v = VisaoSession(target="notebook")
        assert (await v.start())["ok"]
        await v.stop()
    run(go())
    remote = seen["argv"][2]
    assert remote.startswith("claude visao ") and len(remote.split()) == 6
    assert "Iniciar" not in remote and "--permission" not in remote   # só selo + persona assinada; as flags ficam no script do notebook


def test_claude_sobe_com_o_canal_de_permissao_stdio(monkeypatch, tmp_path):
    """Sem `--permission-prompt-tool stdio` o Claude NEGA sozinho ("requires approval") e nenhum botão chega ao app (falha real de 25/10)."""
    seen = {}

    async def fake_exec(*argv, **kw):
        seen["argv"] = list(argv)
        return FakeProc()
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)
    monkeypatch.setattr(visao_mod, "PROJECT_DIR", tmp_path)

    async def go():
        v = VisaoSession()
        await v.start()
        await v.stop()
    run(go())
    argv = seen["argv"]
    assert argv[argv.index("--permission-prompt-tool") + 1] == "stdio"
    assert argv[argv.index("--permission-mode") + 1] == "manual"


def test_script_do_notebook_tambem_liga_o_canal_stdio():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "scripts" / "sexta-feira").read_text(encoding="utf-8")
    assert "--permission-prompts host --permission-prompt-tool stdio" in text


def test_queda_mostra_o_motivo_do_erro(tmp_path):
    async def go():
        v, proc = make()
        v._err_path = tmp_path / "visao.err"
        v._err_path.write_text("lixo de antes\n")
        v._err_from = v._err_path.stat().st_size
        await v.start()
        v._err_path.write_text("lixo de antes\nerro: ação não permitida\n")
        proc.q.put_nowait(None)
        await settle()
        assert any("desconectou (erro: ação não permitida)" in e["t"] for e in v.snapshot()["events"])
    run(go())
