"""
Agent2 - Agent de composition elaboree du prompt

Combines every contextual signal available -- the marketer's own prompt,
the client's own calendar (calendar_store.db), the public calendar
(Google Calendar, via integrations/google_calendar_client.py), and
detected social trends (integrations/social_trends_client.py) -- plus the
client's brand identity (brand_profiles/{client_id}_brand.yaml), into ONE
structured context_brief. Agent3 (image selection) and Agent4 (caption
generation) both read this directly instead of each re-deriving context
themselves.

context_brief shape:
{
    # --- Brand identity (loaded once here so every downstream agent
    #     reads the exact same values within one pipeline run) ---
    "mission": str,
    "vision": str,
    "objectifs_marketing": list[str],
    "tone_of_voice": str,
    "visual_style": {"color_palette": [...], "fonts": [...], "logo_placement": str},

    # --- Raw contextual signals (kept available for Agent3's tag scoring) ---
    "human_brief": str,
    "calendar_events": [{"name": str, "date": "YYYY-MM-DD", "type": str, "source": str}],
    "trending_topics": [str],

    # --- The actual "plan for a post": Agent2 picks ONE primary angle
    #     from everything above, so Agent3/Agent4 aren't left guessing
    #     which signal should drive this particular post ---
    "content_plan": {
        "primary_angle": str,
        "angle_source": "human_brief" | "client_calendar" | "public_holiday" | "trend" | "no_new_topic",
        "suggested_tone": str,
        "call_to_action": str,
        "suggested_hashtags": list[str],
    },

    "revision_instructions": Optional[str],
}

Also the first stop of the revision loop (see utils/revision.py): if the
client rejected because the overall theme/context felt off, Agent6 targets
this node in its revision_plan and this function folds the revision
instructions into the context_brief. Every other agent (3, 4, 5) checks
the plan the same way right after this one.

WHO decides whether to post at all now lives here, not in the scheduler.
api/services/auto_trigger_service.py used to search calendars/trends
itself before ever starting the pipeline; that duplicated this module's
own signal-gathering and could disagree with what got picked. Now the
scheduler always just starts a run with an EMPTY human_brief, and:

  - human_brief present  -> a client explicitly asked for this post.
    That always wins outright (priority #1 below) -- no search needed.
  - human_brief empty     -> nobody asked for this post explicitly, so
    it only makes sense as an automatic one. This function then looks at
    TODAY's calendar events (client, then public holiday) and detected
    trends, in that order, and skips anything trigger_store says already
    produced a post (see _find_new_scheduled_topic). If nothing new
    turns up, content_plan.angle_source is set to "no_new_topic" and
    graph/pipeline_graph.py's routing sends the run straight to END
    before Agent3 ever runs -- see route_after_prompt_composition.

Only TODAY's events are considered for this decision (not the full
CALENDAR_LOOKAHEAD_DAYS window used for calendar_events/context below),
so a run doesn't fire days early just because an event is upcoming --
it fires on the day, once, then trigger_store remembers it.
"""

from datetime import date
from typing import Optional

from integrations.context_signals import get_merged_calendar_events
from integrations.social_trends_client import get_trending_topics
from state import PipelineState
from trigger_store import store as trigger_store
from utils.brand_profile import load_brand_profile
from utils.logger import get_logger
from utils.revision import is_revision_pass, get_my_revision_instruction

logger = get_logger("Agent2_PromptComposer")

NODE_NAME = "agent2_compose_prompt"

# Sentinel angle_source meaning "nothing new to post about" -- checked by
# graph/pipeline_graph.py's route_after_prompt_composition to short-circuit
# the run before Agent3/4/5 do any real (costly) work for nothing.
NO_NEW_TOPIC = "no_new_topic"


def _find_new_scheduled_topic(
    client_id: str,
    client_events: list[dict],
    public_events: list[dict],
    trending_topics: list[str],
) -> Optional[tuple[str, str]]:
    """Scheduler-triggered runs only (empty human_brief): picks ONE new
    reason to post, or returns None if there isn't one.

    Priority (highest first), same order client-prompted runs would use:
      1. The client's own special calendar event happening TODAY
         (calendar_store.db) -- deliberately scheduled by the client, so
         it beats a generic public holiday.
      2. A public holiday / editorial calendar entry happening TODAY
         (Google Calendar).
      3. A detected trending topic -- lowest-priority signal, since it's
         the least specific to this brand.

    Anything trigger_store already has a record of for this client is
    skipped (a still-upcoming-today event a previous tick already used
    shouldn't fire twice) -- the first candidate that's genuinely new is
    marked used right here and returned; every other agent downstream
    just trusts angle_source, they don't re-check trigger_store.
    """
    today = date.today().isoformat()

    todays_client_events = sorted((e for e in client_events if e["date"] == today), key=lambda e: e["name"])
    for event in todays_client_events:
        key = f"event:{event['name']}:{event['date']}"
        if not trigger_store.has_been_used(client_id, key):
            trigger_store.mark_used(client_id, key, "client_calendar", event["name"])
            return event["name"], "client_calendar"

    todays_public_events = sorted((e for e in public_events if e["date"] == today), key=lambda e: e["name"])
    for event in todays_public_events:
        key = f"event:{event['name']}:{event['date']}"
        if not trigger_store.has_been_used(client_id, key):
            trigger_store.mark_used(client_id, key, "public_holiday", event["name"])
            return event["name"], "public_holiday"

    for topic in trending_topics:
        key = f"trend:{topic.lower()}"
        if not trigger_store.has_been_used(client_id, key):
            trigger_store.mark_used(client_id, key, "trend", topic)
            return topic, "trend"

    return None


def _build_content_plan(primary_angle: str, angle_source: str, brand: dict, trending_topics: list[str]) -> dict:
    """The 'plan for a post': wraps an already-decided primary_angle (see
    compose_prompt_node -- either the human_brief verbatim, or whatever
    _find_new_scheduled_topic picked) with tone/CTA/hashtags, so
    Agent3/Agent4 get one ready-to-use structure regardless of where the
    angle came from."""
    tone = brand.get("tone_of_voice", "")
    if angle_source in ("client_calendar", "public_holiday"):
        tone = f"{tone}, ton festif adapte a l'evenement" if tone else "festif"

    objectives = brand.get("objectifs_marketing", [])
    if "promotion_directe" in objectives:
        call_to_action = "Invitez a visiter la boutique ou a passer commande."
    elif "engagement" in objectives:
        call_to_action = "Invitez la communaute a commenter ou partager."
    else:
        call_to_action = "Invitez a en decouvrir davantage."

    brand_name = (brand.get("client_name") or "").strip()
    brand_hashtag = f"#{brand_name.replace(' ', '')}" if brand_name else None
    hashtag_seed = [t for t in trending_topics if t.startswith("#")][:3]
    suggested_hashtags = ([brand_hashtag] if brand_hashtag else []) + hashtag_seed

    return {
        "primary_angle": primary_angle,
        "angle_source": angle_source,
        "suggested_tone": tone,
        "call_to_action": call_to_action,
        "suggested_hashtags": suggested_hashtags,
    }


def compose_prompt_node(state: PipelineState) -> dict:
    """LangGraph node: merges human brief + calendars + trends + brand
    identity into context_brief, and synthesizes a content_plan from them."""
    instruction = get_my_revision_instruction(state, NODE_NAME)

    if is_revision_pass(state) and instruction is None:
        logger.info("Revision pass: Agent2 not targeted by the revision plan, passing through unchanged.")
        return {}

    logger.info("Running Agent2: prompt composition" + (" (revision)" if instruction else ""))

    client_id = state["client_id"]
    brand = load_brand_profile(client_id)
    human_brief_clean = (state.get("human_brief") or "").strip()

    # Fetched either way: even the no-human-brief path needs these to
    # decide (_find_new_scheduled_topic), and Agent3/Agent6 read the full
    # calendar_events/trending_topics lists regardless of angle_source.
    client_events, public_events = get_merged_calendar_events(client_id)
    calendar_events = sorted(client_events + public_events, key=lambda e: e["date"])
    trending_topics = get_trending_topics(sector=brand.get("secteur", "gastronomie"))

    if human_brief_clean:
        # Priority #1, always: a client explicitly asked for this post.
        primary_angle, angle_source = human_brief_clean, "human_brief"
    else:
        # No client prompt -- this run only exists because the scheduler
        # started it (see api/services/auto_trigger_service.py). Decide
        # here whether there's actually something new to post about.
        found = _find_new_scheduled_topic(client_id, client_events, public_events, trending_topics)
        if found is None:
            logger.info(f"No new topic for client '{client_id}' -- nothing to post this tick.")
            return {
                "context_brief": {
                    "mission": brand.get("mission", ""),
                    "vision": brand.get("vision", ""),
                    "objectifs_marketing": brand.get("objectifs_marketing", []),
                    "tone_of_voice": brand.get("tone_of_voice", ""),
                    "visual_style": brand.get("visual_style", {}),
                    "human_brief": "",
                    "calendar_events": calendar_events,
                    "trending_topics": trending_topics,
                    "content_plan": {
                        "primary_angle": "",
                        "angle_source": NO_NEW_TOPIC,
                        "suggested_tone": "",
                        "call_to_action": "",
                        "suggested_hashtags": [],
                    },
                }
            }
        primary_angle, angle_source = found

    content_plan = _build_content_plan(primary_angle, angle_source, brand, trending_topics)

    context_brief = {
        "mission": brand.get("mission", ""),
        "vision": brand.get("vision", ""),
        "objectifs_marketing": brand.get("objectifs_marketing", []),
        "tone_of_voice": brand.get("tone_of_voice", ""),
        "visual_style": brand.get("visual_style", {}),

        "human_brief": state.get("human_brief", ""),
        "calendar_events": calendar_events,
        "trending_topics": trending_topics,

        "content_plan": content_plan,
    }

    if instruction:
        logger.info(f"Applying revision instructions: {instruction['instructions']}")
        context_brief["revision_instructions"] = instruction["instructions"]

    logger.info(
        f"Composed context brief: primary_angle='{content_plan['primary_angle']}' "
        f"(source={content_plan['angle_source']}), {len(calendar_events)} calendar event(s), "
        f"{len(trending_topics)} trending topic(s)"
    )
    return {"context_brief": context_brief}
