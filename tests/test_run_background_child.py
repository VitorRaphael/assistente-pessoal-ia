"""Regressão: um filho que continua rodando em segundo plano não pode segurar o `_run` até o timeout."""
import asyncio
import time

from app.services.skills.sexta_feira import _run


def test_run_returns_even_if_background_child_keeps_running(tmp_path):
    script = tmp_path / "s.sh"
    script.write_text("#!/usr/bin/env bash\nnohup setsid sleep 5 >/dev/null 2>&1 </dev/null &\necho pronto\n")
    script.chmod(0o755)
    start = time.time()
    code, out = asyncio.run(_run([str(script)], 3))
    assert (code, out) == (0, "pronto")
    assert time.time() - start < 2
