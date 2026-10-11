"""Cores em português -> RGB, sem passar pelo LLM.

O modelo local chuta o RGB ("azul claro" saiu ciano); esta tabela é determinística e testável. Os valores já
levam em conta que LED RGB lava as cores: o laranja precisa de pouco verde, senão vira amarelo.
"""
import re

from app.services.text import normalize

COLORS: dict[str, tuple[int, int, int]] = {
    "vermelho": (255, 0, 0), "vermelha": (255, 0, 0),
    "verde": (0, 255, 0),
    "azul": (0, 0, 255),
    "amarelo": (255, 200, 0), "amarela": (255, 200, 0),
    "laranja": (255, 70, 0),
    "roxo": (128, 0, 255), "roxa": (128, 0, 255),
    "violeta": (138, 43, 226),
    "lilas": (180, 120, 255),
    "rosa": (255, 40, 140),
    "magenta": (255, 0, 255),
    "ciano": (0, 255, 255),
    "turquesa": (0, 255, 170),
    "branco": (255, 255, 255), "branca": (255, 255, 255),
    "dourado": (255, 140, 0), "dourada": (255, 140, 0),
    "vinho": (128, 0, 32),
    "marrom": (110, 40, 0),
    "bege": (255, 190, 120),
    "salmao": (255, 80, 60),
    "azul claro": (60, 160, 255), "azul clara": (60, 160, 255), "celeste": (60, 160, 255),
    "azul escuro": (0, 0, 120), "azul escura": (0, 0, 120), "azul marinho": (0, 0, 90),
    "verde claro": (110, 255, 110), "verde clara": (110, 255, 110),
    "verde escuro": (0, 110, 0), "verde escura": (0, 110, 0),
    "verde limao": (150, 255, 0),
    "vermelho escuro": (120, 0, 0), "vermelha escura": (120, 0, 0),
    "rosa claro": (255, 150, 200), "rosa choque": (255, 0, 120),
    "roxo claro": (170, 110, 255), "roxo escuro": (60, 0, 110),
}
_HEX = re.compile(r"#?\b([0-9a-f]{6})\b")
_RGB = re.compile(r"\brgb\s*\(?\s*(\d{1,3})\s*[, ]\s*(\d{1,3})\s*[, ]\s*(\d{1,3})\s*\)?")
_NAMES = sorted(COLORS, key=len, reverse=True)  # "azul claro" antes de "azul"
_LIGHTER = re.compile(r"\b(clarinh[oa]|bem clar[oa]|mais clar[oa])\b")
_DARKER = re.compile(r"\b(escurinh[oa]|bem escur[oa]|mais escur[oa])\b")


def parse_color(text: str) -> tuple[tuple[int, int, int], str] | None:
    """Acha uma cor no texto: nome (com claro/escuro), `#rrggbb` ou `rgb(r,g,b)`. Devolve ((r,g,b), rótulo) ou None."""
    norm = normalize(text)
    if m := _RGB.search(norm):
        rgb = tuple(int(g) for g in m.groups())
        if all(0 <= c <= 255 for c in rgb):
            return rgb, f"rgb({rgb[0]},{rgb[1]},{rgb[2]})"
    if m := _HEX.search(norm):
        h = m.group(1)
        # só aceita hexadecimal que tenha letra ou '#', para "123456" solto não virar cor sem querer
        if "#" in norm or any(c in "abcdef" for c in h):
            return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)), f"#{h}"
    for name in _NAMES:
        if re.search(rf"\b{name}\b", norm):
            rgb = COLORS[name]
            if _LIGHTER.search(norm) and " claro" not in name and " clara" not in name:
                rgb = tuple(min(255, int(c + (255 - c) * 0.45)) for c in rgb)
            elif _DARKER.search(norm) and " escur" not in name:
                rgb = tuple(int(c * 0.5) for c in rgb)
            return rgb, name
    return None
