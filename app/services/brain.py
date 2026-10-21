"""Cliente fino do Ollama com suporte a function calling (tool use)."""
import json
import logging
from collections.abc import AsyncIterator

import httpx

from app.core.config import settings

log = logging.getLogger(__name__)


class BrainError(Exception):
    """Falha ao falar com o Ollama."""


NO_THINK_PREFIXES = ("qwen3", "gemma4", "granite")   # modelos com modo "pensar": por padrão pensam em voz alta (minutos no PC); qwen2.5 NÃO aceita o campo


def no_think(model: str) -> bool:
    """Este modelo precisa de `think: false` na requisição (e os que não têm o modo recusariam o campo)."""
    return model.startswith(NO_THINK_PREFIXES)


class OllamaBrain:
    """Uma chamada ao `/api/chat` do Ollama, sem estado.

    Histórico, ferramentas e laço de decisão ficam em `agent.py`; aqui só há transporte.
    """

    def __init__(self, base_url: str | None = None, model: str | None = None) -> None:
        # None = ler de `settings` a cada chamada (mesmo comportamento do Assistant).
        self._base_url = base_url
        self._model = model

    async def chat_stream(self, messages: list[dict], tools: list[dict] | None = None) -> AsyncIterator[str | dict]:
        """Chama o `/api/chat` com `stream: true`.

        Emite cada pedaço de texto (`str`) assim que o Ollama o produz e, por último, UM `dict` com a
        mensagem completa do assistente: `content` e, se houver, `tool_calls`
        (`[{"function": {"name": ..., "arguments": {...}}}]`). Quando o modelo decide chamar ferramentas,
        normalmente não há texto a emitir, só o `dict` final.
        """
        payload: dict = {
            "model": self._model or settings.ollama_model,
            "stream": True,
            "options": {"num_ctx": settings.ollama_num_ctx},
            "keep_alive": settings.ollama_keep_alive,
            "messages": messages,
        }
        if no_think(self._model or settings.ollama_model):
            payload["think"] = False  # Qwen3/Gemma 4/Granite "pensam" em voz alta por padrão: isso custa minutos por resposta
        if tools:
            payload["tools"] = tools
            payload["options"]["temperature"] = 0.2  # chamadas de ferramenta pedem saída mais determinística
        parts: list[str] = []
        tool_calls: list[dict] = []
        try:
            async with httpx.AsyncClient(base_url=self._base_url or settings.ollama_url, timeout=settings.ollama_timeout) as client:
                async with client.stream("POST", "/api/chat", json=payload) as r:
                    r.raise_for_status()
                    async for line in r.aiter_lines():
                        if not line:
                            continue
                        chunk = json.loads(line)
                        if "error" in chunk:
                            raise BrainError(f"Ollama retornou erro: {chunk['error']}")
                        msg = chunk.get("message", {})
                        tool_calls.extend(msg.get("tool_calls") or [])
                        if piece := msg.get("content"):
                            parts.append(piece)
                            yield piece
                        if chunk.get("done"):
                            self._log_usage(chunk)
                            break
        except (httpx.HTTPError, ValueError) as exc:  # ValueError cobre JSONDecodeError
            raise BrainError(f"Ollama indisponível ou com resposta inválida: {exc!r}") from exc
        final: dict = {"role": "assistant", "content": "".join(parts)}
        if tool_calls:
            final["tool_calls"] = tool_calls
        yield final

    @staticmethod
    def _log_usage(chunk: dict) -> None:
        if "prompt_eval_count" in chunk:  # uso real de tokens, para conferir o orçamento
            used = chunk["prompt_eval_count"] + chunk.get("eval_count", 0)
            log.info("tokens prompt=%s resposta=%s total=%s/%s", chunk["prompt_eval_count"], chunk.get("eval_count"), used, settings.ollama_num_ctx)


brain = OllamaBrain()
