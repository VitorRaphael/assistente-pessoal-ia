import sqlite3
from pathlib import Path

from app.core.config import settings


class HistoryStore:
    """Histórico de conversa persistido em SQLite local (stdlib, sem dependências novas)."""

    def _connect(self) -> sqlite3.Connection:
        path = Path(settings.history_db_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS messages ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "session_id TEXT NOT NULL, "
            "role TEXT NOT NULL, "
            "content TEXT NOT NULL, "
            "created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session ON messages (session_id, id)")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS summaries ("
            "session_id TEXT PRIMARY KEY, "
            "content TEXT NOT NULL, "
            "upto_id INTEGER NOT NULL)"  # o resumo cobre as mensagens com id <= upto_id
        )
        return conn

    def add(self, session_id: str, *messages: tuple[str, str]) -> None:
        """Grava mensagens `(role, content)` de uma só vez."""
        conn = self._connect()
        try:
            with conn:
                conn.executemany(
                    "INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)",
                    [(session_id, role, content) for role, content in messages],
                )
        finally:
            conn.close()

    def recent(self, session_id: str, limit: int | None = None) -> list[dict[str, str]]:
        """Últimas `limit` mensagens da sessão, em ordem cronológica."""
        limit = settings.history_max_messages if limit is None else limit
        if limit <= 0:
            return []
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT role, content FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?",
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
        """Mensagens ainda não cobertas pelo resumo: `(id, role, content)`, em ordem cronológica."""
        found = self.summary(session_id)
        upto = found[1] if found else 0
        conn = self._connect()
        try:
            return conn.execute(
                "SELECT id, role, content FROM messages WHERE session_id = ? AND id > ? ORDER BY id",
                (session_id, upto),
            ).fetchall()
        finally:
            conn.close()

    def context(self, session_id: str) -> tuple[str | None, list[dict[str, str]]]:
        """O que vai ao LLM: resumo (se houver) + mensagens não resumidas, limitadas a `history_max_messages`."""
        found = self.summary(session_id)
        rows = self.pending(session_id)[-settings.history_max_messages :] if settings.history_max_messages > 0 else []
        return (found[0] if found else None), [{"role": r, "content": c} for _, r, c in rows]

    def clear(self, session_id: str) -> int:
        conn = self._connect()
        try:
            with conn:
                conn.execute("DELETE FROM summaries WHERE session_id = ?", (session_id,))
                return conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,)).rowcount
        finally:
            conn.close()


history = HistoryStore()
