"""Endereço do servidor JARVIS para os clientes (local ou remoto, ex.: um notebook na mesma rede).

Prioridade: `--url` > `--host`/`--port` > variáveis de ambiente > padrão local. Variáveis (só do cliente; não
confundir com `JARVIS_HOST`, o endereço de escuta do servidor):
    JARVIS_SERVER_URLS  candidatos em ordem de preferência, separados por vírgula (LAN, Tailscale...); o cliente usa o
                        primeiro que responder em /health (ex.: http://192.168.50.8:8000,https://jarvis-machine.tailXXXX.ts.net)
    JARVIS_SERVER_URL   URL completa ou só o host (ws://192.168.0.10:8000/ws, http://jarvis.local:8000, 192.168.0.10)
    JARVIS_SERVER_HOST  host/IP (alternativa mais simples)
    JARVIS_SERVER_PORT  porta (padrão 8000)
    JARVIS_CLIENT_TIMEOUT  segundos sem receber nada do servidor antes de desistir (padrão 120)
"""

import os
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import httpx

DEFAULT_PORT = 8000
DEFAULT_TIMEOUT = 120.0


class ServerAddressError(ValueError):
    """Endereço do servidor inválido."""


def normalize_base_url(value: str, port: int | None = None) -> str:
    """Aceita `ws://ip:8000/ws`, `http://host:8000`, `host`, `host:8000`, `[::1]` -> `http(s)://host:porta` (sem caminho)."""
    value = value.strip()
    if not value:
        raise ServerAddressError("endereço do servidor vazio")
    if "://" not in value:
        value = f"http://{value}"
    parts = urlsplit(value)
    scheme = {"ws": "http", "wss": "https", "http": "http", "https": "https"}.get(parts.scheme)
    if scheme is None:
        raise ServerAddressError(f"esquema não suportado: {parts.scheme!r} (use ws, wss, http ou https)")
    try:
        parsed_port = parts.port
    except ValueError:
        raise ServerAddressError(f"porta inválida em {value!r}") from None
    host = parts.hostname
    if not host:
        raise ServerAddressError(f"host ausente em {value!r}")
    if ":" in host:  # IPv6 literal
        host = f"[{host}]"
    # https/wss sem porta = 443 (ex.: `tailscale serve`); http/ws e host puro = porta do JARVIS (8000)
    final_port = port or parsed_port or (443 if scheme == "https" else DEFAULT_PORT)
    if not 1 <= final_port <= 65535:
        raise ServerAddressError(f"porta fora da faixa: {final_port}")
    return f"{scheme}://{host}:{final_port}"


def resolve_server_url(url: str | None = None, host: str | None = None, port: int | None = None, env=None) -> str:
    """URL base HTTP(S) do servidor, já validada. Os clientes WebSocket usam `to_ws_url`."""
    env = os.environ if env is None else env
    if url:
        return normalize_base_url(url, port)
    host = host or env.get("JARVIS_SERVER_HOST")
    if not host and env.get("JARVIS_SERVER_URL"):
        return normalize_base_url(env["JARVIS_SERVER_URL"], port)
    env_port = env.get("JARVIS_SERVER_PORT")
    try:
        port = port or (int(env_port) if env_port else None)
    except ValueError:
        raise ServerAddressError(f"JARVIS_SERVER_PORT inválida: {env_port!r}") from None
    return normalize_base_url(host or "127.0.0.1", port)


def to_ws_url(base_url: str) -> str:
    return base_url.replace("https://", "wss://", 1).replace("http://", "ws://", 1)


def resolve_timeout(value: float | None = None, env=None) -> float:
    env = os.environ if env is None else env
    if value is None and env.get("JARVIS_CLIENT_TIMEOUT"):
        try:
            value = float(env["JARVIS_CLIENT_TIMEOUT"])
        except ValueError:
            raise ServerAddressError(f"JARVIS_CLIENT_TIMEOUT inválido: {env['JARVIS_CLIENT_TIMEOUT']!r}") from None
    value = DEFAULT_TIMEOUT if value is None else value
    if value <= 0:
        raise ServerAddressError("o timeout deve ser maior que zero")
    return value


def resolve_server_urls(urls: list[str] | None = None, hosts: list[str] | None = None, port: int | None = None, env=None) -> list[str]:
    """Candidatos em ordem de preferência (sem repetições). Um só candidato = comportamento de `resolve_server_url`."""
    env = os.environ if env is None else env
    raw = list(urls or []) + list(hosts or [])
    if not raw and env.get("JARVIS_SERVER_URLS"):
        raw = [x for x in re.split(r"[,\s]+", env["JARVIS_SERVER_URLS"]) if x]
    if not raw:
        return [resolve_server_url(None, None, port, env)]
    return list(dict.fromkeys(normalize_base_url(r, port) for r in raw))


def probe_health(base_url: str, timeout: float = 2.0) -> bool:
    """True se `base_url` responde ao /health como um JARVIS."""
    try:
        r = httpx.get(f"{base_url}/health", timeout=timeout)
        return r.status_code == 200 and r.json().get("status") == "ok"
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def pick_server(candidates: list[str], probe=probe_health, timeout: float = 2.0) -> str | None:
    """Sonda todos em paralelo e devolve o primeiro, na ordem de preferência, que responde; `None` se nenhum."""
    if len(candidates) == 1:
        return candidates[0] if probe(candidates[0], timeout) else None
    with ThreadPoolExecutor(max_workers=len(candidates)) as pool:
        alive = list(pool.map(lambda u: probe(u, timeout), candidates))
    return next((u for u, ok in zip(candidates, alive) if ok), None)
