import asyncio
import json
import sys

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services.screen import ScreenService

FAKE_OK = """import json,sys
open(sys.argv[1],'wb').write(b'\\xff\\xd8fake\\xff\\xd9')
print(json.dumps({"ok": True}))
"""
FAKE_FAIL = """import json
print(json.dumps({"ok": False, "erro": "sem autorização", "precisa_autorizar": True}))
"""


@pytest.fixture
def fake(tmp_path, monkeypatch):
    def make(code):
        f = tmp_path / "fake.py"
        f.write_text(code)
        monkeypatch.setattr(settings, "screen_python", sys.executable)
        monkeypatch.setattr(settings, "screen_helper", str(f))
        monkeypatch.setattr(settings, "screen_token_path", str(tmp_path / "tok.json"))
        monkeypatch.setattr(settings, "screen_min_interval", 0.0)
    return make


async def _settle(svc):
    while svc._task and not svc._task.done():
        await asyncio.sleep(0.01)


def test_desligado_nao_captura(fake):
    fake(FAKE_OK)
    svc = ScreenService()
    assert svc.latest() is None and svc._task is None
    assert svc.status()["ligado"] is False


def test_captura_e_guarda_so_em_memoria(fake, tmp_path):
    fake(FAKE_OK)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        frame = await svc.fresh()  # espera a captura e já devolve o quadro novo
        return svc, frame

    svc, frame = asyncio.run(run())
    assert frame.startswith(b"\xff\xd8")
    assert svc.status()["pc"]["tem_imagem"] is True
    assert not list(tmp_path.glob("*.jpg"))  # nada em disco


def test_falha_vira_erro_legivel(fake):
    fake(FAKE_FAIL)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        svc.latest()
        await _settle(svc)
        return svc.status()

    st = asyncio.run(run())
    assert st["pc"]["estado"] == "erro" and "autorização" in st["pc"]["erro"]


def test_desliga_sozinho_e_apaga_imagem(fake):
    fake(FAKE_OK)
    now = [100.0]

    async def run():
        svc = ScreenService()
        svc._clock = lambda: now[0]
        svc.enable(1)
        svc.latest()
        await _settle(svc)
        assert svc.latest() is not None
        now[0] += 61
        return svc

    svc = asyncio.run(run())
    assert svc.latest() is None
    assert svc.status()["ligado"] is False and svc._frame is None


def test_limita_minutos():
    svc = ScreenService()
    svc.enable(9999)
    assert svc.status()["expira_em"] <= settings.screen_max_minutes * 60
    svc.disable()


def test_rotas_e_botao_parar(fake):
    fake(FAKE_OK)
    c = TestClient(app)
    assert c.get("/screens/pc.jpg").status_code == 409
    assert c.post("/screens/on", json={"minutes": 5}).json()["ligado"] is True
    r = c.get("/screens/pc.jpg")
    assert r.status_code in (200, 202)
    assert c.post("/stop").status_code == 200
    assert c.get("/screens").json()["ligado"] is False


def test_nao_reenvia_o_mesmo_quadro(fake):
    fake(FAKE_OK)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        await svc.fresh()
        seq = svc.seq
        assert await svc.fresh(after=seq - 1) is not None and svc.seq == seq  # cliente atrasado: recebe já
        await svc.fresh(after=seq)  # cliente em dia: espera uma captura nova
        return seq, svc.seq

    before, after = asyncio.run(run())
    assert after == before + 1
