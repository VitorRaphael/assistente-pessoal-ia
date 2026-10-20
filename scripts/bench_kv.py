#!/usr/bin/env python3
"""Teste A/B do cache KV quantizado (docs/Fase-A-Velocidade.md): f16 (padrão) x q8_0 x q4_0, e o contexto maior que cada um permite.

Sobe uma SEGUNDA instância do Ollama em 127.0.0.1:11500 (não toca no serviço do Jarvis; descarrega o modelo da principal antes e recarrega
no fim, como bench_igpu.py). Mede memória da GPU compartilhada (GTT, onde o modelo vive na iGPU), velocidade de leitura/geração e se as
respostas (temperatura 0) continuam iguais às do f16. Resultado em data/bench_kv.json. Recusa rodar com treino em andamento.
Uso: scripts/bench_kv.py [--model qwen2.5:7b]"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench_igpu as b  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SENT = ("O Jarvis registra cada tarefa em um arquivo e mostra o resultado em um painel com a hora, o executor, o tempo gasto e o motivo da escolha. ")
QA = ["Quanto é 17 vezes 23? Responda só o número.", "Liste os 3 maiores planetas do sistema solar, em ordem, separados por vírgula.",
      "Explique em duas frases por que o céu é azul.", "Em Python, escreva uma função que inverte uma string, só o código."]


def gtt_mb():
    for d in Path("/sys/class/drm").glob("card*/device"):
        f = d / "mem_info_gtt_used"
        if f.exists():
            return int(f.read_text()) // 2**20
    return -1


def case(label, env, ctx, model):
    proc = b.start({"OLLAMA_IGPU_ENABLE": "1", "OLLAMA_VULKAN": "1", **env})
    out = {"label": label, "env": env, "ctx": ctx}
    try:
        b.call(b.TEST, "/api/generate", {"model": model, "prompt": "oi", "stream": False, "options": {"num_predict": 1, "num_ctx": ctx}}, 900)
        out["gtt_mb"] = gtt_mb()
        out["ram_disp_mb"] = b.avail_mb()
        ps = json.loads(__import__("urllib.request").request.urlopen(b.TEST + "/api/ps", timeout=5).read())
        out["ps_size_mb"] = round(ps["models"][0]["size"] / 2**20) if ps.get("models") else None
        pre = []
        for k in range(2):   # prefixo diferente a cada rodada: sem cache de prefixo
            r = b.call(b.TEST, "/api/generate", {"model": model, "prompt": f"Documento {k + 7000}. " + SENT * 60 + "\nResuma em uma frase.", "stream": False,
                                                  "options": {"num_predict": 40, "temperature": 0, "num_ctx": ctx}}, 900)
            pre.append((round(r["prompt_eval_count"] / (r["prompt_eval_duration"] / 1e9), 1), round(r["eval_count"] / (r["eval_duration"] / 1e9), 2)))
        out["prefill_tok_s"], out["gen_tok_s"] = pre[-1]
        out["answers"] = []
        for q in QA:
            r = b.call(b.TEST, "/api/chat", {"model": model, "stream": False, "messages": [{"role": "user", "content": q}],
                                              "options": {"temperature": 0, "seed": 1, "num_predict": 80, "num_ctx": ctx}}, 900)
            out["answers"].append(r["message"]["content"].strip())
        out["gtt_mb_depois"] = gtt_mb()
        print({k: v for k, v in out.items() if k != "answers"}, flush=True)
    finally:
        b.stop(proc)
        time.sleep(4)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5:7b")
    a = ap.parse_args()
    if (ROOT / "data" / "treino_em_andamento").exists():
        raise SystemExit("há treino em andamento: não rodei")
    b.call(b.MAIN, "/api/generate", {"model": a.model, "keep_alive": 0, "prompt": "", "stream": False}, 60)
    time.sleep(4)
    if b.avail_mb() < 6000:
        b.call(b.MAIN, "/api/generate", {"model": a.model, "prompt": "oi", "stream": False, "keep_alive": "24h", "options": {"num_predict": 1, "num_ctx": 8192}}, 300)
        raise SystemExit(f"pouca memória disponível ({b.avail_mb()} MB): abortei e recarreguei")
    fa = {"OLLAMA_FLASH_ATTENTION": "1"}
    results = []
    try:
        results.append(case("f16 ctx8192", {}, 8192, a.model))
        results.append(case("q8_0 ctx8192", {**fa, "OLLAMA_KV_CACHE_TYPE": "q8_0"}, 8192, a.model))
        results.append(case("q4_0 ctx8192", {**fa, "OLLAMA_KV_CACHE_TYPE": "q4_0"}, 8192, a.model))
        results.append(case("q8_0 ctx16384", {**fa, "OLLAMA_KV_CACHE_TYPE": "q8_0"}, 16384, a.model))
    finally:
        try:
            b.call(b.MAIN, "/api/generate", {"model": a.model, "prompt": "oi", "stream": False, "keep_alive": "24h", "options": {"num_predict": 1, "num_ctx": 8192}}, 300)
        except Exception as exc:
            print("aviso: não recarreguei o modelo na principal:", exc)
        (ROOT / "data" / "bench_kv.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
    base = results[0]
    for r in results:
        same = sum(x == y for x, y in zip(r["answers"], base["answers"]))
        print(f"{r['label']}: GTT {r['gtt_mb']} MB (modelo {r['ps_size_mb']} MB) · leitura {r['prefill_tok_s']} · geração {r['gen_tok_s']} tok/s · respostas iguais ao f16: {same}/{len(QA)}")


if __name__ == "__main__":
    sys.exit(main())
