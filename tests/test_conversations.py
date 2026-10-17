"""Etapa 3: janelas de conversa (lista, criar, renomear, apagar)."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.history import history


def test_sessao_com_mensagens_vira_janela_com_titulo_da_primeira_pergunta():
    history.add("web-aaaa1111", ("user", "  como   funciona\numa rede neural?  "), ("assistant", "É um modelo..."))
    [c] = history.list_conversations()
    assert c["id"] == "web-aaaa1111" and c["title"] == "como funciona uma rede neural?"
    assert c["messages"] == 2 and c["preview"] == "É um modelo..." and c["mode"] == "principal"
    history.add("web-aaaa1111", ("user", "outra pergunta"), ("assistant", "resposta"))
    assert history.list_conversations()[0]["title"] == "como funciona uma rede neural?"  # o título não muda sozinho


def test_titulo_mascara_segredo_e_trace_de_ferramenta_nao_conta():
    history.add("web-bbbb2222", ("user", "usa a senha=abc12345 por favor"), ("assistant", "", {"tool_calls": []}), ("assistant", "ok"))
    c = history.list_conversations()[0]
    assert "abc12345" not in c["title"] and c["messages"] == 2


def test_lista_so_web_por_padrao_e_ordena_pela_mais_recente():
    history.add("default", ("user", "oi"), ("assistant", "olá"))
    history.add("web-0000aaaa", ("user", "primeira"), ("assistant", "a"))
    history.add("web-0000bbbb", ("user", "segunda"), ("assistant", "b"))
    history.add("web-0000aaaa", ("user", "volta na primeira"), ("assistant", "c"))
    assert [c["id"] for c in history.list_conversations()] == ["web-0000aaaa", "web-0000bbbb"]
    assert {c["id"] for c in history.list_conversations(prefix="")} == {"default", "web-0000aaaa", "web-0000bbbb"}


def test_api_criar_renomear_apagar():
    client = TestClient(app)
    new = client.post("/conversations", json={}).json()
    assert new["id"].startswith("web-") and new["title"] == "Nova conversa" and new["mode"] == "principal"
    sid = new["id"]
    history.add(sid, ("user", "teste"), ("assistant", "resposta"))
    assert client.post(f"/conversations/{sid}/rename", json={"title": "  Meu   estudo "}).json()["title"] == "Meu estudo"
    lst = client.get("/conversations").json()
    assert lst["modes"] == ["principal", "estudo"] and [c["id"] for c in lst["conversations"]] == [sid]
    assert client.get(f"/chat/{sid}/history").json()["messages"][0]["content"] == "teste"
    assert client.delete(f"/conversations/{sid}").json() == {"deleted": True}
    assert client.get("/conversations").json()["conversations"] == []
    assert client.get(f"/chat/{sid}/history").json()["messages"] == []  # as mensagens foram junto
    assert client.delete(f"/conversations/{sid}").status_code == 404


def test_api_valida_modo_titulo_e_identificador():
    client = TestClient(app)
    assert client.post("/conversations", json={"mode": "hacker"}).status_code == 422
    assert client.post("/conversations", json={"mode": "estudo", "title": "Cálculo"}).json()["mode"] == "estudo"
    sid = client.get("/conversations").json()["conversations"][0]["id"]
    assert client.post(f"/conversations/{sid}/rename", json={"title": ""}).status_code == 422
    assert client.post("/conversations/web-naoexiste/rename", json={"title": "x"}).status_code == 404
    assert client.delete("/conversations/a;b").status_code in (404, 422)
    assert client.post("/conversations/..%2Fx/rename", json={"title": "x"}).status_code in (404, 422)


def test_apagar_uma_conversa_nao_afeta_as_outras():
    history.add("web-keep0001", ("user", "fica"), ("assistant", "ok"))
    history.add("web-gone0001", ("user", "some"), ("assistant", "ok"))
    history.set_summary("web-gone0001", "resumo", 1)
    assert history.delete_conversation("web-gone0001")
    assert history.summary("web-gone0001") is None and history.recent("web-gone0001") == []
    assert history.recent("web-keep0001")[0]["content"] == "fica"


def test_migracao_traz_sessoes_antigas_para_a_lista(tmp_path, monkeypatch):
    import sqlite3
    from app.core.config import settings
    db = tmp_path / "antigo.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, meta TEXT)")
    conn.execute("INSERT INTO messages (session_id, role, content) VALUES ('web-velha001', 'user', 'pergunta antiga')")
    conn.execute("INSERT INTO messages (session_id, role, content) VALUES ('web-velha001', 'assistant', 'resposta antiga')")
    conn.commit(); conn.close()
    monkeypatch.setattr(settings, "history_db_path", str(db))
    [c] = history.list_conversations()
    assert c["id"] == "web-velha001" and c["title"] == "pergunta antiga" and c["messages"] == 2
