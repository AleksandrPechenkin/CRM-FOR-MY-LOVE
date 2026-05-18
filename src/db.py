"""SQLite storage for processed calls (deduplication)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS processed_calls (
    call_key TEXT PRIMARY KEY,
    deal_hint TEXT,
    audio_path TEXT,
    comment_preview TEXT,
    processed_at TEXT NOT NULL
);
"""


class ProcessedCallsDB:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._path = db_path
        with sqlite3.connect(db_path) as conn:
            conn.executescript(SCHEMA)

    def is_processed(self, call_key: str) -> bool:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                "SELECT 1 FROM processed_calls WHERE call_key = ?",
                (call_key,),
            ).fetchone()
        return row is not None

    def mark_processed(
        self,
        call_key: str,
        deal_hint: str,
        audio_path: str,
        comment_preview: str,
    ) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO processed_calls
                (call_key, deal_hint, audio_path, comment_preview, processed_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (call_key, deal_hint, audio_path, comment_preview[:500], now),
            )
