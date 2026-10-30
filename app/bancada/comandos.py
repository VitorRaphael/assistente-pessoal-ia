"""Comandos curtos digitados no painel (uma letra + argumentos). Mesma lógica dos atalhos C-b."""

from __future__ import annotations

from .config import ConfigError
from .mesa import Mesa, MesaError

AJUDA = ("d <texto> desvio · m <raia> <texto> mensagem · b <de> <para> [nota] bastão · "
         "t <objetivo> [|| critério] tarefa · n <raia> [bash] nova · r <raia> reiniciar · f <raia> foco · "
         "l liberar retidas · q sair")


def executar(mesa: Mesa, linha: str) -> str:
    """Executa e devolve uma linha de resultado para o painel. Erro esperado vira texto, nunca exceção."""
    linha = linha.strip()
    if not linha:
        return ""
    cmd, _, resto = linha.partition(" ")
    cmd, resto = cmd.lower(), resto.strip()
    try:
        return _executar(mesa, cmd, resto)
    except (MesaError, ConfigError, ValueError) as e:
        return f"✖ {e}"


def _executar(mesa: Mesa, cmd: str, resto: str) -> str:
    b = mesa.b
    if cmd in ("?", "h", "ajuda"):
        return AJUDA
    if cmd in ("d", "desvio"):
        m = mesa.desvio(resto)
        return f"⚑ desvio para {b.raia(m.para).titulo}: {_situacao(m.estado)}"
    if cmd in ("m", "msg", "enviar"):
        para, _, texto = resto.partition(" ")
        if not texto.strip():
            raise MesaError("uso: m <raia> <texto>")
        m = mesa.enviar(para, texto)
        return f"✉ para {b.raia(m.para).titulo}: {_situacao(m.estado)}"
    if cmd in ("b", "bastao", "passar"):
        partes = resto.split(" ", 2)
        if len(partes) < 2:
            raise MesaError("uso: b <de> <para> [nota]")
        m = mesa.passar(partes[0], partes[1], partes[2] if len(partes) > 2 else "")
        return f"⇄ bastão {b.raia(partes[0]).titulo} → {b.raia(m.para).titulo}: {_situacao(m.estado)}"
    if cmd in ("t", "tarefa"):
        objetivo, _, criterio = resto.partition("||")
        enviadas = mesa.tarefa(objetivo, criterio)
        return f"◎ tarefa criada (.bancada/TAREFA.md); largada para {', '.join(b.raia(m.para).titulo for m in enviadas) or 'ninguém'}"
    if cmd in ("n", "nova"):
        raia, _, programa = resto.partition(" ")
        mesa.nova(raia, programa.strip())
        return f"＋ novo terminal na raia {b.raia(raia).titulo}"
    if cmd in ("r", "reiniciar"):
        mesa.reiniciar(resto)
        return f"↻ raia {b.raia(resto).titulo} reiniciada"
    if cmd in ("f", "foco"):
        mesa.foco(resto)
        return ""
    if cmd in ("l", "liberar"):
        n = mesa.liberar(resto)
        return f"liberadas {n} mensagens" if n else "nenhuma mensagem retida"
    if cmd in ("q", "sair"):
        mesa.t.cmd("detach-client", "-s", f"={mesa.sessao}")
        return ""
    raise MesaError(f"comando desconhecido: {cmd} (? para ajuda)")


def _situacao(estado: str) -> str:
    return {"entregue": "entregue", "retida": "retida (limite por hora)"}.get(estado, "na fila, entra quando a raia estiver pronta")
