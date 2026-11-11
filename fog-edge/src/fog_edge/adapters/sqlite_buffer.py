"""SQLite-backed outbox storage for offline message buffering (QoS 1)."""

import json
import logging
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class PendingMessage:
    id: int
    topic: str
    payload: str
    created_at: str
    qos: int


class SqliteOutbox:
    """Outbox persistence ensuring no critical candidate events are lost during broker downtime."""

    def __init__(self, db_path: str = "/data/outbox.db") -> None:
        self.db_path = db_path
        # Ensure parent directory exists
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        return conn

    def _init_db(self) -> None:
        conn = self._get_connection()
        try:
            with conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS outbox_messages (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        topic TEXT NOT NULL,
                        payload TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        qos INTEGER DEFAULT 1,
                        sent INTEGER DEFAULT 0
                    );
                """)
                conn.execute("""
                    CREATE INDEX IF NOT EXISTS idx_outbox_pending
                    ON outbox_messages (sent, id);
                """)
        finally:
            conn.close()

    def save(self, topic: str, payload: dict[str, Any], qos: int = 1) -> int:
        """Stores a message into the outbox."""
        payload_str = json.dumps(payload)
        now_utc = datetime.now(timezone.utc).isoformat()

        conn = self._get_connection()
        try:
            with conn:
                cur = conn.cursor()
                cur.execute(
                    """
                    INSERT INTO outbox_messages (topic, payload, created_at, qos, sent)
                    VALUES (?, ?, ?, ?, 0);
                    """,
                    (topic, payload_str, now_utc, qos),
                )
                msg_id = cur.lastrowid or 0
        finally:
            conn.close()

        logger.debug("Message mis en outbox (#%d) pour le topic %s", msg_id, topic)
        return msg_id

    def get_pending(self, limit: int = 100) -> list[PendingMessage]:
        """Returns unacknowledged messages in FIFO order."""
        conn = self._get_connection()
        try:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT id, topic, payload, created_at, qos
                FROM outbox_messages
                WHERE sent = 0
                ORDER BY id ASC
                LIMIT ?;
                """,
                (limit,),
            )
            rows = cur.fetchall()
        finally:
            conn.close()

        return [
            PendingMessage(
                id=r[0],
                topic=r[1],
                payload=r[2],
                created_at=r[3],
                qos=r[4],
            )
            for r in rows
        ]

    def mark_sent(self, message_id: int) -> None:
        """Marks a message as sent (or deletes it)."""
        conn = self._get_connection()
        try:
            with conn:
                conn.execute(
                    "UPDATE outbox_messages SET sent = 1 WHERE id = ?;",
                    (message_id,),
                )
        finally:
            conn.close()

    def count_pending(self) -> int:
        """Returns the number of queued unacknowledged messages."""
        conn = self._get_connection()
        try:
            cur = conn.cursor()
            cur.execute("SELECT COUNT(*) FROM outbox_messages WHERE sent = 0;")
            row = cur.fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()

    def purge_sent(self, keep_latest: int = 1000) -> None:
        """Cleans up old sent messages."""
        conn = self._get_connection()
        try:
            with conn:
                conn.execute(
                    """
                    DELETE FROM outbox_messages
                    WHERE sent = 1 AND id NOT IN (
                        SELECT id FROM outbox_messages WHERE sent = 1 ORDER BY id DESC LIMIT ?
                    );
                    """,
                    (keep_latest,),
                )
        finally:
            conn.close()
