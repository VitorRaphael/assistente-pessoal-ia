"""Cliente de microfone do JARVIS: grava a voz, envia ao servidor e fala a resposta.

Padrão: WebSocket `/ws` em streaming (`client/voice_stream.py`): começa a falar na primeira frase pronta,
reconecta sozinho se o servidor cair. `--http` usa o caminho antigo (`/voice/chat`, WAV completo).

Uso (a partir de ~/Projeto Jarvis, com o venv):
    venv/bin/python -m client.mic_client                 # Enter para começar e Enter para parar
    venv/bin/python -m client.mic_client --seconds 5     # grava 5 s fixos
    venv/bin/python -m client.mic_client --loop          # conversa contínua (Ctrl+C sai)
    venv/bin/python -m client.mic_client --http          # sem streaming
    venv/bin/python -m client.mic_client --host 192.168.50.8        # servidor remoto (porta 8000)
    venv/bin/python -m client.mic_client --url ws://192.168.50.8:8000/ws   # ou URL completa
    # LAN + Tailscale: repita --url (ou JARVIS_SERVER_URLS=a,b); usa o primeiro que responder em /health
    venv/bin/python -m client.mic_client --url http://192.168.50.8:8000 --url https://jarvis-machine.tailXXXX.ts.net
    JARVIS_SERVER_HOST=192.168.50.8 venv/bin/python -m client.mic_client   # ou por variável de ambiente

Requer `sounddevice` (e a lib de sistema PortAudio: `sudo apt install libportaudio2`).
"""

import argparse
import asyncio
import io
import sys
import wave
from urllib.parse import unquote

import httpx
import numpy as np

from client.config import ServerAddressError, pick_server, resolve_server_urls, resolve_timeout, to_ws_url

SAMPLE_RATE = 16000  # o Whisper trabalha em 16 kHz mono


def _sd():
    try:
        import sounddevice as sd
    except OSError as exc:  # PortAudio ausente
        sys.exit(f"sounddevice indisponível ({exc}). Instale: sudo apt install libportaudio2")
    return sd


def to_wav_bytes(samples: np.ndarray, rate: int = SAMPLE_RATE) -> bytes:
    """int16 mono -> bytes de um WAV."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.asarray(samples, dtype=np.int16).tobytes())
    return buf.getvalue()


def from_wav_bytes(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16), w.getframerate()


def record(seconds: float | None = None) -> np.ndarray:
    """Grava do microfone padrão. Sem `seconds`: Enter para começar e Enter para parar."""
    sd = _sd()
    if seconds:
        print(f"Gravando {seconds:g} s...")
        data = sd.rec(int(seconds * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="int16")
        sd.wait()
        return data[:, 0]
    chunks: list[np.ndarray] = []
    input("Pressione Enter para falar...")
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", callback=lambda d, *_: chunks.append(d.copy())):
        input("Gravando... pressione Enter para parar.")
    return np.concatenate(chunks)[:, 0] if chunks else np.zeros(0, dtype=np.int16)


def send_audio(wav: bytes, url: str = "http://127.0.0.1:8000", session_id: str = "default", timeout: float = 180.0):
    """Envia o WAV a /voice/chat. Devolve (transcrição, resposta_texto, wav_da_resposta)."""
    r = httpx.post(
        f"{url}/voice/chat",
        params={"session_id": session_id},
        files={"audio": ("fala.wav", wav, "audio/wav")},
        timeout=timeout,
    )
    if r.status_code == 422:
        return "", "", b""  # nenhuma fala detectada
    r.raise_for_status()
    return unquote(r.headers.get("x-transcript", "")), unquote(r.headers.get("x-response", "")), r.content


def play(wav: bytes) -> None:
    samples, rate = from_wav_bytes(wav)
    sd = _sd()
    sd.play(samples, rate)
    sd.wait()


def talk_once(url: str, session_id: str, seconds: float | None) -> bool:
    samples = record(seconds)
    if samples.size == 0:
        print("Nada gravado.")
        return False
    try:
        heard, answer, wav = send_audio(to_wav_bytes(samples), url, session_id)
    except httpx.ConnectError as exc:
        print(f"Sem conexão com {url} ({exc}). O servidor está ligado e o IP mudou? No servidor: hostname -I")
        return False
    except httpx.TimeoutException:
        print(f"O servidor em {url} não respondeu a tempo.")
        return False
    except httpx.HTTPError as exc:
        print(f"Erro ao falar com o JARVIS: {exc}")
        return False
    if not wav:
        print("Não ouvi nenhuma fala.")
        return False
    print(f"Você: {heard}\nJARVIS: {answer}")
    play(wav)
    return True


async def stream_loop(url: str, session_id: str, seconds: float | None, loop: bool, timeout: float = 120.0) -> None:
    """Escuta -> /ws -> fala em streaming. A gravação (bloqueante) roda em thread."""
    from client.voice_stream import ServerError, VoiceClient, VoiceConnectionError

    jarvis = VoiceClient(to_ws_url(url), session_id, on_token=lambda t: print(t, end="", flush=True), response_timeout=timeout)
    try:
        while True:
            samples = await asyncio.to_thread(record, seconds)
            if samples.size == 0:
                print("Nada gravado.")
            else:
                try:
                    print("JARVIS: ", end="", flush=True)
                    turn = await jarvis.turn(to_wav_bytes(samples))
                    print(f"\n(Você disse: {turn.transcript})" + ("  [conexão interrompida]" if turn.interrupted else ""))
                except ServerError as exc:
                    print(f"\n{'Não ouvi nenhuma fala.' if exc.code == 'no_speech' else f'Erro do JARVIS: {exc}'}")
                except VoiceConnectionError as exc:
                    print(f"\n{exc}")
            if not loop:
                break
    finally:
        await jarvis.close()


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Cliente de microfone do JARVIS")
    p.add_argument("--url", action="append", help="URL do servidor (http://IP:8000, ws://IP:8000/ws, https://nome.ts.net); repita para "
                   "vários (LAN, Tailscale...): vale o primeiro que responder. Padrão: JARVIS_SERVER_URLS/URL ou local")
    p.add_argument("--host", action="append", help="IP ou nome do servidor (ex.: 192.168.50.8, jarvis-machine); repetível; padrão: JARVIS_SERVER_HOST")
    p.add_argument("--port", type=int, help="porta do servidor (padrão 8000 ou JARVIS_SERVER_PORT)")
    p.add_argument("--timeout", type=float, help="segundos sem resposta do servidor antes de desistir (padrão 120)")
    p.add_argument("--session", default="default")
    p.add_argument("--seconds", type=float, help="duração fixa da gravação (padrão: Enter inicia/para)")
    p.add_argument("--loop", action="store_true", help="conversa contínua")
    p.add_argument("--http", action="store_true", help="usa /voice/chat (sem streaming)")
    args = p.parse_args(argv)
    try:
        candidates = resolve_server_urls(args.url, args.host, args.port)
        timeout = resolve_timeout(args.timeout)
    except ServerAddressError as exc:
        p.error(str(exc))
    url = candidates[0]
    if len(candidates) > 1 or args.url or args.host:  # endereço escolhido de propósito: confirma que responde
        chosen = pick_server(candidates)
        if chosen:
            url = chosen
        else:
            print("Nenhum servidor respondeu em /health: " + ", ".join(candidates) + ". Tentando o primeiro mesmo assim.")
    print(f"Servidor: {url}" + (f"  (candidatos: {', '.join(candidates)})" if len(candidates) > 1 else ""))
    try:
        if not args.http:
            asyncio.run(stream_loop(url, args.session, args.seconds, args.loop, timeout))
            return
        while True:
            talk_once(url, args.session, args.seconds)
            if not args.loop:
                break
    except (KeyboardInterrupt, EOFError):
        print()


if __name__ == "__main__":
    main()
