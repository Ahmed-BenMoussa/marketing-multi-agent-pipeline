"""
Data models for client-created calendar events.

Two kinds of client actions map to two shapes here:
- a one-off event (EventCreate / EventRecord)
- a cycled/recurring event (RecurringEventCreate / RecurringEventRecord),
  stored once with a recurrence rule, expanded into occurrences on read.
"""

from datetime import date
from enum import Enum
from typing import Optional
from pydantic import BaseModel


class RecurrenceFrequency(str, Enum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    YEARLY = "yearly"


class EventCreate(BaseModel):
    client_id: str
    title: str
    event_date: date
    description: Optional[str] = None
    tags: list[str] = []


class EventRecord(EventCreate):
    id: str
    source: str = "client"  # "client" | "google_calendar_tunisia"


class RecurringEventCreate(BaseModel):
    client_id: str
    title: str
    start_date: date
    description: Optional[str] = None
    tags: list[str] = []
    frequency: RecurrenceFrequency
    interval: int = 1          # e.g. every 2 weeks -> frequency=weekly, interval=2
    end_date: Optional[date] = None  # None = repeats indefinitely (or up to a horizon)


class RecurringEventRecord(RecurringEventCreate):
    id: str
    source: str = "client_recurring"
