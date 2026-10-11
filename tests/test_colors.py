import pytest

from app.services.colors import parse_color


@pytest.mark.parametrize("text,rgb", [
    ("deixa a ram vermelha", (255, 0, 0)),
    ("azul claro", (60, 160, 255)),       # antes o LLM devolvia ciano
    ("AZUL ESCURO", (0, 0, 120)),
    ("verde limão", (150, 255, 0)),
    ("#ff00aa", (255, 0, 170)),
    ("rgb(10, 20, 30)", (10, 20, 30)),
    ("laranja", (255, 70, 0)),
])
def test_cores_conhecidas(text, rgb):
    assert parse_color(text)[0] == rgb


def test_modificador_clarinho_clareia_e_escurinho_escurece():
    base = parse_color("verde")[0]
    assert parse_color("verde clarinho")[0][0] > base[0]
    assert sum(parse_color("vermelho escurinho")[0]) < sum(parse_color("vermelho")[0])


@pytest.mark.parametrize("text", ["bom dia", "senha 123456", "rgb(300,0,0)", ""])
def test_sem_cor(text):
    assert parse_color(text) is None


def test_todas_as_cores_da_tabela_sao_validas():
    from app.services.colors import COLORS
    assert all(len(c) == 3 and all(0 <= v <= 255 for v in c) for c in COLORS.values())
