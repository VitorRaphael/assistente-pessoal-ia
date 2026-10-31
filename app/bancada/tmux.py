"""Único ponto que fala com o tmux. Servidor próprio (`-L jarvis-bancada`): atalhos e opções nunca tocam o tmux do usuário."""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

SOCKET = "jarvis-bancada"
_SEP = "\x1f"   # separador de campos que nenhum título de painel usa
_CAMPOS = (
    "#{pane_id}", "#{@bancada_raia}", "#{pane_active}", "#{window_active}", "#{session_attached}",
    "#{pane_dead}", "#{pane_current_command}", "#{pane_start_command}", "#{pane_height}",
)


class TmuxError(RuntimeError):
    pass


@dataclass(frozen=True)
class Painel:
    id: str
    raia: str          # vazio = não é raia (o painel de controle, por exemplo)
    ativo: bool        # é o painel ativo da janela ativa
    cliente: bool      # alguém está com a sessão aberta
    morto: bool
    comando: str
    altura: int = 0    # linhas do painel (0 = desconhecida)

    @property
    def humano_olhando(self) -> bool:
        """O usuário pode estar digitando aqui: não escrevemos por cima."""
        return self.ativo and self.cliente


Runner = Callable[[Sequence[str]], str]


def _executar(args: Sequence[str]) -> str:
    try:
        r = subprocess.run(list(args), capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise TmuxError(f"tmux não respondeu: {e}") from e
    if r.returncode != 0:
        raise TmuxError(r.stderr.strip() or f"tmux falhou ({r.returncode})")
    return r.stdout


class Tmux:
    def __init__(self, socket: str = SOCKET, runner: Runner | None = None, pausa: float = 0.3) -> None:
        self.socket = socket
        self._runner = runner or _executar
        self._pausa = pausa

    def cmd(self, *args: str) -> str:
        return self._runner(["tmux", "-L", self.socket, *args])

    def disparar(self, *args: str) -> None:
        """Comando que fica aberto até alguém fechá-lo (popup): não espera, não tem limite de tempo."""
        try:
            subprocess.Popen(["tmux", "-L", self.socket, *args], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError as e:
            raise TmuxError(f"tmux não respondeu: {e}") from e

    def existe(self, sessao: str) -> bool:
        try:
            self.cmd("has-session", "-t", f"={sessao}")
        except TmuxError:
            return False
        return True

    def paineis(self, sessao: str) -> list[Painel]:
        saida = self.cmd("list-panes", "-s", "-t", f"={sessao}", "-F", _SEP.join(_CAMPOS))
        paineis = []
        for linha in saida.splitlines():
            c = linha.split(_SEP)
            if len(c) < len(_CAMPOS):
                continue
            paineis.append(Painel(
                id=c[0], raia=c[1], ativo=c[2] == "1" and c[3] == "1", cliente=c[4] not in ("", "0"),
                morto=c[5] == "1", comando=c[6], altura=int(c[8]) if c[8].isdigit() else 0,
            ))
        return paineis

    def tela(self, painel: str, historico: int = 0) -> str:
        """Texto do painel sem cores (`-J` junta linhas quebradas). `historico` = linhas de rolagem a incluir."""
        args = ["capture-pane", "-p", "-J", "-t", painel]
        if historico:
            args += ["-S", f"-{historico}"]
        return self.cmd(*args)

    def digitar(self, painel: str, linha: str) -> None:
        """Digita uma linha literal e só então Enter (TUIs como o Claude perdem o Enter se ele vier colado no texto)."""
        self.cmd("send-keys", "-t", painel, "-l", linha)
        time.sleep(self._pausa)
        self.cmd("send-keys", "-t", painel, "Enter")

    def opcao_painel(self, painel: str, nome: str, valor: str) -> None:
        self.cmd("set-option", "-p", "-t", painel, nome, valor)

    def alvo(self, sessao: str) -> str:
        """Id exato da sessão (`$3`). `set-option`/`set-hook` no tmux 3.6 não aceitam `=nome`, e o nome puro casa por prefixo."""
        for linha in self.cmd("list-sessions", "-F", f"#{{session_name}}{_SEP}#{{session_id}}").splitlines():
            nome, _, sid = linha.partition(_SEP)
            if nome == sessao:
                return sid
        raise TmuxError(f"sessão {sessao} não existe")

    def opcao_sessao(self, sessao: str, nome: str, valor: str) -> None:
        self.cmd("set-option", "-t", self.alvo(sessao), nome, valor)

    def ler_opcao_sessao(self, sessao: str, nome: str) -> str:
        try:
            return self.cmd("show-options", "-v", "-t", self.alvo(sessao), nome).strip()
        except TmuxError:
            return ""
