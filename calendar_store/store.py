"""
Persists client-created events (one-off and recurring) in SQLite, and
expands recurring events into concrete occurrences for a given date range.

This module owns ONLY client-created data. Google Calendar (Tunisia
holidays etc.) is read-only and lives in integrations/google_calendar_client.py;
the two are merged together in api/services/calendar_service.py, not here --
this keeps "our data" and "external data" cleanly separated.
"""

import sqlite3
import uuid
from datetime import date, timedelta
from dateutil.relativedelta import relativedelta

from calendar_store.models import (
    EventCreate, EventRecord,
    RecurringEventCreate, RecurringEventRecord,
    RecurrenceFrequency,
)
from utils.logger import get_logger

logger = get_logger("CalendarStore")

DB_PATH = "calendar_store.db"


def _get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = _get_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id TEXT PRIMARY KEY,
            client_id TEXT NOT NULL,
            title TEXT NOT NULL,
            event_date TEXT NOT NULL,
            description TEXT,
            tags TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS recurring_events (
            id TEXT PRIMARY KEY,
            client_id TEXT NOT NULL,
            title TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT,
            description TEXT,
            tags TEXT,
            frequency TEXT NOT NULL,
            interval INTEGER NOT NULL DEFAULT 1
        )
    """)
    conn.commit()
    conn.close()


# --- One-off events -------------------------------------------------------

def create_event(payload: EventCreate) -> EventRecord:
    record = EventRecord(id=str(uuid.uuid4()), **payload.model_dump())
    conn = _get_conn()
    conn.execute(
        "INSERT INTO events (id, client_id, title, event_date, description, tags) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (record.id, record.client_id, record.title, str(record.event_date),
         record.description, ",".join(record.tags)),
    )
    conn.commit()
    conn.close()
    logger.info(f"Created event '{record.title}' on {record.event_date}")
    return record


def delete_event(event_id: str) -> None:
    conn = _get_conn()
    conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
    conn.execute("DELETE FROM recurring_events WHERE id = ?", (event_id,))
    conn.commit()
    conn.close()


# --- Recurring ("cycled") events -------------------------------------------

def create_recurring_event(payload: RecurringEventCreate) -> RecurringEventRecord:
    record = RecurringEventRecord(id=str(uuid.uuid4()), **payload.model_dump())
    conn = _get_conn()
    conn.execute(
        "INSERT INTO recurring_events "
        "(id, client_id, title, start_date, end_date, description, tags, frequency, interval) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (record.id, record.client_id, record.title, str(record.start_date),
         str(record.end_date) if record.end_date else None,
         record.description, ",".join(record.tags),
         record.frequency.value, record.interval),
    )
    conn.commit()
    conn.close()
    logger.info(f"Created recurring event '{record.title}' every {record.interval} {record.frequency.value}")
    return record


def _expand_occurrences(rec: RecurringEventRecord, range_start: date, range_end: date) -> list[EventRecord]:
    """Turns a stored recurrence rule into concrete EventRecord occurrences
    within [range_start, range_end]. Nothing is duplicated in the DB --
    occurrences are computed on demand."""
    step = {
        RecurrenceFrequency.DAILY: relativedelta(days=rec.interval),
        RecurrenceFrequency.WEEKLY: relativedelta(weeks=rec.interval),
        RecurrenceFrequency.MONTHLY: relativedelta(months=rec.interval),
        RecurrenceFrequency.YEARLY: relativedelta(years=rec.interval),
    }[rec.frequency]

    occurrences = []
    current = rec.start_date
    hard_limit = rec.end_date or range_end
    while current <= min(hard_limit, range_end):
        if current >= range_start:
            occurrences.append(EventRecord(
                id=f"{rec.id}::{current.isoformat()}",
                client_id=rec.client_id,
                title=rec.title,
                event_date=current,
                description=rec.description,
                tags=rec.tags,
                source="client_recurring",
            ))
        current = current + step
    return occurrences


def list_events(client_id: str, range_start: date, range_end: date) -> list[EventRecord]:
    """Returns all client one-off events + expanded recurring occurrences
    for the given range. Does NOT include Google Calendar data -- see
    api/services/calendar_service.py for the merged view."""
    conn = _get_conn()

    rows = conn.execute(
        "SELECT * FROM events WHERE client_id = ? AND event_date BETWEEN ? AND ?",
        (client_id, str(range_start), str(range_end)),
    ).fetchall()
    one_off = [
        EventRecord(
            id=r["id"], client_id=r["client_id"], title=r["title"],
            event_date=r["event_date"], description=r["description"],
            tags=r["tags"].split(",") if r["tags"] else [],
        ) for r in rows
    ]

    recurring_rows = conn.execute(
        "SELECT * FROM recurring_events WHERE client_id = ?", (client_id,)
    ).fetchall()
    conn.close()

    expanded = []
    for r in recurring_rows:
        rec = RecurringEventRecord(
            id=r["id"], client_id=r["client_id"], title=r["title"],
            start_date=r["start_date"], end_date=r["end_date"],
            description=r["description"],
            tags=r["tags"].split(",") if r["tags"] else [],
            frequency=r["frequency"], interval=r["interval"],
        )
        expanded.extend(_expand_occurrences(rec, range_start, range_end))

    return one_off + expanded
