"""Análise do feedback dos testes (docs/feedback/feedback.jsonl) cruzado com a auditoria (data/audit.jsonl).

Só lê e resume: propõe, nunca altera nada. O objetivo é achar padrões (o que falha mais, onde o Jarvis diz uma coisa e a
auditoria mostra outra) para virarem frase de avaliação, regra do roteador ou ajuste de prompt, revisados pelo usuário.
"""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
FEEDBACK = ROOT / "docs" / "feedback" / "feedback.jsonl"
AUDIT = ROOT / "data" / "audit.jsonl"
SEVERITY = {"falha": 2, "parcial": 1, "ok": 0}


def load(path: Path) -> list[dict]:
    rows = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue  # linha corrompida não derruba a análise
            if isinstance(row, dict):
                rows.append(row)
    except OSError:
        pass
    return rows


def analyze(feedback: list[dict], audit: list[dict] | None = None) -> dict:
    verdicts = Counter(r.get("veredito", "?") for r in feedback)
    problems = [r for r in feedback if SEVERITY.get(r.get("veredito"), 0) > 0]
    causes = Counter((r.get("causa") or "").strip() for r in problems if (r.get("causa") or "").strip())
    tools_in_failures = Counter(t for r in problems for t in (r.get("ferramentas") or []))
    no_tool_failures = [r for r in problems if not r.get("ferramentas")]  # falhou sem chamar nada: típico de resposta inventada
    sources = Counter(r.get("origem", "?") for r in feedback)
    audit_tools = Counter(a.get("tool") for a in (audit or []) if a.get("tool"))
    denied = [a for a in (audit or []) if a.get("ok") is False]
    total = len(feedback)
    return {
        "total": total,
        "verdicts": dict(verdicts),
        "ok_rate": round(100 * verdicts.get("ok", 0) / total) if total else None,
        "top_causes": causes.most_common(5),
        "tools_in_failures": tools_in_failures.most_common(5),
        "failed_without_tool": [r.get("pedido", "")[:90] for r in no_tool_failures][:5],
        "sources": dict(sources),
        "audit_tools": audit_tools.most_common(8),
        "audit_denied": len(denied),
    }


def render(report: dict) -> str:
    if not report["total"]:
        return "Sem feedback registrado ainda."
    v = report["verdicts"]
    lines = [f"Testes: {report['total']} (ok {v.get('ok', 0)}, parcial {v.get('parcial', 0)}, falha {v.get('falha', 0)}); "
             f"taxa de acerto {report['ok_rate']}%."]
    if report["top_causes"]:
        lines.append("Causas mais citadas:")
        lines += [f"  {n}x {c}" for c, n in report["top_causes"]]
    if report["failed_without_tool"]:
        lines.append("Falhas SEM nenhuma ferramenta chamada (risco de resposta inventada):")
        lines += [f"  - {p}" for p in report["failed_without_tool"]]
    if report["tools_in_failures"]:
        lines.append("Ferramentas presentes nas falhas: " + ", ".join(f"{t} ({n})" for t, n in report["tools_in_failures"]))
    if report["audit_tools"]:
        lines.append("Mais usadas (auditoria): " + ", ".join(f"{t} ({n})" for t, n in report["audit_tools"]))
    lines.append(f"Chamadas recusadas/com erro na auditoria: {report['audit_denied']}.")
    return "\n".join(lines)


def build() -> str:
    return render(analyze(load(FEEDBACK), load(AUDIT)))
