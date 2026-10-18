"""Respostas que sobrevivem à queda da conexão.

Antes, a resposta era gerada DENTRO da conexão WebSocket: celular que sai do app = navegador suspende a página = conexão cai =
o servidor cancelava a resposta. Agora cada pedido vira uma tarefa de fundo (`Job`) por sessão, que guarda os eventos
(`token`/`done`/`error`/`stopped`). A conexão só "assiste": ao voltar (`?resume=1`) ela recebe tudo de novo, desde o começo.
O botão de parar continua valendo (`/stop`). Jobs terminados ficam guardados por `KEEP_SECONDS` para o app reconectar.
"""
import asyncio
import time

from app.services.push import push

KEEP_SECONDS = 900.0
TERMINAL = {"done", "error", "stopped"}


class Job:
    def __init__(self, question: str) -> None:
        self.question = question
        self.events: list[dict] = []
        self.finished_at: float | None = None
        self.task: asyncio.Task | None = None   # a tarefa que gera a resposta (para a interrupção por voz)
        self.watchers = 0  # conexões acompanhando este pedido agora (0 = ninguém vai ver a resposta chegar)
        self._cond = asyncio.Condition()

    @property
    def running(self) -> bool:
        return self.finished_at is None

    async def publish(self, event: dict) -> None:
        async with self._cond:
            self.events.append(event)
            if event["type"] in TERMINAL:
                self.finished_at = time.monotonic()
            self._cond.notify_all()

    async def follow(self, start: int = 0):
        """Entrega os eventos a partir de `start` e termina depois do evento final."""
        i = start
        self.watchers += 1
        try:
            while True:
                async with self._cond:
                    await self._cond.wait_for(lambda: i < len(self.events))
                    batch = self.events[i:]
                for ev in batch:
                    i += 1
                    yield ev
                    if ev["type"] in TERMINAL:
                        return
        finally:
            self.watchers -= 1


class JobBoard:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._tasks: set[asyncio.Task] = set()  # referência forte: tarefa solta pode ser coletada no meio

    def get(self, session_id: str) -> Job | None:
        self._prune()
        return self._jobs.get(session_id)

    def start(self, session_id: str, question: str, work) -> Job | None:
        """Começa `work(job)` em segundo plano. None se a sessão já tem uma resposta em andamento."""
        current = self.get(session_id)
        if current is not None and current.running:
            return None
        job = Job(question)
        self._jobs[session_id] = job
        task = job.task = asyncio.create_task(self._run(job, work))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return job

    @staticmethod
    async def _run(job: Job, work) -> None:
        try:
            await work(job)
        except asyncio.CancelledError:
            if job.running:
                await asyncio.shield(job.publish({"type": "stopped", "message": "Interrompido."}))
            raise
        except Exception as exc:  # o trabalho tratou o que esperava; o resto vira erro visível, nunca job pendurado
            if job.running:
                await job.publish({"type": "error", "message": f"Erro interno: {type(exc).__name__}"})
        finally:
            if job.running:
                await job.publish({"type": "error", "message": "A resposta terminou sem resultado."})
            if job.events and job.events[-1]["type"] == "done":
                push.answer_ready(lambda: job.watchers)  # texto genérico; só avisa se o app não estiver aberto

    def cancel(self, session_id: str) -> bool:
        """Interrompe o pedido em andamento DESTA conversa (barge-in): o job publica `stopped` e o modelo local para de gerar."""
        job = self._jobs.get(session_id)
        if job is not None and job.running and job.task is not None:
            job.task.cancel()
            return True
        return False

    def _prune(self) -> None:
        now = time.monotonic()
        for sid in [s for s, j in self._jobs.items() if j.finished_at is not None and now - j.finished_at > KEEP_SECONDS]:
            del self._jobs[sid]


jobs = JobBoard()
