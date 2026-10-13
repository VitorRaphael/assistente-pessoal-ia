import pytest

from app.services.router import Route, render, router
from app.services.skills import tablet_repair


@pytest.mark.parametrize("frase", ["conserta o tablet", "Jarvis, arruma a segunda tela", "reinicia o sunshine", "o tablet caiu", "tablet sem imagem",
                                   "resolve o moonlight"])
def test_frases_que_reparam_o_tablet(frase):
    route = router.match(frase)
    assert route is not None and route.tool == "reparar_tablet"


@pytest.mark.parametrize("frase", ["não conserta o tablet", "o tablet caiu?", "abre o youtube", "apaga a tela do tablet", "liga o tablet"])
def test_outras_frases_nao_reparam(frase):
    route = router.match(frase)
    assert route is None or route.tool != "reparar_tablet"


def test_comando_do_claude_so_com_nome_de_relatorio_valido():
    cmd = tablet_repair.claude_command("/x/y/data/diagnostico/tablet-20261013-193822.md")
    assert cmd and "data/diagnostico/tablet-20261013-193822.md" in cmd and "Não altere nada" in cmd
    assert tablet_repair.claude_command("/etc/passwd") is None
    assert tablet_repair.claude_command("tablet-1.md; rm -rf ~") is None


def test_resposta_mostra_o_comando_quando_falha():
    route = Route("reparar_tablet")
    bad = {"ok": False, "resultado": "falhou", "causa": "GNOME recusou", "report": "tablet-20261013-193822.md",
           "claude": tablet_repair.claude_command("tablet-20261013-193822.md"), "error": "x"}
    text = render(route, bad)
    assert "Não consegui" in text and "claude \"Leia data/diagnostico/tablet-20261013-193822.md" in text
    assert "funcionando" in render(route, {"ok": True, "resultado": "ok"})
    assert "Consertei" in render(route, {"ok": True, "resultado": "reparado", "causa": "GNOME recusou"})
