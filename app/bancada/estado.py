"""Estado de cada raia lido da tela, com padrões medidos ao vivo (claude 2.1.288 e agy 1.4.10, 2026-10-30).

Ordem importa: o pedido de permissão do agy aparece com o rodapé ainda dizendo "esc to cancel",
então "precisa de você" é conferido antes de "trabalhando". Só as últimas linhas da tela contam,
para um texto antigo da conversa não disparar nada.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

TRABALHANDO = "trabalhando"
PRONTO = "pronto"
PERMISSAO = "permissão"
CONFIANCA = "confiar na pasta"
COTA = "sem cota"
PERGUNTA = "pergunta"   # menu de escolha aberto (ex.: AskUserQuestion): um Enter alheio responderia por você
PARADO = "parado"

PRECISA_DE_VOCE = frozenset({PERMISSAO, CONFIANCA, COTA, PERGUNTA, PARADO})
ICONE = {TRABALHANDO: "⟳", PRONTO: "●", PERMISSAO: "⚠", CONFIANCA: "⚠", COTA: "⛔", PERGUNTA: "?", PARADO: "✖"}
_LINHAS = 16   # só o rodapé: texto antigo da conversa não dispara estado (lição do Herdr/bosun e do CAO #68)


@dataclass(frozen=True)
class Perfil:
    nome: str
    trabalhando: re.Pattern | None = None   # None = sem marcador; tela mudando conta como trabalho
    permissao: re.Pattern | None = None
    confianca: re.Pattern | None = None
    cota: re.Pattern | None = None
    pergunta: re.Pattern | None = None


def _r(padrao: str) -> re.Pattern:
    return re.compile(padrao, re.I)


PERFIS = {
    "claude": Perfil(
        "claude",
        # o rodapé sai cortado em raia estreita ("esc to interrup…"); a linha de progresso "Verbo… (2s ·" também vale
        trabalhando=_r(r"esc to interr|…\s*\(\d+(m \d+)?s\b"),
        permissao=_r(r"do you want to (proceed|create|make|edit|run|allow|fetch|delete|write)|❯ 1\. yes|would you like to proceed"),
        confianca=_r(r"yes, i trust this folder|is this a project you created or one\s+you trust"),
        cota=_r(r"usage limit reached|you've hit your (usage )?limit|limit reached ∙ resets|out of extra usage"),
        pergunta=_r(r"enter to select|↑/↓ to navigate|esc to cancel"),
    ),
    "agy": Perfil(
        "agy",
        trabalhando=_r(r"esc to cancel"),
        permissao=_r(r"requesting permission for|run this command\?|allow (access to this url|calling this tool|this (action|edit))\?|yes, (run|allow)"),
        confianca=_r(r"do you trust the contents of this project|yes, i trust this folder"),
        cota=_r(r"quota (exceeded|exhausted)|resource[_ ]exhausted|rate limit(ed)? reached|out of (ai )?credits"),
        pergunta=_r(r"↑/↓ navigate"),
    ),
}
PERFIS["gemini"] = PERFIS["agy"]
PERFIS["shell"] = Perfil("shell")


# Aviso de consumo do Claude no rodapé ("You've used 94% of your session limit · resets 9:20pm"), medido 2026-10-30.
_COTA_USADA = re.compile(r"used (\d{1,3})% of your (session|weekly|week|5-hour|opus)[\w ]*? limit", re.I)


def cota_usada(tela: str) -> tuple[int, str] | None:
    """(porcentagem, janela) quando a CLI mostra quanto da cota já foi; senão None. A conta é a mesma em todas as raias do Claude."""
    achados = list(_COTA_USADA.finditer("\n".join(tela.splitlines()[-_LINHAS:])))
    if not achados:
        return None
    m = achados[-1]
    return min(int(m.group(1)), 100), m.group(2).lower()


def perfil(cli: str) -> Perfil:
    return PERFIS.get(cli, PERFIS["shell"])


def ler(tela: str, p: Perfil, mudou: bool = False, morto: bool = False) -> str:
    if morto:
        return PARADO
    fim = "\n".join([linha for linha in tela.splitlines() if linha.strip()][-_LINHAS:])
    for padrao, estado in ((p.confianca, CONFIANCA), (p.permissao, PERMISSAO), (p.cota, COTA), (p.pergunta, PERGUNTA)):
        if padrao is not None and padrao.search(fim):
            return estado
    if p.trabalhando is not None:
        return TRABALHANDO if p.trabalhando.search(fim) else PRONTO
    return TRABALHANDO if mudou else PRONTO
