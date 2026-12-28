from contextlib import closing
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class AuditLogger:
    """Lightweight SQLite audit log for tracking Agentic RAG decisions."""

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = Path(db_path or get_settings().audit_db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS query_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    question TEXT NOT NULL,
                    source_used TEXT NOT NULL,
                    retries INTEGER NOT NULL DEFAULT 0,
                    answer_preview TEXT NOT NULL,
                    trace_json TEXT NOT NULL,
                    citations_json TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ingestion_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    chunks_indexed INTEGER NOT NULL,
                    namespace TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def log_query(
        self,
        question: str,
        answer: str,
        source_used: str,
        trace: list[str],
        citations: list[dict[str, Any]],
        retries: int = 0,
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        preview = answer[:300]
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                INSERT INTO query_audit (
                    created_at, question, source_used, retries,
                    answer_preview, trace_json, citations_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    now,
                    question,
                    source_used,
                    retries,
                    preview,
                    json.dumps(trace),
                    json.dumps(citations),
                ),
            )
            conn.commit()
            row_id = int(cursor.lastrowid)
        logger.debug("Logged query audit row_id=%s source=%s", row_id, source_used)
        return row_id

    def log_ingestion(
        self,
        filename: str,
        chunks_indexed: int,
        namespace: str,
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn:
            cursor = conn.execute(
                """
                INSERT INTO ingestion_audit (
                    created_at, filename, chunks_indexed, namespace
                )
                VALUES (?, ?, ?, ?)
                """,
                (now, filename, chunks_indexed, namespace),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def recent_queries(self, limit: int = 20) -> list[dict[str, Any]]:
        safe_limit = max(1, min(limit, 100))
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT id, created_at, question, source_used, retries,
                       answer_preview, trace_json, citations_json
                FROM query_audit
                ORDER BY id DESC
                LIMIT ?
                """,
                (safe_limit,),
            ).fetchall()

        results: list[dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "id": row["id"],
                    "created_at": row["created_at"],
                    "question": row["question"],
                    "source_used": row["source_used"],
                    "retries": row["retries"],
                    "answer_preview": row["answer_preview"],
                    "trace": json.loads(row["trace_json"]),
                    "citations": json.loads(row["citations_json"]),
                }
            )
        return results


_audit_logger: AuditLogger | None = None


def get_audit_logger() -> AuditLogger:
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger
