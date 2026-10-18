"""Atalhos para sites de uso diário (YouTube, Gmail, Spotify, WhatsApp, LinkedIn...).

Segurança: o LLM só escolhe o NOME do atalho; a URL vem desta tabela (ou de `data/sites.json`, mantido pelo
usuário) e é validada como http(s). Nunca há URL livre vinda do modelo neste caminho.
No notebook, o script restrito tem a própria lista fixa de nomes (`open site <nome>`); sites só do JSON ficam no PC.
"""
import json
import logging
from pathlib import Path

from app.services.devices import SITES as CAP_SITES, devices
from app.core.config import settings
from app.services.skills.base import SkillError
from app.services.skills.system import system, validate_url
from app.services.text import normalize

log = logging.getLogger(__name__)

# nome canônico -> (URL, descrição para o usuário). Gmail: /u/0 = 1ª conta logada no navegador, /u/1 = 2ª.
SITES: dict[str, tuple[str, str]] = {
    "youtube": ("https://www.youtube.com/", "YouTube"),
    "youtube-renato-cariani": ("https://www.youtube.com/@renatocariani", "canal do Renato Cariani no YouTube"),
    "spotify": ("https://open.spotify.com/", "Spotify"),
    "gmail-1": ("https://mail.google.com/mail/u/0/", "Gmail da conta 1"),
    "gmail-2": ("https://mail.google.com/mail/u/1/", "Gmail da conta 2"),
    "whatsapp": ("https://web.whatsapp.com/", "WhatsApp Web"),
    "linkedin": ("https://www.linkedin.com/feed/", "LinkedIn"),
    "github": ("https://github.com/", "GitHub"),
    "gemini": ("https://gemini.google.com/", "Gemini"),
    "claude": ("https://claude.ai/", "Claude"),
}
# Nomes que o notebook (script restrito) conhece; precisa bater com `open site` em scripts/sexta-feira.
NOTEBOOK_SITES = frozenset(SITES)
USER_SITES = Path(__file__).resolve().parents[3] / "data" / "sites.json"  # {"nome": {"url": "https://...", "label": "..."}} — opcional


def load_sites(extra: Path | None = None) -> dict[str, tuple[str, str]]:
    """Atalhos embutidos + os do usuário. Entrada inválida no JSON é ignorada (com aviso), nunca derruba o Jarvis."""
    sites = dict(SITES)
    path = extra if extra is not None else USER_SITES
    try:
        raw = json.loads(path.read_text())
    except (OSError, ValueError):
        return sites
    if not isinstance(raw, dict):
        return sites
    for name, item in raw.items():
        try:
            key = normalize(name).replace(" ", "-")
            sites[key] = (validate_url(item["url"]), str(item.get("label") or key))
        except (KeyError, TypeError, SkillError) as exc:
            log.warning("atalho inválido em %s ignorado (%s): %r", path, exc, name)
    return sites


class SitesService:
    def names(self) -> list[str]:
        return sorted(load_sites())

    def resolve(self, name: str) -> tuple[str, tuple[str, str]]:
        key = normalize(name).replace(" ", "-").replace("_", "-")
        sites = load_sites()
        if key not in sites:
            raise SkillError(f"Site desconhecido: {name!r}. Disponíveis: {', '.join(sorted(sites))}")
        return key, sites[key]

    async def open(self, name: str, target: str = "pc", browser: str | None = None) -> dict:
        target = devices.target(target or "pc", CAP_SITES).id
        key, (url, label) = self.resolve(name)
        nav = (browser or settings.browser_preferido or "padrao").lower().strip()
        nav = {"google-chrome": "chrome", "padrão": "padrao", "default": "padrao"}.get(nav, nav)
        if nav not in ("firefox", "chrome", "padrao"):
            raise SkillError("Navegador inválido: use firefox, chrome ou padrao.")
        if target == "pc":
            await system.open_url(url, nav)
        else:
            if key not in NOTEBOOK_SITES:
                raise SkillError(f"{label} só está disponível no PC (o notebook só abre os atalhos fixos)")
            await devices.run(devices.get(target), "open", "site", key, nav)
        log.info("site aberto: %s em %s (%s)", key, target, nav)
        return {"site": key, "label": label, "target": target, "navegador": nav}


sites = SitesService()
