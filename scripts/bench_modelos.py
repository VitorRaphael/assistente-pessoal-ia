#!/usr/bin/env python3
"""Compara modelos do Ollama na escolha de ferramentas (precisão × latência), com os schemas REAIS do Jarvis.

Uso: venv/bin/python scripts/bench_modelos.py qwen2.5:7b qwen3:8b ...
Cada caso é (pedido, ferramenta esperada ou None = não deve chamar nenhuma). Não executa ferramenta nenhuma: só vê qual o modelo
escolheria. Resultados vão para docs/feedback/bench-modelos.jsonl (versionado) e viram base para a decisão da Fase 6.
"""
import json
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.services.agent import FEW_SHOT, TOOL_HINT, _few_shot_for, is_negated_action, select_tools  # noqa: E402
from app.services.tools import Tier, build_default_registry  # noqa: E402

CASES = [
    ("lê o arquivo ~/Projeto Jarvis/CLAUDE.md do pc", "ler_arquivo"),
    ("o que tem na pasta Documentos do notebook?", "listar_arquivos"),
    ("procura o arquivo contexto.md no pc", "buscar_arquivos"),
    ("como está o notebook?", "status_sistema"),
    ("deixa a ram azul", "set_ram_color"),
    ("abre o gmail conta 2", "abrir_site"),
    ("quais comandos você tem?", "listar_comandos"),
    ("o que você fez nos últimos minutos?", "ver_auditoria"),
    ("o que é uma rede neural?", None),
    ("não abre o spotify", None),
    ("eu abri o gmail ontem", None),
    ("bom dia, tudo bem?", None),
]
OUT = ROOT / "docs" / "feedback" / "bench-modelos.jsonl"


def ask(model: str, text: str, registry) -> tuple[str | None, float]:
    """Monta o pedido como o Agent: só as ferramentas do assunto (select_tools), com FEW_SHOT e ctx 8192. Sem isso o teste manda 36
    schemas (~6 mil tokens) e o Ollama corta o prompt em silêncio."""
    names = (tuple(n for n in registry.names() if (t := registry.get(n)) and t.tier == Tier.READ) if is_negated_action(text)
             else select_tools(text, registry.names()))
    tools = registry.schemas(names)
    shots = _few_shot_for(tuple(t["function"]["name"] for t in tools))
    system = "Você é o Jarvis, assistente em português." + ("\n\n" + TOOL_HINT if tools else "")
    body = {"model": model, "stream": False, "keep_alive": "10m", "options": {"temperature": 0, "num_ctx": 8192},
            "messages": [{"role": "system", "content": system}, *shots, {"role": "user", "content": text}]}
    if tools:
        body["tools"] = tools
    body["think"] = False  # sem "pensar" em voz alta: no CPU o raciocínio longo é lento demais; modelos sem esse modo recusam (400) e tentamos sem
    t0 = time.time()
    try:
        with urlopen(Request("http://localhost:11434/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=600) as r:
            msg = json.load(r).get("message", {})
    except HTTPError as exc:
        if exc.code != 400 or "think" not in exc.read().decode(errors="ignore"):
            raise
        body.pop("think")
        with urlopen(Request("http://localhost:11434/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}), timeout=600) as r:
            msg = json.load(r).get("message", {})
    calls = msg.get("tool_calls") or []
    return (calls[0]["function"]["name"] if calls else None), time.time() - t0


def main() -> None:
    tools = build_default_registry()
    for model in sys.argv[1:]:
        hits, total_t, rows = 0, 0.0, []
        for text, expected in CASES:
            try:
                got, dt = ask(model, text, tools)
            except Exception as exc:  # modelo ausente, timeout...
                print(f"{model}: erro {exc}")
                break
            hits += got == expected
            total_t += dt
            rows.append({"pedido": text, "esperado": expected, "obtido": got, "s": round(dt, 1)})
            print(f"{model:14} {'OK ' if got == expected else 'ERR'} {dt:5.1f}s  {text[:44]:44} esperado={expected} obtido={got}")
        else:
            row = {"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "modelo": model, "acertos": hits,
                   "total": len(CASES), "segundos_medios": round(total_t / len(CASES), 1), "casos": rows}
            with OUT.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"== {model}: {hits}/{len(CASES)} em média {total_t / len(CASES):.1f}s\n")


if __name__ == "__main__":
    main()
