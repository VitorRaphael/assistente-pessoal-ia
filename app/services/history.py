import json
import re
import secrets
import sqlite3
from pathlib import Path

from app.core.config import settings
from app.core.security import redact

MODES = ("principal", "estudo")  # 'estudo' = professor (Gemini); ver Agent._study_path
SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
TITLE_MAX = 60


class HistoryStore:
    """Histórico de conversa persistido em SQLite local (stdlib, sem dependências novas)."""

    _ready: str | None = None   # arquivo cujo esquema/migração já foi conferido neste processo

    def _connect(self) -> sqlite3.Connection:
        path = Path(settings.history_db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
        if self._ready == str(path):   # ~6 conexões por pedido: o DDL e a varredura de migração só valem na primeira
            conn.execute("PRAGMA synchronous=NORMAL")
            return conn
        conn.execute("PRAGMA journal_mode=WAL")   # persistente no arquivo: commits sem fsync duplo
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS messages ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "session_id TEXT NOT NULL, "
            "role TEXT NOT NULL, "
            "content TEXT NOT NULL, "
            "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        if "meta" not in {row[1] for row in conn.execute("PRAGMA table_info(messages)")}:
            # JSON com o trace de ferramentas: {"tool_calls": [...]} no assistant, {"tool_name": ...} no tool.
            conn.execute("ALTER TABLE messages ADD COLUMN meta TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages (session_id, id)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS summaries ("
            "session_id TEXT PRIMARY KEY, "
            "content TEXT NOT NULL, "
            "upto_id INTEGER NOT NULL)"  # o resumo cobre as mensagens com id <= upto_id
        )
        conn.execute(
            "CREATE TABLE IF NOT EXISTS conversations ("
            "session_id TEXT PRIMARY KEY, "
            "title TEXT NOT NULL DEFAULT '', "
            "mode TEXT NOT NULL DEFAULT 'principal', "
            "created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f','now')), "
            "updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%f','now')))"
        )
        conn.execute(   # memória de trabalho: o quadro de pedidos de cada conversa (status e resultado)
            "CREATE TABLE IF NOT EXISTS tasks ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL, request TEXT NOT NULL, "
            "status TEXT NOT NULL DEFAULT 'em andamento', outcome TEXT NOT NULL DEFAULT '', "
            "created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now','localtime')), "
            "updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M:%S','now','localtime')))"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tasks_session ON tasks (session_id, id)")
        missing = conn.execute("SELECT session_id, MAX(created_at) FROM messages WHERE session_id NOT IN "
                               "(SELECT session_id FROM conversations) GROUP BY session_id").fetchall()
        if missing:  # sessões que já tinham mensagens antes das "janelas" (ou criadas por outro caminho) entram na lista
            with conn:
                for sid, last in missing:
                    first = conn.execute("SELECT content FROM messages WHERE session_id = ? AND role = 'user' AND meta IS NULL ORDER BY id LIMIT 1", (sid,)).fetchone()
                    title = str(redact(" ".join(first[0].split())[:TITLE_MAX])) if first else ""
                    conn.execute("INSERT OR IGNORE INTO conversations (session_id, title, created_at, updated_at) VALUES (?, ?, ?, ?)", (sid, title, last, last))
        self._ready = str(path)
        return conn

    def add(self, session_id: str, *messages: tuple) -> None:
        """Grava mensagens de uma só vez: `(role, content)` ou `(role, content, meta)`.

        `meta` (dict) marca o trace de ferramentas: o modelo vê as chamadas passadas e não imita só o texto
        ("pronto") sem chamar a ferramenta. Essas linhas não aparecem em `recent()` (API) nem no resumo.
        """
        conn = self._connect()
        try:
            with conn:
                conn.executemany(
                    "INSERT INTO messages (session_id, role, content, meta) VALUES (?, ?, ?, ?)",
                    [(session_id, m[0], m[1], json.dumps(m[2], ensure_ascii=False) if len(m) > 2 else None) for m in messages],
                )
                conn.execute(  # toda sessão com mensagens vira uma "janela de conversa" (as antigas aparecem sozinhas)
                    "INSERT INTO conversations (session_id) VALUES (?) "
                    "ON CONFLICT(session_id) DO UPDATE SET updated_at = strftime('%Y-%m-%d %H:%M:%f','now')",
                    (session_id,),
                )
                first_user = next((m[1] for m in messages if m[0] == "user" and len(m) == 2), None)
                if first_user:  # título = começo da primeira pergunta (mascarado); só se ainda não tem
                    conn.execute("UPDATE conversations SET title = ? WHERE session_id = ? AND title = ''",
                                 (str(redact(" ".join(first_user.split())[:TITLE_MAX])), session_id))
        finally:
            conn.close()

    # ---- memória de trabalho: pedidos da conversa ----
    def task_begin(self, session_id: str, request: str) -> int:
        conn = self._connect()
        try:
            with conn:
                return conn.execute("INSERT INTO tasks (session_id, request) VALUES (?, ?)",
                                    (session_id, str(redact(" ".join(request.split())[:200])))).lastrowid
        finally:
            conn.close()

    def task_finish(self, task_id: int, status: str, outcome: str = "") -> None:
        conn = self._connect()
        try:
            with conn:
                conn.execute("UPDATE tasks SET status = ?, outcome = ?, updated_at = strftime('%Y-%m-%d %H:%M:%S','now','localtime') WHERE id = ?",
                             (status, str(redact(" ".join(outcome.split())[:160])), task_id))
        finally:
            conn.close()

    def tasks(self, session_id: str, limit: int = 5) -> list[dict]:
        """Últimos pedidos desta conversa (do mais antigo ao mais novo)."""
        conn = self._connect()
        try:
            rows = conn.execute("SELECT request, status, outcome, created_at FROM tasks WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                                (session_id, limit)).fetchall()
        finally:
            conn.close()
        return [{"pedido": r, "status": st, "resultado": o, "hora": c[11:16]} for r, st, o, c in reversed(rows)]

    def recent(self, session_id: str, limit: int | None = None) -> list[dict[str, str]]:
        """Últimas `limit` mensagens de texto da sessão (sem o trace de ferramentas), em ordem cronológica."""
        limit = settings.history_max_messages if limit is None else limit
        if limit <= 0:
            return []
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT role, content FROM messages WHERE session_id = ? AND meta IS NULL ORDER BY id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        finally:
            conn.close()
        return [{"role": role, "content": content} for role, content in reversed(rows)]

    def summary(self, session_id: str) -> tuple[str, int] | None:
        """Resumo corrido da sessão: `(texto, upto_id)` ou None."""
        conn = self._connect()
        try:
            row = conn.execute("SELECT content, upto_id FROM summaries WHERE session_id = ?", (session_id,)).fetchone()
        finally:
            conn.close()
        return (row[0], row[1]) if row else None

    def set_summary(self, session_id: str, content: str, upto_id: int) -> None:
        conn = self._connect()
        try:
            with conn:
                conn.execute(
                    "INSERT INTO summaries (session_id, content, upto_id) VALUES (?, ?, ?) "
                    "ON CONFLICT(session_id) DO UPDATE SET content = excluded.content, upto_id = excluded.upto_id",
                    (session_id, content, upto_id),
                )
        finally:
            conn.close()

    def pending(self, session_id: str) -> list[tuple[int, str, str]]:
        """Mensagens de texto ainda não cobertas pelo resumo: `(id, role, content)`, em ordem cronológica."""
        found = self.summary(session_id)
        upto = found[1] if found else 0
        conn = self._connect()
        try:
            return conn.execute(
                "SELECT id, role, content FROM messages WHERE session_id = ? AND id > ? AND meta IS NULL ORDER BY id",
                (session_id, upto),
            ).fetchall()
        finally:
            conn.close()

    def context(self, session_id: str) -> tuple[str | None, list[dict]]:
        """O que vai ao LLM: resumo (se houver) + mensagens não resumidas (com o trace de ferramentas),
        limitadas a `history_max_messages`."""
        found = self.summary(session_id)
        if settings.history_max_messages <= 0:
            return (found[0] if found else None), []
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT role, content, meta FROM messages WHERE session_id = ? AND id > ? ORDER BY id DESC LIMIT ?",
                (session_id, found[1] if found else 0, settings.history_max_messages),
            ).fetchall()
        finally:
            conn.close()
        messages: list[dict] = []
        for role, content, meta in reversed(rows):
            message = {"role": role, "content": content}
            if meta:
                message.update(json.loads(meta))
            messages.append(message)
        return (found[0] if found else None), messages

    # ---- janelas de conversa ----
    @staticmethod
    def _iso(ts: str | None) -> str | None:
        return ts.replace(" ", "T") + "Z" if ts else None  # CURRENT_TIMESTAMP do SQLite é UTC

    def create_conversation(self, mode: str = "principal", title: str = "") -> dict:
        if mode not in MODES:
            raise ValueError(f"modo inválido: {mode}")
        session_id = "web-" + secrets.token_hex(4)
        conn = self._connect()
        try:
            with conn:
                conn.execute("INSERT INTO conversations (session_id, title, mode) VALUES (?, ?, ?)",
                             (session_id, str(redact(" ".join(title.split())[:TITLE_MAX])), mode))
        finally:
            conn.close()
        return self.get_conversation(session_id)

    def list_conversations(self, prefix: str = "web-", limit: int = 100) -> list[dict]:
        """Janelas de conversa, a mais recente primeiro. `prefix=""` inclui as sessões de outras origens (voz, CLI)."""
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT c.session_id, c.title, c.mode, c.created_at, c.updated_at, "
                "(SELECT COUNT(*) FROM messages m WHERE m.session_id = c.session_id AND m.meta IS NULL), "
                "(SELECT content FROM messages m WHERE m.session_id = c.session_id AND m.meta IS NULL AND m.role = 'assistant' "
                " ORDER BY m.id DESC LIMIT 1) "
                "FROM conversations c ORDER BY c.updated_at DESC, (SELECT MAX(id) FROM messages WHERE session_id = c.session_id) DESC, c.rowid DESC"
            ).fetchall()
        finally:
            conn.close()
        out = [{"id": sid, "title": title or "Nova conversa", "mode": mode, "created_at": self._iso(created),
                "updated_at": self._iso(updated), "messages": count, "preview": " ".join((last or "").split())[:80]}
               for sid, title, mode, created, updated, count, last in rows if sid.startswith(prefix)]
        return out[:limit]

    def mode(self, session_id: str) -> str:
        """Modo da conversa (`principal` se a sessão não é uma janela cadastrada)."""
        conn = self._connect()
        try:
            row = conn.execute("SELECT mode FROM conversations WHERE session_id = ?", (session_id,)).fetchone()
        finally:
            conn.close()
        return row[0] if row else "principal"

    def get_conversation(self, session_id: str) -> dict | None:
        return next((c for c in self.list_conversations(prefix="", limit=100_000) if c["id"] == session_id), None)

    def rename_conversation(self, session_id: str, title: str) -> bool:
        conn = self._connect()
        try:
            with conn:
                return conn.execute("UPDATE conversations SET title = ? WHERE session_id = ?",
                                    (str(redact(" ".join(title.split())[:TITLE_MAX])), session_id)).rowcount > 0
        finally:
            conn.close()

    def delete_conversation(self, session_id: str) -> bool:
        """Apaga mensagens, resumo e a própria janela. False se ela não existia."""
        removed = self.clear(session_id)
        conn = self._connect()
        try:
            with conn:
                return conn.execute("DELETE FROM conversations WHERE session_id = ?", (session_id,)).rowcount > 0 or removed > 0
        finally:
            conn.close()

    def clear(self, session_id: str) -> int:
        conn = self._connect()
        try:
            with conn:
                conn.execute("DELETE FROM summaries WHERE session_id = ?", (session_id,))
                conn.execute("DELETE FROM tasks WHERE session_id = ?", (session_id,))
                return conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,)).rowcount
        finally:
            conn.close()


history = HistoryStore()
