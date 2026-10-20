import asyncio

from app.services.assistant import KEEP_TRACE_LAST, OLD_REPLY_CHARS, prune_history
from app.services.loopguard import LoopGuard


def test_guard_permite_duas_iguais_e_barra_a_terceira():
    g = LoopGuard()
    assert g.check("media_control", {"action": "next"}) is None
    assert g.check("media_control", {"action": "next"}) is None      # "pula duas músicas" é legítimo
    assert g.check("media_control", {"action": "next"}) is not None
    assert g.check("media_control", {"action": "pause"}) is None     # outra chamada continua livre
    assert not g.must_answer


def test_guard_ordem_dos_argumentos_nao_importa_e_ping_pong_e_barrado():
    g = LoopGuard()
    assert g.check("a", {"x": 1, "y": 2}) is None
    assert g.check("a", {"y": 2, "x": 1}) is None
    g2 = LoopGuard()
    assert [g2.check("a", {}), g2.check("b", {}), g2.check("a", {})] == [None, None, None]
    assert g2.check("b", {}) is not None                              # A-B-A-B


def test_guard_depois_de_dois_bloqueios_exige_resposta_em_texto():
    g = LoopGuard()
    for _ in range(3):
        g.check("a", {})
    assert not g.must_answer
    g.check("a", {})
    assert g.must_answer


def _trace(n):
    return [{"role": "user", "content": f"u{n}"}, {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "t"}}]},
            {"role": "tool", "tool_name": "t", "content": '{"ok": true}'}, {"role": "assistant", "content": f"r{n}"}]


def test_poda_remove_trace_antigo_mas_mantem_o_recente_e_o_texto():
    kept = _trace(1) + _trace(2) + _trace(3) + _trace(4)
    out = prune_history(kept)
    assert [m["content"] for m in out if m["role"] in ("user", "assistant") and m["content"]] == ["u1", "r1", "u2", "r2", "u3", "r3", "u4", "r4"]
    assert all(m["role"] != "tool" for m in out[:len(out) - KEEP_TRACE_LAST]) and sum(m["role"] == "tool" for m in out) == 2   # só o trace dos 2 últimos pedidos
    assert not any("tool_calls" in m for m in out[:4])


def test_poda_encurta_resposta_antiga_longa_e_nao_a_recente():
    longa = "x" * (OLD_REPLY_CHARS + 300)
    kept = [{"role": "assistant", "content": longa}] + [{"role": "user", "content": f"u{i}"} for i in range(KEEP_TRACE_LAST - 1)] + [{"role": "assistant", "content": longa}]
    out = prune_history(kept)
    assert out[0]["content"].endswith("[…]") and len(out[0]["content"]) < len(longa)
    assert out[-1]["content"] == longa
