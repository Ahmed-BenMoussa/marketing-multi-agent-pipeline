"""
Bridges the desktop app's 'create a post now' action to the existing
LangGraph pipeline. This is the ONLY place that knows about both the API
layer and the graph -- routes never call the graph directly.

The pipeline itself is the single source of truth for a post's progress:
every node's output is persisted to CHECKPOINT_DB_PATH (pipeline_state.db)
by the graph's SqliteSaver checkpointer (see graph/pipeline_graph.py). This
module no longer keeps its own in-memory status dict -- get_post_status()
reads straight from that checkpoint via graph.get_state(), so status
survives an API restart and stays consistent with what main.py's
resume_after_client_response() sees.
"""

import threading
import uuid
from functools import lru_cache

from fastapi import BackgroundTasks

from agents.agent2_prompt_composer import NO_NEW_TOPIC
from graph.pipeline_graph import build_pipeline_graph
from posts_store import store as posts_store
from utils.logger import get_logger

logger = get_logger("PipelineTriggerService")

# How each non-client angle_source is phrased for posts_store.trigger_reason
# / the desktop app's Publications list. "human_brief" needs no entry --
# those posts keep trigger_reason=None, same as before.
_TRIGGER_REASON_LABELS = {
    "client_calendar": "Evenement client",
    "public_holiday": "Jour ferie / calendrier public",
    "trend": "Tendance detectee",
}


@lru_cache(maxsize=1)
def _get_graph():
    """Compiled graph + its SqliteSaver checkpointer, built once and reused.

    Building it lazily (not at import time) keeps import side effects out of
    api/main.py's startup path and matches how main.py builds it per-run.
    The checkpointer connects to CHECKPOINT_DB_PATH (pipeline_state.db) --
    that file is the shared state store between this service, main.py, and
    any future webhook handler that resumes a paused run.
    """
    return build_pipeline_graph()


def _run_pipeline(post_id: str, client_id: str, prompt: str) -> None:
    """Runs synchronously inside a FastAPI BackgroundTask (a thread pool
    worker), so it doesn't block the request/response cycle but also
    doesn't need to be async itself."""
    graph = _get_graph()
    config = {"configurable": {"thread_id": post_id}}
    initial_state = {
        "post_id": post_id,
        "client_id": client_id,
        "human_brief": prompt,
    }

    logger.info(f"Pipeline starting for post {post_id} (client {client_id})")
    try:
        # Entry point is agent1_label_images (see graph.set_entry_point in
        # graph/pipeline_graph.py) -- this is what "calls Agent1".
        graph.invoke(initial_state, config)

        content_plan = _get_content_plan(post_id)
        if content_plan.get("angle_source") == NO_NEW_TOPIC:
            # Agent2 found nothing new to post about (scheduler-triggered
            # run, see agents/agent2_prompt_composer.py) -- the graph
            # already ended right after Agent2 (route_after_prompt_composition),
            # so there's no draft, no email, nothing worth showing. Discard
            # rather than leaving an empty "en_cours" entry forever.
            logger.info(f"Post {post_id} (client {client_id}) discarded: no new topic this tick.")
            _discard_post(post_id)
            return

        angle_source = content_plan.get("angle_source")
        if angle_source in _TRIGGER_REASON_LABELS:
            reason = f"{_TRIGGER_REASON_LABELS[angle_source]} : {content_plan.get('primary_angle', '')}"
            posts_store.set_trigger_reason(post_id, reason)

        logger.info(f"Pipeline run for post {post_id} finished/paused.")
        _read_and_sync_status(post_id)
    except Exception:
        logger.exception(f"Pipeline run failed for post {post_id}")
        # Without this, a crashed run would leave the post permanently
        # showing "en_cours" in the Publications list with no way for the
        # client to know it actually failed.
        posts_store.mark_error(post_id)


def _get_content_plan(post_id: str) -> dict:
    """Reads back Agent2's content_plan from the just-updated checkpoint."""
    graph = _get_graph()
    config = {"configurable": {"thread_id": post_id}}
    snapshot = graph.get_state(config)
    if not snapshot or not snapshot.values:
        return {}
    return (snapshot.values.get("context_brief") or {}).get("content_plan") or {}


def _discard_post(post_id: str) -> None:
    """Same cleanup as delete_post() below -- factored out since this is
    the ONE other place (besides the client explicitly deleting a post)
    that removes a post/checkpoint instead of just updating its status."""
    graph = _get_graph()
    try:
        graph.checkpointer.delete_thread(post_id)
    except AttributeError:
        logger.warning(
            f"Checkpointer has no delete_thread() -- post {post_id} removed from the "
            f"list but its pipeline checkpoint data may still exist on disk"
        )
    except Exception:
        logger.exception(f"Failed to delete checkpoint thread for discarded post {post_id}, continuing anyway")
    posts_store.delete_post(post_id)


def post_now(
    prompt: str,
    client_id: str,
    background_tasks: BackgroundTasks | None = None,
    trigger_reason: str | None = None,
) -> str:
    """Client action #1: 'ask agents to create a post'.

    Generates a post_id (used as the LangGraph thread_id), schedules the
    full pipeline run (Agent1 -> ... -> Agent6, then pause), and returns
    immediately so the desktop app can poll /posts/{post_id}/status.

    background_tasks is optional: the API route passes FastAPI's real
    BackgroundTasks (runs after the response is sent). The auto-trigger
    scheduler (api/services/auto_trigger_service.py) has no request/
    response cycle to hang a BackgroundTasks off of, so when it's None
    the run is kicked off in a plain daemon thread instead -- same
    "don't block the caller" effect, without needing a fake request context.

    trigger_reason is set only when the scheduler started this post
    automatically (a new calendar event or trend, no explicit client
    prompt) -- see posts_store.create_post_index for where it's surfaced.
    """
    post_id = str(uuid.uuid4())
    reason_suffix = f" (auto-triggered: {trigger_reason})" if trigger_reason else ""
    logger.info(f"post_now received for client {client_id}: '{prompt[:60]}...'{reason_suffix}")

    posts_store.create_post_index(post_id, client_id, prompt, trigger_reason=trigger_reason)

    if background_tasks is not None:
        background_tasks.add_task(_run_pipeline, post_id, client_id, prompt)
    else:
        threading.Thread(target=_run_pipeline, args=(post_id, client_id, prompt), daemon=True).start()

    return post_id


# Fine-grained pipeline status -> coarse bucket the "Publications" list
# filters/displays by (posts_store.DISPLAY_STATUSES). "regenerating" maps
# to rejete_en_revision rather than en_cours: in this graph, that status
# is ONLY ever reached right after a client rejection (see
# route_after_validation in graph/pipeline_graph.py), so it genuinely
# means "was rejected, agents are revising it now" -- there is no separate
# terminal "rejected" state, since a rejection always loops back into
# revision rather than dead-ending the post.
_DISPLAY_STATUS_MAP = {
    "started": "en_cours",
    "pending": "en_cours",
    "publishing": "en_cours",
    "regenerating": "rejete_en_revision",
    "pending_client_validation": "en_attente",
    "done": "publie",
}


def get_post_status(post_id: str) -> dict | None:
    """Client polls this after post_now() (or submit_validation()) to
    track pipeline progress.

    Reads the current PipelineState straight from the checkpointer via
    thread_id=post_id. Returns None if no checkpoint exists yet for that
    id (e.g. the background task hasn't started/persisted its first step
    yet, or the id is wrong)."""
    return _read_and_sync_status(post_id)


def _read_and_sync_status(post_id: str) -> dict | None:
    """Computes the current status from the checkpoint AND syncs
    posts_store's index to match -- the ONE place that does both, so
    every caller (get_post_status, and the background tasks below) keeps
    the index correct without duplicating this logic.

    This used to run ONLY when get_post_status() was polled by the
    client. That's fine for post-now (which polls right after creating a
    post) but left the index permanently stale for any post approved or
    rejected from the Publications list, since nothing there was polling
    /status -- the pipeline would finish, but posts_store.db would never
    hear about it. _run_pipeline and _resume_pipeline below now call this
    directly after their graph.invoke() succeeds, so the index is synced
    the moment the state actually changes, not just when someone asks."""
    graph = _get_graph()
    config = {"configurable": {"thread_id": post_id}}

    snapshot = graph.get_state(config)
    if not snapshot or not snapshot.values:
        return None

    values = snapshot.values

    if values.get("publish_results"):
        status = "done"
    elif values.get("validation_status") == "approved":
        # Client just approved -- Agent7 hasn't written publish_results yet.
        status = "publishing"
    elif values.get("validation_status") == "rejected":
        # Client just rejected -- pipeline looped back (Agent3/4/5) and
        # hasn't produced a fresh draft yet.
        status = "regenerating"
    elif values.get("validation_status") == "pending":
        # Agent6 sent the draft to the client and the graph paused here
        # (interrupt_after) -- this is the normal "resting" state where
        # the desktop app should show the draft + approve/reject controls.
        status = "pending_client_validation"
    elif values.get("generated_text") or values.get("final_visual_url"):
        status = "pending"
    else:
        status = "started"

    posts_store.sync_post_index(
        post_id,
        display_status=_DISPLAY_STATUS_MAP.get(status, "en_cours"),
        generated_text=values.get("generated_text"),
        final_visual_url=values.get("final_visual_url"),
    )

    return {
        "status": status,
        "generated_text": values.get("generated_text"),
        "final_visual_url": values.get("final_visual_url"),
    }

def _resume_pipeline(post_id: str) -> None:
    """Runs in a FastAPI BackgroundTask after submit_validation() has
    already written the client's decision into the checkpoint. Resuming
    with input=None re-enters the pregel loop at the interrupt point and
    re-evaluates route_after_validation with the updated state."""
    graph = _get_graph()
    config = {"configurable": {"thread_id": post_id}}

    logger.info(f"Resuming pipeline for post {post_id} after client decision")
    try:
        graph.invoke(None, config)
        logger.info(f"Pipeline resume for post {post_id} finished/paused.")
        _read_and_sync_status(post_id)
    except Exception:
        logger.exception(f"Pipeline resume failed for post {post_id}")
        posts_store.mark_error(post_id)


def submit_validation(
    post_id: str,
    decision: str,
    feedback: str | None,
    background_tasks: BackgroundTasks,
) -> None:
    """Client action #2: approve or reject the draft Agent6 sent.

    Writes the decision straight into the checkpointed PipelineState
    (validation_status + client_feedback), then schedules the resume as a
    background task -- route_after_validation (see graph/pipeline_graph.py)
    picks the next node from there: Agent7 if approved, or back to an
    earlier agent (Agent6.determine_retry_target -- stubbed for now,
    always Agent4) if rejected.

    Raises ValueError if no pipeline run exists for post_id, so the route
    can turn that into a 404.
    """
    graph = _get_graph()
    config = {"configurable": {"thread_id": post_id}}

    snapshot = graph.get_state(config)
    if not snapshot or not snapshot.values:
        raise ValueError(f"No pipeline run found for post_id={post_id}")

    logger.info(f"Client decision for post {post_id}: {decision}")
    graph.update_state(
        config,
        {"validation_status": decision, "client_feedback": feedback},
    )
    # Immediate sync so the Publications list reflects "in progress"
    # right away, instead of only updating once _resume_pipeline's
    # background task finishes (which can take a while -- it re-runs
    # agents on a rejection).
    _read_and_sync_status(post_id)

    background_tasks.add_task(_resume_pipeline, post_id)


def delete_post(post_id: str) -> None:
    """Client action: delete a post from the 'Publications' list.

    Always removes it from posts_store's index (that's what actually
    drives the list). Also best-effort deletes the underlying LangGraph
    checkpoint thread so its state doesn't linger -- see _discard_post,
    which does the exact same cleanup for the other case where a post
    disappears (Agent2 found no new topic for a scheduler-triggered run)."""
    _discard_post(post_id)
    logger.info(f"Deleted post {post_id}")