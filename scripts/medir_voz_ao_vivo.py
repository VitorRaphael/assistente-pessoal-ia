#!/usr/bin/env python3
"""Mede a conversa ao vivo de ponta a ponta no servidor REAL (127.0.0.1:8000): fala sintética em português, degradada como um microfone ruim,
enviada como o app envia (WAV 16 kHz mono). Mostra o tempo até a transcrição, até a 1ª frase falada e até o fim. Só frases inofensivas
(consulta, conversa): nada de comandos que mudem o sistema. Uso: venv/bin/python -m scripts.medir_voz_ao_vivo"""
import asyncio
import io
import json
import time
import wave
from pathlib import Path

import numpy as np
import websockets

from scripts.bench_voz import degrade, synth

PHRASES = ["Como está a carga do computador agora?", "Me explica em duas frases o que é um processo no sistema operacional."]
URL = "ws://127.0.0.1:8000/ws?session_id=bench-voz"


def wav16k(x):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()


async def one(phrase):
    token = Path("data/local_token").read_text().strip()
    audio = wav16k(degrade(*synth(phrase)))
    async with websockets.connect(URL, subprotocols=["jarvis", f"tk.{token}"], max_size=None) as ws:
        await ws.recv()   # ready
        await ws.send("\x01live:on")
        t0 = time.time()
        await ws.send(audio)
        t = {}
        frames = 0
        async for m in ws:
            now = time.time() - t0
            if isinstance(m, bytes):
                frames += 1
                t.setdefault("1ª frase falada", now)
                continue
            ev = json.loads(m)
            if ev["type"] == "transcript":
                t["transcrição"] = now
                t["texto"] = ev["message"]
            elif ev["type"] == "token":
                t.setdefault("1º token", now)
            elif ev["type"] == "done":
                t["texto pronto"] = now
            elif ev["type"] == "speech_end":
                t["fim da fala"] = now
                break
            elif ev["type"] == "error":
                t["erro"] = ev.get("message")
                break
    return phrase, t, frames


async def main():
    for p in PHRASES:
        phrase, t, frames = await one(p)
        print(f"\n“{phrase}”\n  ouvido como: “{t.get('texto')}”")
        for k in ("transcrição", "1º token", "1ª frase falada", "texto pronto", "fim da fala"):
            if k in t:
                print(f"  {k:16s} {t[k]:5.2f} s")
        print(f"  frases em áudio: {frames}" + (f" · ERRO: {t['erro']}" if "erro" in t else ""))


if __name__ == "__main__":
    asyncio.run(main())
