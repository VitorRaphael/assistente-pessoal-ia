"""Painel de controle da bancada (Textual): o topo da tela, acima das raias. Fundo preto, uma faixa compacta.

O vigia roda aqui (uma volta por segundo, em thread). Fechar o painel não para nenhuma raia.
"""

from __future__ import annotations

import time

from textual.app import App, ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Input, Static

from . import estado as est
from .comandos import executar
from .mesa import Mesa, MesaError, Situacao
from .uso import curto
from .vigia import resumir

_NIVEL = {est.TRABALHANDO: "trabalhando", est.PRONTO: "pronto"}


def _tempo(segundos: float) -> str:
    s = int(max(0, segundos))
    return f"{s}s" if s < 60 else f"{s // 60}min" if s < 3600 else f"{s // 3600}h{(s % 3600) // 60:02d}"


class Cartao(Static):
    def mostrar(self, s: Situacao, agora: float) -> None:
        r = s.raia
        cor = {"alerta": "#ff5f5f", "trabalhando": "#ffd75f", "pronto": "#87d787"}.get(self._nivel(s), "#6c6c6c")
        fila = f"  [#5fafff]✉ {s.pendentes}[/]" if s.pendentes else ""
        retida = f"  [#ff5f5f]⏸ {s.retidas}[/]" if s.retidas else ""
        olho = " [#5fafff]◂ você[/]" if s.olhando else ""
        tokens = ""
        if s.tokens:
            tokens = f"  [#6c6c6c]↑{curto(s.tokens['entrada'])} ↓{curto(s.tokens['saida'])}[/]"
        if s.cota and s.cota[0] >= 80:
            tokens += f"  [#ff5f5f]⛽ {s.cota[0]}%[/]"
        linha3 = s.resumo or ("só leitura" if not r.pode_editar else "escreve no projeto")
        self.update(
            f"[bold #5fafff]{r.icone} {s.numero}[/] [bold]{r.titulo}[/] [#6c6c6c]{r.cli}[/]{olho}\n"
            f"[{cor}]{est.ICONE.get(s.estado, '·')} {s.estado}[/] [#6c6c6c]{_tempo(agora - s.desde)}[/]{fila}{retida}{tokens}\n"
            f"[#8a8a8a]{linha3}[/]"
        )
        for nivel in ("alerta", "trabalhando", "pronto"):
            self.set_class(self._nivel(s) == nivel, nivel)

    @staticmethod
    def _nivel(s: Situacao) -> str:
        return "alerta" if s.estado in est.PRECISA_DE_VOCE else _NIVEL.get(s.estado, "")


class PainelApp(App):
    TITLE = "Jarvis · Bancada"
    CSS = """
    Screen { background: #000000; color: #b2b2b2; }
    #raias { height: 5; }
    Cartao { width: 1fr; height: 5; border: round #262626; padding: 0 1; background: #000000; }
    Cartao.trabalhando { border: round #ffd75f; }
    Cartao.pronto { border: round #3a3a3a; }
    Cartao.alerta { border: heavy #ff5f5f; }
    #barra { height: 1; }
    #barra Button { min-width: 0; height: 1; border: none; margin: 0 1 0 0; padding: 0 1; background: #1c1c1c; color: #d0d0d0; }
    #barra Button:hover { background: #303030; }
    #barra Button.-primary { background: #1d3b5a; color: #5fafff; }
    #linha { width: 1fr; height: 1; color: #6c6c6c; padding: 0 1; }
    #cmd { height: 1; border: none; background: #0b0b0b; color: #d0d0d0; padding: 0 1; }
    #cmd:focus { border: none; background: #121212; }
    """

    def __init__(self, mesa: Mesa) -> None:
        super().__init__()
        self.mesa = mesa
        self._resumindo: set[str] = set()

    def compose(self) -> ComposeResult:
        with Horizontal(id="raias"):
            for r in self.mesa.b.raias:
                yield Cartao(id=f"r-{r.id}")
        with Horizontal(id="barra"):
            yield Button("◎ Tarefa", id="b-tarefa", variant="primary", compact=True)
            yield Button("? Como usar", id="b-ajuda", compact=True)
            yield Static(f"◉ Jarvis · {self.mesa.b.nome} — digite ? para a lista de comandos", id="linha")
        yield Input(placeholder="comando (? ajuda) — ex.: d o teste quebrou com KeyError", id="cmd")

    def on_mount(self) -> None:
        self.set_interval(1.0, self._volta)
        self._volta()

    def _volta(self) -> None:
        self.run_worker(self._vigiar, thread=True, exclusive=True, group="vigia")

    def _vigiar(self) -> None:
        try:
            situacoes, terminaram = self.mesa.tick()
        except MesaError as e:
            self.call_from_thread(self._linha, f"✖ {e}")
            return
        self.call_from_thread(self._mostrar, situacoes)
        if self.mesa.b.resumo_local:
            for raia, tela in terminaram:
                if raia.id not in self._resumindo:
                    self._resumindo.add(raia.id)
                    self.run_worker(lambda r=raia, t=tela: self._resumir(r, t), thread=True, group="resumo")

    def _resumir(self, raia, tela: str) -> None:
        try:
            texto = resumir(tela)
            if texto:
                self.mesa.resumos[raia.id] = texto
                self.mesa.diario.registrar("resumo", raia=raia.id, texto=texto)
        finally:
            self._resumindo.discard(raia.id)

    def _mostrar(self, situacoes: list[Situacao]) -> None:
        agora = time.time()
        for s in situacoes:
            self.query_one(f"#r-{s.raia.id}", Cartao).mostrar(s, agora)

    def _linha(self, texto: str) -> None:
        self.query_one("#linha", Static).update(texto)

    def on_button_pressed(self, evento: Button.Pressed) -> None:
        tecla = {"b-tarefa": "t", "b-ajuda": "?"}.get(evento.button.id or "")
        if tecla:
            self.run_worker(lambda: self._abrir_popup(tecla), thread=True, group="popup")

    def _abrir_popup(self, tecla: str) -> None:
        try:
            self.mesa.popup(tecla)
        except Exception as e:   # um botão nunca derruba o painel
            self.call_from_thread(self._linha, f"✖ {e}")

    def on_input_submitted(self, evento: Input.Submitted) -> None:
        linha = evento.value
        evento.input.value = ""
        self.run_worker(lambda: self.call_from_thread(self._linha, executar(self.mesa, linha) or " "),
                        thread=True, group="cmd")


def rodar(mesa: Mesa) -> None:
    PainelApp(mesa).run()
