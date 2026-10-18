import asyncio
import json

import pytest

from app.core.config import settings
from app.services import push as push_mod
from app.services.push import PushService

SUB = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "k" * 20, "auth": "a" * 10}}


def run(c):
    return asyncio.run(c)


@pytest.fixture
def svc():
    t = [100.0]
    sent = []
    s = PushService(sender=lambda sub, payload: sent.append((sub, json.loads(payload))), clock=lambda: t[0])
    s._t, s._sent = t, sent
    return s


def test_inscricao_valida_e_guardada_por_aparelho(svc):
    with pytest.raises(ValueError):
        svc.subscribe("d1", {"endpoint": "http://inseguro", "keys": SUB["keys"]})
    with pytest.raises(ValueError):
        svc.subscribe("d1", {"endpoint": SUB["endpoint"], "keys": {}})
    svc.subscribe("d1", SUB)
    assert svc.subscribed("d1") and not svc.subscribed("d2")
    assert svc.unsubscribe("d1") and not svc.subscribed("d1")


def test_aviso_so_com_texto_generico_e_com_intervalo_minimo(svc):
    svc.subscribe("d1", SUB)
    assert run(svc.send("answer", "Jarvis", "Sua resposta está pronta.")) == 1
    assert svc._sent[0][1] == {"title": "Jarvis", "body": "Sua resposta está pronta.", "kind": "answer"}
    assert run(svc.send("answer", "Jarvis", "x")) == 0          # 2º em seguida: barrado
    svc._t[0] += 11
    assert run(svc.send("answer", "Jarvis", "y")) == 1
    assert run(svc.send("approval", "Jarvis", "z")) == 1         # outro tipo tem o próprio intervalo


def test_sem_inscricao_ou_desligado_nao_envia(svc, monkeypatch):
    assert run(svc.send("answer", "J", "b")) == 0
    svc.subscribe("d1", SUB)
    monkeypatch.setattr(settings, "push_enabled", False)
    assert run(svc.send("test", "J", "b")) == 0 and svc._sent == []


def test_inscricao_morta_410_e_removida_e_falha_nao_levanta(monkeypatch):
    class Gone(Exception):
        response = type("R", (), {"status_code": 410})()

    def boom(sub, payload):
        raise Gone()
    s = PushService(sender=boom)
    s.subscribe("d1", SUB)
    assert run(s.send("answer", "J", "b")) == 0
    assert not s.subscribed("d1")


def test_so_avisa_resposta_pronta_se_ninguem_assiste_e_o_app_nao_esta_aberto(svc, monkeypatch):
    monkeypatch.setattr(push_mod, "DONE_GRACE", 0)
    svc.subscribe("d1", SUB)

    async def go(watchers, app_open):
        if app_open:
            svc.touch()
        svc.answer_ready(lambda: watchers)
        await asyncio.sleep(0.05)
    run(go(1, False))
    assert svc._sent == []                    # alguém ainda assiste
    svc._t[0] += 11
    run(go(0, True))
    assert svc._sent == []                    # o app está aberto (consultando /approvals)
    svc._t[0] += 11
    run(go(0, False))
    assert len(svc._sent) == 1 and svc._sent[0][1]["kind"] == "answer"


def test_aprovacao_pendente_avisa_so_com_app_fechado(svc, monkeypatch):
    monkeypatch.setattr(push_mod, "DONE_GRACE", 0)
    svc.subscribe("d1", SUB)

    async def go():
        svc.approval_pending()
        await asyncio.sleep(0.05)
    run(go())
    assert svc._sent[0][1]["kind"] == "approval" and "aprovação" in svc._sent[0][1]["body"]


def test_rotas_exigem_aparelho_e_guardam_a_inscricao(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import routes
    from app.main import app
    who = {"id": "dev1"}
    monkeypatch.setattr(routes.device_auth, "verify_token", lambda t: who["id"])
    svc = PushService(sender=lambda s, p: None)
    monkeypatch.setattr(routes, "push", svc)
    c = TestClient(app)
    assert len(c.get("/push/key").json()["key"]) > 40
    assert c.post("/push/subscribe", json=SUB).status_code == 200 and svc.subscribed("dev1")
    assert c.post("/push/subscribe", json={"endpoint": "http://x", "keys": SUB["keys"]}).status_code == 400
    assert c.post("/push/test").json() == {"sent": 1}
    assert c.post("/push/unsubscribe").json() == {"unsubscribed": True}
    who["id"] = None
    assert c.get("/push/key").status_code == 403


def test_inscricao_so_aceita_servicos_de_push_conhecidos(svc):
    for bad in ("https://127.0.0.1:47990/x", "https://sunshine.local/api", "https://exemplo.test/push", "https://fcm.googleapis.com.evil.test/x"):
        with pytest.raises(ValueError):
            svc.subscribe("d1", {"endpoint": bad, "keys": SUB["keys"]})
    svc.subscribe("d1", {"endpoint": "https://updates.push.services.mozilla.com/wpush/v2/abc", "keys": SUB["keys"]})
