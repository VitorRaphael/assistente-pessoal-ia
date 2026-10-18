"""Acesso por aparelho (docs/Seguranca-Acesso.md): pareamento uma vez, credencial própria e token que vence todo dia às 04:00.

- Pareamento: o PC gera um código de uso único (10 min). O aparelho o troca por uma credencial própria (`device_id` + segredo).
- Token de acesso: `v1.<device_id>.<validade>.<assinatura>`, assinado com uma chave do servidor. Vence na próxima 04:00; o aparelho
  pede outro SOZINHO com o segredo, e o segredo também troca a cada renovação (o antigo vale só até o novo ser usado).
- Segredo já gasto que reaparece = aparelho revogado (sinal de cópia): a conta é refeita no pareamento.
- Revogação por aparelho. Arquivos em `data/` com permissão 0600. Nada disto protege de um programa que roda como você no PC e
  lê esses arquivos: é uma camada a mais, não a única.
"""
import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timedelta
from pathlib import Path

from app.core.config import settings

CODE_TTL = 600.0
MAX_CODES = 5
MAX_FAILS = 5          # tentativas erradas por janela
FAIL_WINDOW = 60.0
MAX_TOKEN_AGE = 26 * 3600.0  # validade máxima aceita de um token de acesso (a rotação diária sorteia de 1 h a 25 h)


class AuthLocked(Exception):
    """Muitas tentativas erradas seguidas: espere um minuto."""


def _h(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def next_rotation(now: float, hour: int | None = None) -> float:
    """Próxima 04:00 (hora local) com pelo menos 1 h pela frente, para o token nunca nascer quase vencido."""
    hour = settings.auth_rotation_hour if hour is None else hour
    dt = datetime.fromtimestamp(now).astimezone()
    target = dt.replace(hour=hour, minute=0, second=0, microsecond=0)
    while target <= dt + timedelta(hours=1):
        target += timedelta(days=1)
    return target.timestamp()


class DeviceAuth:
    def __init__(self, path: str | None = None, key_path: str | None = None, local_path: str | None = None, clock=time.time) -> None:
        self._path, self._key_path, self._local_path, self._clock = path, key_path, local_path, clock
        self._lock = threading.RLock()
        self._fails: dict[str, deque[float]] = {}
        self._key: bytes | None = None

    # ---- arquivos ----
    def _file(self, attr: str, default: str) -> Path:
        return Path(getattr(self, attr) or default)

    @staticmethod
    def _secret_file(path: Path, make) -> str:
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(make())
        return path.read_text().strip()

    @property
    def key(self) -> bytes:
        if self._key is None:
            self._key = bytes.fromhex(self._secret_file(self._file("_key_path", settings.auth_key_path), lambda: secrets.token_hex(32)))
        return self._key

    def local_token(self) -> str:
        """Segredo dos scripts que rodam NO PC (reiniciar_jarvis.sh etc.): arquivo 0600, nunca sai do PC."""
        return self._secret_file(self._file("_local_path", settings.auth_local_token_path), lambda: secrets.token_urlsafe(32))

    def _load(self) -> dict:
        path = self._file("_path", settings.auth_devices_path)
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return {"devices": {}, "codes": {}}

    def _save(self, data: dict) -> None:
        path = self._file("_path", settings.auth_devices_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, ensure_ascii=False)
        tmp.replace(path)

    # ---- pareamento ----
    def create_pairing_code(self, name: str) -> str:
        with self._lock:
            data, now = self._load(), self._clock()
            data["codes"] = {k: v for k, v in data["codes"].items() if v["exp"] > now}
            if len(data["codes"]) >= MAX_CODES:
                raise ValueError("Já há códigos de pareamento pendentes demais; espere 10 minutos.")
            code = secrets.token_urlsafe(16)
            data["codes"][_h(code)] = {"name": " ".join(str(name).split())[:40] or "aparelho", "exp": now + CODE_TTL}
            self._save(data)
            return code

    def _bucket(self, key: str) -> deque:
        q = self._fails.setdefault(key, deque())
        now = self._clock()
        while q and now - q[0] > FAIL_WINDOW:
            q.popleft()
        return q

    def _check_locked(self, key: str) -> None:
        # contadores separados (pareamento; cada aparelho; "desconhecido"): quem chuta não bloqueia a renovação dos seus aparelhos
        if len(self._bucket(key)) >= MAX_FAILS:
            raise AuthLocked("Muitas tentativas erradas. Espere um minuto.")

    def _fail(self, key: str) -> None:
        self._bucket(key).append(self._clock())

    def pair(self, code: str) -> dict | None:
        """Troca o código de uso único por uma credencial de aparelho. None se o código não vale."""
        with self._lock:
            self._check_locked("pair")
            data, now = self._load(), self._clock()
            entry = data["codes"].pop(_h(str(code)), None)
            if entry is None or entry["exp"] < now:
                self._fail("pair")
                self._save(data)
                return None
            device_id, secret = secrets.token_hex(6), secrets.token_urlsafe(32)
            data["devices"][device_id] = {"name": entry["name"], "created": now, "last_seen": now, "revoked": False,
                                          "cur": _h(secret), "prev": None, "olds": []}
            self._save(data)
            return {"device_id": device_id, "name": entry["name"], "secret": secret, **self.issue_token(device_id)}

    # ---- renovação ----
    def refresh(self, device_id: str, secret: str) -> dict | None:
        """Aparelho renova sozinho: devolve token novo + segredo novo. None se inválido/revogado."""
        with self._lock:
            data, now = self._load(), self._clock()
            dev = data["devices"].get(str(device_id))
            key = f"dev:{device_id}" if dev is not None else "dev:desconhecido"
            self._check_locked(key)
            if dev is None or dev["revoked"]:
                self._fail(key)
                return None
            h = _h(str(secret))
            olds = dev.setdefault("olds", [])
            if any(hmac.compare_digest(h, o) for o in olds):  # segredo já gasto e superado: cópia antiga em uso
                dev["revoked"] = True
                self._save(data)
                return None
            if hmac.compare_digest(h, dev["cur"]):            # o aparelho provou ter o segredo mais novo: o anterior fica gasto
                if dev["prev"]:
                    olds.append(dev["prev"])
                dev["prev"] = h
            elif dev["prev"] and hmac.compare_digest(h, dev["prev"]):
                olds.append(dev["cur"])                        # resposta perdida (ou cópia): o "novo" nunca usado fica gasto;
            else:                                              # se alguém o apresentar depois, houve duas cópias: revoga
                self._fail(key)
                return None
            dev["olds"] = olds[-8:]
            new_secret = secrets.token_urlsafe(32)
            dev.update(cur=_h(new_secret), last_seen=now)
            self._save(data)
            return {"device_id": str(device_id), "secret": new_secret, **self.issue_token(str(device_id))}

    # ---- token de acesso ----
    def _sign(self, device_id: str, exp: int) -> str:
        return hmac.new(self.key, f"{device_id}.{exp}".encode(), hashlib.sha256).hexdigest()[:40]

    def issue_token(self, device_id: str) -> dict:
        exp = int(next_rotation(self._clock()))
        return {"token": f"v1.{device_id}.{exp}.{self._sign(device_id, exp)}", "expires_at": exp}

    def verify_token(self, token: str | None) -> str | None:
        """device_id se o token é válido (assinatura, validade, aparelho não revogado)."""
        parts = str(token or "").split(".")
        if len(parts) != 4 or parts[0] != "v1" or not parts[2].isdigit():
            return None
        _, device_id, exp, sig = parts
        now = self._clock()
        # teto: a próxima rotação fica a no máximo ~25 h; token "eterno" forjado com uma chave vazada nunca vale
        if not (now <= int(exp) <= now + MAX_TOKEN_AGE) or not hmac.compare_digest(sig, self._sign(device_id, int(exp))):
            return None
        dev = self._load()["devices"].get(device_id)
        return device_id if dev and not dev["revoked"] else None

    def local_valid(self, candidate: str | None) -> bool:
        return bool(candidate) and hmac.compare_digest(str(candidate).encode(), self.local_token().encode())

    # ---- gestão ----
    def devices(self) -> list[dict]:
        with self._lock:
            return [{"id": i, "name": d["name"], "created": d["created"], "last_seen": d["last_seen"], "revoked": d["revoked"]}
                    for i, d in self._load()["devices"].items()]

    def revoke(self, device_id: str) -> bool:
        with self._lock:
            data = self._load()
            dev = data["devices"].get(str(device_id))
            if dev is None:
                return False
            dev["revoked"] = True
            self._save(data)
            return True


device_auth = DeviceAuth()
