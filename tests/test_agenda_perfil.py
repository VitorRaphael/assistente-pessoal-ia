from datetime import datetime

from app.services.skills.agenda import TZ, upcoming
from app.services.profile import now_text

ICS = """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART;TZID=America/Sao_Paulo:20261020T140000
DTEND;TZID=America/Sao_Paulo:20261020T150000
SUMMARY:Reunião com o time
LOCATION:Sala 2
END:VEVENT
BEGIN:VEVENT
DTSTART:20261019T120000Z
RRULE:FREQ=WEEKLY;BYDAY=MO,TU,WE;COUNT=10
SUMMARY:Estudo\\, Java
END:VEVENT
BEGIN:VEVENT
DTSTART;VALUE=DATE:20261021
SUMMARY:Feriado
END:VEVENT
BEGIN:VEVENT
DTSTART:20261020T200000Z
STATUS:CANCELLED
SUMMARY:Cancelado
END:VEVENT
END:VCALENDAR
"""


def test_agenda_lista_eventos_repetidos_e_ignora_cancelados():
    lo = datetime(2026, 10, 20, 0, 0, tzinfo=TZ)
    ev = upcoming(ICS, lo, datetime(2026, 10, 22, 0, 0, tzinfo=TZ))
    assert [(e["quando"], e["titulo"]) for e in ev] == [
        ("20/10 09:00", "Estudo, Java"), ("20/10 14:00", "Reunião com o time"), ("dia inteiro, 21/10", "Feriado"), ("21/10 09:00", "Estudo, Java")]
    assert ev[1]["local"] == "Sala 2"


def test_relogio():
    assert now_text(datetime(2026, 10, 20, 16, 5, tzinfo=TZ)) == "terça-feira, 20/10/2026, 16:05 (horário de Brasília)"


def test_sobre_mim_organiza_na_pasta_certa(tmp_path):
    import asyncio
    from app.core.config import settings
    from app.services.agent import Agent
    from app.services.profile import classify, profile
    from app.services.router import router
    assert classify("eu gosto de rock nacional")[0] == "02-gostos.md"
    assert classify("meu nome é Vitor")[0] == "01-identidade.md"
    assert classify("acordo às 6h e estudo Java")[0] == "03-rotina-e-trabalho.md"
    assert classify("o céu é azul")[0] == "anotacoes.md"
    agent = Agent(router=router)
    out = asyncio.run(agent.run("Sobre mim, eu gosto de rock nacional", "s-sm"))
    assert out == "Anotado em Gostos."
    assert "rock nacional" in (tmp_path / "perfil" / "02-gostos.md").read_text()
    assert "rock nacional" in profile.text()
    assert "senhas" in asyncio.run(agent.run("sobre mim: minha senha é 123", "s-sm"))


def test_quadro_de_pedidos_por_conversa():
    from app.services.assistant import Assistant
    from app.services.history import history
    a = history.task_begin("c1", "gera o relatório")
    b = history.task_begin("c2", "outra conversa")
    history.task_finish(b, "concluído", "ok")
    sent = Assistant._payload("cadê?", "c1", stream=False)["messages"][0]["content"]
    assert 'gera o relatório" → em andamento' in sent and "outra conversa" not in sent   # cada conversa tem a sua janela
    history.task_finish(a, "falhou", "TimeoutError")
    assert 'falhou: TimeoutError' in Assistant._payload("cadê?", "c1", stream=False)["messages"][0]["content"]
    history.clear("c1")
    assert history.tasks("c1") == []
