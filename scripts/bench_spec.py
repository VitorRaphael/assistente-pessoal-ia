#!/usr/bin/env python3
"""Teste A/B da decodificação especulativa (docs/Estudo-IA-e-Plano-de-Evolucao.md, Fase A, item 4).

O llama-server que o Ollama traz aceita `--spec-type ngram-*` (rascunho tirado do próprio texto: ZERO RAM extra) e `--model-draft` (modelo
pequeno), mas o Ollama não repassa essas opções. Aqui sobe-se um llama-server de teste em 127.0.0.1:11600 com o mesmo GGUF do modelo e compara
a geração (tok/s, saída idêntica com temperatura 0) por tipo de tarefa. NÃO mexe no serviço do Jarvis: só descarrega o modelo dele antes (RAM)
e recarrega no fim, como o bench_igpu.py. Resultado em data/bench_spec.json. Recusa rodar se há treino em andamento ou pouca memória.
Uso: scripts/bench_spec.py [--model qwen2.5:7b] [--n 120] [--variants base,ngram-mod,...]
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRAFT = [""]   # preenchido por --draft
MAIN, PORT = "http://127.0.0.1:11434", 11600
OLLAMA = str(Path("~/.local/bin/ollama").expanduser())
SERVER = str(Path("~/.local/lib/ollama/llama-server").expanduser())
VARIANTS = {
    "base": [],
    "ngram-mod": ["--spec-type", "ngram-mod", "--spec-ngram-mod-n-min", "4", "--spec-ngram-mod-n-max", "16"],
    "ngram-map-k": ["--spec-type", "ngram-map-k", "--spec-ngram-map-k-size-n", "4", "--spec-ngram-map-k-size-m", "8"],
    "ngram-simple": ["--spec-type", "ngram-simple", "--spec-ngram-simple-size-n", "4", "--spec-ngram-simple-size-m", "8"],
    # rascunho por modelo pequeno (o GGUF do --draft entra em {DRAFT}); gpu = camadas do rascunho na iGPU, cpu = rascunho na CPU
    "draft-gpu4": ["--spec-type", "draft-simple", "--spec-draft-model", "{DRAFT}", "--spec-draft-n-max", "4", "--spec-draft-ngl", "99"],
    "draft-gpu8": ["--spec-type", "draft-simple", "--spec-draft-model", "{DRAFT}", "--spec-draft-n-max", "8", "--spec-draft-ngl", "99"],
    "draft-cpu4": ["--spec-type", "draft-simple", "--spec-draft-model", "{DRAFT}", "--spec-draft-n-max", "4", "--spec-draft-ngl", "0"],
}
DOC = ("O Jarvis registra cada tarefa em um arquivo e mostra o resultado em um painel com a hora, o executor, o tempo gasto e o motivo da escolha. "
       "Quando o pedido é simples, o roteador resolve sozinho. Quando é complexo, o modelo local conversa e chama ferramentas. ") * 3
TASKS = {   # (instrução, tipo): free = texto livre; copy = reaproveita o contexto; json = saída estruturada repetitiva
    "livre": "Explique em um parágrafo, em português, por que um assistente pessoal local é mais privado que um na nuvem.",
    "copia": f"Texto:\n{DOC}\nRepita o texto acima palavra por palavra, sem mudar nada.",
    "json": 'Gere uma lista JSON com 6 objetos no formato {"hora": "08:00", "tarefa": "...", "status": "pendente"} para a rotina de um estudante.',
}


def http(path, body=None, timeout=900, port=PORT):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def avail_mb():
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable"):
            return int(line.split()[1]) // 1024
    return 0


def blob_of(model):
    out = subprocess.run([OLLAMA, "show", "--modelfile", model], capture_output=True, text=True, check=True).stdout
    m = re.search(r"^FROM (\S+)", out, re.M)
    if not m or not Path(m.group(1)).exists():
        raise SystemExit("não achei o GGUF do modelo")
    return m.group(1)


def serve(blob, extra):
    extra = [DRAFT[0] if x == "{DRAFT}" else x for x in extra]
    log = open("/tmp/claude-1000/llama-spec.log", "w")
    cmd = [SERVER, "--model", blob, "--port", str(PORT), "--host", "127.0.0.1", "--no-webui", "-c", "4096", "-np", "1",
           "--flash-attn", "auto", "-b", "1024", "-ub", "1024", "--no-jinja", *extra]
    proc = subprocess.Popen(cmd, stdout=log, stderr=log, start_new_session=True)
    for _ in range(180):
        try:
            if http("/health", timeout=2).get("status") == "ok":
                return proc
        except Exception:
            time.sleep(1)
        if proc.poll() is not None:
            break
    kill(proc)
    raise RuntimeError("llama-server não subiu (ver /tmp/claude-1000/llama-spec.log)")


def kill(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        proc.wait(timeout=20)
    except Exception:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass


def run_variant(name, blob, n):
    proc = serve(blob, VARIANTS[name])
    res = {"variant": name, "tasks": {}}
    try:
        http("/completion", {"prompt": "oi", "n_predict": 2, "cache_prompt": False})   # aquece
        for task, text in TASKS.items():
            prompt = f"<|im_start|>system\nVocê é o JARVIS. Responda em português.<|im_end|>\n<|im_start|>user\n{text}<|im_end|>\n<|im_start|>assistant\n"
            r = http("/completion", {"prompt": prompt, "n_predict": n, "temperature": 0, "top_k": 1, "seed": 1, "cache_prompt": False})
            t = r.get("timings", {})
            res["tasks"][task] = {"gen_tok_s": round(t.get("predicted_per_second", 0), 2), "gen_tokens": t.get("predicted_n"),
                                  "draft_n": t.get("draft_n"), "draft_accepted": t.get("draft_n_accepted"), "text": r.get("content", "")}
            print(name, task, {k: v for k, v in res["tasks"][task].items() if k != "text"}, flush=True)
    finally:
        kill(proc)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--n", type=int, default=120)
    ap.add_argument("--draft", default="qwen2.5:0.5b", help="modelo pequeno (mesmo tokenizer) para as variantes draft-*")
    ap.add_argument("--variants", default="base,ngram-simple")
    a = ap.parse_args()
    if (ROOT / "data" / "treino_em_andamento").exists():
        raise SystemExit("há treino em andamento (data/treino_em_andamento): não rodei")
    blob = blob_of(a.model)
    if any(v.startswith("draft") for v in a.variants.split(",")):
        DRAFT[0] = blob_of(a.draft)
    http("/api/generate", {"model": a.model, "keep_alive": 0, "prompt": "", "stream": False}, 60, port=11434)   # libera a RAM da principal
    time.sleep(3)
    if avail_mb() < 6500:
        http("/api/generate", {"model": a.model, "prompt": "oi", "stream": False, "keep_alive": "24h", "options": {"num_predict": 1, "num_ctx": 8192}}, 300, port=11434)
        raise SystemExit(f"pouca memória disponível ({avail_mb()} MB): abortei e recarreguei o modelo")
    results = []
    try:
        for v in a.variants.split(","):
            results.append(run_variant(v, blob, a.n))
    finally:
        try:
            http("/api/generate", {"model": a.model, "prompt": "oi", "stream": False, "keep_alive": "24h", "options": {"num_predict": 1, "num_ctx": 8192}}, 300, port=11434)
        except Exception as exc:
            print("aviso: não recarreguei o modelo na principal:", exc)
        (ROOT / "data" / "bench_spec.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
    base = next((r for r in results if r["variant"] == "base"), None)
    for r in results:
        line = []
        for task, d in r["tasks"].items():
            same = base and base["tasks"][task]["text"] == d["text"]
            gain = f"{d['gen_tok_s'] / base['tasks'][task]['gen_tok_s']:.2f}x" if base and base["tasks"][task]["gen_tok_s"] else "-"
            line.append(f"{task} {d['gen_tok_s']} tok/s ({gain}{', saída igual' if same else ', SAÍDA DIFERENTE'})")
        print(f"{r['variant']}: " + " | ".join(line))


if __name__ == "__main__":
    sys.exit(main())
