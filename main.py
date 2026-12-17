"""
Entry point.

Run this to simulate a full pipeline execution:
  1. Fresh run: agents 1 -> 6, then pipeline pauses at "pending" client validation.
  2. Resume: simulates the client approving, pipeline continues to Agent7.

  python main.py
"""

from graph.pipeline_graph import build_pipeline_graph
from utils.logger import get_logger

logger = get_logger("Main")


def run_new_post(post_id: str, client_id: str, human_brief: str):
    graph = build_pipeline_graph()

    # thread_id ties this run to a specific checkpoint in the SQLite DB --
    # it's what lets us resume the exact same run later.
    config = {"configurable": {"thread_id": post_id}}

    initial_state = {
        "post_id": post_id,
        "client_id": client_id,
        "human_brief": human_brief,
    }

    logger.info(f"=== Starting pipeline for post {post_id} ===")
    final_state = graph.invoke(initial_state, config)
    logger.info(f"=== Pipeline paused. Status: {final_state.get('validation_status')} ===")
    return graph, config, final_state


def resume_after_client_response(graph, config, approved: bool, feedback: str = ""):
    """
    Call this from your email-webhook handler once the client replies.
    It patches validation_status into the persisted state, then resumes
    the graph from its checkpoint -- Agent7 (or a re-generation loop) runs next.
    """
    new_status = "approved" if approved else "rejected"
    logger.info(f"=== Resuming pipeline with client response: {new_status} ===")

    graph.update_state(config, {"validation_status": new_status, "client_feedback": feedback})
    final_state = graph.invoke(None, config)  # None = resume from checkpoint, no new input

    logger.info(f"=== Pipeline finished. Publish results: {final_state.get('publish_results')} ===")
    return final_state


if __name__ == "__main__":
    graph, config, state = run_new_post(
        post_id="post_001",
        client_id="client_x",
        human_brief="Mettre en avant les vendanges de cette semaine",
    )

    # Simulating the client's email reply arriving later
    resume_after_client_response(graph, config, approved=True)
