"""
Tracks which calendar events and trending topics have ALREADY caused an
automatic post to be created (see api/services/auto_trigger_service.py),
so the scheduler doesn't start a new post every single tick just because
a still-upcoming event or still-trending topic is still there -- only the
first time each one is seen, per client.
"""

import sqlite3
from datetime import datetime, timezone

from utils.logger import get_logger

logger = get_logger("TriggerStore")

DB_PATH = "trigger_store.db"


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = _get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS seen_triggers (
            client_id TEXT NOT NULL,
            trigger_key TEXT NOT NULL,
            trigger_type TEXT NOT NULL,
            trigger_label TEXT NOT NULL,
            first_seen_at TEXT NOT NULL,
            PRIMARY KEY (client_id, trigger_key)
        )
    """)
    conn.commit()
    conn.close()


def has_been_used(client_id: str, trigger_key: str) -> bool:
    conn = _get_conn()
    row = conn.execute(
        "SELECT 1 FROM seen_triggers WHERE client_id = ? AND trigger_key = ?",
        (client_id, trigger_key),
    ).fetchone()
    conn.close()
    return row is not None


def mark_used(client_id: str, trigger_key: str, trigger_type: str, trigger_label: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    conn = _get_conn()
    conn.execute(
        "INSERT OR IGNORE INTO seen_triggers "
        "(client_id, trigger_key, trigger_type, trigger_label, first_seen_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (client_id, trigger_key, trigger_type, trigger_label, now),
    )
    conn.commit()
    conn.close()
    logger.info(f"Marked trigger as used for client '{client_id}': [{trigger_type}] {trigger_label}")
