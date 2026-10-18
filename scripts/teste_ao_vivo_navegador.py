#!/usr/bin/env python3
"""Teste de ponta a ponta da conversa ao vivo NO NAVEGADOR (Chrome de verdade, microfone falso tocando uma frase em português).
Sobe/usa uma instância de teste em http://localhost:8011 (ver docs/Conversa-ao-Vivo.md), liga o "ao vivo" e mostra os tempos que o app registra
no console (?debug). Uso: venv/bin/python -m scripts.teste_ao_vivo_navegador "Como está a carga do computador agora?" """
import asyncio
import io
import json
import subprocess
import sys
import time
import urllib.request
import wave

import numpy as np
import websockets

from scripts.bench_voz import degrade, synth

PHRASE = sys.argv[1] if len(sys.argv) > 1 else "Como está a carga do computador agora?"
URL = "http://localhost:8011/?debug"


def mic_wav(path):
    voice = degrade(*synth(PHRASE), snr_db=18)
    x = np.concatenate([np.zeros(16000 * 2), voice, np.zeros(16000 * 14)])
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())


async def main():
    mic = "/tmp/claude-1000/e2e/mic.wav"
    mic_wav(mic)
    chrome = subprocess.Popen(["google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--remote-debugging-port=9333",
                               "--user-data-dir=/tmp/claude-1000/e2e/chrome", "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                               f"--use-file-for-fake-audio-capture={mic}%noloop", "--autoplay-policy=no-user-gesture-required", "--mute-audio", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            try:
                tabs = json.loads(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=1).read())
                page = next(t for t in tabs if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.5)
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=None) as cdp:
            n = 0

            async def call(method, **params):
                nonlocal n
                n += 1
                await cdp.send(json.dumps({"id": n, "method": method, "params": params}))
                return n
            await call("Runtime.enable")
            await call("Page.enable")
            await call("Page.navigate", url=URL)
            t0 = time.time()
            clicked = False
            while time.time() - t0 < 38:
                try:
                    m = json.loads(await asyncio.wait_for(cdp.recv(), 1))
                except asyncio.TimeoutError:
                    m = {}
                if not clicked and time.time() - t0 > 4:   # página carregada e conectada: liga o ao vivo
                    clicked = True
                    await call("Runtime.evaluate", expression="document.getElementById('mic').click()", userGesture=True)
                if m.get("method") == "Runtime.consoleAPICalled":
                    args = [a.get("value", a.get("description", "")) for a in m["params"]["args"]]
                    if args and args[0] == "[live]":
                        print(f"{time.time() - t0:5.1f}s ", *args[2:])
                elif m.get("method") == "Runtime.exceptionThrown":
                    print("ERRO NA PÁGINA:", m["params"]["exceptionDetails"].get("exception", {}).get("description", "")[:200])
    finally:
        chrome.terminate()


if __name__ == "__main__":
    asyncio.run(main())
