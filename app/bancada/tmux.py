"""Único ponto que fala com o tmux. Servidor próprio (`-L jarvis-bancada`): atalhos e opções nunca tocam o tmux do usuário."""

from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

SOCKET = "jarvis-bancada"
_SEP = "\x1f"   # separador de campos que nenhum título de painel usa
_CAMPOS = (
    "#{pane_id}", "#{@bancada_raia}", "#{pane_active}", "#{window_active}", "#{session_attached}",
    "#{pane_dead}", "#{pane_current_command}", "#{pane_start_command}", "#{pane_height}", "#{@bancada_interno}", "#{pane_top}",
)
LANE = "lane"   # nome da sessão dentro do tmux interno de cada raia: as abas da raia são as janelas dela
_OPCOES_INTERNAS = frozenset({"@bancada_nome", "@bancada_rotulo", "@bancada_nivel"})   # o título/cor da raia vive na barra de abas dela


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
    topo: int = 0      # linha em que o painel começa (raias da mesma fileira têm o mesmo topo)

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
        self.interno: dict[str, str] = {}   # painel externo -> socket do tmux interno (as abas) daquela raia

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

    def _dentro(self, painel: str) -> "Tmux | None":
        sock = self.interno.get(painel)
        return Tmux(socket=sock, runner=self._runner, pausa=self._pausa) if sock else None

    def _esperar_interno(self, dentro: "Tmux") -> None:
        """O tmux interno sobe junto com o painel, um instante depois: espera ele existir (até ~3 s)."""
        for _ in range(30):
            try:
                dentro.cmd("has-session", "-t", f"={LANE}")
                return
            except TmuxError:
                time.sleep(0.1)

    def paineis(self, sessao: str) -> list[Painel]:
        saida = self.cmd("list-panes", "-s", "-t", f"={sessao}", "-F", _SEP.join(_CAMPOS))
        paineis = []
        for linha in saida.splitlines():
            c = linha.split(_SEP)
            if len(c) < len(_CAMPOS):
                continue
            morto = c[5] == "1"
            if c[9]:
                self.interno[c[0]] = c[9]
                try:   # a raia só "morreu" quando o programa da aba 1 saiu (o painel externo é só a janela do tmux interno)
                    morto = morto or self._dentro(c[0]).cmd("display-message", "-p", "-t", f"={LANE}:1", "#{pane_dead}").strip() == "1"
                except TmuxError:
                    morto = True
            paineis.append(Painel(
                id=c[0], raia=c[1], ativo=c[2] == "1" and c[3] == "1", cliente=c[4] not in ("", "0"),
                morto=morto, comando=c[6], altura=int(c[8]) if c[8].isdigit() else 0,
                topo=int(c[10]) if c[10].isdigit() else 0,
            ))
        return paineis

    def tela(self, painel: str, historico: int = 0) -> str:
        """Texto do painel sem cores (`-J` junta linhas quebradas). `historico` = linhas de rolagem a incluir.
        Numa raia, é sempre a aba 1 (a principal), mesmo que você esteja olhando outra aba."""
        dentro = self._dentro(painel)
        args = ["capture-pane", "-p", "-J", "-t", f"={LANE}:1" if dentro else painel]
        if historico:
            args += ["-S", f"-{historico}"]
        return (dentro or self).cmd(*args)

    def tela_ativa(self, painel: str, historico: int = 0) -> str:
        """Igual a `tela`, mas da aba que o usuário está vendo agora (usada pelo desvio)."""
        dentro = self._dentro(painel)
        args = ["capture-pane", "-p", "-J", "-t", f"={LANE}:" if dentro else painel]
        if historico:
            args += ["-S", f"-{historico}"]
        return (dentro or self).cmd(*args)

    def digitar(self, painel: str, linha: str) -> None:
        """Digita uma linha literal e só então Enter (TUIs como o Claude perdem o Enter se ele vier colado no texto).
        Numa raia, vai para a aba 1, nunca para a aba que você está usando."""
        dentro = self._dentro(painel)
        alvo, quem = (f"={LANE}:1", dentro) if dentro else (painel, self)
        quem.cmd("send-keys", "-t", alvo, "-l", linha)
        time.sleep(self._pausa)
        quem.cmd("send-keys", "-t", alvo, "Enter")

    def opcao_painel(self, painel: str, nome: str, valor: str) -> None:
        dentro = self._dentro(painel)
        if dentro and nome in _OPCOES_INTERNAS:
            self._esperar_interno(dentro)
            dentro.cmd("set-option", "-g", nome, valor)
            return
        self.cmd("set-option", "-p", "-t", painel, nome, valor)

    # ---- abas da raia (janelas do tmux interno)
    def abas(self, painel: str) -> list[tuple[int, str, bool]]:
        """(índice, tela, morta) das abas 2, 3... da raia; a aba 1 é a principal e já é lida por `tela`."""
        dentro = self._dentro(painel)
        if not dentro:
            return []
        try:
            saida = dentro.cmd("list-windows", "-t", f"={LANE}", "-F", f"#{{window_index}}{_SEP}#{{pane_dead}}")
        except TmuxError:
            return []
        abas = []
        for linha in saida.splitlines():
            idx, _, morta = linha.partition(_SEP)
            if idx.isdigit() and int(idx) != 1:
                try:
                    abas.append((int(idx), dentro.cmd("capture-pane", "-p", "-J", "-t", f"={LANE}:{idx}"), morta == "1"))
                except TmuxError:
                    continue
        return abas

    def marcar_aba(self, painel: str, indice: int, texto: str) -> None:
        dentro = self._dentro(painel)
        if dentro:
            dentro.cmd("set-option", "-w", "-t", f"={LANE}:{indice}", "@aba_estado", texto)

    def trocar_aba(self, painel: str, ref: str) -> None:
        """`+` próxima, `-` anterior, ou o número da aba (mesmo efeito de clicar nos números do topo da raia)."""
        dentro = self._dentro(painel)
        if not dentro:
            raise TmuxError("esta raia não tem abas")
        if ref in ("+", "-"):
            dentro.cmd("next-window" if ref == "+" else "previous-window", "-t", f"={LANE}")
        else:
            dentro.cmd("select-window", "-t", f"={LANE}:{ref}")

    def nova_aba(self, painel: str, pasta: str, comando: str) -> str:
        dentro = self._dentro(painel)
        if not dentro:
            raise TmuxError("esta raia não tem abas")
        return dentro.cmd("new-window", "-t", f"={LANE}:", "-c", pasta, "-P", "-F", "#{window_index}", comando).strip()

    def reiniciar_principal(self, painel: str, pasta: str, comando: str) -> None:
        dentro = self._dentro(painel)
        if not dentro:
            raise TmuxError("esta raia não tem abas")
        dentro.cmd("respawn-window", "-k", "-t", f"={LANE}:1", "-c", pasta, comando)

    def matar_internos(self) -> None:
        """Encerra o tmux interno de todas as raias (cada raia tem um servidor próprio, `jarvis-lane-*`)."""
        base = Path(os.environ.get("TMUX_TMPDIR", "/tmp")) / f"tmux-{os.getuid()}"
        for sock in base.glob("jarvis-lane-*"):
            try:
                self.cmd_em(sock.name, "kill-server")
            except TmuxError:
                pass
        self.interno.clear()

    def cmd_em(self, socket: str, *args: str) -> str:
        return self._runner(["tmux", "-L", socket, *args])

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
