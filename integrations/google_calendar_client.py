"""
Wraps the Google Calendar API (v3, API-key auth against PUBLIC calendars
only -- no OAuth flow, no cost) to fetch Tunisia public holidays and,
optionally, a second curated calendar of marketing-relevant events
(campaign dates, "world days", editorial calendar entries) -- used by
Agent2/Agent3 as one of the contextual sources, and by the desktop app's
calendar view via api/services/calendar_service.py.

Free tier: an API key is enough (no OAuth, no user consent screen)
because we only ever read PUBLIC calendars -- the standard "Holidays in
Tunisia" calendar, plus an optional public calendar the client curates
themselves. Google Calendar API's free read quota (~1,000,000
requests/day) is effectively unlimited for a project this size.
Get a free key: https://console.cloud.google.com/apis/credentials
(enable "Google Calendar API" on any GCP project first).

Kept separate from agent logic so it can be reused, mocked, or swapped
(e.g. for a different calendar provider) without touching agent code.
"""

from datetime import date, timedelta

from config import MOCK_MODE, GOOGLE_CALENDAR_API_KEY, GOOGLE_CALENDAR_CUSTOM_ID
from utils.logger import get_logger

logger = get_logger("GoogleCalendarClient")

# Public Google Calendar ID for Tunisia holidays (standard Google
# "Holidays in Tunisia" calendar). Read-only, API-key auth is sufficient.
TUNISIA_HOLIDAYS_CALENDAR_ID = "en.tn#holiday@group.v.calendar.google.com"


class GoogleCalendarError(Exception):
    """Raised on any Google Calendar API failure (missing/invalid key,
    network, quota, unknown calendar id). get_tunisia_holidays() lets
    this propagate -- it backs a live FastAPI route
    (api/routes/calendar_routes.py) where a real error should surface.
    get_upcoming_events() catches it instead, since it backs a pipeline
    node (agents/agent2_prompt_composer.py) that must never crash the
    whole run just because a calendar fetch failed."""


def _fetch_events(calendar_id: str, time_min: date, time_max: date) -> list[dict]:
    """Low-level call: lists events on one public calendar between
    time_min and time_max (inclusive), with recurring events expanded
    into concrete occurrences. Returns raw Google Calendar API event dicts."""
    if not GOOGLE_CALENDAR_API_KEY:
        raise GoogleCalendarError("GOOGLE_CALENDAR_API_KEY is not configured")

    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError

    try:
        service = build("calendar", "v3", developerKey=GOOGLE_CALENDAR_API_KEY, cache_discovery=False)
        response = (
            service.events()
            .list(
                calendarId=calendar_id,
                timeMin=f"{time_min.isoformat()}T00:00:00Z",
                timeMax=f"{time_max.isoformat()}T23:59:59Z",
                singleEvents=True,
                orderBy="startTime",
            )
            .execute()
        )
        return response.get("items", [])
    except HttpError as exc:
        raise GoogleCalendarError(f"Google Calendar API error for '{calendar_id}': {exc}") from exc
    except Exception as exc:
        # google-api-python-client surfaces auth/network failures as
        # plain exceptions (not always HttpError) -- catch broadly here
        # so callers only ever have one error type (GoogleCalendarError)
        # to handle.
        raise GoogleCalendarError(f"Google Calendar request failed for '{calendar_id}': {exc}") from exc


def _event_date(raw_event: dict) -> str:
    """Google returns all-day events as {'date': 'YYYY-MM-DD'} and timed
    events as {'dateTime': 'YYYY-MM-DDTHH:MM:SS...'} -- normalize both to
    a plain YYYY-MM-DD string, which is all downstream code needs."""
    start = raw_event.get("start", {})
    if "date" in start:
        return start["date"]
    if "dateTime" in start:
        return start["dateTime"][:10]
    return date.today().isoformat()


def get_tunisia_holidays(range_start: date, range_end: date) -> list[dict]:
    """Returns Tunisia public holidays/events between range_start and
    range_end. Shape: [{"name": str, "date": "YYYY-MM-DD"}, ...].
    Raises GoogleCalendarError on failure -- see the class docstring for
    why this one is allowed to propagate."""
    if MOCK_MODE or not GOOGLE_CALENDAR_API_KEY:
        logger.info("MOCK_MODE: returning sample Tunisia holidays")
        return [
            {"name": "Fete de l'Independance", "date": "2026-03-20"},
            {"name": "Fete du Travail", "date": "2026-05-01"},
            {"name": "Fete de la Republique", "date": "2026-07-25"},
        ]

    raw_events = _fetch_events(TUNISIA_HOLIDAYS_CALENDAR_ID, range_start, range_end)
    holidays = [{"name": e.get("summary", "Evenement"), "date": _event_date(e)} for e in raw_events]
    logger.info(f"Fetched {len(holidays)} Tunisia holiday(s) from Google Calendar")
    return holidays


def get_upcoming_events(days_ahead: int = 14) -> list[dict]:
    """Returns marketing-relevant upcoming events for Agent2/Agent3:
    Tunisia public holidays, plus (if GOOGLE_CALENDAR_CUSTOM_ID is set) a
    second curated public calendar for campaign dates / "world days" /
    other content-calendar entries the client maintains themselves.
    Shape: [{"name": str, "date": "YYYY-MM-DD", "type": str}, ...].

    Never raises -- any fetch failure is logged and that source is
    simply dropped, so a Google Calendar hiccup degrades the pipeline's
    context (fewer events) instead of breaking the whole run."""
    if MOCK_MODE or not GOOGLE_CALENDAR_API_KEY:
        logger.info("MOCK_MODE: returning sample calendar events")
        return [
            {"name": "Fete des Vendanges", "date": str(date.today()), "type": "fete_traditionnelle"},
            {"name": "Journee du Patrimoine", "date": str(date.today()), "type": "culturel"},
        ]

    range_start = date.today()
    range_end = range_start + timedelta(days=days_ahead)

    events: list[dict] = []

    try:
        holidays = get_tunisia_holidays(range_start, range_end)
        events += [{**h, "type": "jour_ferie"} for h in holidays]
    except GoogleCalendarError as exc:
        logger.warning(f"Tunisia holidays fetch failed, continuing without them: {exc}")

    if GOOGLE_CALENDAR_CUSTOM_ID:
        try:
            raw_custom = _fetch_events(GOOGLE_CALENDAR_CUSTOM_ID, range_start, range_end)
            events += [
                {"name": e.get("summary", "Evenement"), "date": _event_date(e), "type": "campagne"}
                for e in raw_custom
            ]
        except GoogleCalendarError as exc:
            logger.warning(f"Custom calendar fetch failed, continuing without it: {exc}")

    events.sort(key=lambda e: e["date"])
    logger.info(f"Fetched {len(events)} upcoming event(s) for the next {days_ahead} day(s)")
    return events
