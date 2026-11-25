"""SQLite outbox adapter for fog-hub offline resilience."""

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass
class OutboxMessage:
    id: int
    topic: str
    payload: dict[str, Any]
    qos: int
    created_at: str


_CREATE_TABLE = """
            CREATE TABLE IF NOT EXISTS outbox (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                topic TEXT NOT NULL,
                payload TEXT NOT NULL,
                qos INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
        """


class SQLiteOutbox:
    """Ordered persistent outbox storing alerts when cloud broker is unreachable.

    Guarantees FIFO delivery and duplicate-safe replay.
    """

    def __init__(self, db_path: str = "fog_hub_outbox.db") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = (
            threading.Lock()
        )  # appelée par le fil MQTT et par la boucle principale
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute(_CREATE_TABLE)
        self._conn.commit()

    def save(self, topic: str, payload: dict[str, Any], qos: int = 1) -> int:
        created_at = datetime.now(tz=timezone.utc).isoformat()
        with self._lock:
            cur = self._conn.execute(
                "INSERT INTO outbox (topic, payload, qos, created_at) VALUES (?, ?, ?, ?)",
                (topic, json.dumps(payload), qos, created_at),
            )
            self._conn.commit()
            return cur.lastrowid or 0

    def get_pending(self, limit: int = 100) -> list[OutboxMessage]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, topic, payload, qos, created_at FROM outbox ORDER BY id LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            OutboxMessage(
                id=r[0],
                topic=r[1],
                payload=json.loads(r[2]),
                qos=r[3],
                created_at=r[4],
            )
            for r in rows
        ]

    def mark_sent(self, message_id: int) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM outbox WHERE id = ?", (message_id,))
            self._conn.commit()

    def count_pending(self) -> int:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) FROM outbox").fetchone()
        return row[0] if row else 0

    def close(self) -> None:
        self._conn.close()
