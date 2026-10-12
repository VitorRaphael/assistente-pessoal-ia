#!/usr/bin/env python3
"""Imprime a análise do feedback de testes (padrões de falha, taxa de acerto). Uso: venv/bin/python scripts/analise_feedback.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.services.feedback_report import build  # noqa: E402

print(build())
