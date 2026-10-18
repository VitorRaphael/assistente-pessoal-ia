"""Acesso por aparelho: pareamento, renovação diária às 04:00, revogação e exigência na API (docs/Seguranca-Acesso.md)."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.core import deviceauth as da
from app.core.config import settings
from app.core.deviceauth import AuthLocked, DeviceAuth
from app.main import app


class Clock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def auth(tmp_path):
    clock = Clock()
    a = DeviceAuth(str(tmp_path / "dev.json"), str(tmp_path / "key"), str(tmp_path / "local"), clock=clock)
    a.clock = clock
    return a


def ts(y, m, d, hh, mm=0):
    return datetime(y, m, d, hh, mm).astimezone().timestamp()


# ---------- 04:00 ----------
@pytest.mark.parametrize("now,expected", [
    (ts(2026, 10, 18, 10), ts(2026, 10, 19, 4)),       # de manhã/tarde: amanhã às 04:00
    (ts(2026, 10, 18, 2), ts(2026, 10, 18, 4)),        # antes das 4h: hoje às 04:00
    (ts(2026, 10, 18, 3, 30), ts(2026, 10, 19, 4)),    # faltaria menos de 1 h: pula para o dia seguinte
    (ts(2026, 10, 18, 4, 0), ts(2026, 10, 19, 4)),
])
def test_token_vence_na_proxima_04h(now, expected):
    assert da.next_rotation(now, 4) == expected


# ---------- pareamento ----------
def test_codigo_de_pareamento_e_de_uso_unico(auth):
    code = auth.create_pairing_code("celular")
    dev = auth.pair(code)
    assert dev["name"] == "celular" and dev["secret"] and auth.verify_token(dev["token"]) == dev["device_id"]
    assert auth.pair(code) is None


def test_codigo_vence_em_10_minutos(auth):
    code = auth.create_pairing_code("tablet")
    auth.clock.t += da.CODE_TTL + 1
    assert auth.pair(code) is None


def test_tentativas_erradas_travam_o_pareamento_mas_nao_a_renovacao(auth):
    dev = auth.pair(auth.create_pairing_code("celular"))
    for _ in range(da.MAX_FAILS):
        assert auth.pair("codigo-errado-xxxxx") is None
    with pytest.raises(AuthLocked):
        auth.pair("codigo-errado-xxxxx")
    assert auth.refresh(dev["device_id"], dev["secret"]) is not None  # renovação legítima continua funcionando
    auth.clock.t += da.FAIL_WINDOW + 1
    assert auth.pair("codigo-errado-xxxxx") is None  # destravou (e continua inválido)


# ---------- renovação ----------
def test_renovacao_troca_o_segredo_e_o_token(auth):
    dev = auth.pair(auth.create_pairing_code("celular"))
    new = auth.refresh(dev["device_id"], dev["secret"])
    assert new["secret"] != dev["secret"] and auth.verify_token(new["token"])
    assert auth.refresh(dev["device_id"], new["secret"]) is not None


def test_resposta_perdida_nao_tranca_o_aparelho(auth):
    dev = auth.pair(auth.create_pairing_code("celular"))
    auth.refresh(dev["device_id"], dev["secret"])             # a resposta nunca chegou ao aparelho
    again = auth.refresh(dev["device_id"], dev["secret"])     # ele tenta de novo com o segredo antigo
    assert again is not None and auth.refresh(dev["device_id"], again["secret"]) is not None


def test_segredo_antigo_repetido_depois_do_novo_ser_usado_revoga(auth):
    dev = auth.pair(auth.create_pairing_code("celular"))
    s1 = dev["secret"]
    s2 = auth.refresh(dev["device_id"], s1)["secret"]
    s3 = auth.refresh(dev["device_id"], s2)["secret"]          # o aparelho legítimo avançou (s1 ficou gasto)
    assert auth.refresh(dev["device_id"], s1) is None          # alguém usou uma cópia velha
    assert auth.devices()[0]["revoked"] is True
    assert auth.refresh(dev["device_id"], s3) is None          # e o aparelho todo foi revogado


def test_duas_copias_do_mesmo_segredo_revogam_quando_a_outra_aparece(auth):
    dev = auth.pair(auth.create_pairing_code("celular"))
    s2 = auth.refresh(dev["device_id"], dev["secret"])["secret"]   # a resposta com s2 chegou ao aparelho legítimo
    auth.refresh(dev["device_id"], dev["secret"])                    # um ladrão usa a cópia do s1 (aceito: graça)
    assert auth.refresh(dev["device_id"], s2) is None                # o aparelho legítimo aparece com s2 (já superado)
    assert auth.devices()[0]["revoked"] is True                      # conflito detectado: revoga os dois lados


def test_token_adulterado_vencido_ou_revogado_nao_vale(auth):
    dev = auth.pair(auth.create_pairing_code("celular"))
    tok = dev["token"]
    parts = tok.split(".")
    assert auth.verify_token(".".join([parts[0], parts[1], str(int(parts[2]) + 86400), parts[3]])) is None  # validade esticada
    assert auth.verify_token(tok[:-1] + ("0" if tok[-1] != "0" else "1")) is None
    assert auth.verify_token("v1.abc") is None and auth.verify_token(None) is None
    auth.clock.t = dev["expires_at"] + 1
    assert auth.verify_token(tok) is None                       # venceu às 04:00
    auth.clock.t = 1_800_000_000.0
    assert auth.revoke(dev["device_id"]) and auth.verify_token(tok) is None


def test_arquivos_sao_privados(auth, tmp_path):
    auth.pair(auth.create_pairing_code("celular"))
    auth.local_token()
    for name in ("dev.json", "key", "local"):
        assert oct((tmp_path / name).stat().st_mode & 0o777) == "0o600"


# ---------- API ----------
@pytest.fixture
def api(auth, monkeypatch):
    monkeypatch.setattr(da, "device_auth", auth)
    import app.api.routes as routes
    monkeypatch.setattr(routes, "device_auth", auth)
    monkeypatch.setattr(settings, "auth_enforce", True)
    monkeypatch.setattr(settings, "api_token", "")
    return TestClient(app)


def test_api_exige_token_de_aparelho_pareado(api, auth):
    assert api.get("/health").status_code == 200 and api.get("/").status_code == 200   # páginas públicas
    assert api.get("/delegations").status_code == 401
    dev = auth.pair(auth.create_pairing_code("celular"))
    assert api.get("/delegations", headers={"X-Jarvis-Token": dev["token"]}).status_code == 200
    assert api.get("/delegations", headers={"Authorization": "Bearer " + dev["token"]}).status_code == 200
    assert api.get("/delegations", headers={"X-Jarvis-Token": "v1.x.1.y"}).status_code == 401
    auth.revoke(dev["device_id"])
    assert api.get("/delegations", headers={"X-Jarvis-Token": dev["token"]}).status_code == 401


def test_api_aceita_o_segredo_local_dos_scripts(api, auth):
    assert api.get("/delegations", headers={"X-Jarvis-Token": auth.local_token()}).status_code == 200


def test_endpoints_de_pareamento_e_renovacao(api, auth):
    code = auth.create_pairing_code("tablet")
    r = api.post("/auth/pair", json={"code": code})
    assert r.status_code == 200 and r.json()["name"] == "tablet"
    dev = r.json()
    assert api.post("/auth/pair", json={"code": code}).status_code == 401              # uso único
    r2 = api.post("/auth/token", json={"device_id": dev["device_id"], "secret": dev["secret"]})
    assert r2.status_code == 200 and r2.json()["secret"] != dev["secret"]
    assert api.post("/auth/token", json={"device_id": dev["device_id"], "secret": "x" * 20}).status_code == 401
    assert api.get("/auth/devices").status_code == 401                                  # lista exige token
    ok = api.get("/auth/devices", headers={"X-Jarvis-Token": r2.json()["token"]})
    assert ok.status_code == 200 and ok.json()["devices"][0]["name"] == "tablet"
    assert "secret" not in str(ok.json())


def test_websocket_exige_token(api, auth):
    from starlette.websockets import WebSocketDisconnect
    with api.websocket_connect("/ws") as ws:
        with pytest.raises(WebSocketDisconnect) as e:
            ws.receive_json()
        assert e.value.code == 4401
    dev = auth.pair(auth.create_pairing_code("celular"))
    with api.websocket_connect("/ws", subprotocols=["jarvis", "tk." + dev["token"]]) as ws:
        assert ws.receive_json()["type"] == "ready"


def test_script_de_acesso_e_servido_publicamente(api):
    r = api.get("/pwa/auth.js")           # com a exigência ligada: as páginas precisam dele ANTES de ter token
    assert r.status_code == 200 and "javascript" in r.headers["content-type"] and "jarvisAuth" in r.text
    assert api.get("/pwa/outro.js").status_code == 404   # continua sendo uma lista fixa
    for page in ("/", "/tablet", "/painel"):
        assert '/pwa/auth.js' in api.get(page).text


def test_token_forjado_com_validade_eterna_e_recusado(tmp_path):
    from app.core.deviceauth import DeviceAuth
    t = [1_000_000.0]
    da = DeviceAuth(path=str(tmp_path / "d.json"), key_path=str(tmp_path / "k"), local_path=str(tmp_path / "l"), clock=lambda: t[0])
    out = da.pair(da.create_pairing_code("celular"))
    dev = out["device_id"]
    assert da.verify_token(out["token"]) == dev
    forged_exp = int(t[0] + 100 * 365 * 86400)  # mesmo com a assinatura certa (chave vazada), o teto de 26 h recusa
    assert da.verify_token(f"v1.{dev}.{forged_exp}.{da._sign(dev, forged_exp)}") is None


def test_jsonfile_escrita_atomica_privada_e_sem_tmp_sobrando(tmp_path):
    import os
    import stat

    from app.core.jsonfile import read_json, write_json
    p = tmp_path / "sub" / "estado.json"
    write_json(p, {"a": "ç"})
    assert read_json(p, None) == {"a": "ç"} and stat.S_IMODE(os.stat(p).st_mode) == 0o600
    write_json(p, {"a": 2}, private=False)
    assert read_json(p, None) == {"a": 2} and [f.name for f in p.parent.iterdir()] == ["estado.json"]   # nenhum .tmp sobrou
    assert read_json(tmp_path / "nao-existe.json", {"x": 1}) == {"x": 1}
