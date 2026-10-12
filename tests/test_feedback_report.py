import json

from app.services.feedback_report import analyze, load, render

ROWS = [
    {"veredito": "ok", "ferramentas": ["status_sistema"], "origem": "a"},
    {"veredito": "falha", "ferramentas": [], "causa": "sem tool_call", "pedido": "lê o arquivo X", "origem": "a"},
    {"veredito": "parcial", "ferramentas": ["listar_arquivos"], "causa": "sem tool_call", "origem": "b"},
]


def test_analise_conta_e_aponta_falha_sem_ferramenta():
    r = analyze(ROWS, [{"tool": "status_sistema", "ok": True}, {"tool": "x", "ok": False}])
    assert r["total"] == 3 and r["ok_rate"] == 33
    assert r["top_causes"] == [("sem tool_call", 2)]
    assert r["failed_without_tool"] == ["lê o arquivo X"]
    assert r["audit_denied"] == 1
    assert "SEM nenhuma ferramenta" in render(r)


def test_vazio_e_arquivo_corrompido(tmp_path):
    assert render(analyze([])) == "Sem feedback registrado ainda."
    f = tmp_path / "f.jsonl"
    f.write_text("lixo\n" + json.dumps(ROWS[0]) + "\n[1,2]\n")
    assert len(load(f)) == 1
    assert load(tmp_path / "nao-existe.jsonl") == []
