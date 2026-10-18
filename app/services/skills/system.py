"""Automação do sistema: abrir aplicativos e URLs no desktop onde o JARVIS roda.

Segurança: o LLM nunca fornece comandos. Aplicativos vêm de uma ALLOWLIST (nome -> executável) e URLs só
passam com esquema http/https. Nada é executado por shell (`shell=False`, argumentos em lista).
"""
import asyncio
import logging
import re
import shutil
import subprocess
from urllib.parse import urlparse

from app.core.config import settings
from app.services.skills.base import SkillError, graphical_env

log = logging.getLogger(__name__)

# nome canônico -> (executável, argumentos fixos). Adicione apps aqui; é a única porta de entrada.
APPS: dict[str, tuple[str, ...]] = {
    "navegador": ("firefox",),
    "arquivos": ("nautilus",),
    "editor de texto": ("gnome-text-editor",),
    "calculadora": ("gnome-calculator",),
}
# apelidos que o usuário/LLM costuma usar -> nome canônico
ALIASES: dict[str, str] = {
    "firefox": "navegador", "browser": "navegador", "internet": "navegador",
    "nautilus": "arquivos", "gerenciador de arquivos": "arquivos", "explorador de arquivos": "arquivos",
    "editor": "editor de texto", "bloco de notas": "editor de texto", "notas": "editor de texto",
    "calc": "calculadora",
}
BROWSERS = {"firefox": "firefox", "chrome": "google-chrome", "google-chrome": "google-chrome", "chromium": "chromium"}   # "padrao" não está aqui: usa o xdg-open
URL_OPENER = "xdg-open"  # abre no navegador padrão da sessão (Firefox)
ALLOWED_SCHEMES = {"http", "https"}
_SCHEME_PREFIX = re.compile(r"^[a-z][a-z0-9+.-]*:(?!\d)", re.I)  # "esquema:" (mas não "host:8080")


def _normalize(name: str) -> str:
    key = " ".join(str(name).lower().split())
    return ALIASES.get(key, key)


def validate_url(url: str) -> str:
    """Aceita só http(s) com host; devolve a URL limpa. Qualquer outra coisa (file:, javascript:...) é recusada."""
    url = str(url).strip()
    if "://" not in url:
        if _SCHEME_PREFIX.match(url):  # "javascript:...", "data:..." sem "//": nunca receber https:// na frente
            raise SkillError(f"URL não permitida: {url!r} (só http/https)")
        url = f"https://{url}"  # "gemini.google.com" -> https
    parsed = urlparse(url)
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.hostname or any(c.isspace() for c in url):
        raise SkillError(f"URL não permitida: {url!r} (só http/https)")
    return parsed.geturl()


class SystemService:
    def known_apps(self) -> list[str]:
        return sorted(APPS)

    def _spawn(self, argv: list[str]) -> None:
        """Dispara o processo desvinculado do JARVIS (sobrevive ao restart do serviço) e sem bloquear."""
        subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True, env=graphical_env(),
        )

    async def open_application(self, name: str) -> str:
        canonical = _normalize(name)
        argv = APPS.get(canonical)
        if argv is None:
            raise SkillError(f"Aplicativo não permitido: {name!r}. Disponíveis: {', '.join(self.known_apps())}")
        if shutil.which(argv[0]) is None:
            raise SkillError(f"O programa '{argv[0]}' não está instalado nesta máquina")
        try:
            await asyncio.to_thread(self._spawn, list(argv))
        except OSError as exc:
            raise SkillError(f"Não consegui abrir {canonical}: {exc}") from exc
        log.info("aplicativo aberto: %s", canonical)
        return canonical

    async def open_url(self, url: str, browser: str | None = None) -> str:
        clean = validate_url(url)
        exe = BROWSERS.get((browser or settings.browser_preferido or "padrao").lower().strip())
        argv = [exe, clean] if exe and shutil.which(exe) else [URL_OPENER, clean]   # sem o navegador pedido, cai no padrão da sessão
        if shutil.which(argv[0]) is None:
            raise SkillError(f"'{argv[0]}' não está instalado nesta máquina")
        try:
            await asyncio.to_thread(self._spawn, argv)
        except OSError as exc:
            raise SkillError(f"Não consegui abrir a URL: {exc}") from exc
        log.info("URL aberta: %s", clean)
        return clean


system = SystemService()
