"""
Merges the two calendar sources into one list for the desktop app:
- read-only Tunisia public holidays/events from Google Calendar
  (integrations/google_calendar_client.py -- existing module)
- client-created events, one-off and recurring (calendar_store/store.py)

The desktop app only ever talks to this merged view; it doesn't need to
know these are two different sources under the hood.
"""

from datetime import date
from calendar_store import store as calendar_store
from calendar_store.models import EventRecord
from integrations.google_calendar_client import get_tunisia_holidays  # existing module, extended
from utils.logger import get_logger

logger = get_logger("CalendarService")


def get_merged_calendar(client_id: str, range_start: date, range_end: date) -> list[EventRecord]:
    client_events = calendar_store.list_events(client_id, range_start, range_end)

    tunisia_events_raw = get_tunisia_holidays(range_start, range_end)
    tunisia_events = [
        EventRecord(
            id=f"tn::{e['date']}::{e['name']}",
            client_id=client_id,
            title=e["name"],
            event_date=e["date"],
            description=None,
            tags=["jour_ferie", "tunisie"],
            source="google_calendar_tunisia",
        )
        for e in tunisia_events_raw
    ]

    merged = client_events + tunisia_events
    merged.sort(key=lambda e: e.event_date)
    return merged
