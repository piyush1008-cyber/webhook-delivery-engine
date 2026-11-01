"""SQLite event persistence and delivery history tracking."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional
from src.models import EventStatus, WebhookEvent

SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS webhook_events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    target_url TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    secret TEXT NOT NULL,
    max_retries INTEGER NOT NULL,
    status TEXT NOT NULL,
    attempts_count INTEGER NOT NULL DEFAULT 0,
    last_response_status INTEGER,
    last_error TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS delivery_attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL REFERENCES webhook_events(event_id),
    attempt_number INTEGER NOT NULL,
    response_status INTEGER,
    duration_ms REAL,
    error_message TEXT,
    attempted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


class WebhookStorage:
    """Manages transactional event and delivery attempt persistence."""

    def __init__(self, db_path: Path | str = "webhooks.db"):
        self.db_path = str(db_path)
        self._init_db()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._get_conn() as conn:
            conn.executescript(SCHEMA_DDL)
            conn.commit()

    def save_event(self, event: WebhookEvent) -> None:
        """Inserts or updates a webhook event record."""
        payload_str = json.dumps(event.payload)
        now = datetime.now().isoformat()

        with self._get_conn() as conn:
            conn.execute(
                """
                INSERT INTO webhook_events 
                (event_id, event_type, target_url, payload_json, secret, max_retries, status, attempts_count, last_response_status, last_error, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(event_id) DO UPDATE SET
                    status=excluded.status,
                    attempts_count=excluded.attempts_count,
                    last_response_status=excluded.last_response_status,
                    last_error=excluded.last_error,
                    updated_at=excluded.updated_at
                """,
                (
                    event.event_id,
                    event.event_type,
                    event.target_url,
                    payload_str,
                    event.secret,
                    event.max_retries,
                    event.status.value,
                    event.attempts_count,
                    event.last_response_status,
                    event.last_error,
                    now,
                    now,
                ),
            )
            conn.commit()

    def record_attempt(
        self,
        event_id: str,
        attempt_number: int,
        response_status: Optional[int],
        duration_ms: float,
        error_message: Optional[str] = None,
    ) -> None:
        """Records an individual delivery attempt into audit logs."""
        with self._get_conn() as conn:
            conn.execute(
                """
                INSERT INTO delivery_attempts (event_id, attempt_number, response_status, duration_ms, error_message)
                VALUES (?, ?, ?, ?, ?)
                """,
                (event_id, attempt_number, response_status, duration_ms, error_message),
            )
            conn.commit()

    def get_summary(self) -> Dict[str, int]:
        """Returns count of events per status."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) as count FROM webhook_events GROUP BY status"
            ).fetchall()
            return {r["status"]: r["count"] for r in rows}

    def get_dead_letter_events(self) -> List[WebhookEvent]:
        """Retrieves events routed to Dead Letter Queue."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM webhook_events WHERE status = ?",
                (EventStatus.DEAD_LETTER.value,),
            ).fetchall()

            events = []
            for r in rows:
                events.append(
                    WebhookEvent(
                        event_id=r["event_id"],
                        event_type=r["event_type"],
                        target_url=r["target_url"],
                        payload=json.loads(r["payload_json"]),
                        secret=r["secret"],
                        max_retries=r["max_retries"],
                        status=EventStatus(r["status"]),
                        attempts_count=r["attempts_count"],
                        last_response_status=r["last_response_status"],
                        last_error=r["last_error"],
                    )
                )
            return events
