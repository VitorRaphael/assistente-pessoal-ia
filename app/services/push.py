"""Aviso no celular com o app fechado (Web Push / VAPID): "sua resposta está pronta" e "há uma ação esperando você".

Privacidade: o aviso passa pelo serviço de push do navegador (Google/Mozilla...), então o texto é SEMPRE genérico, nunca o conteúdo da
resposta, do comando ou do pedido. Só aparelhos pareados se inscrevem. Sem inscrição, nada é enviado. Falha de envio nunca derruba nada.
"""
import asyncio
import base64
import json
import logging
import os
import time
from pathlib import Path
from urllib.parse import urlparse

from app.core.config import settings

log = logging.getLogger(__name__)

POLL_FRESH = 6.0        # o app aberto consulta /approvals a cada 2 s: sem consulta recente = app fechado ou em segundo plano
DONE_GRACE = 3.0        # espera um pouco antes de avisar "pronta": o app pode reconectar na hora
PUSH_HOSTS = (".googleapis.com", ".push.services.mozilla.com", ".push.apple.com", ".notify.windows.com", "web.push.apple.com")
MIN_GAP = 10.0          # no máximo um aviso do mesmo tipo a cada 10 s


def _b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


class PushService:
    def __init__(self, sender=None, clock=time.monotonic) -> None:
        self._sender = sender or self._webpush
        self._clock = clock
        self._last_poll = 0.0
        self._last_sent: dict[str, float] = {}
        self._tasks: set[asyncio.Task] = set()

    # ---- chaves e inscrições ----
    def _vapid_file(self) -> Path:
        path = Path(settings.push_vapid_path)
        if not path.exists():
            from py_vapid import Vapid
            path.parent.mkdir(parents=True, exist_ok=True)
            v = Vapid()
            v.generate_keys()
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as f:
                f.write(v.private_pem())
        return path

    def public_key(self) -> str:
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        from py_vapid import Vapid
        v = Vapid.from_file(str(self._vapid_file()))
        return _b64url(v.public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))

    def _load(self) -> dict:
        try:
            return json.loads(Path(settings.push_subs_path).read_text())
        except (OSError, ValueError):
            return {}

    def _save(self, data: dict) -> None:
        path = Path(settings.push_subs_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        tmp.replace(path)

    def subscribe(self, device_id: str, sub: dict) -> None:
        keys = sub.get("keys") or {}
        host = (urlparse(str(sub.get("endpoint", ""))).hostname or "").lower()
        if not str(sub.get("endpoint", "")).startswith("https://") or not host.endswith(PUSH_HOSTS) or not keys.get("p256dh") or not keys.get("auth"):
            raise ValueError("Inscrição inválida.")  # só serviços de push conhecidos: evita usar o PC para chamar a rede interna (SSRF)
        data = self._load()
        data[device_id] = {"endpoint": sub["endpoint"], "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]}, "ts": time.time()}
        self._save(data)

    def unsubscribe(self, device_id: str) -> bool:
        data = self._load()
        gone = data.pop(device_id, None) is not None
        self._save(data)
        return gone

    def subscribed(self, device_id: str) -> bool:
        return device_id in self._load()

    # ---- envio ----
    def _webpush(self, sub: dict, payload: str) -> None:
        from pywebpush import webpush
        webpush(subscription_info=sub, data=payload, vapid_private_key=str(self._vapid_file()),
                vapid_claims={"sub": settings.public_url}, ttl=600)

    async def send(self, kind: str, title: str, body: str, only: str | None = None) -> int:
        """Envia a todos os aparelhos inscritos (ou a um). Devolve quantos receberam. Inscrição morta (404/410) é removida."""
        if not settings.push_enabled:
            return 0
        now = self._clock()
        if now - self._last_sent.get(kind, -1e9) < MIN_GAP:
            return 0
        self._last_sent[kind] = now
        payload = json.dumps({"title": title, "body": body, "kind": kind})
        sent = 0
        for device, sub in list(self._load().items()):
            if only and device != only:
                continue
            try:
                await asyncio.to_thread(self._sender, {"endpoint": sub["endpoint"], "keys": sub["keys"]}, payload)
                sent += 1
            except Exception as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status in (404, 410):
                    self.unsubscribe(device)
                log.warning("push falhou para %s: %s", device, type(exc).__name__)
        return sent

    # ---- gatilhos ----
    def touch(self) -> None:
        """O app aberto consultou /approvals agora."""
        self._last_poll = self._clock()

    def app_is_open(self) -> bool:
        return self._clock() - self._last_poll < POLL_FRESH

    def _spawn(self, coro) -> None:
        try:
            task = asyncio.get_running_loop().create_task(coro)
        except RuntimeError:
            coro.close()
            return
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def approval_pending(self) -> None:
        """Uma ação sensível ficou esperando: avisa se o app não está aberto."""
        async def go():
            await asyncio.sleep(DONE_GRACE)
            if not self.app_is_open():
                await self.send("approval", "Jarvis", "Há uma ação esperando a sua aprovação.")
        self._spawn(go())

    def answer_ready(self, watchers) -> None:
        """Resposta terminou: avisa se ninguém estava assistindo (`watchers()` = quantas conexões acompanham o pedido)."""
        async def go():
            await asyncio.sleep(DONE_GRACE)
            if watchers() == 0 and not self.app_is_open():
                await self.send("answer", "Jarvis", "Sua resposta está pronta.")
        self._spawn(go())


push = PushService()
