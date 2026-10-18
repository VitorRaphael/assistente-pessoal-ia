"""Camada de segurança do Jarvis: níveis de permissão, auditoria, confirmação e token opcional da API.

Princípios:
- O LLM nunca é a autoridade: quem decide se uma ferramenta roda é a política em código (`Tier`).
- Tudo o que roda fica registrado (auditoria), com segredos mascarados.
- Ação sensível exige confirmação explícita do usuário, em outro turno, e expira.
"""
import hmac
import json
import logging
import re
import secrets
import threading
import time
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from app.core.config import settings

log = logging.getLogger(__name__)


class Tier(str, Enum):
    READ = "read"            # só consulta (status, listar): livre
    ACTION = "action"        # muda algo reversível e do dia a dia (cor, abrir site, Sexta Feira): livre, registrado
    SENSITIVE = "sensitive"  # difícil de desfazer ou que expõe dados (apagar/escrever arquivo, comando): pede confirmação


_SECRET_KEY = re.compile(r"token|senha|password|passwd|secret|chave|key|authorization|cookie", re.I)
_SECRET_IN_TEXT = re.compile(r"(?i)\b(token|access_token|api[_-]?key|key|secret|password|senha|bearer)\b[=:\s]+[^\s&\"']+")
_MAX_VALUE = 200


def redact(value, key: str = ""):
    """Copia os argumentos para o log: mascara segredos e corta textos longos (nada de dump de arquivo no log)."""
    if _SECRET_KEY.search(key):
        return "***"
    if isinstance(value, str):
        value = _SECRET_IN_TEXT.sub(r"\1=***", value)  # "?token=abc", "Bearer xyz" dentro de URLs e textos
    if isinstance(value, dict):
        return {str(k): redact(v, str(k)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v, key) for v in value[:20]]
    if isinstance(value, str) and len(value) > _MAX_VALUE:
        return value[:_MAX_VALUE] + f"…(+{len(value) - _MAX_VALUE})"
    return value


class AuditLog:
    """JSONL append-only. Rotaciona para `.1` ao passar do limite (guarda uma geração). Falha de I/O nunca derruba a ação."""

    def __init__(self, path: str | None = None, max_bytes: int | None = None) -> None:
        self._path = path
        self._max = max_bytes
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        return Path(self._path or settings.audit_path)

    def record(self, **fields) -> None:
        entry = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **{k: redact(v, k) for k, v in fields.items()}}
        line = json.dumps(entry, ensure_ascii=False, default=str) + "\n"
        try:
            with self._lock:
                path = self.path
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.exists() and path.stat().st_size + len(line) > (self._max or settings.audit_max_bytes):
                    path.replace(path.with_suffix(path.suffix + ".1"))
                fresh = not path.exists()
                with path.open("a", encoding="utf-8") as f:
                    f.write(line)
                if fresh:
                    path.chmod(0o600)  # os argumentos das ações são privados
        except OSError:
            log.exception("não consegui gravar a auditoria")

    def tail(self, n: int = 20) -> list[dict]:
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()[-n:]
        except OSError:
            return []
        out = []
        for line in lines:
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
        return out


@dataclass
class Pending:
    tool: str
    arguments: dict
    expires: float
    info: dict | None = None  # explicação para a tela de aprovação (montada em código, nunca pelo LLM)


class Confirmations:
    """Ações sensíveis aguardando o "confirmo" do usuário, por sessão. Uma por sessão; expira; consumida ao usar."""

    def __init__(self, ttl: float | None = None, clock=time.monotonic) -> None:
        self._ttl = ttl
        self._clock = clock
        self._items: dict[str, Pending] = {}

    def pending(self, session: str) -> bool:
        item = self._items.get(session)
        return item is not None and item.expires >= self._clock()

    def request(self, session: str, tool: str, arguments: dict, info: dict | None = None) -> None:
        ttl = self._ttl if self._ttl is not None else settings.confirm_ttl_seconds
        now = self._clock()
        self._items = {k: v for k, v in self._items.items() if v.expires >= now}  # descarta as vencidas
        self._items[session] = Pending(tool, dict(arguments), self._clock() + ttl, info)

    def listing(self) -> list[dict]:
        """Pedidos pendentes de todas as sessões, para a tela de aprovação. Argumentos já mascarados."""
        now = self._clock()
        return [{"session": k, "tool": v.tool, "arguments": redact(v.arguments), "info": v.info or {},
                 "seconds_left": max(0, round(v.expires - now))}
                for k, v in self._items.items() if v.expires >= now]

    def cancel_all(self) -> int:
        n = len(self._items)
        self._items.clear()
        return n

    def peek(self, session: str) -> Pending | None:
        item = self._items.get(session)
        return item if item is not None and item.expires >= self._clock() else None

    def take(self, session: str) -> Pending | None:
        item = self._items.pop(session, None)
        if item is None or item.expires < self._clock():
            return None
        return item

    def cancel(self, session: str) -> bool:
        return self._items.pop(session, None) is not None


def token_required() -> bool:
    return bool(settings.api_token) or settings.auth_enforce


def token_valid(candidate: str | None) -> bool:
    """Aceita: o token fixo (JARVIS_API_TOKEN), o segredo local dos scripts do PC ou o token de acesso de um aparelho pareado
    (vence todo dia às 04:00). Sem nenhum exigido, tudo é aceito (fase de pareamento)."""
    if not token_required():
        return True
    if not candidate:
        return False
    # em bytes: compare_digest levanta TypeError com str não-ASCII (cabeçalho "X-Jarvis-Token: é" viraria erro 500)
    if settings.api_token and hmac.compare_digest(str(candidate).encode(), settings.api_token.encode()):
        return True
    from app.core.deviceauth import device_auth  # import tardio: deviceauth lê as settings
    return device_auth.local_valid(candidate) or device_auth.verify_token(candidate) is not None


def extract_token(headers, query_token: str | None = None) -> str | None:
    auth = headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return headers.get("x-jarvis-token") or query_token


def new_token() -> str:
    return secrets.token_urlsafe(32)


audit = AuditLog()
confirmations = Confirmations()
