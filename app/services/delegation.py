"""Registro de delegações: quem recebeu cada tarefa (roteador, LLM local, Gemini, Claude), por quê, quanto custou.

Alimenta o painel (ao vivo + histórico) e, com o tempo, mostra onde o roteamento pode melhorar.
Só registra METADADOS e um trecho curto e mascarado do pedido; nunca guarda respostas nem conteúdo de arquivo.
"""
import itertools
import json
import threading
import time
from pathlib import Path

from app.core.config import settings
from app.core.security import redact

EXECUTORS = ("jarvis-roteador", "jarvis-llm", "gemini", "claude")
CLOUD = {"gemini", "claude"}
_TASK_MAX = 160


class DelegationLog:
    def __init__(self, path: str | None = None, clock=time.time) -> None:
        self._path = path
        self._clock = clock
        self._lock = threading.Lock()
        self._active: dict[int, dict] = {}
        self._ids = itertools.count(int(clock() * 1000))

    @property
    def path(self) -> Path:
        return Path(self._path or settings.delegation_path)

    # ---- escrita ----
    def begin(self, session: str, task: str, origin: str = "usuario") -> int:
        did = next(self._ids)
        with self._lock:
            self._active[did] = {"id": did, "ts": self._clock(), "session": session, "origem": origin,
                                 "tarefa": str(redact(task[:_TASK_MAX])), "executor": "jarvis-llm", "motivo": "", "status": "rodando"}
        return did

    def update(self, did: int, **fields) -> None:
        with self._lock:
            if did in self._active:
                self._active[did].update(fields)

    def finish(self, did: int, status: str, **fields) -> dict | None:
        with self._lock:
            rec = self._active.pop(did, None)
            if rec is None:
                return None
            rec.update(fields)
            rec["status"] = status
            rec["ms"] = round((self._clock() - rec["ts"]) * 1000)
            rec["saiu_do_pc"] = rec["executor"] in CLOUD
            self._append(rec)
        return rec

    def record_cloud(self, executor: str, task: str, motivo: str, status: str, cota: int = 1, ms: int = 0, erro: str | None = None,
                     session: str = "*", saiu_do_pc: bool = True) -> dict:
        """Chamada já concluída a uma IA da nuvem (usada pelos handoffs das próximas etapas)."""
        rec = {"id": next(self._ids), "ts": self._clock(), "session": session, "origem": "jarvis", "tarefa": str(redact(task[:_TASK_MAX])),
               "executor": executor, "motivo": motivo, "status": status, "ms": ms, "cota": cota, "saiu_do_pc": saiu_do_pc, "erro": erro}
        with self._lock:
            self._append(rec)
        return rec

    def _append(self, rec: dict) -> None:
        line = json.dumps(rec, ensure_ascii=False, default=str) + "\n"
        try:
            path = self.path
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size + len(line) > settings.delegation_max_bytes:
                path.replace(path.with_suffix(path.suffix + ".1"))
            fresh = not path.exists()
            with path.open("a", encoding="utf-8") as f:
                f.write(line)
            if fresh:
                path.chmod(0o600)
        except OSError:
            pass  # o registro nunca derruba a tarefa

    # ---- leitura ----
    def active(self) -> list[dict]:
        with self._lock:
            now = self._clock()
            return [{**r, "ms": round((now - r["ts"]) * 1000)} for r in self._active.values()]

    def tail(self, n: int = 50, executor: str | None = None) -> list[dict]:
        out: list[dict] = []
        for path in (self.path.with_suffix(self.path.suffix + ".1"), self.path):
            try:
                lines = path.read_text(encoding="utf-8").splitlines()
            except OSError:
                continue
            for line in lines:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
        if executor:
            out = [r for r in out if r.get("executor") == executor]
        return out[-n:][::-1]  # mais recente primeiro

    def stats(self, hours: float = 24.0) -> dict:
        since = self._clock() - hours * 3600
        recs = [r for r in self.tail(100_000) if r.get("ts", 0) >= since]
        by: dict[str, dict] = {}
        for r in recs:
            d = by.setdefault(r.get("executor", "?"), {"tarefas": 0, "erros": 0, "parados": 0, "ms_total": 0, "cota": 0})
            d["tarefas"] += 1
            d["erros"] += r.get("status") == "erro"
            d["parados"] += r.get("status") == "parado"
            d["ms_total"] += r.get("ms", 0)
            d["cota"] += r.get("cota", 0)
        for d in by.values():
            d["ms_medio"] = round(d["ms_total"] / d["tarefas"]) if d["tarefas"] else 0
            del d["ms_total"]
        return {"janela_horas": hours, "total": len(recs), "por_executor": by,
                "lentas_10s": sum(1 for r in recs if r.get("executor") == "jarvis-llm" and r.get("ms", 0) > 10_000)}

    def quota(self, executor: str = "gemini") -> dict:
        """Cota usada na janela móvel. O limite é uma ESTIMATIVA configurável (ver config); meça e ajuste."""
        if executor != "gemini":
            return {"executor": executor, "limite": None}
        window = settings.gemini_quota_window_hours
        since = self._clock() - window * 3600
        used = sum(r.get("cota", 0) for r in self.tail(100_000, executor) if r.get("ts", 0) >= since and r.get("status") != "bloqueado")
        limit = settings.gemini_quota_limit
        return {"executor": executor, "usado": used, "limite": limit, "restante": max(0, limit - used),
                "janela_horas": window, "estimativa": True}

    def quota_ok(self, executor: str = "gemini", needed: int = 1, reserve: int = 20) -> bool:
        """Deixa uma reserva (para o uso manual do usuário) antes de o roteador mandar mais tarefas."""
        q = self.quota(executor)
        return q["limite"] is None or q["restante"] - needed >= reserve


delegations = DelegationLog()
