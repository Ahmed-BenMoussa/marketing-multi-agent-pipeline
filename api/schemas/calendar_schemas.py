"""Request/response models for the calendar routes."""

from datetime import date
from pydantic import BaseModel
from calendar_store.models import RecurrenceFrequency


class EventCreateRequest(BaseModel):
    client_id: str
    title: str
    event_date: date
    description: str | None = None
    tags: list[str] = []


class RecurringEventCreateRequest(BaseModel):
    client_id: str
    title: str
    start_date: date
    description: str | None = None
    tags: list[str] = []
    frequency: RecurrenceFrequency
    interval: int = 1
    end_date: date | None = None


class EventResponse(BaseModel):
    id: str
    client_id: str
    title: str
    event_date: date
    description: str | None = None
    tags: list[str] = []
    source: str  # "client" | "client_recurring" | "google_calendar_tunisia"


class RecurringEventResponse(BaseModel):
    id: str
    client_id: str
    title: str
    start_date: date
    end_date: date | None = None
    description: str | None = None
    tags: list[str] = []
    frequency: RecurrenceFrequency
    interval: int
    source: str
