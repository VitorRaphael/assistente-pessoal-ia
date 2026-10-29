"""Trava por senha (ou PIN), no lugar da digital WebAuthn — pedido do usuário em 2026-10-29: o modelo tradicional serve ao celular e ao desktop.

Uma senha só, definida NO PC (`scripts/parear.sh --senha`), guardada como hash scrypt com sal. No celular, o campo de senha do app aceita o
preenchimento automático do aparelho (Samsung Pass / Google), que pede a digital do próprio celular. A aprovação de uma ação continua ligada
ao texto: o servidor guarda um ticket com `sha256(nonce + aparelho + ação)`, de uso único e 60 s; trocar o comando depois do pedido é recusado.
Tentativas erradas esperam cada vez mais (5 erros seguidos = 30 s, dobrando até 15 min).
Limite: não protege de um programa que já roda como você no PC e lê `data/`.
"""
import hashlib
import hmac
import json
import secrets
import threading
import time
from contextvars import ContextVar
from pathlib import Path

from app.core.config import settings
from app.core.jsonfile import write_json

CHALLENGE_TTL = 60.0   # desafio de aprovação
MAX_TICKETS = 50       # desafios pendentes ao mesmo tempo (memória)
MIN_LEN = 4            # PIN de 4 dígitos serve; senha maior é melhor
MAX_LEN = 128
FREE_TRIES = 5         # erros seguidos antes de a espera começar
BASE_WAIT, MAX_WAIT = 30.0, 900.0


class PasskeyError(Exception):
    """Recusa com motivo legível (senha errada, desafio inválido, sem senha definida...)."""


def action_digest(device_id: str, action: dict) -> str:
    return hashlib.sha256(json.dumps({"device": device_id, "action": action}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _scrypt(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32).hex()


class Passkeys:
    """Nome mantido (rotas e testes antigos): agora guarda a senha de desbloqueio em vez de chaves WebAuthn."""

    def __init__(self, path: str | None = None, clock=time.time, **_ignored) -> None:
        self._path, self._clock = path, clock
        self._lock = threading.RLock()
        self._tickets: dict[str, dict] = {}  # desafios em andamento (memória: somem se o serviço reiniciar)
        self._fails, self._blocked_until = 0, 0.0

    def _file(self) -> Path:
        return Path(self._path or settings.passkey_path)

    def _load(self) -> dict:
        try:
            return json.loads(self._file().read_text())
        except (OSError, ValueError):
            return {}

    # ---- senha (definida no PC) ----
    def has_password(self) -> bool:
        d = self._load()
        return bool(d.get("salt") and d.get("hash"))

    def set_password(self, password: str) -> None:
        if not isinstance(password, str) or not (MIN_LEN <= len(password) <= MAX_LEN):
            raise PasskeyError(f"A senha precisa ter de {MIN_LEN} a {MAX_LEN} caracteres.")
        with self._lock:
            salt = secrets.token_bytes(16)
            write_json(self._file(), {"salt": salt.hex(), "hash": _scrypt(password, salt), "created": self._clock()})
            self._fails, self._blocked_until = 0, 0.0

    def clear_password(self) -> None:
        with self._lock:
            write_json(self._file(), {})

    def check_password(self, password: str) -> bool:
        """True se a senha confere. Erros seguidos geram espera crescente (também recusa a certa durante a espera)."""
        with self._lock:
            now = self._clock()
            if self._blocked_until > now:
                raise PasskeyError(f"Muitas tentativas erradas. Espere {int(self._blocked_until - now) + 1} s.")
            d = self._load()
            ok = False
            if d.get("salt") and d.get("hash") and isinstance(password, str) and len(password) <= MAX_LEN:
                ok = hmac.compare_digest(_scrypt(password, bytes.fromhex(d["salt"])), d["hash"])
            if ok:
                self._fails = 0
                return True
            self._fails += 1
            if self._fails >= FREE_TRIES:
                self._blocked_until = now + min(MAX_WAIT, BASE_WAIT * 2 ** (self._fails - FREE_TRIES))
            return False

    # ---- consulta (o aparelho já foi autenticado pelo token; a senha vale para todos) ----
    def has_credential(self, device_id: str) -> bool:
        return self.has_password()

    def revoke_device(self, device_id: str) -> int:
        return 0   # a senha não é por aparelho; revogar o aparelho já corta o acesso

    def _sweep(self) -> None:
        now = self._clock()
        self._tickets = {k: v for k, v in self._tickets.items() if v["exp"] > now}
        if len(self._tickets) >= MAX_TICKETS:
            raise PasskeyError("Desafios demais pendentes; espere um minuto.")

    # ---- aprovação de uma ação ----
    def begin_assertion(self, device_id: str, action: dict) -> dict:
        """Devolve o `ticket` (o servidor guarda o hash da ação) e `options.kind == "password"` para o app pedir a senha."""
        with self._lock:
            if not self.has_password():
                raise PasskeyError("Ainda não há senha definida. No PC: scripts/parear.sh --senha")
            self._sweep()
            ticket = secrets.token_urlsafe(16)
            self._tickets["as:" + ticket] = {"digest": action_digest(device_id, action), "device": device_id, "exp": self._clock() + CHALLENGE_TTL}
            return {"ticket": ticket, "options": {"kind": "password"}, "expires_in": int(CHALLENGE_TTL)}

    def verify_assertion(self, ticket: str, device_id: str, action: dict, credential: dict) -> bool:
        """True só se a senha confere e o ticket é deste aparelho e desta ação. O ticket é consumido de qualquer jeito."""
        with self._lock:
            t = self._tickets.pop("as:" + str(ticket), None)
            if not t or t["exp"] <= self._clock() or t["device"] != device_id:
                raise PasskeyError("Desafio expirado ou já usado: peça de novo.")
            if t["digest"] != action_digest(device_id, action):
                raise PasskeyError("A ação mudou depois do pedido de senha; nada foi executado.")
            if not self.check_password(str((credential or {}).get("password", ""))):
                raise PasskeyError("Senha incorreta.")
            return True


class SessionUnlocks:
    """Conversa destravada pela senha: vale enquanto houver uso (ociosidade) e até um teto absoluto; o Parar trava tudo.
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
    """A senha é exigida só se a política está ligada E já existe uma senha definida (senão ninguém conseguiria destravar)."""
    return settings.passkey_required and passkeys.has_password()


def unlock_action(session: str) -> dict:
    """A ação que a senha confirma: destravar ESTA conversa (o aparelho entra no hash)."""
    return {"type": "session_unlock", "session": str(session)}


passkeys = Passkeys()
unlocks = SessionUnlocks()
# Aparelho que fez o pedido atual (WebSocket/rota de chat): as ferramentas conferem o desbloqueio DELE, não de qualquer aparelho.
current_device: ContextVar[str | None] = ContextVar("jarvis_current_device", default=None)
