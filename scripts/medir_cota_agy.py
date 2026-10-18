#!/usr/bin/env python3
"""Mede a cota real do Antigravity CLI no plano do usuário (docs/Plano-App-e-Tri-IA.md, Etapa 5). GASTA A ASSINATURA: só com ordem dele.

Faz chamadas mínimas (`agy -p "Responda apenas: ok"`, modelo barato, pasta vazia) em sequência e para no primeiro resultado diferente de
SUCCESS, quando o texto indicar limite, ou em --max chamadas. Grava cada chamada em data/cota_agy.jsonl. Uso: scripts/medir_cota_agy.py [--max 100]
"""
import argparse
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

LIMIT_WORDS = ("quota", "rate limit", "rate-limit", "exhaust", "resource_exhausted", "too many requests", "limit reached", "credits")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=int, default=5)
    ap.add_argument("--confirmo-gastar", action="store_true", help="obrigatório: cada chamada gasta ~11,8 mil tokens da SUA cota do Gemini")
    ap.add_argument("--model", default="gemini-3.8-flash-low")
    a = ap.parse_args()
    if not a.confirmo_gastar:
        raise SystemExit(f"Cada chamada gasta ~11,8 mil tokens da sua cota (o prompt fixo do agy); {a.max} chamadas = ~{a.max * 11.8:.0f} mil. "
                         "Em 2026-10-18 uma medição de 144 chamadas (1,7 milhão de tokens) consumiu a janela de 5 h. Use --confirmo-gastar se for mesmo preciso.")
    binary = shutil.which("agy") or str(Path("~/.local/bin/agy").expanduser())
    log = Path(__file__).resolve().parent.parent / "data" / "cota_agy.jsonl"
    log.parent.mkdir(exist_ok=True)
    start = time.time()
    with tempfile.TemporaryDirectory(prefix="jarvis-cota-") as cwd, log.open("a") as out:
        for i in range(1, a.max + 1):
            t0 = time.time()
            p = subprocess.run([binary, "-p", "Responda apenas: ok", "--output-format", "json", "--effort", "low", "--model", a.model],
                               cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=180)
            raw = (p.stdout + p.stderr)
            try:
                d = json.loads(p.stdout)
            except ValueError:
                d = {}
            status = d.get("status", f"sem-json(rc={p.returncode})")
            rec = {"n": i, "ts": t0, "dt": round(time.time() - t0, 1), "status": status, "tokens": (d.get("usage") or {}).get("total_tokens"),
                   "limite_no_texto": status != "SUCCESS" and any(w in raw.lower() for w in LIMIT_WORDS), "trecho": raw[:300] if status != "SUCCESS" else ""}
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out.flush()
            print(f"{i:3d} {status} {rec['dt']}s tokens={rec['tokens']}" + ("  <-- LIMITE?" if rec["limite_no_texto"] or status != "SUCCESS" else ""), flush=True)
            if status != "SUCCESS" or rec["limite_no_texto"]:
                print("parei:", raw[:400])
                return 0
    print(f"{a.max} chamadas sem limite em {round(time.time() - start)} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
