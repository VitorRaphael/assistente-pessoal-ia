#!/usr/bin/env python3
"""Mede se o Ollama (CPU ou iGPU) atrapalha o vídeo do tablet (Sunshine) e quanto o modelo rende, no Ollama PRINCIPAL (11434).

Enquanto roda o mesmo prompt de ~2.600 tokens, amostra a cada 0,5 s: pacotes/s enviados pela placa de rede (o vídeo do tablet é quase todo o tráfego)
e a ocupação da GPU. Tela parada gera ~30 quadros/s mínimos, então QUEDA de pacotes/s = codificador sem tempo de GPU.
Uso: scripts/teste_igpu_sunshine.py RÓTULO   (grava em data/teste_igpu_sunshine.jsonl)
"""
import json
import statistics as st
import sys
import threading
import time
import urllib.request
from pathlib import Path

IFACE = "enp3s0"
SENT = ("O sistema Jarvis registra cada tarefa em um arquivo e mostra o resultado em um painel com a hora, o executor, o tempo gasto e o motivo "
        "da escolha. ")


def tx_packets():
    for line in open("/proc/net/dev"):
        if line.strip().startswith(IFACE + ":"):
            return int(line.split()[10])
    return 0


def gpu_busy():
    try:
        return int(open("/sys/class/drm/card0/device/gpu_busy_percent").read())
    except OSError:
        return -1


def sample(seconds=None, stop=None):
    pps, gpu, last, t0 = [], [], tx_packets(), time.time()
    while (stop is None or not stop.is_set()) and (seconds is None or time.time() - t0 < seconds):
        time.sleep(0.5)
        now = tx_packets()
        pps.append((now - last) * 2)
        gpu.append(gpu_busy())
        last = now
    return pps, gpu


def summary(pps, gpu):
    return {"amostras": len(pps), "pps_mediana": st.median(pps), "pps_min": min(pps), "pps_p10": sorted(pps)[len(pps) // 10],
            "gpu_media": round(st.mean(gpu), 1), "gpu_max": max(gpu)}


def main():
    label = sys.argv[1]
    idle = summary(*sample(10))
    stop, box = threading.Event(), {}
    th = threading.Thread(target=lambda: box.update(zip(("pps", "gpu"), sample(stop=stop))))
    th.start()
    prompt = f"Documento {int(time.time()) % 100000}. " + SENT * 70 + "\nResuma em uma frase."
    body = {"model": "qwen2.5:7b", "prompt": prompt, "stream": False, "keep_alive": "24h",
            "options": {"num_predict": 48, "temperature": 0, "num_ctx": 8192}}
    t0 = time.time()
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    r = json.loads(urllib.request.urlopen(req, timeout=900).read())
    total = round(time.time() - t0, 1)
    stop.set()
    th.join()
    out = {"label": label, "ocioso": idle, "durante_o_modelo": summary(box["pps"], box["gpu"]), "prompt_tokens": r["prompt_eval_count"],
           "prefill_tok_s": round(r["prompt_eval_count"] / (r["prompt_eval_duration"] / 1e9), 1),
           "gen_tok_s": round(r["eval_count"] / (r["eval_duration"] / 1e9), 2), "total_s": total}
    Path(__file__).resolve().parent.parent.joinpath("data", "teste_igpu_sunshine.jsonl").open("a").write(json.dumps(out) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
