# Projeto-jarvis

JARVIS: assistente pessoal **local-first** (FastAPI + Ollama `gemma4:e4b`), com voz (Faster-Whisper + Piper),
controle de RGB da RAM (OpenRGB), abrir apps/sites, controle de mídia (MPRIS) e acesso remoto seguro via Tailscale.

- Documentação e estado atual: [`docs/contexto.md`](docs/contexto.md) (vault Obsidian em `docs/`).
- Rodar: `python -m venv venv && venv/bin/pip install -r requirements.txt && cp .env.example .env && venv/bin/uvicorn app.main:app`
- Testes: `venv/bin/python -m pytest`
