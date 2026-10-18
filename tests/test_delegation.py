

def test_insights_por_tipo_e_sugestoes(tmp_path):
    from app.services.delegation import DelegationLog
    t = [1000.0]
    lg = DelegationLog(str(tmp_path / "d.jsonl"), clock=lambda: t[0])
    for _ in range(4):  # mesmo pedido, sempre acabando na mesma ferramenta, lento
        lg._append({"id": 1, "ts": t[0], "executor": "jarvis-llm", "motivo": "sem rota direta", "status": "ok", "ms": 15000,
                   "tarefa": "Abre a calculadora", "ferramentas": ["open_application"]})
    for _ in range(3):
        lg._append({"id": 2, "ts": t[0], "executor": "jarvis-roteador", "motivo": "regra do roteador: x", "status": "ok", "ms": 9, "tarefa": "status"})
    lg._append({"id": 3, "ts": t[0], "executor": "gemini", "motivo": "prompt do usuário no Terminal", "status": "ok", "ms": 8000, "tarefa": "q", "cota": 1})
    out = lg.insights(24)
    tipos = {x["tipo"]: x for x in out["por_tipo"]}
    assert tipos["pergunta no Terminal"]["cota"] == 1 and tipos["regra do roteador (sem IA)"]["p50_ms"] == 9
    texto = " ".join(out["sugestoes"])
    assert "candidato a regra do roteador" in texto and "abre a calculadora" in texto and "passaram de 10 s" not in texto  # só 4 pedidos: pouco para a regra de lentidão
    assert out["consultivo"] is True
