"""Texto que sai de um terminal é dado de fora: tira sequências de controle e segredos antes de ir a outra IA."""

from __future__ import annotations

import re

# CSI (cores, cursor), OSC (título, área de transferência OSC 52, links) e escapes soltos.
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]")
_CONTROLE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
# Invisíveis que escondem texto de quem lê (largura zero, inversão bidi, "tag characters").
_INVISIVEIS = re.compile("[​-‏‪-‮⁠-⁤⁦-⁩﻿\U000e0000-\U000e007f]")
_SEGREDOS = [
    re.compile(r"(?i)\b(token|access_token|api[_-]?key|secret|password|senha|bearer|authorization)\b(\s*[=:]\s*|\s+)[^\s&\"']+"),
    re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{16,}"),   # Anthropic / OpenAI
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}"),            # Google
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),        # GitHub
    re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),      # Slack
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
]


def _mascara(m: re.Match) -> str:
    return f"{m.group(1)}{m.group(2)}***" if m.re is _SEGREDOS[0] else "***"


def limpar(texto: str, limite: int = 20_000) -> str:
    """Sem escapes de terminal, sem caracteres de controle (exceto quebra de linha e tab), segredos mascarados."""
    texto = _ANSI.sub("", texto)
    texto = _CONTROLE.sub("", texto.replace("\r\n", "\n").replace("\r", "\n"))
    texto = _INVISIVEIS.sub("", texto)
    for padrao in _SEGREDOS:
        texto = padrao.sub(_mascara, texto)
    if len(texto) > limite:
        texto = "…(início cortado)\n" + texto[-limite:]
    return texto


def uma_linha(texto: str, limite: int = 300) -> str:
    """Uma linha só, para digitar num terminal: quebra de linha num prompt de TUI enviaria a mensagem pela metade."""
    texto = " ".join(limpar(texto, limite * 4).split())
    return texto if len(texto) <= limite else texto[: limite - 1] + "…"


def sem_linhas_vazias_no_fim(tela: str) -> str:
    return "\n".join(tela.rstrip().splitlines())
