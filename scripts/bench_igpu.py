#!/usr/bin/env python3
"""Teste A/B da iGPU (docs/Plano-App-e-Tri-IA.md, Etapa 0): mesmo prompt, Ollama só CPU x com a Vega (Vulkan).

NÃO mexe no Ollama do Jarvis (porta 11434 / serviço): sobe uma SEGUNDA instância temporária em 127.0.0.1:11500 com os mesmos modelos.
Descarrega antes o modelo da principal para caber na RAM (o Jarvis recarrega no próximo pedido) e o recarrega no fim.
Cada rodada usa um prefixo diferente (sem cache de prefixo): mede prefill (tokens/s) e geração (tokens/s). Resultado em data/bench_igpu.json.
Uso: scripts/bench_igpu.py [--model qwen2.5:7b] [--runs 3]
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

MAIN, TEST = "http://127.0.0.1:11434", "http://127.0.0.1:11500"
OLLAMA = str(Path("~/.local/bin/ollama").expanduser())
SENT = ("O sistema Jarvis registra cada tarefa em um arquivo e mostra o resultado em um painel com a hora, o executor, o tempo gasto e o motivo "
        "da escolha. ")


def call(base, path, body, timeout=600):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def avail_mb():
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable"):
            return int(line.split()[1]) // 1024
    return 0


def start(env_extra):
    env = {**os.environ, "OLLAMA_HOST": "127.0.0.1:11500", **env_extra}
    log = open("/tmp/claude-1000/ollama-test.log", "w")
    proc = subprocess.Popen([OLLAMA, "serve"], env=env, stdout=log, stderr=log, start_new_session=True)
    for _ in range(60):
        try:
            urllib.request.urlopen(TEST + "/api/tags", timeout=2)
            return proc
        except Exception:
            time.sleep(1)
    stop(proc)
    raise SystemExit("a instância de teste não subiu")


def stop(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=15)
    except Exception:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass


def run_case(label, env_extra, model, runs):
    proc = start(env_extra)
    out = {"label": label, "env": env_extra, "runs": []}
    try:
        call(TEST, "/api/generate", {"model": model, "prompt": "oi", "stream": False, "options": {"num_predict": 1, "num_ctx": 8192}}, 900)  # carrega
        for k in range(runs):
            prompt = f"Documento {k + 1000}. " + SENT * 70 + "\nResuma em uma frase."
            t0 = time.time()
            r = call(TEST, "/api/generate", {"model": model, "prompt": prompt, "stream": False, "keep_alive": "5m",
                                              "options": {"num_predict": 48, "temperature": 0, "num_ctx": 8192}}, 900)
            out["runs"].append({"prompt_tokens": r["prompt_eval_count"], "prefill_tok_s": round(r["prompt_eval_count"] / (r["prompt_eval_duration"] / 1e9), 1),
                                "gen_tokens": r["eval_count"], "gen_tok_s": round(r["eval_count"] / (r["eval_duration"] / 1e9), 2),
                                "total_s": round(time.time() - t0, 1), "mem_disp_mb": avail_mb()})
            print(label, out["runs"][-1], flush=True)
        ps = call(TEST, "/api/ps", {}) if False else json.loads(urllib.request.urlopen(TEST + "/api/ps", timeout=5).read())
        out["ps"] = [{"name": m["name"], "size": m["size"], "size_vram": m.get("size_vram")} for m in ps.get("models", [])]
    finally:
        stop(proc)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--runs", type=int, default=3)
    a = ap.parse_args()
    print("memória disponível antes:", avail_mb(), "MB")
    call(MAIN, "/api/generate", {"model": a.model, "keep_alive": 0, "prompt": "", "stream": False}, 60)  # descarrega o modelo da principal
    time.sleep(3)
    if avail_mb() < 6500:
        raise SystemExit(f"pouca memória disponível ({avail_mb()} MB): abortei sem testar")
    results = []
    try:
        results.append(run_case("CPU", {}, a.model, a.runs))
        results.append(run_case("iGPU", {"OLLAMA_IGPU_ENABLE": "1", "OLLAMA_VULKAN": "1"}, a.model, a.runs))
    finally:
        try:  # recarrega o modelo na principal para o Jarvis não pagar a 1ª chamada fria
            call(MAIN, "/api/generate", {"model": a.model, "prompt": "oi", "stream": False, "keep_alive": "24h", "options": {"num_predict": 1, "num_ctx": 8192}}, 300)
        except Exception as exc:
            print("aviso: não recarreguei o modelo na principal:", exc)
        Path(__file__).resolve().parent.parent.joinpath("data", "bench_igpu.json").write_text(json.dumps(results, indent=1))
    for r in results:
        pf = [x["prefill_tok_s"] for x in r["runs"]]
        gn = [x["gen_tok_s"] for x in r["runs"]]
        print(f"{r['label']}: prefill {sum(pf) / len(pf):.1f} tok/s · geração {sum(gn) / len(gn):.2f} tok/s")


if __name__ == "__main__":
    sys.exit(main())
