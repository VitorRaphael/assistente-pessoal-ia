"""Reparo da 2ª tela do tablet (Sunshine) sem monitor/teclado no PC. Roda `scripts/tablet-reparo.sh` (só age se estiver quebrado).

Sempre deixa um diagnóstico em `data/diagnostico/`. O Jarvis só MOSTRA o comando para o Claude do PC ler o diagnóstico;
nunca o executa nem monta tarefa a partir de texto vindo de fora (o comando é fixo, só o nome do arquivo muda).
"""
import asyncio
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "tablet-reparo.sh"
TIMEOUT = 200.0  # o script espera até ~2 min o Sunshine voltar
_REPORT = re.compile(r"^tablet-\d{8}-\d{6}\.md$")


def claude_command(report: str) -> str | None:
    """Comando (texto) para o usuário colar no terminal do PC; None se o nome do relatório não for o esperado."""
    name = Path(report).name
    if not _REPORT.match(name):
        return None
    return (f'cd ~/"Projeto Jarvis" && claude "Leia data/diagnostico/{name}, investigue por que a 2ª tela do tablet '
            f'(Sunshine) falhou e proponha a correção. Não altere nada antes de eu aprovar."')


def _run() -> dict:
    try:
        done = subprocess.run([str(SCRIPT)], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": f"reparo do tablet não rodou: {exc}"}
    fields = dict(line.split("=", 1) for line in done.stdout.splitlines() if "=" in line)
    result = fields.get("resultado", "falhou")
    report = fields.get("relatorio", "")
    out = {"ok": result in ("ok", "reparado"), "resultado": result, "causa": fields.get("causa", "-"),
           "report": Path(report).name if report else "", "claude": claude_command(report) if report else None}
    if not out["ok"]:
        out["error"] = "a 2ª tela do tablet continua sem captura"
    return out


async def repair() -> dict:
    return await asyncio.to_thread(_run)
