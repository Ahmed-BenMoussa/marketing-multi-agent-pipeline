"""
Shared context-signal fetchers used both by Agent2 (to build a single
post's context_brief -- see agents/agent2_prompt_composer.py) and by the
auto-trigger scheduler (api/services/auto_trigger_service.py) to decide
WHETHER a new post should even be started.

Kept here instead of inside agents/agent2_prompt_composer.py so the
scheduler doesn't need to import agent-node code just to read
calendar data -- it's a plain data fetch, not a pipeline step.
"""

from datetime import date, timedelta

from calendar_store.store import list_events as list_client_events
from integrations.google_calendar_client import get_upcoming_events
from utils.logger import get_logger

logger = get_logger("ContextSignals")

CALENDAR_LOOKAHEAD_DAYS = 14


def get_merged_calendar_events(client_id: str) -> tuple[list[dict], list[dict]]:
    """Returns (client_events, public_events) SEPARATELY -- every caller
    that cares about priority (Agent2's content_plan, the auto-trigger
    checker) needs to tell them apart: the client's own deliberately-
    scheduled events outrank generic public holidays."""
    public_events = get_upcoming_events(days_ahead=CALENDAR_LOOKAHEAD_DAYS)

    range_start = date.today()
    range_end = range_start + timedelta(days=CALENDAR_LOOKAHEAD_DAYS)
    try:
        client_records = list_client_events(client_id, range_start, range_end)
        client_events = [
            {
                "name": r.title,
                "date": r.event_date.isoformat(),
                "type": "evenement_client",
                "source": r.source,
            }
            for r in client_records
        ]
    except Exception as exc:
        # calendar_store is local SQLite -- failures here should be rare,
        # but nothing that reads it should crash over the client's own
        # optional calendar data.
        logger.warning(f"Client calendar (calendar_store) fetch failed, continuing without it: {exc}")
        client_events = []

    return client_events, public_events
