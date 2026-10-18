#!/usr/bin/env python3
"""Banca de teste da voz (conversa ao vivo): precisão (taxa de erro de palavras) e tempo do reconhecimento por modelo/parâmetro.
Gera frases em português com o Piper, estraga o áudio (ruído a ~12 dB, corte de agudos, volume baixo) para parecer um microfone de celular
e mede cada configuração. Uso: scripts/bench_voz.py small medium large-v3-turbo"""
import io
import re
import sys
import time
import wave

import numpy as np

PHRASES = [
    "Jarvis, apaga as luzes da RAM",
    "Qual é a temperatura do computador agora?",
    "Abre o YouTube do Renato Cariani",
    "Desliga o notebook, por favor",
    "Me explica em duas frases o que é um processo no sistema operacional",
    "Muda a cor da memória para azul claro e depois me diz como está a carga do PC",
    "Pede para o Gemini resumir o arquivo readme ponto md",
    "Ativa a Sexta Feira e coloca o notebook à esquerda do monitor",
]
PROMPT = "Jarvis, Sexta Feira, notebook, PC, Tailscale, Spotify, YouTube, Gmail, WhatsApp, terminal, Gemini, Claude, RAM."


def synth(text):
    from piper import PiperVoice
    v = PiperVoice.load("data/voices/pt_BR-faber-medium.onnx")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        v.synthesize_wav(text, w)
    buf.seek(0)
    with wave.open(buf) as w:
        sr, raw = w.getframerate(), w.readframes(w.getnframes())
    return sr, np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def degrade(sr, x, snr_db=12, seed=3):
    rng = np.random.default_rng(seed)
    n = len(x)
    f = np.fft.rfft(x)
    f[int(len(f) * 0.62):] *= 0.15                       # corta agudos (microfone ruim)
    x = np.fft.irfft(f, n)
    x = x * (0.18 / (np.max(np.abs(x)) + 1e-9))          # fala baixa
    noise = rng.standard_normal(n)
    noise = np.convolve(noise, np.ones(8) / 8, mode="same") # ruído "rosado"
    noise *= np.sqrt(np.mean(x ** 2) / (10 ** (snr_db / 10))) / (np.std(noise) + 1e-9)
    y = np.clip(x + noise, -1, 1)
    # reamostra para 16 kHz (o que o app envia)
    idx = np.linspace(0, len(y) - 1, int(len(y) * 16000 / sr))
    return np.interp(idx, np.arange(len(y)), y).astype(np.float32)


def norm(t):
    return re.sub(r"[^a-z0-9 ]", "", t.lower().replace("ç", "c").replace("ã", "a").replace("á", "a").replace("é", "e").replace("ê", "e").replace("í", "i")
                  .replace("ó", "o").replace("ô", "o").replace("ú", "u").replace("à", "a")).split()


def wer(ref, hyp):
    r, h = norm(ref), norm(hyp)
    d = np.zeros((len(r) + 1, len(h) + 1), dtype=int)
    d[:, 0], d[0, :] = np.arange(len(r) + 1), np.arange(len(h) + 1)
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            d[i, j] = min(d[i - 1, j] + 1, d[i, j - 1] + 1, d[i - 1, j - 1] + (r[i - 1] != h[j - 1]))
    return d[len(r), len(h)] / max(1, len(r))


def main():
    from faster_whisper import WhisperModel
    clips = [(p, degrade(*synth(p))) for p in PHRASES]
    print(f"{len(clips)} frases, {sum(len(a) for _, a in clips) / 16000:.1f} s de áudio no total")
    for name in sys.argv[1:] or ["small"]:
        t0 = time.time()
        m = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=8)
        load = time.time() - t0
        m.transcribe(clips[0][1], language="pt", beam_size=1)   # aquecimento
        for label, kw in (("beam1", dict(beam_size=1)), ("beam5+prompt", dict(beam_size=5, initial_prompt=PROMPT, condition_on_previous_text=False)),
                          ("beam2+prompt", dict(beam_size=2, initial_prompt=PROMPT, condition_on_previous_text=False))):
            errs, t = [], 0.0
            for ref, audio in clips:
                t1 = time.time()
                segs, _ = m.transcribe(audio, language="pt", vad_filter=True, temperature=0, **kw)
                hyp = " ".join(s.text for s in segs)
                t += time.time() - t1
                errs.append(wer(ref, hyp))
            print(f"{name:18s} {label:13s} carga {load:4.1f}s · tempo/frase {t / len(clips):.2f}s · erro de palavras {100 * np.mean(errs):.1f}%")
        del m


if __name__ == "__main__":
    main()
