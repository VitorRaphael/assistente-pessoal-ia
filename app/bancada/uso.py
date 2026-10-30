"""Tokens gastos por raia do Claude, lidos do transcript local (o hook `Stop` informa o caminho).

Estimativa local, como o ccusage: o medidor oficial é a tela de uso da conta.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from .diario import anexar, ler_jsonl


def tokens_transcript(caminho: Path) -> dict[str, int]:
    """Soma o uso das respostas do assistente, contando cada mensagem uma vez (o transcript repete por bloco)."""
    vistos: set[str] = set()
    total = {"entrada": 0, "saida": 0, "cache": 0}
    try:
        linhas = caminho.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return total
    for linha in linhas:
        try:
            e = json.loads(linha)
        except json.JSONDecodeError:
            continue
        msg = e.get("message") if isinstance(e, dict) else None
        if e.get("type") != "assistant" or not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
            continue
        chave = f"{msg.get('id')}:{e.get('requestId')}"
        if chave in vistos:
            continue
        vistos.add(chave)
        u = msg["usage"]
        total["entrada"] += int(u.get("input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
        total["saida"] += int(u.get("output_tokens") or 0)
        total["cache"] += int(u.get("cache_read_input_tokens") or 0)
    return total


def registrar_hook(pasta_dados: Path, raia: str, entrada: str) -> None:
    """Chamado pelo hook do Claude (stdin = JSON do evento). Nunca falha alto: hook com erro atrapalharia a IA."""
    try:
        evento = json.loads(entrada or "{}")
    except json.JSONDecodeError:
        return
    registro = {"ts": round(time.time(), 3), "raia": raia, "evento": str(evento.get("hook_event_name", ""))[:40]}
    transcript = evento.get("transcript_path")
    if isinstance(transcript, str) and transcript.endswith(".jsonl"):
        registro["transcript"] = transcript
    if isinstance(evento.get("message"), str):
        registro["mensagem"] = evento["message"][:200]
    anexar(pasta_dados / "eventos.jsonl", registro)


def tokens_por_raia(pasta_dados: Path) -> dict[str, dict[str, int]]:
    ultimo: dict[str, str] = {}
    for e in ler_jsonl(pasta_dados / "eventos.jsonl"):
        if e.get("transcript"):
            ultimo[e["raia"]] = e["transcript"]
    return {raia: tokens_transcript(Path(t)) for raia, t in ultimo.items()}


def curto(n: int) -> str:
    return f"{n / 1_000_000:.1f}M" if n >= 1_000_000 else f"{n / 1000:.1f}k" if n >= 1000 else str(n)


if __name__ == "__main__":   # pragma: no cover - uso manual
    print(tokens_transcript(Path(sys.argv[1])))
