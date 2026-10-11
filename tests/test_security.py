import asyncio
import json

import pytest

from app.core import security
from app.core.config import settings
from app.core.security import AuditLog, Confirmations, Tier, redact
from app.services.tools import Tool, ToolRegistry


def run(coro):
    return asyncio.run(coro)


def test_redact_mascara_segredos_e_corta_textos_longos():
    out = redact({"token": "abc", "nested": {"senha": "x", "ok": "y"}, "texto": "a" * 500, "lista": list(range(50))})
    assert out["token"] == "***" and out["nested"] == {"senha": "***", "ok": "y"}
    assert len(out["texto"]) < 260 and out["texto"].endswith("…(+300)")
    assert len(out["lista"]) == 20


def test_auditoria_grava_jsonl_e_rotaciona(tmp_path):
    log = AuditLog(str(tmp_path / "a.jsonl"), max_bytes=400)
    for i in range(10):
        log.record(tool="t", n=i, password="segredo")
    assert (tmp_path / "a.jsonl.1").exists()
    entries = log.tail(3)
    assert entries and all(e["password"] == "***" for e in entries)
    assert "segredo" not in (tmp_path / "a.jsonl").read_text()


def test_auditoria_nao_derruba_quando_o_disco_falha(tmp_path):
    (tmp_path / "bloqueio").write_text("arquivo, não pasta")
    AuditLog(str(tmp_path / "bloqueio" / "a.jsonl")).record(tool="t")  # não levanta


def test_confirmacao_expira_e_e_consumida():
    now = [0.0]
    c = Confirmations(ttl=10, clock=lambda: now[0])
    c.request("s", "apagar", {"x": 1})
    assert c.take("s").tool == "apagar" and c.take("s") is None
    c.request("s", "apagar", {})
    now[0] = 11
    assert c.take("s") is None
    c.request("s", "apagar", {})
    assert c.cancel("s") is True and c.cancel("s") is False


def make_registry(calls):
    registry = ToolRegistry()

    async def apagar(nome):
        calls.append(nome)
        return {"ok": True}

    async def ler():
        return {"ok": True}

    registry.register(Tool("apagar", "x", {"type": "object", "properties": {}}, apagar, Tier.SENSITIVE))
    registry.register(Tool("ler", "x", {"type": "object", "properties": {}}, ler, Tier.READ))
    return registry


def test_ferramenta_sensivel_nao_roda_sem_confirmacao():
    calls = []
    registry = make_registry(calls)
    first = run(registry.execute("apagar", {"nome": "a.txt"}, "sess"))
    assert first["ok"] is False and first["needs_confirmation"] is True and calls == []
    done = run(registry.confirm("sess"))
    assert done["tool"] == "apagar" and done["result"]["ok"] is True and calls == ["a.txt"]
    assert run(registry.confirm("sess")) is None  # a confirmação é de uso único


def test_confirmacao_de_outra_sessao_nao_vale():
    calls = []
    registry = make_registry(calls)
    run(registry.execute("apagar", {"nome": "a"}, "sessao-A"))
    assert run(registry.confirm("sessao-B")) is None and calls == []


def test_toda_execucao_vai_para_a_auditoria():
    registry = make_registry([])
    run(registry.execute("ler", {}, "s1"))
    run(registry.execute("inexistente", {}, "s1"))
    run(registry.execute("apagar", {"nome": "x"}, "s1"))
    entries = security.audit.tail(10)
    assert [e["tool"] for e in entries] == ["ler", "inexistente", "apagar"]
    assert entries[2]["needs_confirmation"] is True and entries[0]["tier"] == "read"


def test_token_da_api(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "")
    assert security.token_valid(None) and not security.token_required()
    monkeypatch.setattr(settings, "api_token", "segredo")
    assert security.token_required() and security.token_valid("segredo")
    assert not security.token_valid("errado") and not security.token_valid(None) and not security.token_valid("")
    assert security.extract_token({"authorization": "Bearer abc"}) == "abc"
    assert security.extract_token({"x-jarvis-token": "t"}) == "t"
    assert security.extract_token({}, "q") == "q"
    assert len(security.new_token()) >= 40


def test_ferramentas_reais_tem_nivel_definido():
    from app.services.tools import build_default_registry
    registry = build_default_registry()
    assert registry.get("status_sistema").tier is Tier.READ
    assert registry.get("get_ram_status").tier is Tier.READ
    assert registry.get("abrir_site").tier is Tier.ACTION


def test_redact_mascara_segredo_dentro_de_texto():
    out = redact({"url": "https://x.com/a?token=abc123&b=1", "txt": "use Bearer xyz agora"})
    assert "abc123" not in out["url"] and "xyz" not in out["txt"] and "b=1" in out["url"]


def test_token_nao_ascii_so_e_invalido(monkeypatch):
    monkeypatch.setattr(settings, "api_token", "segredo")
    assert security.token_valid("é") is False  # antes: TypeError


def test_confirmacao_diz_exatamente_o_que_vai_rodar():
    registry = make_registry([])
    out = run(registry.execute("apagar", {"nome": "a.txt", "token": "s3"}, "sess"))
    assert out["pending"] == "apagar({'nome': 'a.txt', 'token': '***'})" and "pendente" in out["error"]
    assert registry.has_pending("sess") and registry.cancel_pending("sess") and not registry.has_pending("sess")
