import pytest

from app.services.router import router
from tests.eval.frases import DIRETO, LLM, VARIACAO


def got(message):
    route = router.match(message)
    return (route.tool, route.arguments) if route and route.tool else None


@pytest.mark.parametrize("message,expected", DIRETO + VARIACAO)
def test_roteia_como_esperado(message, expected):
    assert got(message) == expected


@pytest.mark.parametrize("message", LLM)
def test_nao_roteia_falso_positivo(message):
    assert router.match(message) is None
