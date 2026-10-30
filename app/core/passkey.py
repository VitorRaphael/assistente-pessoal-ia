"""Aprovação por digital/rosto (WebAuthn) — docs/Plano-Comandos-pelo-Telefone.md.

Separa o canal da aprovação do canal do pedido: quem só tem o token do aparelho não consegue aprovar uma ação crítica; é preciso
uma assinatura feita pela chave que fica DENTRO do telefone (desbloqueada por digital/rosto). O desafio assinado é
`sha256(nonce + aparelho + ação)`: o servidor o recalcula com a ação que ele mesmo guardou, então não dá para trocar o comando
depois da digital. Cada desafio é de uso único e vence em 60 s.
Limite: não protege de um programa que já roda como você no PC e pode ler/alterar `data/` (o arquivo guarda só chaves PÚBLICAS).
"""
import hashlib
import json
import secrets
import threading
import time
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import urlparse

from webauthn import (
    generate_authentication_options, generate_registration_options, options_to_json,
    verify_authentication_response, verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorAttachment, AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor, ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.core.config import settings
from app.core.jsonfile import write_json

CODE_TTL = 600.0       # código de cadastro (gerado no PC)
CHALLENGE_TTL = 60.0   # desafio de aprovação / de cadastro
MAX_TICKETS = 50       # desafios pendentes ao mesmo tempo (memória)
MAX_CODES = 5


class PasskeyError(Exception):
    """Recusa com motivo legível (código/desafio inválido, assinatura errada, sem cadastro...)."""


def action_digest(device_id: str, action: dict) -> str:
    return hashlib.sha256(json.dumps({"device": device_id, "action": action}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _h(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class Passkeys:
    def __init__(self, path: str | None = None, clock=time.time, rp_id: str | None = None, origin: str | None = None) -> None:
        self._path, self._clock = path, clock
        self._rp_id, self._origin = rp_id, origin
        self._lock = threading.RLock()
        self._tickets: dict[str, dict] = {}  # desafios em andamento (memória: somem se o serviço reiniciar)

    # ---- configuração ----
    @property
    def rp_id(self) -> str:
        return self._rp_id or (urlparse(settings.public_url).hostname or "localhost")

    @property
    def origin(self) -> str:
        if self._origin:
            return self._origin
        u = urlparse(settings.public_url)
        return f"{u.scheme}://{u.netloc}"

    # ---- arquivo ----
    def _file(self) -> Path:
        return Path(self._path or settings.passkey_path)

    def _load(self) -> dict:
        try:
            return json.loads(self._file().read_text())
        except (OSError, ValueError):
            return {"credentials": {}, "codes": {}}

    def _save(self, data: dict) -> None:
        write_json(self._file(), data)

    def _sweep(self) -> None:
        now = self._clock()
        self._tickets = {k: v for k, v in self._tickets.items() if v["exp"] > now}
        if len(self._tickets) >= MAX_TICKETS:
            raise PasskeyError("Desafios demais pendentes; espere um minuto.")

    # ---- consulta ----
    def credentials(self, device_id: str | None = None) -> list[dict]:
        out = []
        for cid, c in self._load()["credentials"].items():
            if device_id is None or c["device"] == device_id:
                out.append({"id": cid, "device": c["device"], "name": c["name"], "revoked": c.get("revoked", False)})
        return out

    def has_credential(self, device_id: str) -> bool:
        return any(not c["revoked"] for c in self.credentials(device_id))

    def revoke_device(self, device_id: str) -> int:
        with self._lock:
            data, n = self._load(), 0
            for c in data["credentials"].values():
                if c["device"] == device_id and not c.get("revoked"):
                    c["revoked"] = True
                    n += 1
            self._save(data)
            return n

    # ---- cadastro (o código nasce NO PC; vale para um aparelho já pareado) ----
    def create_registration_code(self, device_id: str, name: str) -> str:
        with self._lock:
            data, now = self._load(), self._clock()
            data["codes"] = {k: v for k, v in data["codes"].items() if v["exp"] > now}
            if len(data["codes"]) >= MAX_CODES:
                raise PasskeyError("Há códigos de cadastro pendentes demais; espere 10 minutos.")
            code = secrets.token_urlsafe(16)
            data["codes"][_h(code)] = {"device": device_id, "name": " ".join(str(name).split())[:40] or "aparelho", "exp": now + CODE_TTL}
            self._save(data)
            return code

    def begin_registration(self, code: str | None, device_id: str, platform: bool = True, name: str = "aparelho") -> dict:
        """Cadastro com código do PC (aparelho que já tem digital ganha outra) ou SEM código, só na primeira vez de um aparelho pareado
        (a digital/senha do próprio telefone é exigida pelo sistema: `user_verification=REQUIRED`). `platform=False`: PC sem leitor próprio."""
        with self._lock:
            if code:
                entry = self._load()["codes"].get(_h(code))
                if not entry or entry["exp"] <= self._clock() or entry["device"] != device_id:
                    raise PasskeyError("Código de cadastro inválido ou vencido.")
                key, who = "reg:" + _h(code), entry["name"]
            else:
                if self.has_credential(device_id):
                    raise PasskeyError("Este aparelho já tem digital; para cadastrar outra, gere um código no PC (scripts/parear.sh --digital).")
                key, who = "reg:self:" + device_id, " ".join(str(name).split())[:40] or "aparelho"
            self._sweep()
            sel = dict(user_verification=UserVerificationRequirement.REQUIRED, resident_key=ResidentKeyRequirement.DISCOURAGED)
            if platform:
                sel["authenticator_attachment"] = AuthenticatorAttachment.PLATFORM  # a digital/senha/padrão do próprio telefone, não chave USB
            opts = generate_registration_options(
                rp_id=self.rp_id, rp_name="Jarvis", user_name=who, user_id=device_id.encode(), user_display_name=who,
                authenticator_selection=AuthenticatorSelectionCriteria(**sel),
                exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(c["id"])) for c in self.credentials(device_id)],
            )
            self._tickets[key] = {"challenge": opts.challenge, "name": who, "exp": self._clock() + CHALLENGE_TTL}
            return json.loads(options_to_json(opts))

    def finish_registration(self, code: str | None, device_id: str, credential: dict) -> dict:
        with self._lock:
            data = self._load()
            key = "reg:" + (_h(code) if code else "self:" + device_id)
            ticket = self._tickets.pop(key, None)
            entry = data["codes"].get(_h(code)) if code else None
            if code and (not entry or entry["exp"] <= self._clock() or entry["device"] != device_id):
                raise PasskeyError("Cadastro expirado: gere outro código.")
            if not ticket or ticket["exp"] <= self._clock():
                raise PasskeyError("Cadastro expirado: tente de novo.")
            if not code and self.has_credential(device_id):
                raise PasskeyError("Este aparelho já tem digital.")
            try:
                v = verify_registration_response(credential=credential, expected_challenge=ticket["challenge"], expected_rp_id=self.rp_id,
                                                 expected_origin=self.origin, require_user_verification=True)
            except Exception as exc:
                raise PasskeyError(f"Cadastro recusado: {exc}") from exc
            cid = bytes_to_base64url(v.credential_id)
            data["credentials"][cid] = {"device": device_id, "name": ticket["name"], "public_key": bytes_to_base64url(v.credential_public_key),
                                        "sign_count": v.sign_count, "created": self._clock(), "revoked": False}
            if code:
                del data["codes"][_h(code)]  # uso único
            self._save(data)
            return {"id": cid, "device": device_id, "name": ticket["name"]}

    # ---- aprovação de uma ação ----
    def begin_assertion(self, device_id: str, action: dict) -> dict:
        """Devolve as opções para o navegador e um `ticket` (o servidor guarda desafio e hash da ação)."""
        with self._lock:
            creds = [c for c in self._load()["credentials"].items() if c[1]["device"] == device_id and not c[1].get("revoked")]
            if not creds:
                raise PasskeyError("Este aparelho não tem digital cadastrada.")
            self._sweep()
            nonce = secrets.token_bytes(16)
            digest = action_digest(device_id, action)
            challenge = hashlib.sha256(nonce + digest.encode()).digest()
            opts = generate_authentication_options(
                rp_id=self.rp_id, challenge=challenge, user_verification=UserVerificationRequirement.REQUIRED,
                allow_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(cid)) for cid, _ in creds])
            ticket = secrets.token_urlsafe(16)
            self._tickets["as:" + ticket] = {"challenge": challenge, "digest": digest, "device": device_id, "exp": self._clock() + CHALLENGE_TTL}
            return {"ticket": ticket, "options": json.loads(options_to_json(opts)), "expires_in": int(CHALLENGE_TTL)}

    def verify_assertion(self, ticket: str, device_id: str, action: dict, credential: dict) -> bool:
        """True só se a assinatura é de uma digital cadastrada DESTE aparelho sobre ESTA ação. O ticket é consumido de qualquer jeito."""
        with self._lock:
            t = self._tickets.pop("as:" + str(ticket), None)
            if not t or t["exp"] <= self._clock() or t["device"] != device_id:
                raise PasskeyError("Desafio expirado ou já usado: peça de novo.")
            if t["digest"] != action_digest(device_id, action):
                raise PasskeyError("A ação mudou depois do pedido de digital; nada foi executado.")
            data = self._load()
            cid = str((credential or {}).get("id", ""))
            c = data["credentials"].get(cid)
            if not c or c["device"] != device_id or c.get("revoked"):
                raise PasskeyError("Digital não reconhecida neste aparelho.")
            try:
                v = verify_authentication_response(
                    credential=credential, expected_challenge=t["challenge"], expected_rp_id=self.rp_id, expected_origin=self.origin,
                    credential_public_key=base64url_to_bytes(c["public_key"]), credential_current_sign_count=c["sign_count"],
                    require_user_verification=True)
            except Exception as exc:
                raise PasskeyError(f"Assinatura recusada: {exc}") from exc
            c["sign_count"] = v.new_sign_count
            self._save(data)
            return True


class SessionUnlocks:
    """Conversa destravada pela digital: vale enquanto houver uso (ociosidade) e até um teto absoluto; o Parar trava tudo.
    Em memória de propósito: reiniciar o Jarvis trava todas as sessões."""

    def __init__(self, idle: float = 28800.0, maximum: float = 28800.0, clock=time.monotonic) -> None:
        self.idle, self.maximum, self._clock = idle, maximum, clock
        self._items: dict[str, dict] = {}

    def unlock(self, session: str, device_id: str) -> None:
        now = self._clock()
        self._items[session] = {"device": device_id, "last": now, "start": now}

    def is_unlocked(self, session: str, device_id: str, touch: bool = True) -> bool:
        item, now = self._items.get(session), self._clock()
        if not item or item["device"] != device_id:
            return False
        if now - item["last"] > self.idle or now - item["start"] > self.maximum:
            del self._items[session]
            return False
        if touch:
            item["last"] = now
        return True

    def is_session_unlocked(self, session: str) -> bool:
        """Qualquer aparelho que destravou esta conversa (a quem ESCREVE o pedido não importa: a prova de presença já foi dada)."""
        item = self._items.get(session)
        return bool(item) and self.is_unlocked(session, item["device"], touch=True)

    def device_unlocked(self, device_id: str) -> bool:
        """O aparelho passou pela digital (ao abrir o app) e ainda vale (ociosidade/teto)?"""
        now = self._clock()
        return any(it["device"] == device_id and now - it["last"] <= self.idle and now - it["start"] <= self.maximum for it in self._items.values())

    def attach(self, session: str, device_id: str) -> bool:
        """Conversa nova/aberta num aparelho já destravado: herda o desbloqueio SEM nova digital. Aparelho travado: não faz nada."""
        if not self.device_unlocked(device_id):
            return False
        now = self._clock()
        start = min((it["start"] for it in self._items.values() if it["device"] == device_id), default=now)   # o teto conta desde a digital
        self._items[session] = {"device": device_id, "last": now, "start": start}
        return True

    def lock_device(self, device_id: str) -> int:
        """O app saiu da tela: trava todas as conversas deste aparelho."""
        gone = [s for s, it in self._items.items() if it["device"] == device_id]
        for s in gone:
            del self._items[s]
        return len(gone)

    def lock(self, session: str) -> bool:
        return self._items.pop(session, None) is not None

    def lock_all(self) -> int:
        n = len(self._items)
        self._items.clear()
        return n


def gate_active() -> bool:
    """A digital é exigida só se a política está ligada E já existe alguma digital cadastrada (senão ninguém conseguiria destravar)."""
    return settings.passkey_required and any(not c["revoked"] for c in passkeys.credentials())


def unlock_action(session: str) -> dict:
    """A ação que a digital assina: destravar ESTA conversa (o aparelho entra no hash)."""
    return {"type": "session_unlock", "session": str(session)}


passkeys = Passkeys()
unlocks = SessionUnlocks()
# Aparelho que fez o pedido atual (WebSocket/rota de chat): as ferramentas conferem o desbloqueio DELE, não de qualquer aparelho.
current_device: ContextVar[str | None] = ContextVar("jarvis_current_device", default=None)
