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
from app.core.jsonfile import read_json, write_json
from app.core.security import redact

CLOUD = {"gemini", "claude"}
_TASK_MAX = 160


SESSION_COST = 12_000  # tokens de uma chamada mínima do agy (o prompt fixo dele já tem ~11,8 mil)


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
                     session: str = "*", saiu_do_pc: bool = True, tokens: int = 0) -> dict:
        """Chamada já concluída a uma IA da nuvem (usada pelos handoffs das próximas etapas)."""
        rec = {"id": next(self._ids), "ts": self._clock(), "session": session, "origem": "jarvis", "tarefa": str(redact(task[:_TASK_MAX])),
               "executor": executor, "motivo": motivo, "status": status, "ms": ms, "cota": cota, "saiu_do_pc": saiu_do_pc, "erro": erro, "tokens": int(tokens or 0)}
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

    @staticmethod
    def kind(r: dict) -> str:
        ex, why = r.get("executor", "?"), (r.get("motivo") or "").lower()
        if ex == "jarvis-roteador":
            return "regra do roteador (sem IA)"
        if ex == "jarvis-llm":
            return "conversa ou pedido livre (modelo local)"
        if ex == "gemini":
            return ("resumo de arquivo" if "braçal" in why or "resumo" in why else "pergunta no Terminal" if "terminal" in why
                    else "aula (modo estudo)" if "estudo" in why or "professor" in why else "outro (Gemini)")
        return "briefing para o Claude" if ex == "claude" else "outro"

    def insights(self, hours: float = 24.0 * 7) -> dict:
        """Roteamento aprendido, só CONSULTIVO: tempo e resultado por tipo de tarefa e sugestões (quem delega continua sendo o usuário).
        As sugestões saem das regras abaixo sobre o histórico; nada muda sozinho."""
        since = self._clock() - hours * 3600
        recs = [r for r in self.tail(100_000) if r.get("ts", 0) >= since and r.get("status") != "interrompido"]
        by: dict[str, list[dict]] = {}
        for r in recs:
            by.setdefault(self.kind(r), []).append(r)

        def pct(values: list[int], q: float) -> int:
            return sorted(values)[min(len(values) - 1, int(q * len(values)))] if values else 0
        table = []
        for k, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
            ms = [r.get("ms", 0) for r in rs if r.get("status") == "ok"]
            table.append({"tipo": k, "n": len(rs), "ok": sum(r.get("status") == "ok" for r in rs), "erros": sum(r.get("status") == "erro" for r in rs),
                          "p50_ms": pct(ms, 0.5), "p90_ms": pct(ms, 0.9), "cota": sum(r.get("cota", 0) for r in rs)})
        tips: list[str] = []
        local = [r for r in by.get("conversa ou pedido livre (modelo local)", []) if r.get("status") == "ok"]
        slow = [r for r in local if r.get("ms", 0) > 10_000]
        if len(local) >= 5 and len(slow) / len(local) > 0.25:
            tips.append(f"{round(100 * len(slow) / len(local))}% dos pedidos livres no modelo local passaram de 10 s (mediana {pct([r['ms'] for r in local], 0.5) // 1000} s). "
                        "Perguntas gerais, sem dados pessoais, podem ir ao Gemini pela aba Gemini do Terminal; quem decide é você.")
        repeated: dict[tuple, list[int]] = {}
        for r in local:
            if r.get("ferramentas") and len(r["ferramentas"]) == 1:
                repeated.setdefault((" ".join(str(r.get("tarefa", "")).lower().split())[:80], r["ferramentas"][0]), []).append(r.get("ms", 0))
        for (text, tool), ms in sorted(repeated.items(), key=lambda kv: -len(kv[1])):
            if len(ms) >= 3:
                tips.append(f"“{text}” foi ao modelo local {len(ms)} vezes (mediana {pct(ms, 0.5) // 1000} s) e sempre acabou em {tool}: candidato a regra do roteador (ficaria em ~10 ms).")
        router = by.get("regra do roteador (sem IA)", [])
        if recs and len(router) / len(recs) >= 0.4:
            tips.append(f"{round(100 * len(router) / len(recs))}% das tarefas já são resolvidas pelo roteador sem IA: bom, manter regras novas por esse caminho.")
        q = self.quota("gemini")
        if q.get("limite") and q["usado"] / q["limite"] > 0.6:
            tips.append(f"Cota estimada do Gemini em {round(100 * q['usado'] / q['limite'])}%: segure tarefas não urgentes.")
        errs = sum(t["erros"] for t in table)
        if recs and errs / len(recs) > 0.1:
            tips.append(f"{errs} de {len(recs)} tarefas deram erro nesta janela: veja o histórico filtrando por status.")
        return {"janela_horas": hours, "total": len(recs), "por_tipo": table, "sugestoes": tips, "consultivo": True}

    def quota(self, executor: str = "gemini") -> dict:
        """Cota usada na janela móvel. O limite é uma ESTIMATIVA configurável (ver config); meça e ajuste."""
        if executor != "gemini":
            return {"executor": executor, "limite": None}
        window = settings.gemini_quota_window_hours
        since = self._clock() - window * 3600
        used = sum(r.get("cota", 0) for r in self.tail(100_000, executor) if r.get("ts", 0) >= since and r.get("status") != "bloqueado")
        limit = settings.gemini_quota_limit
        until = self.blocked_until()
        return {"executor": executor, "usado": used, "limite": limit, "restante": max(0, limit - used),
                "janela_horas": window, "estimativa": True,
                "tokens_sessao": self.tokens_window(settings.gemini_session_hours), "orcamento_sessao": settings.gemini_budget_session_tokens,
                "tokens_semana": self.tokens_window(24 * 7), "orcamento_semana": settings.gemini_budget_week_tokens,
                "sessao_horas": settings.gemini_session_hours, "bloqueado_ate": until, "bloqueio_nota": self._state().get("note", "") if until else ""}

    # ---- limites reais do Gemini: tokens por janela, bloqueio até a cota voltar ----
    def tokens_window(self, hours: float) -> int:
        since = self._clock() - hours * 3600
        return sum(int(r.get("tokens", 0) or 0) for r in self.tail(100_000, "gemini") if r.get("ts", 0) >= since)

    def _state(self) -> dict:
        return read_json(settings.gemini_state_path, {})

    def blocked_until(self) -> float | None:
        until = self._state().get("blocked_until")
        return until if until and until > self._clock() else None

    def block(self, until_ts: float, note: str = "") -> None:
        """Nada vai ao Gemini até `until_ts` (limite atingido: informado pelo usuário ou detectado na resposta do agy)."""
        write_json(settings.gemini_state_path, {"blocked_until": until_ts, "note": note, "since": self._clock()})

    def unblock(self) -> None:
        write_json(settings.gemini_state_path, {})

    def why_not(self, executor: str = "gemini") -> str | None:
        """Motivo (em português, para o usuário) de NÃO enviar ao Gemini agora; None = pode enviar."""
        if executor != "gemini":
            return None
        until = self.blocked_until()
        if until:
            return f"o limite do Gemini foi atingido; volta às {time.strftime('%H:%M', time.localtime(until))}" + (f" ({self._state().get('note')})" if self._state().get("note") else "")
        q = self.quota(executor)
        for used, budget, label in ((q["tokens_sessao"], q["orcamento_sessao"], f"a janela de {settings.gemini_session_hours:g} h"), (q["tokens_semana"], q["orcamento_semana"], "a semana")):
            if budget and used + SESSION_COST > budget:
                return f"o orçamento do Jarvis para {label} acabou ({used:,}/{budget:,} tokens); o resto fica para o seu uso".replace(",", ".")
        return None

    def quota_ok(self, executor: str = "gemini", needed: int = 1, reserve: int = 20) -> bool:
        """Deixa uma reserva (para o uso manual do usuário) antes de o roteador mandar mais tarefas; respeita bloqueio e orçamento de tokens."""
        if self.why_not(executor):
            return False
        q = self.quota(executor)
        return q["limite"] is None or q["restante"] - needed >= reserve


delegations = DelegationLog()
