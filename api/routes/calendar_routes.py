"""
Calendar routes -- client action #2: view the calendar, add an event by
clicking a day, or create a cycled/recurring event.
"""

from datetime import date, timedelta
from fastapi import APIRouter

from api.schemas.calendar_schemas import (
    EventCreateRequest, RecurringEventCreateRequest, EventResponse, RecurringEventResponse,
)
from api.services.calendar_service import get_merged_calendar
from calendar_store import store as calendar_store
from calendar_store.models import EventCreate, RecurringEventCreate

router = APIRouter(prefix="/calendar", tags=["calendar"])


@router.get("/events", response_model=list[EventResponse])
def list_events(client_id: str, range_start: date | None = None, range_end: date | None = None):
    """Returns the merged calendar: Tunisia holidays + client events
    (one-off and expanded recurring occurrences) for the given range.
    Defaults to the current month if no range is given."""
    range_start = range_start or date.today().replace(day=1)
    range_end = range_end or (range_start + timedelta(days=31))
    return get_merged_calendar(client_id, range_start, range_end)


@router.post("/events", response_model=EventResponse)
def create_event(payload: EventCreateRequest):
    """Client clicks a day and adds a one-off event."""
    record = calendar_store.create_event(EventCreate(**payload.model_dump()))
    return record


@router.post("/events/recurring", response_model=RecurringEventResponse)
def create_recurring_event(payload: RecurringEventCreateRequest):
    """Client creates a cycled event (e.g. 'every Monday', 'every month')."""
    record = calendar_store.create_recurring_event(RecurringEventCreate(**payload.model_dump()))
    return record


@router.delete("/events/{event_id}")
def delete_event(event_id: str):
    calendar_store.delete_event(event_id)
    return {"deleted": event_id}
