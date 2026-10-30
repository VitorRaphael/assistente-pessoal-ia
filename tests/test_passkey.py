import hashlib
import json
import struct

import cbor2
import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import bytes_to_base64url as b64

from app.core.passkey import PasskeyError, Passkeys, SessionUnlocks, unlock_action

RP, ORIGIN = "pc.test", "https://pc.test"


class FakePhone:
    """Autenticador de plataforma simulado (digital já verificada): ES256, formato de atestado 'none'."""

    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.cred_id = b"cred-" + b"x" * 16
        self.count = 0

    def _auth_data(self, flags, extra=b""):
        return hashlib.sha256(RP.encode()).digest() + bytes([flags]) + struct.pack(">I", self.count) + extra

    def register(self, options):
        n = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        data = self._auth_data(0x45, b"\0" * 16 + struct.pack(">H", len(self.cred_id)) + self.cred_id + cose)
        client = json.dumps({"type": "webauthn.create", "challenge": options["challenge"], "origin": ORIGIN}).encode()
        return {"id": b64(self.cred_id), "rawId": b64(self.cred_id), "type": "public-key", "clientExtensionResults": {},
                "response": {"attestationObject": b64(cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data})), "clientDataJSON": b64(client)}}

    def assert_(self, options, origin=ORIGIN):
        self.count += 1
        data = self._auth_data(0x05)
        client = json.dumps({"type": "webauthn.get", "challenge": options["challenge"], "origin": origin}).encode()
        sig = self.key.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {"id": b64(self.cred_id), "rawId": b64(self.cred_id), "type": "public-key", "clientExtensionResults": {},
                "response": {"authenticatorData": b64(data), "clientDataJSON": b64(client), "signature": b64(sig)}}
DESKTOP_UA = {"user-agent": "Mozilla/5.0 (X11; Linux x86_64; rv:130.0) Gecko/20100101 Firefox/130.0"}
PHONE_UA = {"user-agent": "Mozilla/5.0 (Linux; Android 14; SM-S926B) AppleWebKit/537.36 Chrome/130 Mobile Safari/537.36"}



@pytest.fixture
def env(tmp_path):
    clock = [1000.0]
    pk = Passkeys(path=str(tmp_path / "pk.json"), clock=lambda: clock[0], rp_id=RP, origin=ORIGIN)
    phone = FakePhone()
    code = pk.create_registration_code("dev1", "celular")
    pk.finish_registration(code, "dev1", phone.register(pk.begin_registration(code, "dev1")))
    return pk, phone, clock


def test_cadastro_e_aprovacao_da_sessao(env):
    pk, phone, _ = env
    assert pk.has_credential("dev1")
    a = pk.begin_assertion("dev1", unlock_action("s1"))
    assert pk.verify_assertion(a["ticket"], "dev1", unlock_action("s1"), phone.assert_(a["options"])) is True


def test_codigo_de_cadastro_e_de_uso_unico_e_do_aparelho(env):
    pk, phone, _ = env
    code = pk.create_registration_code("dev2", "tablet")
    with pytest.raises(PasskeyError):
        pk.begin_registration(code, "dev1")  # outro aparelho não usa o código
    opts = pk.begin_registration(code, "dev2")
    pk.finish_registration(code, "dev2", FakePhone().register(opts))
    with pytest.raises(PasskeyError):
        pk.begin_registration(code, "dev2")  # já gasto


def test_acao_trocada_depois_do_pedido_e_recusada(env):
    pk, phone, _ = env
    a = pk.begin_assertion("dev1", unlock_action("s1"))
    with pytest.raises(PasskeyError, match="mudou"):
        pk.verify_assertion(a["ticket"], "dev1", unlock_action("OUTRA"), phone.assert_(a["options"]))


def test_ticket_so_vale_uma_vez_e_vence(env):
    pk, phone, clock = env
    a = pk.begin_assertion("dev1", unlock_action("s1"))
    cred = phone.assert_(a["options"])
    assert pk.verify_assertion(a["ticket"], "dev1", unlock_action("s1"), cred)
    with pytest.raises(PasskeyError):
        pk.verify_assertion(a["ticket"], "dev1", unlock_action("s1"), cred)  # replay
    b = pk.begin_assertion("dev1", unlock_action("s1"))
    clock[0] += 61
    with pytest.raises(PasskeyError, match="expirado"):
        pk.verify_assertion(b["ticket"], "dev1", unlock_action("s1"), phone.assert_(b["options"]))


def test_assinatura_de_outra_chave_e_origem_errada_sao_recusadas(env):
    pk, phone, _ = env
    a = pk.begin_assertion("dev1", unlock_action("s1"))
    intruso = FakePhone()
    intruso.cred_id = phone.cred_id  # mesmo id, chave diferente
    with pytest.raises(PasskeyError, match="recusada"):
        pk.verify_assertion(a["ticket"], "dev1", unlock_action("s1"), intruso.assert_(a["options"]))
    b = pk.begin_assertion("dev1", unlock_action("s1"))
    with pytest.raises(PasskeyError, match="recusada"):
        pk.verify_assertion(b["ticket"], "dev1", unlock_action("s1"), phone.assert_(b["options"], origin="https://evil.test"))


def test_aparelho_sem_digital_ou_revogado_nao_aprova(env):
    pk, phone, _ = env
    with pytest.raises(PasskeyError):
        pk.begin_assertion("dev-sem-cadastro", unlock_action("s1"))
    assert pk.revoke_device("dev1") == 1
    with pytest.raises(PasskeyError):
        pk.begin_assertion("dev1", unlock_action("s1"))


def test_sessao_destravada_expira_por_ociosidade_e_teto_e_o_parar_trava():
    t = [0.0]
    u = SessionUnlocks(idle=900, maximum=3600, clock=lambda: t[0])
    u.unlock("s1", "dev1")
    assert u.is_unlocked("s1", "dev1") and not u.is_unlocked("s1", "dev2")  # só o aparelho que destravou
    t[0] = 800
    assert u.is_unlocked("s1", "dev1")  # o uso renova a ociosidade
    for t[0] in (1600, 2400, 3200):
        assert u.is_unlocked("s1", "dev1")
    t[0] = 3700
    assert not u.is_unlocked("s1", "dev1")  # teto absoluto, mesmo com uso
    u.unlock("s2", "dev1")
    assert u.lock_all() == 1 and not u.is_unlocked("s2", "dev1")
    u.unlock("s3", "dev1")
    t[0] = 5000
    assert not u.is_unlocked("s3", "dev1")  # ocioso


# ---- rotas ----
@pytest.fixture
def api(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.api import routes
    from app.main import app
    pk = Passkeys(path=str(tmp_path / "pk.json"), rp_id=RP, origin=ORIGIN)
    monkeypatch.setattr(routes, "passkeys", pk)
    monkeypatch.setattr(routes, "unlocks", SessionUnlocks())
    who = {"id": "dev1"}
    monkeypatch.setattr(routes.device_auth, "verify_token", lambda t: who["id"])
    return TestClient(app), pk, routes, who


def _cadastra(c, pk):
    phone = FakePhone()
    code = pk.create_registration_code("dev1", "celular")
    opts = c.post("/passkey/register/begin", json={"code": code}).json()
    assert c.post("/passkey/register/finish", json={"code": code, "credential": phone.register(opts)}).status_code == 200
    return phone


def test_rota_fluxo_completo_cadastro_destrava_e_parar_nao_trava(api):
    c, pk, routes, _ = api
    assert c.get("/passkey/status?session=s1", headers=PHONE_UA).json() == {"registered": False, "unlocked": False, "password": False}
    phone = _cadastra(c, pk)
    assert c.get("/passkey/status?session=s1", headers=PHONE_UA).json() == {"registered": True, "unlocked": False, "password": False}
    a = c.post("/passkey/unlock/begin", json={"session": "s1"}).json()
    r = c.post("/passkey/unlock/finish", json={"session": "s1", "ticket": a["ticket"], "credential": phone.assert_(a["options"])})
    assert r.status_code == 200 and c.get("/passkey/status?session=s1").json()["unlocked"] is True
    assert c.get("/passkey/status?session=outra").json()["unlocked"] is False  # só a conversa destravada
    c.post("/stop")
    assert c.get("/passkey/status?session=s1").json()["unlocked"] is True  # decisão do usuário (2026-10-20): Parar não pede digital de novo


def test_rota_nao_destrava_com_assinatura_de_outra_conversa(api):
    c, pk, _, _ = api
    phone = _cadastra(c, pk)
    a = c.post("/passkey/unlock/begin", json={"session": "s1"}).json()
    cred = phone.assert_(a["options"])
    r = c.post("/passkey/unlock/finish", json={"session": "s2", "ticket": a["ticket"], "credential": cred})  # outra conversa
    assert r.status_code == 403
    assert c.get("/passkey/status?session=s2").json()["unlocked"] is False


def test_rota_exige_aparelho_pareado(api):
    c, _, routes, who = api
    who["id"] = None
    assert c.get("/passkey/status").status_code == 403
    assert c.post("/passkey/unlock/begin", json={"session": "s1"}).status_code == 403


# ---- /terminal/run ----
def _destrava(c, pk, phone, session="s1"):
    a = c.post("/passkey/unlock/begin", json={"session": session}).json()
    assert c.post("/passkey/unlock/finish", json={"session": session, "ticket": a["ticket"], "credential": phone.assert_(a["options"])}).status_code == 200


def test_terminal_so_roda_com_a_conversa_destravada(api, monkeypatch, tmp_path):
    from app.core.config import settings
    monkeypatch.setattr(settings, "terminal_workdir", str(tmp_path / "J"))
    c, pk, _, _ = api
    phone = _cadastra(c, pk)
    body = {"session": "s1", "target": "pc", "command": "echo ola-mundo"}
    r = c.post("/terminal/run", json=body)
    assert r.status_code == 403 and r.json()["needs"] == "unlock" and "ola-mundo" not in r.text.replace("echo ola-mundo", "")
    _destrava(c, pk, phone)
    r = c.post("/terminal/run", json=body)
    assert r.status_code == 200 and "ola-mundo" in r.text and "[saiu com código 0]" in r.text
    assert c.post("/terminal/run", json={**body, "session": "s2"}).status_code == 403  # outra conversa continua travada


def test_terminal_comando_de_risco_roda_sem_segunda_digital(api, monkeypatch, tmp_path):
    from app.core.config import settings
    monkeypatch.setattr(settings, "terminal_workdir", str(tmp_path / "J"))
    c, pk, _, _ = api
    phone = _cadastra(c, pk)
    _destrava(c, pk, phone)
    body = {"session": "s1", "target": "pc", "command": f"rm -r {tmp_path}/nao-existe"}   # decisão do usuário: só a digital ao abrir o app
    r = c.post("/terminal/run", json=body)
    assert r.status_code == 200 and "[saiu com código" in r.text


def test_terminal_bloqueado_nem_com_digital(api):
    c, pk, _, _ = api
    phone = _cadastra(c, pk)
    _destrava(c, pk, phone)
    r = c.post("/terminal/run", json={"session": "s1", "target": "pc", "command": "rm -rf /"})
    assert r.status_code == 400 and "barrado" in r.json()["detail"]


def test_terminal_gemini_exige_digital_e_devolve_so_texto(api, monkeypatch):
    c, pk, routes, _ = api
    phone = _cadastra(c, pk)

    async def fake_ask(prompt, session="*"):
        return {"resposta": "um loop repete", "tokens": 3}
    monkeypatch.setattr(routes.handoff, "ask", fake_ask)
    body = {"session": "s1", "prompt": "o que é um loop?"}
    assert c.post("/terminal/gemini", json=body).status_code == 403  # travada
    _destrava(c, pk, phone)
    r = c.post("/terminal/gemini", json=body)
    assert r.status_code == 200 and r.json()["resposta"] == "um loop repete"


# ---- digital nas ações sensíveis (needs_unlock) ----
def test_acao_sensivel_com_digital_cadastrada_so_roda_em_conversa_destravada(api, monkeypatch):
    import asyncio

    from app.services import tools as tools_mod
    c, pk, routes, _ = api
    monkeypatch.setattr(tools_mod, "unlocks", routes.unlocks)  # o mesmo cofre de sessões que a rota usa
    monkeypatch.setattr("app.core.passkey.passkeys", pk)
    monkeypatch.setattr(tools_mod, "gate_active", lambda: True)
    ran = []

    async def fake_handler(prompt):
        ran.append(prompt)
        return {"ok": True}
    reg = tools_mod.build_default_registry()
    tool = reg.get("abrir_gemini_no_terminal")
    assert tool.needs_unlock and reg.get("abrir_terminal").needs_unlock and reg.get("apagar_arquivo").needs_unlock
    assert not reg.get("notificar").needs_unlock
    object.__setattr__(tool, "handler", fake_handler)

    first = asyncio.run(reg.execute("abrir_gemini_no_terminal", {"prompt": "oi"}, "chat1"))
    assert first["needs_confirmation"]
    blocked = asyncio.run(reg.confirm("chat1"))                       # "confirmo" sem digital
    assert blocked["result"]["needs_unlock"] and ran == []
    assert reg.has_pending("chat1")                                   # continua pendente, nada foi consumido
    phone = _cadastra(c, pk)
    _destrava(c, pk, phone, "chat1")
    other = asyncio.run(reg.confirm("chat1", "outro-aparelho"))       # outro aparelho (sem digital nesta conversa) não aprova
    assert other["result"]["needs_unlock"] and ran == []
    done = asyncio.run(reg.confirm("chat1", "dev1"))
    assert done["result"]["ok"] and ran == ["oi"]


def test_aprovacao_pela_rota_pede_digital_e_depois_aprova(api, monkeypatch):
    from app.services import tools as tools_mod
    from app.services.agent import agent
    c, pk, routes, _ = api
    monkeypatch.setattr(tools_mod, "unlocks", routes.unlocks)
    monkeypatch.setattr(tools_mod, "gate_active", lambda: True)
    ran = []

    async def fake_handler(**kw):
        ran.append(kw)
        return {"ok": True}
    tool = agent._tools.get("apagar_arquivo")
    original = tool.handler
    object.__setattr__(tool, "handler", fake_handler)  # Tool é imutável; restaurado no fim para não vazar para outros testes
    from app.core.security import confirmations
    confirmations.request("chat2", "apagar_arquivo", {"nome": "x.txt"}, {})
    try:
        r = c.post("/approvals/chat2/approve")
        assert r.status_code == 403 and r.json()["needs"] == "unlock" and ran == []
        phone = _cadastra(c, pk)
        _destrava(c, pk, phone, "chat2")
        r = c.post("/approvals/chat2/approve")
        assert r.status_code == 200 and ran
    finally:
        object.__setattr__(tool, "handler", original)


def test_sem_digital_cadastrada_o_confirmo_continua_valendo(monkeypatch):
    from app.core import passkey
    assert passkey.gate_active() is False  # conftest: arquivo de digitais vazio => ninguém ficaria sem acesso


def test_aparelho_so_revoga_a_si_mesmo(api, monkeypatch):
    c, _, routes, who = api
    revoked = []
    monkeypatch.setattr(routes.device_auth, "revoke", lambda d: revoked.append(d) or True)
    assert c.post("/auth/devices/outro-aparelho/revoke").status_code == 403 and revoked == []
    assert c.post("/auth/devices/dev1/revoke").status_code == 200 and revoked == ["dev1"]
    who["id"] = None  # segredo local do PC / CLI: revoga qualquer um
    assert c.post("/auth/devices/outro-aparelho/revoke").status_code == 200


def test_outro_aparelho_nao_aprova_acao_que_exige_digital_de_conversa_destravada_por_um_terceiro(api, monkeypatch):
    from app.core.security import confirmations
    from app.services import tools as tools_mod
    from app.services.agent import agent
    c, pk, routes, who = api
    monkeypatch.setattr(tools_mod, "unlocks", routes.unlocks)
    monkeypatch.setattr(tools_mod, "gate_active", lambda: True)
    phone = _cadastra(c, pk)
    _destrava(c, pk, phone, "chat3")           # o aparelho dev1 destrava
    ran = []

    async def fake_handler(**kw):
        ran.append(kw)
        return {"ok": True}
    tool = agent._tools.get("apagar_arquivo")
    original = tool.handler
    object.__setattr__(tool, "handler", fake_handler)
    try:
        confirmations.request("chat3", "apagar_arquivo", {"nome": "x.txt"}, {})
        who["id"] = "tablet-sem-digital"       # outro aparelho tenta aprovar na mesma conversa
        r = c.post("/approvals/chat3/approve")
        assert r.status_code == 403 and ran == []
        who["id"] = "dev1"
        assert c.post("/approvals/chat3/approve").status_code == 200 and ran
    finally:
        object.__setattr__(tool, "handler", original)


def test_supervisao_ligada_avisa_nas_maquinas(api, monkeypatch):
    import asyncio

    from app.services.screen import screen
    c, _, routes, _ = api
    monkeypatch.setattr(routes.settings, "screen_notify", True)   # o conftest desliga; este teste confere o aviso com a função trocada
    sent = []

    async def fake_notify(device, text):
        sent.append((device, text))
    monkeypatch.setattr(routes.files, "notify", fake_notify)
    monkeypatch.setattr(screen, "enable", lambda minutes=None: {"ligado": True})
    monkeypatch.setattr(routes.device_auth, "devices", lambda: [{"id": "dev1", "name": "celular app"}])
    assert c.post("/screens/on", json={}).json() == {"ligado": True}
    asyncio.run(asyncio.sleep(0))
    assert {d for d, _ in sent} <= {"pc", "notebook"}


# ---- digital ao abrir o app (desbloqueio por aparelho) e aprovação automática ----
def test_desbloqueio_por_aparelho_herdado_por_conversas_novas_e_travado_ao_sair():
    t = [0.0]
    u = SessionUnlocks(idle=1800, maximum=28800, clock=lambda: t[0])
    assert u.attach("s2", "d1") is False                       # aparelho travado: nada herda
    u.unlock("s1", "d1")
    assert u.device_unlocked("d1") and not u.device_unlocked("d2")
    assert u.attach("s2", "d1") and u.is_unlocked("s2", "d1")  # conversa nova herda, sem nova digital
    assert not u.is_unlocked("s2", "d2")                       # outro aparelho continua de fora
    assert u.lock_device("d1") == 2 and not u.device_unlocked("d1") and not u.is_unlocked("s1", "d1")
    assert u.attach("s3", "d1") is False                       # app saiu da tela: precisa da digital de novo


def test_rotas_attach_e_lock_device(api):
    c, pk, routes, _ = api
    phone = _cadastra(c, pk)
    assert c.post("/passkey/attach", json={"session": "nova"}).json() == {"unlocked": False}   # travado: não herda
    _destrava(c, pk, phone, "s1")
    assert c.post("/passkey/attach", json={"session": "nova"}).json() == {"unlocked": True}
    assert c.get("/passkey/status?session=nova").json()["unlocked"] is True
    assert c.post("/passkey/lock-device").json() == {"locked": 2}
    assert c.get("/passkey/status?session=nova").json()["unlocked"] is False and c.get("/passkey/status?session=s1").json()["unlocked"] is False


def test_aprovacao_automatica_so_com_aparelho_destravado_e_comando_de_baixo_risco(api, monkeypatch):
    import asyncio

    from app.core.passkey import current_device
    from app.services import tools as tools_mod
    c, pk, routes, _ = api
    monkeypatch.setattr(tools_mod, "unlocks", routes.unlocks)
    monkeypatch.setattr(tools_mod, "gate_active", lambda: True)
    reg = tools_mod.build_default_registry()
    ran = []

    async def fake(**kw):
        ran.append(kw)
        return {"ok": True}
    originals = {n: reg.get(n).handler for n in ("executar_comando", "energia")}
    for n in originals:
        object.__setattr__(reg.get(n), "handler", fake)
    try:
        phone = _cadastra(c, pk)
        current_device.set("dev1")
        travado = asyncio.run(reg.execute("executar_comando", {"dispositivo": "pc", "comando": "ls -la"}, "auto1"))
        assert travado["needs_confirmation"] and ran == []                       # app travado: nada roda sozinho
        _destrava(c, pk, phone, "auto1")
        ok = asyncio.run(reg.execute("executar_comando", {"dispositivo": "pc", "comando": "ls -la"}, "auto1"))
        assert ok == {"ok": True} and len(ran) == 1                              # destravado + comando comum: roda direto, sem cartão
        monkeypatch.setattr(tools_mod.settings, "trust_unlocked_device", False)   # modo antigo: risco ainda pede confirmação
        risco = asyncio.run(reg.execute("executar_comando", {"dispositivo": "pc", "comando": "sudo systemctl restart jarvis"}, "auto1"))
        assert risco["needs_confirmation"] and len(ran) == 1                     # sudo continua pedindo confirmação
        energia = asyncio.run(reg.execute("energia", {"dispositivo": "notebook", "acao": "desligar"}, "auto1"))
        assert energia["needs_confirmation"] and len(ran) == 1                   # irreversível: só com "confirmo"
        done = asyncio.run(reg.confirm("auto1"))                                 # "confirmo" falado: o aparelho vem da conexão (contextvar)
        assert done["result"] == {"ok": True} and len(ran) == 2
        monkeypatch.setattr(tools_mod.settings, "trust_unlocked_device", True)    # padrão (2026-10-20): digital ao abrir vale para tudo
        assert asyncio.run(reg.execute("energia", {"dispositivo": "notebook", "acao": "desligar"}, "auto1")) == {"ok": True} and len(ran) == 3
        current_device.set("outro-aparelho")
        assert asyncio.run(reg.execute("executar_comando", {"dispositivo": "pc", "comando": "ls"}, "auto1"))["needs_confirmation"]   # outro aparelho não herda
    finally:
        for n, h in originals.items():
            object.__setattr__(reg.get(n), "handler", h)
        current_device.set(None)


# ---- /visao (sessão remota do Claude Code): mesma trava do terminal ----
def test_visao_exige_pareamento_e_digital(api):
    c, pk, _, who = api
    body = {"session": "s1"}
    who["id"] = None
    assert c.post("/visao/start", json=body).status_code == 403          # aparelho não pareado
    who["id"] = "dev1"
    r = c.post("/visao/start", json=body)
    assert r.status_code == 403 and "digital" in r.json()["detail"]      # pareado, mas conversa travada: nada é aberto
    assert c.post("/visao/send", json={**body, "text": "oi"}).status_code == 403
    assert c.post("/visao/approve", json={**body, "rid": "x", "allow": True}).status_code == 403
    assert c.get("/visao/events?session=s1&wait=0").status_code == 403
    assert c.get("/visao/list?session=s1").status_code == 403
    assert c.post("/visao/stop", json=body).status_code == 200            # parar nunca exige digital


# ---- 1º cadastro sem passo no PC (a digital/senha do próprio telefone é exigida pelo sistema) ----
def test_primeiro_cadastro_sem_codigo_e_o_segundo_exige_codigo_do_pc(tmp_path):
    clock = [1000.0]
    pk = Passkeys(path=str(tmp_path / "pk.json"), clock=lambda: clock[0], rp_id=RP, origin=ORIGIN)
    phone = FakePhone()
    pk.finish_registration(None, "novo", phone.register(pk.begin_registration(None, "novo", True, "celular app novo")))
    assert pk.has_credential("novo") and pk.credentials("novo")[0]["name"] == "celular app novo"
    with pytest.raises(PasskeyError, match="já tem digital"):
        pk.begin_registration(None, "novo")          # já cadastrado: outra digital só com código do PC
    assert not pk.has_credential("outro")             # o cadastro de um aparelho não vale para outro
    opts = pk.begin_registration(None, "outro")
    with pytest.raises(PasskeyError):
        pk.finish_registration(None, "novo", FakePhone().register(opts))   # o desafio do "outro" não serve a "novo"


def test_rota_cadastro_sem_codigo_ja_destrava_a_conversa(api):
    c, pk, routes, _ = api
    phone = FakePhone()
    opts = c.post("/passkey/register/begin", json={"platform": True}).json()
    r = c.post("/passkey/register/finish", json={"session": "s9", "credential": phone.register(opts)})
    assert r.status_code == 200 and r.json()["unlocked"] is True
    assert c.get("/passkey/status?session=s9", headers=PHONE_UA).json() == {"registered": True, "unlocked": True, "password": False}
    assert c.post("/passkey/register/begin", json={}).status_code == 400   # 2ª vez sem código do PC: recusado


# ---------------------------------------------------------------- computador: senha do Linux no lugar da digital


def _com_senha(monkeypatch, certa="correta"):
    from app.core import oslogin
    monkeypatch.setattr(oslogin.PasswordGate, "_check", staticmethod(lambda p: p == certa))
    monkeypatch.setattr(oslogin, "helper", lambda: "/usr/sbin/unix_chkpwd")
    oslogin.password_gate._state.clear()


def test_senha_do_linux_destrava_no_computador(api, monkeypatch):
    c, _, _, _ = api
    _com_senha(monkeypatch)
    assert c.get("/passkey/status?session=s1", headers=DESKTOP_UA).json()["password"] is True
    assert c.get("/passkey/status?session=s1", headers=PHONE_UA).json()["password"] is False
    r = c.post("/passkey/unlock/password", json={"session": "s1", "password": "errada"}, headers=DESKTOP_UA)
    assert r.status_code == 403 and "incorreta" in r.json()["detail"] and "errada" not in r.text.replace("incorreta", "")
    assert c.get("/passkey/status?session=s1", headers=DESKTOP_UA).json()["unlocked"] is False
    r = c.post("/passkey/unlock/password", json={"session": "s1", "password": "correta"}, headers=DESKTOP_UA)
    assert r.status_code == 200 and r.json()["unlocked"] is True
    assert c.get("/passkey/status?session=s1", headers=DESKTOP_UA).json()["unlocked"] is True


def test_celular_nao_usa_a_senha(api, monkeypatch):
    c, _, _, _ = api
    _com_senha(monkeypatch)
    r = c.post("/passkey/unlock/password", json={"session": "s1", "password": "correta"}, headers=PHONE_UA)
    assert r.status_code == 403 and "digital" in r.json()["detail"]


def test_senha_trava_apos_5_erros_e_nunca_vai_ao_log(api, monkeypatch, caplog):
    c, _, _, _ = api
    _com_senha(monkeypatch)
    for _ in range(5):
        c.post("/passkey/unlock/password", json={"session": "s1", "password": "segredo-errado"}, headers=DESKTOP_UA)
    r = c.post("/passkey/unlock/password", json={"session": "s1", "password": "correta"}, headers=DESKTOP_UA)
    assert r.status_code == 403 and "Aguarde" in r.json()["detail"]   # travado: nem a certa vale agora
    assert "segredo-errado" not in caplog.text
