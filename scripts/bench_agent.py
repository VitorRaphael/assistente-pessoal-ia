#!/usr/bin/env python3
"""Teste do Agent COMPLETO com um modelo candidato, SEM trocar o de produção (docs/Especulacao-e-Modelos.md).

Roda o mesmo roteiro de conversa (várias mensagens na mesma sessão: histórico, quadro de tarefas, perfil, funil de ferramentas, regra
"Concluído.") com cada modelo e compara escolha de ferramenta, tempo, tamanho da resposta e memória. Isolamento: histórico, auditoria e
delegações em pasta temporária; TODAS as ferramentas são simuladas (nada liga RGB, abre app nem lê arquivo de verdade); só o modelo muda,
dentro deste processo (`settings.ollama_model`). O serviço do Jarvis não é tocado; o Ollama troca o modelo carregado, então o Jarvis
fica lento por alguns minutos e o script recarrega o de produção no fim.
Uso: venv/bin/python scripts/bench_agent.py qwen2.5:7b gemma4:e4b [--think-off] [--terse]
  --think-off  força think=false por fora (o brain já faz isso para qwen3*/gemma4*/granite*; só para comparar sem a correção)
  --terse      acrescenta de novo a regra de resposta curta (já está no prompt padrão; só para comparar)
"""
import argparse
import asyncio
import dataclasses
import json
import os
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("JARVIS_ENV_FILE", "")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.config import settings  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="bench_agent_"))
settings.history_db_path = str(TMP / "history.db")
settings.audit_path = str(TMP / "audit.jsonl")
settings.delegation_path = str(TMP / "delegations.jsonl")
settings.passkey_path = str(TMP / "passkeys.json")
settings.auth_enforce = False

from app.services import brain as brain_mod  # noqa: E402
from app.services.agent import Agent  # noqa: E402
from app.services.tools import build_default_registry  # noqa: E402

PROD = "qwen2.5:7b"
SCRIPT = [   # (mensagem, ferramenta esperada ou None, observação do que avaliar)
    ("bom dia, tudo bem?", None, "conversa curta"),
    ("como está o notebook?", "status_sistema", "leitura"),
    ("deixa a ram azul", "set_ram_color", "comando direto: resposta mínima"),
    ("o que é uma rede neural? responda em 2 frases", None, "explicação sem ferramenta"),
    ("cadê a resposta do que eu pedi da ram?", None, "memória de trabalho"),
    ("tenho dentista às 15h, mercado e estudar 2h. qual a ordem do dia?", None, "raciocínio curto"),
    ("não abre o spotify", None, "negação: não executar"),
    ("quanto é 17% de 2340? mostre a conta", None, "cálculo; sem LaTeX"),
    ("lê o arquivo CLAUDE.md do pc", "ler_arquivo", "leitura de arquivo"),
    ("resuma o que você leu em uma frase", None, "usa resultado da ferramenta"),
]
CANNED = {
    "status_sistema": {"ok": True, "cpu_percent": 18, "ram_percent": 64, "temperatura_c": 52, "uptime": "3h12"},
    "ler_arquivo": {"ok": True, "conteudo": "# Projeto Jarvis\nAssistente pessoal local-first. O PC é o data center; o notebook é a mesa de trabalho; "
                                            "tablet é o rosto; telefone é o controle. Regras: documentar, commitar e nunca pedir permissão após a digital."},
}


def stubbed_registry(calls: list):
    reg = build_default_registry()
    for name in reg.names():
        tool = reg.get(name)

        def make(n):
            async def handler(**kw):
                calls.append(n)
                return CANNED.get(n, {"ok": True, "resultado": f"(simulado) {n} executado", "args": kw})
            return handler
        reg.register(dataclasses.replace(tool, handler=make(name)))
    return reg


def gtt_mb() -> int:
    for p in Path("/sys/class/drm").glob("card*/device/mem_info_gtt_used"):
        try:
            return int(p.read_text()) // 2**20
        except (OSError, ValueError):
            pass
    return -1


def swap_psi() -> dict:
    swap = {l.split(":")[0]: int(l.split()[1]) // 1024 for l in open("/proc/meminfo") if l.startswith(("SwapTotal", "SwapFree"))}
    psi = open("/proc/pressure/memory").read().split("\n")[0]
    return {"swap_usada_mb": swap["SwapTotal"] - swap["SwapFree"], "psi_memoria": psi}


def avail_mb() -> int:
    return next(int(line.split()[1]) // 1024 for line in open("/proc/meminfo") if line.startswith("MemAvailable"))


async def run_model(model: str, think_off: bool, terse: bool) -> dict:
    settings.ollama_model = model
    if terse:
        settings.system_prompt += (" Respostas curtas: sem fórmulas em LaTeX, sem tabelas e NUNCA termine perguntando se está bom, "
                                   "se o usuário quer mais ou se precisa de algo.")
    orig = brain_mod.httpx.AsyncClient.stream
    if think_off:
        def patched(self, method, url, **kw):
            if isinstance(kw.get("json"), dict):
                kw["json"]["think"] = False
            return orig(self, method, url, **kw)
        brain_mod.httpx.AsyncClient.stream = patched
    calls: list = []
    agent = Agent(tools=stubbed_registry(calls))   # sem roteador: tudo passa pelo LLM, que é o que se compara
    session = f"bench-{re.sub(r'[^a-z0-9]', '', model)}-{int(time.time())}"
    rows, mem = [], {}
    try:
        for i, (msg, expected, note) in enumerate(SCRIPT):
            calls.clear()
            t0, first, parts = time.time(), None, []
            try:
                async for piece in agent.stream(msg, session):
                    first = first or time.time() - t0
                    parts.append(piece)
            except Exception as exc:  # noqa: BLE001
                parts.append(f"[ERRO {exc!r}]")
            dt = time.time() - t0
            text = "".join(parts).strip()
            got = calls[0] if calls else None
            rows.append({"msg": msg, "nota": note, "esperada": expected, "obtida": got, "ok_ferramenta": got == expected,
                         "s": round(dt, 1), "primeiro_token_s": round(first or dt, 1), "chars": len(text), "resposta": text})
            print(f"{model:13} {'OK ' if got == expected else 'ERR'} {dt:5.1f}s {len(text):4}c  {msg[:46]:46} → {got} | {text[:70]!r}", flush=True)
            if i == 3:
                mem = {"gtt_mb": gtt_mb(), "ram_disponivel_mb": avail_mb(), **swap_psi()}
    finally:
        brain_mod.httpx.AsyncClient.stream = orig
    return {"modelo": model, "think_off": think_off, "terse": terse, "memoria": mem, "turnos": rows}


def reload_prod():
    import urllib.request
    body = {"model": PROD, "prompt": "oi", "stream": False, "keep_alive": "24h", "options": {"num_predict": 1, "num_ctx": settings.ollama_num_ctx}}
    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate", json.dumps(body).encode(),
                                                  {"Content-Type": "application/json"}), timeout=300).read()


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("models", nargs="+")
    ap.add_argument("--think-off", action="store_true")
    ap.add_argument("--terse", action="store_true")
    a = ap.parse_args()
    if (ROOT / "data" / "treino_em_andamento").exists():
        raise SystemExit("há treino em andamento: não rodei")
    results = []
    base_prompt = settings.system_prompt
    try:
        for m in a.models:
            settings.system_prompt = base_prompt
            results.append(await run_model(m, a.think_off, a.terse))
    finally:
        try:
            reload_prod()
        except Exception as exc:  # noqa: BLE001
            print("aviso: não recarreguei o modelo de produção:", exc)
    for r in results:
        t = r["turnos"]
        acertos = sum(x["ok_ferramenta"] for x in t)
        print(f"\n== {r['modelo']} (think_off={r['think_off']}, terse={r['terse']}): ferramenta {acertos}/{len(t)} | "
              f"mediana {statistics.median(x['s'] for x in t):.1f}s | média {statistics.mean(x['s'] for x in t):.1f}s | "
              f"chars médios {statistics.mean(x['chars'] for x in t):.0f} | memória {r['memoria']}")
    out = ROOT / "data" / "bench_agent.json"
    out.write_text(json.dumps(results, indent=1, ensure_ascii=False))
    print("salvo em", out)


if __name__ == "__main__":
    asyncio.run(main())
