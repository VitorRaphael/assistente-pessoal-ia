"""Controle de mídia via MPRIS (padrão D-Bus do Linux), falando com o `gdbus` do sistema.

Funciona com qualquer player que exponha `org.mpris.MediaPlayer2.*`: app do Spotify, VLC, Rhythmbox e o próprio
Firefox quando toca mídia (inclusive o Spotify Web Player de conta grátis). Não precisa de conta, OAuth nem
dependências Python. Limite: MPRIS controla o que já está tocando/aberto; não busca músicas.
"""
import asyncio
import logging
import re
import shutil
from urllib.parse import quote

from app.services.skills.base import SkillError

log = logging.getLogger(__name__)

MPRIS_PREFIX = "org.mpris.MediaPlayer2."
OBJECT_PATH = "/org/mpris/MediaPlayer2"
PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
ACTIONS = {  # nome aceito -> método MPRIS
    "play": "Play", "pause": "Pause", "toggle": "PlayPause",
    "next": "Next", "previous": "Previous", "stop": "Stop",
}
TIMEOUT = 5.0
_STR = r"""(?:'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)")"""  # string GVariant entre aspas simples ou duplas


def _unescape(single: str | None, double: str | None) -> str:
    raw = single if single is not None else (double or "")
    return re.sub(r"\\(.)", r"\1", raw)


def parse_players(output: str) -> list[str]:
    return re.findall(rf"'({re.escape(MPRIS_PREFIX)}[^']+)'", output)


def parse_status(output: str) -> str:
    m = re.search(_STR, output)
    return _unescape(*m.groups()) if m else "Unknown"


def parse_metadata(output: str) -> dict:
    """Extrai título, artistas e álbum do dict GVariant devolvido pelo `gdbus` (`<{'xesam:title': <'..'>, ...}>`)."""
    meta: dict = {}
    m = re.search(rf"'xesam:title': <{_STR}>", output)
    if m:
        meta["title"] = _unescape(*m.groups())
    m = re.search(rf"'xesam:album': <{_STR}>", output)
    if m:
        meta["album"] = _unescape(*m.groups())
    m = re.search(r"'xesam:artist': <\[(.*?)\]>", output)
    if m:
        meta["artist"] = ", ".join(_unescape(a, b) for a, b in re.findall(_STR, m.group(1)))
    return meta


def friendly_name(bus_name: str) -> str:
    return bus_name.removeprefix(MPRIS_PREFIX).split(".instance")[0]


class MediaService:
    async def _gdbus(self, *args: str) -> str:
        if shutil.which("gdbus") is None:
            raise SkillError("'gdbus' não está instalado nesta máquina")
        proc = await asyncio.create_subprocess_exec(
            "gdbus", "call", "--session", *args,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), TIMEOUT)
        except TimeoutError:
            proc.kill()
            raise SkillError("O player não respondeu a tempo") from None
        if proc.returncode != 0:
            raise SkillError(f"Falha no D-Bus: {err.decode(errors='replace').strip()[:200]}")
        return out.decode(errors="replace")

    async def _prop(self, player: str, name: str) -> str:
        return await self._gdbus(
            "--dest", player, "--object-path", OBJECT_PATH,
            "--method", "org.freedesktop.DBus.Properties.Get", PLAYER_IFACE, name,
        )

    async def players(self) -> list[str]:
        out = await self._gdbus(
            "--dest", "org.freedesktop.DBus", "--object-path", "/org/freedesktop/DBus",
            "--method", "org.freedesktop.DBus.ListNames",
        )
        return parse_players(out)

    async def pick(self) -> tuple[str, str]:
        """Escolhe o player: o que está tocando; senão Spotify; senão o primeiro. Devolve (bus_name, status)."""
        names = await self.players()
        if not names:
            raise SkillError(
                "Nenhum player de mídia ativo. Abra o Spotify (app ou web player no navegador) e dê play uma vez."
            )
        statuses = {n: parse_status(await self._prop(n, "PlaybackStatus")) for n in names}
        playing = [n for n in names if statuses[n] == "Playing"]
        spotify = [n for n in names if "spotify" in n.lower()]
        chosen = (playing or spotify or names)[0]
        return chosen, statuses[chosen]

    async def control(self, action: str) -> dict:
        method = ACTIONS.get(str(action).lower().strip())
        if method is None:
            raise SkillError(f"Ação inválida: {action!r}. Use: {', '.join(ACTIONS)}")
        player, _ = await self.pick()
        await self._gdbus("--dest", player, "--object-path", OBJECT_PATH, "--method", f"{PLAYER_IFACE}.{method}")
        status = parse_status(await self._prop(player, "PlaybackStatus"))
        log.info("mídia: %s em %s -> %s", method, player, status)
        return {"player": friendly_name(player), "action": method, "status": status}

    async def now_playing(self) -> dict:
        player, status = await self.pick()
        meta = parse_metadata(await self._prop(player, "Metadata"))
        return {"player": friendly_name(player), "status": status, **meta}


def spotify_search_url(query: str) -> str:
    query = " ".join(str(query).split())
    if not query:
        raise SkillError("Diga o que procurar (música, artista ou playlist)")
    return f"https://open.spotify.com/search/{quote(query, safe='')}"


media = MediaService()
