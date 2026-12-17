"""
Detects trending topics/events relevant to the client's sector -- Agent2's
trend-detection input ("un algorithme qui detecte les tendances : un grand
evenement sportif, une election, une tendance sur les reseaux sociaux").

Free implementation: Google Trends via pytrends (unofficial, no API key,
no cost). Two signals are combined:

  1. General daily trending searches for the region -- this is what
     surfaces big, UNPLANNED events (a major match, an election, breaking
     news) without Agent2 needing to know about them in advance. This is
     the actual "detects a big sporting event / election" mechanism: we
     don't hardcode a list of events, we ask what's spiking right now.
  2. Sector-specific rising search queries (e.g. "patisserie") -- a
     narrower signal that catches trends specific to the client's
     industry, which wouldn't necessarily make the general daily list.

pytrends is an unofficial, reverse-engineered client (Google has no
official free trends API) -- it can break or get temporarily rate-limited
independently of anything in this codebase. Every call is wrapped so a
Trends hiccup degrades this to an empty list rather than taking down
Agent2 or the pipeline.
"""

from config import MOCK_MODE
from utils.logger import get_logger

logger = get_logger("SocialTrendsClient")

DEFAULT_REGION = "tunisia"  # pytrends trending_searches(pn=...) value
DEFAULT_GEO = "TN"          # pytrends build_payload(geo=...) value
MAX_TOPICS = 8


def _fetch_general_trending(geo: str) -> list[str]:
    """Google's daily trending searches for the region -- catches big,
    unplanned events (sports, politics, viral news) without needing a
    keyword list to check against."""
    from pytrends.request import TrendReq

    pytrends = TrendReq(hl="fr-TN", tz=60)
    df = pytrends.today_searches(pn=geo)

    return df.tolist()


def _fetch_sector_related_trends(sector: str, geo: str) -> list[str]:
    """Rising search queries related specifically to the client's sector
    -- narrower than the general list, catches industry trends that
    wouldn't make the daily trending list on their own."""
    from pytrends.request import TrendReq

    pytrends = TrendReq(hl="fr-TN", tz=60)
    pytrends.build_payload([sector], timeframe="now 7-d", geo=geo)
    related = pytrends.related_queries()
    rising = (related.get(sector) or {}).get("rising")
    if rising is None or rising.empty:
        return []
    return rising["query"].tolist()


def get_trending_topics(sector: str = "gastronomie") -> list[str]:
    """Returns up to MAX_TOPICS trending topics, most relevant first
    (general trends before sector-specific ones -- big unplanned events
    tend to matter more to a single post's timeliness than a slow-moving
    industry trend)."""
    if MOCK_MODE:
        logger.info("MOCK_MODE: returning sample trending topics")
        return ["#recettesautomne", "#circuitcourt", "#faitmaison"]

    topics: list[str] = []

    try:
        topics += _fetch_general_trending(DEFAULT_GEO)
    except Exception as exc:
        logger.warning(f"General trending-searches fetch failed, continuing without it: {exc}")

    try:
        topics += _fetch_sector_related_trends(sector, DEFAULT_GEO)
    except Exception as exc:
        logger.warning(f"Sector-related trends fetch failed, continuing without it: {exc}")

    # De-dup (case-insensitive) while preserving priority order, then cap
    # -- Agent2 only needs a handful of candidates, not everything Trends
    # can return.
    seen = set()
    deduped = []
    for t in topics:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(t)

    result = deduped[:MAX_TOPICS]
    logger.info(f"Detected {len(result)} trending topic(s) for sector '{sector}'")
    return result
