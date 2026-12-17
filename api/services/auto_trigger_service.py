"""
Scheduler-only entry point (see api/main.py's APScheduler wiring): on
each tick, unconditionally starts a pipeline run for a client with an
EMPTY human_brief, then gets out of the way.

This used to also refresh Agent1's image library directly and search
calendar/trends itself before deciding whether to even start a run. Both
moved out:

  - Agent1's labeling refresh was pure duplicate work -- Agent1 is
    already the pipeline's own entry point (see
    graph/pipeline_graph.py's set_entry_point), so it runs on every
    single tick anyway, right inside the run this module now starts.
  - The calendar/trend search + "have we already posted about this"
    check now live in Agent2 (agents/agent2_prompt_composer.py), the one
    place that already reads calendar/trends/brand together to build a
    content_plan. Duplicating that logic here, outside the pipeline,
    risked disagreeing with what Agent2 later picked -- and meant two
    places to keep in sync with trigger_store.

If Agent2 finds nothing new to post about, the run ends right after
Agent2 (graph/pipeline_graph.py's route_after_prompt_composition) and
api/services/pipeline_trigger_service.py discards it -- nothing shows up
in the Publications list for a tick where nothing happened.

An explicit client post-now request always bypasses this file entirely
-- see api/services/pipeline_trigger_service.post_now.
"""

from fastapi import BackgroundTasks

from api.services.pipeline_trigger_service import post_now
from utils.logger import get_logger

logger = get_logger("AutoTriggerService")


def check_and_trigger(client_id: str, background_tasks: BackgroundTasks | None = None) -> str:
    """One scheduler tick for one client: starts a pipeline run with an
    empty human_brief and returns its post_id immediately.

    Unlike before, this can no longer tell you synchronously whether the
    run will actually produce anything -- that's now decided by Agent2,
    mid-pipeline, in a background thread/task. Poll
    GET /posts/{post_id}/status if you need to know the outcome; a post
    that turns out to have nothing new to say will simply disappear from
    the index shortly after (see pipeline_trigger_service._discard_post).
    """
    logger.info(f"Auto-trigger tick starting a pipeline run for client '{client_id}'")
    return post_now(prompt="", client_id=client_id, background_tasks=background_tasks)
