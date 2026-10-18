import asyncio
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
FAKE_VARIA = """import json,os,sys
open(sys.argv[1],'wb').write(b'\\xff\\xd8' + os.urandom(8) + b'\\xff\\xd9')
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
        monkeypatch.setattr(settings, "screen_persistent", False)  # nunca abrir o portal de verdade nos testes
    return make


async def _settle(svc, device="pc"):
    while svc._src[device].task and not svc._src[device].task.done():
        await asyncio.sleep(0.01)


def test_desligado_nao_captura(fake):
    fake(FAKE_OK)
    svc = ScreenService()
    assert svc.latest() is None and svc._src['pc'].task is None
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
    assert svc.status()["pc"]["tem_imagem"] is True and svc.status()["notebook"]["tem_imagem"] is False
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
    assert svc.status()["ligado"] is False and svc._src["pc"].frame is None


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
    fake(FAKE_VARIA)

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


def _fake_notebook(monkeypatch, handler):
    from app.services.skills.sexta_feira import sexta_feira
    calls = []

    async def fake(*parts):
        calls.append(parts)
        return await handler(*parts)
    monkeypatch.setattr(sexta_feira, "_notebook", fake)
    return calls


def test_notebook_decodifica_a_imagem(monkeypatch):
    import base64

    async def ok(*parts):
        return "aviso qualquer\nJPEG " + base64.b64encode(b"\xff\xd8nb\xff\xd9").decode()
    calls = _fake_notebook(monkeypatch, ok)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        frame = await svc.fresh(device="notebook")
        return svc, frame

    svc, frame = asyncio.run(run())
    assert frame == b"\xff\xd8nb\xff\xd9"
    assert calls[0][:2] == ("screen", "shot") and calls[0][2].isdigit()
    assert svc.status()["notebook"]["tem_imagem"] is True and svc.status()["pc"]["tem_imagem"] is False  # só captura quem é pedido


def test_notebook_fora_do_ar_vira_erro_legivel(monkeypatch):
    from app.services.skills.base import SkillError

    async def down(*parts):
        raise SkillError("Notebook não respondeu (screen shot)")
    _fake_notebook(monkeypatch, down)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        await svc.fresh(device="notebook")
        return svc.status()["notebook"]

    st = asyncio.run(run())
    assert st["estado"] == "erro" and "Notebook" in st["erro"]


def test_notebook_resposta_corrompida(monkeypatch):
    async def bad(*parts):
        return "JPEG @@@nao-e-base64@@@"
    _fake_notebook(monkeypatch, bad)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        await svc.fresh(device="notebook")
        return svc.status()["notebook"]

    assert "corrompida" in asyncio.run(run())["erro"]


def test_rota_aparelho_desconhecido(fake):
    c = TestClient(app)
    c.post("/screens/on", json={"minutes": 1})
    assert c.get("/screens/geladeira.jpg").status_code == 404
    c.post("/screens/off")


def test_capturador_embutido_no_script_e_identico_ao_arquivo():
    """O script restrito (que roda no notebook) carrega uma cópia do capturador: as duas não podem divergir."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    script = (root / "scripts" / "sexta-feira").read_text()
    inicio = script.index("<<'SHOTPY'\n") + len("<<'SHOTPY'\n")
    embutido = script[inicio:script.index("SHOTPY\n)", inicio)]
    assert embutido == (root / "scripts" / "screen_portal.py").read_text()


def test_script_recusa_largura_invalida():
    import subprocess
    from pathlib import Path
    script = Path(__file__).resolve().parents[1] / "scripts" / "sexta-feira"
    r = subprocess.run([str(script), "screen", "shot", "99999"], capture_output=True, text=True)
    assert r.returncode == 2 and "largura" in r.stderr


def test_notebook_fora_da_rede_tem_mensagem_propria(monkeypatch):
    from app.services import router
    comps = {"pc": {"ok": True}, "notebook": {"ok": False, "error": "notebook inacessível pela rede (suspenso ou sem Wi-Fi)"},
             "teclado": {"ok": False, "error": "notebook inacessível pela rede (suspenso ou sem Wi-Fi)"}}
    assert "suspenso" in router._notebook_hint({"components": comps})
    assert router._notebook_hint({"components": {"notebook": {"ok": False, "error": "outro erro"}}}) == ""


def test_ssh_timeout_vira_notebook_inacessivel(monkeypatch):
    from app.services.skills import sexta_feira as sf
    from app.services.skills.base import SkillError

    async def fake_run(argv, timeout):
        return 255, "ssh: connect to host notebook-vitor port 22: Connection timed out"
    monkeypatch.setattr(sf, "_run", fake_run)
    monkeypatch.setattr(sf, "_need", lambda exe: None)
    with pytest.raises(SkillError, match="inacessível pela rede"):
        asyncio.run(sf.sexta_feira._notebook("screen", "off"))


def test_ssh_tenta_de_novo_uma_vez_quando_a_maquina_ficou_muda(monkeypatch):
    from app.services.skills import sexta_feira as sf
    monkeypatch.setattr(sf, "RETRY_PAUSE", 0)
    monkeypatch.setattr(sf, "_need", lambda exe: None)
    respostas = [(255, "ssh: connect to host x port 22: Connection timed out"), (0, "tela: apagada")]
    chamadas = []

    async def fake_run(argv, timeout):
        chamadas.append(argv)
        return respostas[len(chamadas) - 1]
    monkeypatch.setattr(sf, "_run", fake_run)
    assert asyncio.run(sf.sexta_feira._notebook("screen", "off")) == "tela: apagada"
    assert len(chamadas) == 2


def test_ssh_desiste_depois_de_duas_tentativas(monkeypatch):
    from app.services.skills import sexta_feira as sf
    from app.services.skills.base import SkillError
    monkeypatch.setattr(sf, "RETRY_PAUSE", 0)
    monkeypatch.setattr(sf, "_need", lambda exe: None)
    n = []

    async def fake_run(argv, timeout):
        n.append(1)
        return 255, "ssh: connect to host x port 22: Connection timed out"
    monkeypatch.setattr(sf, "_run", fake_run)
    with pytest.raises(SkillError, match="inacessível pela rede"):
        asyncio.run(sf.sexta_feira._notebook("screen", "off"))
    assert len(n) == 2


def test_quadro_identico_nao_conta_como_novo(fake):
    """Tela parada: a captura repetida é idêntica -> o seq não anda e o pedido volta sem imagem nova (rota: 204)."""
    fake(FAKE_OK)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        await svc.fresh()
        seq = svc.seq
        frame = await svc.fresh(after=seq, wait=0.3)
        return seq, svc.seq, frame, svc._src["pc"].same

    before, after, frame, same = asyncio.run(run())
    assert after == before and frame is not None and same >= 1


def test_tela_parada_espaca_as_capturas(fake):
    fake(FAKE_OK)
    svc = ScreenService()
    s = svc._src["pc"]
    s.state = "ocioso"
    gaps = []
    for n in range(6):
        s.same = n
        gaps.append(svc._gap(s))
    assert gaps == sorted(gaps) and gaps[-1] <= 1.0 and gaps[0] == settings.screen_min_interval


def test_rota_responde_204_quando_nada_mudou(fake, monkeypatch):
    import app.services.screen as mod
    fake(FAKE_OK)
    monkeypatch.setattr(mod, "LONG_POLL", 0.2)
    monkeypatch.setattr(mod.ScreenService.fresh, "__defaults__", (None, "pc", 0.2))
    c = TestClient(app)
    c.post("/screens/on", json={"minutes": 1})
    r = c.get("/screens/pc.jpg")
    assert r.status_code == 200
    seq = r.headers["X-Frame-Seq"]
    r2 = c.get(f"/screens/pc.jpg?after={seq}")
    assert r2.status_code == 204 and r2.content == b"" and r2.headers["X-Frame-Seq"] == seq
    c.post("/screens/off")


FAKE_STREAM = """import json,os,sys
open(sys.argv[1] + '.starts','a').write('x')
print(json.dumps({"ok": True, "size": [1280, 800]}), flush=True)
seq = 0
for n, line in enumerate(sys.stdin):
    if n % 2 == 1:
        sys.stdout.write(f"SAME {seq}\\n"); sys.stdout.flush(); continue
    seq += 1
    img = b'\\xff\\xd8' + os.urandom(8) + b'\\xff\\xd9'
    sys.stdout.buffer.write(f"OK {seq} {len(img)}\\n".encode() + img); sys.stdout.flush()
"""
FAKE_STREAM_FAIL = """import json
print(json.dumps({"ok": False, "erro": "portal fora do ar"}), flush=True)
"""


@pytest.fixture
def fake_stream(fake, tmp_path, monkeypatch):
    def make(code, fallback=FAKE_OK):
        fake(fallback)
        f = tmp_path / "stream.py"
        f.write_text(code)
        monkeypatch.setattr(settings, "screen_persistent", True)
        monkeypatch.setattr(settings, "screen_stream_helper", str(f))
        monkeypatch.setattr(settings, "screen_nice", 0)
        return tmp_path / "tok.json.starts"
    return make


def test_persistente_um_processo_para_muitos_quadros(fake_stream):
    starts = fake_stream(FAKE_STREAM)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        await svc.fresh()
        seqs = [svc.seq]
        for _ in range(4):
            await svc.fresh(after=svc.seq, wait=0.5)
            seqs.append(svc.seq)
        alive = svc._stream.alive
        proc = svc._stream.proc
        svc.disable()
        await asyncio.wait_for(proc.wait(), 5)
        return seqs, alive, proc.returncode, svc._stream.alive

    seqs, alive, rc, alive_after = asyncio.run(run())
    assert starts.read_text() == "x"  # uma sessão só
    assert seqs == sorted(seqs) and seqs[-1] > seqs[0]  # SAME no meio não vira quadro novo, OK vira
    assert alive and rc is not None and not alive_after  # desligar fecha o capturador


def test_persistente_falhou_cai_no_capturador_de_um_quadro(fake_stream):
    fake_stream(FAKE_STREAM_FAIL)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        frame = await svc.fresh()
        return frame, svc._stream_off_until > 0, svc.status()["pc"]["estado"]

    frame, backed_off, estado = asyncio.run(run())
    assert frame.startswith(b"\xff\xd8") and backed_off and estado == "ocioso"


def test_persistente_fecha_sozinho_sem_pedidos(fake_stream, monkeypatch):
    fake_stream(FAKE_STREAM)
    monkeypatch.setattr(settings, "screen_stream_idle", 0.2)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        await svc.fresh()
        proc = svc._stream.proc
        await asyncio.wait_for(proc.wait(), 5)
        return proc.returncode, svc.status()["ligado"]

    rc, ligado = asyncio.run(run())
    assert rc is not None and ligado  # a sessão do portal fecha, o modo continua ligado (reabre no próximo pedido)


FAKE_STREAM_END = """import json,sys
print(json.dumps({"ok": True, "size": [1280, 800]}), flush=True)
for line in sys.stdin:
    sys.stdout.write("ERR a transmissão da tela terminou (compartilhamento encerrado no PC?)\\n"); sys.stdout.flush(); break
"""


def test_parar_no_indicador_do_gnome_desliga_a_supervisao(fake_stream):
    fake_stream(FAKE_STREAM_END)

    async def run():
        svc = ScreenService()
        svc.enable(5)
        await svc.fresh()
        await asyncio.sleep(0.05)
        return svc.status()["ligado"], svc._src["pc"].frame

    ligado, frame = asyncio.run(run())
    assert ligado is False and frame is None  # não cai no capturador antigo: o usuário mandou parar
