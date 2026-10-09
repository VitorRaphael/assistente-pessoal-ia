import asyncio

import pytest

from app.services.agent import claims_action, looks_like_action_request
from app.services.skills import media as media_mod
from app.services.skills.base import SkillError
from app.services.skills.media import MediaService, parse_metadata, parse_players, parse_status, spotify_search_url
from app.services.tools import build_default_registry

NAMES = "(['org.freedesktop.DBus', ':1.5', 'org.mpris.MediaPlayer2.firefox.instance_1_23', 'org.mpris.MediaPlayer2.spotify'],)"
META = ("(<{'mpris:trackid': <objectpath '/com/spotify/track/1'>, 'xesam:title': <'Tempo Perdido'>, "
        "'xesam:artist': <['Legião Urbana', 'Renato Russo']>, 'xesam:album': <\"Dois\">}>,)")


class FakeDBus(MediaService):
    """Troca só o transporte (`gdbus`): o resto da lógica roda de verdade."""

    def __init__(self, names=NAMES, statuses=None, meta=META):
        self.names, self.statuses, self.meta, self.calls = names, statuses or {}, meta, []

    async def _gdbus(self, *args):
        self.calls.append(args)
        dest, method = args[1], args[-1] if "Properties.Get" not in args else None
        if "ListNames" in args[-1]:
            return self.names
        if "Properties.Get" in " ".join(args):
            if args[-1] == "PlaybackStatus":
                return f"(<'{self.statuses.get(dest, 'Paused')}'>,)"
            return self.meta
        if self.statuses.get("fail"):
            raise SkillError("Falha no D-Bus: x")
        self.statuses[dest] = {"Pause": "Paused", "Play": "Playing", "PlayPause": "Playing"}.get(args[-1].split(".")[-1], "Playing")
        return "()"


def run(coro):
    return asyncio.run(coro)


def test_parsers():
    assert parse_players(NAMES) == ["org.mpris.MediaPlayer2.firefox.instance_1_23", "org.mpris.MediaPlayer2.spotify"]
    assert parse_status("(<'Playing'>,)") == "Playing"
    assert parse_metadata(META) == {"title": "Tempo Perdido", "artist": "Legião Urbana, Renato Russo", "album": "Dois"}


def test_metadata_com_apostrofo_e_aspas():
    out = "(<{'xesam:title': <\"Don't Stop\">, 'xesam:artist': <['Guns N\\' Roses']>}>,)"
    assert parse_metadata(out) == {"title": "Don't Stop", "artist": "Guns N' Roses"}


def test_prefere_quem_esta_tocando_senao_spotify():
    svc = FakeDBus(statuses={"org.mpris.MediaPlayer2.firefox.instance_1_23": "Playing"})
    assert run(svc.pick())[0].endswith("firefox.instance_1_23")
    assert run(FakeDBus().pick())[0].endswith(".spotify")


def test_controle_pausa_e_reporta_estado():
    svc = FakeDBus(statuses={"org.mpris.MediaPlayer2.spotify": "Playing"})
    res = run(svc.control("pause"))
    assert res == {"player": "spotify", "action": "Pause", "status": "Paused"}
    assert any(a[-1] == "org.mpris.MediaPlayer2.Player.Pause" for a in svc.calls)


def test_acao_invalida_e_sem_player():
    with pytest.raises(SkillError, match="Ação inválida"):
        run(FakeDBus().control("rm -rf"))
    with pytest.raises(SkillError, match="Nenhum player"):
        run(FakeDBus(names="(['org.freedesktop.DBus'],)").control("play"))


def test_now_playing():
    res = run(FakeDBus().now_playing())
    assert res["title"] == "Tempo Perdido" and res["player"] == "spotify" and res["status"] == "Paused"


def test_busca_do_spotify_codifica_a_consulta():
    assert spotify_search_url("Legião Urbana & co") == "https://open.spotify.com/search/Legi%C3%A3o%20Urbana%20%26%20co"
    with pytest.raises(SkillError):
        spotify_search_url("   ")


def test_registry_nunca_levanta(monkeypatch):
    fake = FakeDBus(statuses={"org.mpris.MediaPlayer2.spotify": "Playing"})
    monkeypatch.setattr("app.services.tools.media", fake)
    reg = build_default_registry()
    assert run(reg.execute("media_control", {"action": "pause"}))["status"] == "Paused"
    assert run(reg.execute("media_control", {"action": "explodir"}))["ok"] is False
    assert run(reg.execute("media_now_playing", {}))["title"] == "Tempo Perdido"


@pytest.mark.parametrize("msg", ["pausa a música", "próxima música", "toca uma playlist", "qual música está tocando", "volta a faixa", "procura Legião Urbana no spotify"])
def test_verificador_reconhece_pedidos_de_musica(msg):
    assert looks_like_action_request(msg)


@pytest.mark.parametrize("msg", ["o que é uma sinfonia?", "qual a capital da França", "obrigado"])
def test_verificador_ignora_conversa(msg):
    assert not looks_like_action_request(msg)


def test_claims_de_musica():
    assert claims_action("Pausei a música.")
