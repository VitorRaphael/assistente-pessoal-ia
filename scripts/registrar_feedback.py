#!/usr/bin/env python3
"""Registra o feedback de um teste do Jarvis em docs/feedback/feedback.jsonl (versionado: dados para análise e melhoria).

Uso: scripts/registrar_feedback.py --pedido "..." --resposta "..." --veredito ok|parcial|falha [--ferramentas a,b] [--nota "..."] [--causa "..."] [--origem claude-pc]
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.core.security import redact  # noqa: E402  (mesma limpeza de segredos do log de auditoria)

FILE = Path(__file__).resolve().parent.parent / "docs" / "feedback" / "feedback.jsonl"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pedido", required=True)
    ap.add_argument("--resposta", required=True)
    ap.add_argument("--veredito", required=True, choices=["ok", "parcial", "falha"])
    ap.add_argument("--ferramentas", default="", help="ferramentas realmente chamadas (da auditoria), separadas por vírgula")
    ap.add_argument("--nota", default="")
    ap.add_argument("--causa", default="", help="causa provável, se falhou")
    ap.add_argument("--origem", default="claude-pc")
    a = ap.parse_args()
    row = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "origem": a.origem, "pedido": a.pedido,
           "resposta": a.resposta[:600], "ferramentas": [t for t in a.ferramentas.split(",") if t], "veredito": a.veredito,
           "nota": a.nota, "causa": a.causa}
    FILE.parent.mkdir(parents=True, exist_ok=True)
    with FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(redact(row), ensure_ascii=False) + "\n")
    print(f"registrado em {FILE.relative_to(FILE.parents[2])}")


if __name__ == "__main__":
    main()
