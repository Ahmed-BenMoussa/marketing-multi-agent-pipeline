"""
Builds the LangGraph StateGraph that connects all 7 agents.

Why LangGraph fits this cahier des charges particularly well:
- Agent6 requires pausing for a real human (the client) to respond by email,
  possibly hours or days later. LangGraph's checkpointer persists the full
  PipelineState to disk (SQLite here) at every step, so the graph can stop
  and be resumed later from exactly where it left off, using a thread_id.
- Agent6 -> Agent7 is conditional (approved/rejected/pending), which maps
  directly onto LangGraph's add_conditional_edges.
"""

import sqlite3

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.sqlite import SqliteSaver

from state import PipelineState
from config import CHECKPOINT_DB_PATH
from agents.agent1_image_labeling import label_images_node
from agents.agent2_prompt_composer import compose_prompt_node, NO_NEW_TOPIC
from agents.agent3_context_selector import select_image_node
from agents.agent4_text_generator import generate_text_node
from agents.agent5_visual_composer import compose_visual_node
from agents.agent6_client_validator import request_validation_node, plan_revision_node
from agents.agent7_publisher import publish_node


def route_after_prompt_composition(state: PipelineState) -> str:
    """Conditional edge: decides where to go after Agent2.

    Normally straight on to Agent3. But for a scheduler-triggered run
    (empty human_brief -- see api/services/auto_trigger_service.py),
    Agent2 itself searches today's calendar/trends and may find nothing
    new to post about (see agents/agent2_prompt_composer.py's
    _find_new_scheduled_topic). In that case content_plan.angle_source is
    NO_NEW_TOPIC and there is nothing useful for Agent3/4/5/6 to do --
    ending here avoids selecting an image, writing a caption, and
    emailing the client about a post nobody asked for and no real event
    justifies. api/services/pipeline_trigger_service.py notices this same
    flag once the run finishes and discards the empty post instead of
    leaving it stuck in the Publications list.
    """
    content_plan = (state.get("context_brief") or {}).get("content_plan") or {}
    if content_plan.get("angle_source") == NO_NEW_TOPIC:
        return END
    return "agent3_select_image"


def route_after_validation(state: PipelineState) -> str:
    """Conditional edge: decides where to go after Agent6.

    Evaluated fresh every time the graph advances past agent6 -- both on
    the first pass (status == "pending", right after interrupt_after
    pauses the graph -- see build_pipeline_graph below) and again when the
    API resumes the run after the client's decision has been written into
    state via graph.update_state().
    """
    status = state.get("validation_status")
    if status == "approved":
        return "agent7_publish"
    elif status == "rejected":
        # Always go build a revision plan first -- it decides which of
        # Agent2-Agent5 actually need to redo their work (see
        # agent6_client_validator.plan_revision_node).
        return "agent6_plan_revision"
    else:
        # status == "pending": shouldn't normally be hit since
        # interrupt_after already paused the graph before this edge is
        # evaluated -- kept as a safe fallback.
        return END


def build_pipeline_graph():
    graph = StateGraph(PipelineState)

    graph.add_node("agent1_label_images", label_images_node)
    graph.add_node("agent2_compose_prompt", compose_prompt_node)
    graph.add_node("agent3_select_image", select_image_node)
    graph.add_node("agent4_generate_text", generate_text_node)
    graph.add_node("agent5_compose_visual", compose_visual_node)
    graph.add_node("agent6_request_validation", request_validation_node)
    graph.add_node("agent6_plan_revision", plan_revision_node)
    graph.add_node("agent7_publish", publish_node)

    graph.set_entry_point("agent1_label_images")

    graph.add_edge("agent1_label_images", "agent2_compose_prompt")
    graph.add_conditional_edges(
        "agent2_compose_prompt",
        route_after_prompt_composition,
        {
            "agent3_select_image": "agent3_select_image",
            END: END,
        },
    )
    graph.add_edge("agent3_select_image", "agent4_generate_text")
    graph.add_edge("agent4_generate_text", "agent5_compose_visual")
    graph.add_edge("agent5_compose_visual", "agent6_request_validation")

    graph.add_conditional_edges(
        "agent6_request_validation",
        route_after_validation,
        {
            "agent7_publish": "agent7_publish",
            "agent6_plan_revision": "agent6_plan_revision",
            END: END,
        },
    )
    # After Agent6 reasons out which agents need to redo their work, the
    # graph always re-enters the producer chain at Agent2 -- each agent
    # (2, 3, 4, 5) then decides individually whether to rework its output
    # or pass through unchanged, based on the revision_plan (see
    # utils/revision.py). This keeps the routing simple: one fixed edge,
    # with the real branching logic living inside each agent.
    graph.add_edge("agent6_plan_revision", "agent2_compose_prompt")
    graph.add_edge("agent7_publish", END)

    # check_same_thread=False: needed because LangGraph may touch the
    # connection from a different thread than the one that created it.
    conn = sqlite3.connect(CHECKPOINT_DB_PATH, check_same_thread=False)
    checkpointer = SqliteSaver(conn)

    # interrupt_after pauses the run right after agent6 finishes, *before*
    # route_after_validation is evaluated -- this is what makes the pause
    # a real, resumable checkpoint (graph.get_state(config).next shows the
    # pending step) instead of the run simply reaching END. When the API
    # later calls graph.update_state(config, {...}) + graph.invoke(None,
    # config), the pregel loop resumes and evaluates route_after_validation
    # against the freshly-updated validation_status/client_feedback.
    return graph.compile(checkpointer=checkpointer, interrupt_after=["agent6_request_validation"])