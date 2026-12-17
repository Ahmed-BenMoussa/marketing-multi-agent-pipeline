"""
Agent6 - Agent de validation client

Has two jobs, both human-in-the-loop, and both powered by a local LLM via
Ollama (see config.py: AGENT6_MODEL_NAME / AGENT6_FALLBACK_MODEL_NAME, and
integrations/ollama_client.py for the client itself):

1. request_validation_node -- writes an event-aware email (using whatever
   calendar events / trending topics Agent2 detected, in state["context_brief"])
   presenting the draft, and asks the client to open the app to approve or
   reject it. Does NOT block: it sends the email, sets
   validation_status="pending", and returns. graph/pipeline_graph.py's
   interrupt_after then pauses the whole run right here -- state is safely
   persisted by the checkpointer, so it can be resumed hours/days later
   from its thread_id (post_id).
   If the LLM call fails outright, this falls back to a safe static email
   template (integrations.email_client.build_fallback_email) rather than
   failing to notify the client at all.

2. plan_revision_node -- runs only when the client rejects. Reasons over
   the client's feedback plus every producer agent's past output (selected
   image, generated text, final visual) using the LLM ONLY -- no keyword
   heuristics -- to decide which of Agent2-Agent5 need to redo their work,
   and writes a tailored instruction for each one. Unlike the email, this
   step has no non-LLM fallback: if both the primary and fallback Ollama
   models fail, the error is raised so it's visible rather than silently
   guessed.
"""

from typing import Dict, Optional

from config import (
    AGENT6_MODEL_NAME,
    AGENT6_FALLBACK_MODEL_NAME,
    DEFAULT_CLIENT_EMAIL,
)
from integrations.email_client import send_validation_email, build_fallback_email, EmailSendError
from integrations.ollama_client import chat_json_with_fallback, OllamaError
from state import PipelineState
from utils.logger import get_logger

logger = get_logger("Agent6_ClientValidator")

# The only node names plan_revision_node is allowed to target -- keeps the
# revision plan valid against the graph's actual edges, regardless of
# what the LLM returns.
VALID_REVISION_TARGETS = [
    "agent2_compose_prompt",
    "agent3_select_image",
    "agent4_generate_text",
    "agent5_compose_visual",
]

_PROMPTS_DIR = "prompts"


def _load_prompt(filename: str) -> str:
    with open(f"{_PROMPTS_DIR}/{filename}") as f:
        return f.read()


def _summarize_events(context_brief: Optional[dict]) -> str:
    """Turns Agent2's context_brief (calendar_events + trending_topics)
    into a short line the email prompt can reason about -- this is how
    Agent6 "sees" that e.g. it's Halloween."""
    context_brief = context_brief or {}
    events = context_brief.get("calendar_events") or []
    trends = context_brief.get("trending_topics") or []

    parts = []
    if events:
        parts.append(", ".join(e.get("name", "") for e in events if e.get("name")))
    if trends:
        parts.append(", ".join(trends))

    return "; ".join(parts) if parts else "aucun evenement particulier detecte"


# ---------------------------------------------------------------------
# 1. Validation email
# ---------------------------------------------------------------------

def _compose_email_with_llm(state: PipelineState) -> dict:
    """Asks the LLM to write the subject/body, referencing the detected
    event/trend context if there's a relevant one. Raises OllamaError if
    every configured model fails -- the caller decides how to degrade."""
    system = _load_prompt("agent6_email_prompt.md").format(
        post_id=state["post_id"],
        caption=state["generated_text"],
        visual_url=state["final_visual_url"],
        events_summary=_summarize_events(state.get("context_brief")),
    )

    email = chat_json_with_fallback(
        system=system,
        user="Write the email now, following the instructions and JSON shape exactly.",
        primary_model=AGENT6_MODEL_NAME,
        fallback_model=AGENT6_FALLBACK_MODEL_NAME,
    )

    if not isinstance(email, dict) or "subject" not in email or "body" not in email:
        raise OllamaError(f"LLM email response missing subject/body: {email}")

    return {"subject": email["subject"], "body": email["body"]}


def request_validation_node(state: PipelineState) -> dict:
    """LangGraph node: sends the draft to the client and pauses the pipeline.

    Raises EmailSendError if SendGrid fails to actually deliver the
    email (bad key, unverified sender, network issue...) -- this is
    intentionally NOT swallowed: a validation request that was never
    sent must not be silently treated as "pending" and left invisible
    to the client. The pipeline run surfaces as failed (see
    api/services/pipeline_trigger_service.py's exception logging) so
    it's visible and can be retried.
    """
    logger.info("Running Agent6: composing validation email with LLM")

    try:
        email = _compose_email_with_llm(state)
    except OllamaError as exc:
        logger.warning(f"LLM email composition failed, falling back to static template: {exc}")
        email = build_fallback_email(
            visual_url=state["final_visual_url"],
            caption=state["generated_text"],
            post_id=state["post_id"],
        )

    send_validation_email(client_email=DEFAULT_CLIENT_EMAIL, subject=email["subject"], body=email["body"])

    logger.info("Validation email sent. Pipeline will pause until client responds.")
    return {
        "validation_status": "pending",
        # Clear any previous plan -- it was already consumed by the
        # producer agents on the way here, and shouldn't leak into a
        # future rejection cycle.
        "revision_plan": None,
    }


# ---------------------------------------------------------------------
# 2. Revision plan (rejection reasoning) -- LLM only, no heuristics
# ---------------------------------------------------------------------

def build_revision_plan(state: PipelineState) -> Dict[str, dict]:
    """Agent6's reasoning step after a client rejection: read the feedback
    and the past outputs of each producer agent, and decide which upstream
    agents need to redo their work. This is LLM reasoning only -- if
    Ollama is unreachable or both models fail, this raises rather than
    silently falling back to a keyword guess.
    """
    system = _load_prompt("agent6_revision_prompt.md").format(
        post_id=state["post_id"],
        feedback=state.get("client_feedback") or "",
        selection_reasoning=state.get("selection_reasoning") or "",
        generated_text=state.get("generated_text") or "",
        final_visual_url=state.get("final_visual_url") or "",
    )

    raw_plan = chat_json_with_fallback(
        system=system,
        user="Build the revision plan now, following the instructions and JSON shape exactly.",
        primary_model=AGENT6_MODEL_NAME,
        fallback_model=AGENT6_FALLBACK_MODEL_NAME,
    )

    return _sanitize_plan(raw_plan, state)


def _sanitize_plan(raw_plan: dict, state: PipelineState) -> Dict[str, dict]:
    """Defends against a model hallucinating keys outside
    VALID_REVISION_TARGETS, or omitting reason/instructions. Doesn't
    change *what* the model decided -- just makes sure the plan is safe
    for the graph to consume."""
    plan: Dict[str, dict] = {}

    if isinstance(raw_plan, dict):
        for node_name, entry in raw_plan.items():
            if node_name not in VALID_REVISION_TARGETS:
                logger.warning(f"Dropping unknown revision target from LLM output: '{node_name}'")
                continue
            if not isinstance(entry, dict):
                continue
            plan[node_name] = {
                "reason": entry.get("reason", ""),
                "instructions": entry.get("instructions", state.get("client_feedback") or ""),
            }

    if not plan:
        # Degenerate output (empty or entirely invalid) -- still not a
        # heuristic *classification*, just a safety net so the pipeline
        # has somewhere to go. Defaults to the most common case.
        logger.warning("LLM produced no usable revision targets; defaulting to agent4_generate_text.")
        plan["agent4_generate_text"] = {
            "reason": "LLM output could not be parsed into a valid target; defaulting to text revision.",
            "instructions": state.get("client_feedback") or "",
        }

    return plan


def plan_revision_node(state: PipelineState) -> dict:
    """LangGraph node: runs once per rejection, before looping back into
    the producer chain (Agent2-Agent5)."""
    logger.info("Running Agent6: reasoning over client feedback with LLM to build a revision plan")

    plan = build_revision_plan(state)
    logger.info(f"Revision plan targets: {list(plan.keys())}")

    return {"revision_plan": plan}