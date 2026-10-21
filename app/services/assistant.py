import asyncio
import time
import json
import logging
from collections.abc import AsyncIterator

import httpx

from app.core.config import settings
from app.services.brain import no_think
from app.services.history import history
from app.services.profile import profile, today_text

DEFAULT_SESSION = "default"

log = logging.getLogger(__name__)

SUMMARY_IDLE_SECONDS = 45.0   # espera ociosa antes de resumir (2 tentativas)
SUMMARY_IDLE_TRIES = 3
SUMMARY_RETRY_SECONDS = 600.0 # depois de uma falha

SUMMARY_PROMPT = (
    "Você mantém a memória de uma conversa entre um usuário e o assistente JARVIS. "
    "Atualize o resumo existente incorporando as novas mensagens. Escreva em terceira pessoa "
    "('O usuário se chama X, mora em Y...'). Preserve TODOS os fatos do usuário (nome, cidade, números, "
    "pets, preferências, decisões) exatamente como ditos; não invente nada e não acrescente interpretações. "
    "Descarte cumprimentos e perguntas triviais já respondidas. "
    "Responda somente com o texto do resumo, sem títulos nem rótulos, com no máximo 150 palavras."
)


def estimate_tokens(text: str) -> int:
    """Estimativa barata de tokens (o Ollama só informa o valor real depois da chamada)."""
    return int(len(text) / settings.chars_per_token) + 4  # +4: overhead de formatação por mensagem


def _log_usage(chunk: dict, session_id: str) -> None:
    """Registra o uso real de tokens informado pelo Ollama."""
    if "prompt_eval_count" in chunk:
        used = chunk["prompt_eval_count"] + chunk.get("eval_count", 0)
        log.info(
            "tokens sessão=%s prompt=%s resposta=%s total=%s/%s",
            session_id, chunk["prompt_eval_count"], chunk.get("eval_count"), used, settings.ollama_num_ctx,
        )


KEEP_TRACE_LAST = 8      # só as últimas mensagens carregam o trace de ferramentas (serve de exemplo ao modelo); o resto é texto
OLD_REPLY_CHARS = 400    # resposta antiga maior que isso é encurtada no prompt (o texto inteiro continua no histórico/banco)


def prune_history(kept: list[dict]) -> list[dict]:
    """Poda DETERMINÍSTICA (sem LLM, ideia do Hermes Agent) das mensagens antigas que vão ao prompt: remove traces de ferramenta antigos
    (44% das mensagens guardadas são trace) e encurta respostas longas antigas. Menos tokens = menos prefill (83 tok/s) e sem gastar a vaga do modelo."""
    cut = max(len(kept) - KEEP_TRACE_LAST, 0)
    out: list[dict] = []
    for i, m in enumerate(kept):
        if i < cut:
            if m["role"] == "tool" or "tool_calls" in m:
                continue
            if len(m["content"]) > OLD_REPLY_CHARS:
                m = {**m, "content": m["content"][:OLD_REPLY_CHARS].rstrip() + " […]"}
        out.append(m)
    return out


class AssistantError(Exception):
    """Falha ao obter resposta do LLM local."""


class Assistant:
    """Cérebro do JARVIS: conversa com um LLM local via Ollama."""

    def __init__(self) -> None:
        self._locks: dict[str, asyncio.Lock] = {}
        self._tasks: set[asyncio.Task] = set()
        self._retry_after: dict[str, float] = {}   # sessão -> momento (monotonic) antes do qual não tenta resumir de novo
        self.busy = lambda: False                  # o Agent troca por "há pedido em andamento?" (o Ollama só tem 1 vaga)

    @staticmethod
    def _payload(message: str, session_id: str, stream: bool, reserve: int = 0) -> dict:
        """`reserve`: tokens já ocupados por algo fora das mensagens (ex.: schemas de ferramentas)."""
        summary, recent = history.context(session_id)
        memory = [{"role": "system", "content": f"Memória de conversas anteriores com este usuário (fatos verdadeiros): {summary}"}] if summary else []
        about = profile.text()
        system = settings.system_prompt + f"\nHoje é {today_text()}."   # só o dia: a hora no prompt quebraria o cache de prefixo a cada minuto
        if about:
            system += "\n\nPerfil do usuário (escrito por ele; use para personalizar escolhas, tom e sugestões, sem recitar nem inventar além disto):\n" + about
        board = history.tasks(session_id)
        if board and board[-1]["status"] == "em andamento" and board[-1]["pedido"] == " ".join(message.split())[:200]:   # o pedido ATUAL já está no quadro; repetido no prompt, o Gemma o tratava como pendência ("seu último pedido está em andamento...")
            board = board[:-1]
        if board:   # memória de trabalho: o que foi pedido NESTA conversa e em que pé está cada coisa
            system += "\n\nPedidos desta conversa (do mais antigo ao mais novo; é o seu quadro de tarefas, confie nele; são só contexto: a mensagem do usuário é sempre a última, responda a ela):\n" + "\n".join(
                f"- {t['hora']} \"{t['pedido']}\" → {t['status']}" + (f": {t['resultado']}" if t["resultado"] else "") for t in board)
        head = [{"role": "system", "content": system}, *memory]
        user = {"role": "user", "content": message}
        # Orçamento por tokens: descarta as mensagens mais antigas até caber na janela.
        budget = settings.ollama_num_ctx - settings.reply_reserve_tokens - reserve
        used = sum(estimate_tokens(m["content"]) for m in (*head, user))
        kept: list[dict] = []
        for m in reversed(recent):
            used += estimate_tokens(m["content"] + (json.dumps(m["tool_calls"]) if "tool_calls" in m else ""))
            if used > budget:
                break
            kept.append(m)
        kept.reverse()
        kept = prune_history(kept)
        # O corte (orçamento/teto) não pode deixar um trace de ferramenta órfão no começo do histórico.
        while kept and (kept[0]["role"] == "tool" or "tool_calls" in kept[0]):
            kept.pop(0)
        if len(kept) < len(recent):
            log.info("sessão=%s: %d mensagens antigas fora do prompt (orçamento de %d tokens)", session_id, len(recent) - len(kept), budget)
        payload = {
            "model": settings.ollama_model,
            "stream": stream,
            "options": {"num_ctx": settings.ollama_num_ctx},
            "keep_alive": settings.ollama_keep_alive,
            "messages": [*head, *kept, user],
        }
        if no_think(settings.ollama_model):
            payload["think"] = False
        return payload

    def schedule_summary(self, session_id: str) -> None:
        """Dispara a sumarização em segundo plano, se houver mensagens antigas demais."""
        if not self._needs_summary(session_id) or time.monotonic() < self._retry_after.get(session_id, 0.0):
            return
        task = asyncio.create_task(self._summarize_safely(session_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @staticmethod
    def _needs_summary(session_id: str) -> bool:
        pending = history.pending(session_id)
        if len(pending) >= settings.history_summary_trigger:
            return True
        return sum(estimate_tokens(c) for _, _, c in pending) >= settings.history_summary_token_trigger

    async def _summarize_safely(self, session_id: str) -> None:
        # O llama-server tem 1 vaga: resumir logo depois da resposta põe o PRÓXIMO pedido do usuário na fila (20-35 s). Espera ocioso.
        for _ in range(SUMMARY_IDLE_TRIES):
            await asyncio.sleep(SUMMARY_IDLE_SECONDS)
            if not self.busy():
                break
        else:
            return  # não ficou ocioso: tenta no próximo turno
        try:
            await self.summarize_if_needed(session_id)
        except AssistantError:
            self._retry_after[session_id] = time.monotonic() + SUMMARY_RETRY_SECONDS   # sem martelar o Ollama a cada turno
            log.warning("Falha ao resumir a sessão %s; nova tentativa em %d s", session_id, SUMMARY_RETRY_SECONDS, exc_info=True)

    async def summarize_if_needed(self, session_id: str) -> bool:
        """Funde as mensagens antigas no resumo corrido, mantendo as mais recentes intactas."""
        lock = self._locks.setdefault(session_id, asyncio.Lock())
        async with lock:
            pending = history.pending(session_id)
            if not self._needs_summary(session_id):
                return False
            old = pending[: max(len(pending) - settings.history_keep_recent, 0)]
            if not old:
                return False
            previous = history.summary(session_id)
            transcript = "\n".join(f"{role}: {content}" for _, role, content in old)
            prompt = f"[RESUMO EXISTENTE]\n{previous[0] if previous else '(vazio)'}\n\n[NOVAS MENSAGENS]\n{transcript}"
            payload = {
                "model": settings.ollama_model,
                "stream": False,
                "options": {"num_ctx": settings.ollama_num_ctx, "num_predict": 256},
                "keep_alive": settings.ollama_keep_alive,
                "messages": [{"role": "system", "content": SUMMARY_PROMPT}, {"role": "user", "content": prompt}],
            }
            if no_think(settings.ollama_model):
                payload["think"] = False
            try:
                async with httpx.AsyncClient(base_url=settings.ollama_url, timeout=settings.ollama_timeout) as client:
                    r = await client.post("/api/chat", json=payload)
                    r.raise_for_status()
                    text = r.json()["message"]["content"].strip()
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                raise AssistantError(f"Falha ao resumir: {exc!r}") from exc
            if not text:
                return False
            history.set_summary(session_id, text, old[-1][0])
            return True

    async def respond(self, message: str, session_id: str = DEFAULT_SESSION) -> str:
        payload = self._payload(message, session_id, stream=False)
        try:
            async with httpx.AsyncClient(base_url=settings.ollama_url, timeout=settings.ollama_timeout) as client:
                r = await client.post("/api/chat", json=payload)
                r.raise_for_status()
                data = r.json()
                answer = data["message"]["content"].strip()
                _log_usage(data, session_id)
        except httpx.HTTPError as exc:
            raise AssistantError(f"Ollama indisponível ou com erro: {exc!r}") from exc
        # Só grava o par pergunta/resposta quando o LLM respondeu com sucesso.
        history.add(session_id, ("user", message), ("assistant", answer))
        self.schedule_summary(session_id)
        return answer

    async def respond_stream(self, message: str, session_id: str = DEFAULT_SESSION) -> AsyncIterator[str]:
        """Gera a resposta em pedaços, conforme o Ollama os produz."""
        payload = self._payload(message, session_id, stream=True)
        parts: list[str] = []
        try:
            async with httpx.AsyncClient(base_url=settings.ollama_url, timeout=settings.ollama_timeout) as client:
                async with client.stream("POST", "/api/chat", json=payload) as r:
                    r.raise_for_status()
                    async for line in r.aiter_lines():
                        if not line:
                            continue
                        chunk = json.loads(line)
                        if "error" in chunk:
                            raise AssistantError(f"Ollama retornou erro: {chunk['error']}")
                        piece = chunk.get("message", {}).get("content", "")
                        if piece:
                            parts.append(piece)
                            yield piece
                        if chunk.get("done"):
                            _log_usage(chunk, session_id)
                            break
        except (httpx.HTTPError, json.JSONDecodeError) as exc:
            raise AssistantError(f"Ollama indisponível ou com erro: {exc!r}") from exc
        # Só grava no histórico se a resposta terminou por completo.
        history.add(session_id, ("user", message), ("assistant", "".join(parts).strip()))
        self.schedule_summary(session_id)


assistant = Assistant()
