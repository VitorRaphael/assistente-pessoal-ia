"""Painel de controle da bancada (Textual): o topo da tela, acima das raias. Fundo preto, duas linhas: botões + comando, e a mensagem. O estado de cada raia fica na borda dela.

O vigia roda aqui (uma volta por segundo, em thread). Fechar o painel não para nenhuma raia.
"""

from __future__ import annotations

from textual.app import App, ComposeResult
from textual.containers import Horizontal
from textual.widgets import Button, Input, Static

from .comandos import executar
from .mesa import Mesa, MesaError
from .vigia import resumir


class PainelApp(App):
    TITLE = "Jarvis · Bancada"
    CSS = """
    Screen { background: #000000; color: #b2b2b2; }
    #barra { height: 1; }
    #barra Button { min-width: 0; height: 1; border: none; margin: 0 1 0 0; padding: 0 1; background: #1c1c1c; color: #d0d0d0; }
    #barra Button:hover { background: #303030; }
    #barra Button.-primary { background: #1d3b5a; color: #5fafff; }
    #linha { width: 1fr; height: 1; color: #6c6c6c; padding: 0 1; }
    #cmd { width: 1fr; height: 1; border: none; background: #0b0b0b; color: #d0d0d0; padding: 0 1; }
    #cmd:focus { border: none; background: #121212; }
    """

    def __init__(self, mesa: Mesa) -> None:
        super().__init__()
        self.mesa = mesa
        self._resumindo: set[str] = set()

    def compose(self) -> ComposeResult:
        with Horizontal(id="barra"):
            yield Button("◎ Tarefa", id="b-tarefa", variant="primary", compact=True)
            yield Button("? Como usar", id="b-ajuda", compact=True)
            yield Input(placeholder="comando (? lista) — ex.: d o teste quebrou com KeyError", id="cmd")
        yield Static(f"◉ Jarvis · {self.mesa.b.nome}", id="linha")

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
                self.call_from_thread(self._linha, f"↳ {raia.titulo}: {texto}")
        finally:
            self._resumindo.discard(raia.id)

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
