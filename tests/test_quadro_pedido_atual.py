"""O pedido atual não pode aparecer no quadro de tarefas do prompt (o Gemma 4 o lia como pendência)."""
from app.services.assistant import Assistant
from app.services.history import history


def test_pedido_atual_fora_do_quadro():
    sid = "t-quadro-atual"
    a = history.task_begin(sid, "bom dia")
    history.task_finish(a, "concluído", "ok")
    history.task_begin(sid, "oi jarvis tudo bem?")   # em andamento: é a mensagem atual
    system = Assistant._payload("oi jarvis tudo bem?", sid, stream=False)["messages"][0]["content"]
    assert "bom dia" in system
    assert "oi jarvis tudo bem?" not in system
    assert "em andamento" not in system
