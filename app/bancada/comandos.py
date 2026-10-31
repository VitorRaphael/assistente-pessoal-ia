"""Comandos curtos digitados no painel (uma letra + argumentos). Mesma lógica dos atalhos C-b."""

from __future__ import annotations

from .config import ConfigError
from .mesa import Mesa, MesaError

AJUDA = ("d <texto> desvio · m <raia> <texto> mensagem · b <de> <para> [nota] bastão · "
         "t <objetivo> [|| critério] tarefa · n <raia> [bash] nova · r <raia> reiniciar · f <raia> foco · "
         "l liberar retidas · q sair")

GUIA = """COMO USAR A MESA DE TRABALHO

A ideia: cada raia tem UMA missão, para você não perder o foco.
  1 Conversar (só lê)   pesquisa e conversa para achar o que a raia Trabalhar precisa saber
  2 Trabalhar (escreve) a única raia que altera os arquivos do projeto
  3 Erros     (escreve) recebe os erros laterais, sem tirar você da raia Trabalhar
  4 Conferir  (só lê)   confere o que a raia Trabalhar fez

ATALHOS (aperte Ctrl+b, solte, e depois a tecla)
  d  Desvio: manda um erro para a raia Erros, com o fim da tela de onde você está
  t  Tarefa: define objetivo e critério; Conversar e Trabalhar começam, Conferir entra depois
  m  Mensagem para uma raia
  b  Bastão: passa o trabalho de uma IA para outra (ex.: a cota de uma acabou)
  e  Entrega as mensagens que ficaram na fila
  n  Nova aba na raia onde você está (ou clique em ＋ aba no topo da raia)
  Clique nos números (1, 2, 3) no topo de cada raia para trocar de aba; a tela não é dividida
  >  próxima aba  ·  <  aba anterior (teclado)
  1-4  vai para a raia   ·   z  zoom na raia   ·   ?  esta ajuda

CORES DA BORDA
  verde = pronta · amarelo = trabalhando · vermelho = precisa de você · azul = sem estado

DICAS
  - Um erro lateral? Use o Desvio e continue onde estava; o resultado volta como mensagem.
  - A tarefa só fica pronta quando a raia Conferir disser que está.
  - Se uma raia pedir permissão, você decide: a mesa nunca aprova sozinha.
  - Cota do Claude acima de 80% aparece na borda; passe o bastão para a raia do agy.
  - Para encerrar tudo, rode: bancada fechar (fechar só a janela mantém as raias vivas).
"""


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
