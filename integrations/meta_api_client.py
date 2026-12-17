"""
Publishes approved content to Facebook and Instagram via the Meta Graph API,
formatted per platform. Used by Agent7 (agents/agent7_publisher.py).

Facebook is fully implemented (real Graph API calls, see
publish_to_facebook). Instagram is still mocked -- its Graph API only
accepts a *publicly reachable* image_url (no direct file upload like
Facebook's /photos endpoint), so it needs real image hosting sorted out
first. Revisit HF/S3/CDN hosting before implementing it for real.

Scheduling: rather than running our own cron/polling loop, Facebook posts
are handed to Meta's native scheduled publishing (published=false +
scheduled_publish_time) -- Meta's own infrastructure holds and fires the
post. See compute_schedule_time() for the "today's slot if reachable,
else publish now" logic.
"""

import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests

from config import (
    MOCK_MODE,
    META_ACCESS_TOKEN,
    IMAGES_DIR,
    FACEBOOK_POST_TIME,
    FACEBOOK_POST_TIMEZONE,
)
from utils.logger import get_logger

logger = get_logger("MetaAPIClient")

GRAPH_API_VERSION = "v21.0"
GRAPH_API_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

# Meta rejects scheduled_publish_time values less than ~10 minutes out.
# A small buffer avoids a request landing right on that edge and getting
# rejected by the time it reaches Meta's servers.
MIN_SCHEDULE_LEAD_MINUTES = 10

REQUEST_TIMEOUT_SECONDS = 30


def _resolve_local_image_path(visual_url: str) -> str:
    """Maps a '/static/images/...' URL (see api/main.py's StaticFiles
    mount) back to the actual file on disk under IMAGES_DIR.

    This is what lets publish_to_facebook upload the image directly
    (multipart/form-data) instead of needing it hosted somewhere publicly
    reachable -- Facebook's /{page-id}/photos endpoint accepts either a
    `url` or a raw file upload via the `source` field; we use the latter.
    """
    prefix = "/static/images/"
    if not visual_url.startswith(prefix):
        raise ValueError(
            f"Cannot resolve a local file for visual_url={visual_url!r}: "
            f"expected it to start with {prefix!r} (see api/main.py's static mount)."
        )
    relative_path = visual_url[len(prefix):]
    return os.path.join(IMAGES_DIR, relative_path)


def compute_schedule_time(post_time: str | None = None, timezone_name: str | None = None) -> int | None:
    """Returns a unix timestamp for *today's* configured daily posting slot,
    or None if that slot can't be scheduled for (already passed today, or
    inside Meta's minimum lead time).

    Deliberately does NOT roll forward to tomorrow -- if a post gets
    approved after today's slot has gone by, publishing it a full day
    late is worse than just publishing it now (see publish_to_facebook,
    which treats None as "publish immediately instead").
    """
    post_time = post_time or FACEBOOK_POST_TIME
    timezone_name = timezone_name or FACEBOOK_POST_TIMEZONE

    hour_str, minute_str = post_time.split(":")
    tz = ZoneInfo(timezone_name)
    now = datetime.now(tz)
    candidate = now.replace(hour=int(hour_str), minute=int(minute_str), second=0, microsecond=0)

    if candidate >= now + timedelta(minutes=MIN_SCHEDULE_LEAD_MINUTES):
        return int(candidate.timestamp())
    return None


def publish_to_facebook(page_id: str, visual_url: str, caption: str, page_access_token: str | None = None) -> dict:
    """Publishes (or schedules) a photo post to a Facebook Page.

    page_access_token should come from the client's brand profile
    (social_accounts.facebook_page_access_token) -- falls back to the
    global META_ACCESS_TOKEN env var for local/single-client testing.
    """
    token = page_access_token or META_ACCESS_TOKEN

    if MOCK_MODE or not token:
        logger.info(f"MOCK_MODE: would publish to Facebook page {page_id}")
        return {"platform": "facebook", "status": "mock_published", "post_id": "mock_fb_123"}

    image_path = _resolve_local_image_path(visual_url)
    scheduled_ts = compute_schedule_time()

    data = {"caption": caption, "access_token": token}
    if scheduled_ts is not None:
        data["published"] = "false"
        data["scheduled_publish_time"] = str(scheduled_ts)
        logger.info(f"Scheduling Facebook post for page {page_id} at unix time {scheduled_ts}")
    else:
        logger.info(f"Today's posting slot has passed or is too close -- publishing to Facebook page {page_id} now")

    with open(image_path, "rb") as image_file:
        response = requests.post(
            f"{GRAPH_API_BASE}/{page_id}/photos",
            data=data,
            files={"source": image_file},
            timeout=REQUEST_TIMEOUT_SECONDS,
        )

    if not response.ok:
        raise RuntimeError(f"Facebook publish failed ({response.status_code}): {response.text}")

    payload = response.json()
    result = {
        "platform": "facebook",
        "status": "scheduled" if scheduled_ts is not None else "published",
        # Unscheduled photo-post responses only include "id" (the photo
        # id); scheduled/feed-style responses include "post_id" too --
        # fall back so callers always get something usable.
        "post_id": payload.get("post_id", payload.get("id")),
    }
    if scheduled_ts is not None:
        result["scheduled_publish_time"] = scheduled_ts
    return result


def publish_to_instagram(business_id: str, visual_url: str, caption: str) -> dict:
    if MOCK_MODE or not META_ACCESS_TOKEN:
        logger.info(f"MOCK_MODE: would publish to Instagram business account {business_id}")
        return {"platform": "instagram", "status": "mock_published", "post_id": "mock_ig_456"}

    # TODO: real Graph API call - create media container (needs a public
    # image_url, unlike Facebook's direct upload) then publish it.
    raise NotImplementedError("Real Instagram publishing not yet implemented")
