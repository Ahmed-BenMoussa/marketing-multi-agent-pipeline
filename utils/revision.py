"""
Shared helper used by every producer agent (Agent2-Agent5) to support the
targeted revision loop.

How it fits together (see agents/agent6_client_validator.py and
graph/pipeline_graph.py for the rest):
  1. Client rejects a draft with feedback -> validation_status="rejected".
  2. Agent6's plan_revision_node reasons over that feedback and writes
     revision_plan: a dict of {agent_node_name: {"reason", "instructions"}}
     for exactly the agents that need to redo their work.
  3. The graph then always re-enters the producer chain at Agent2.
  4. Every producer agent (2, 3, 4, 5) calls get_my_revision_instruction()
     at the start of its node function:
       - if it's a normal first pass (not a revision), it works as usual.
       - if it's a revision pass and this agent IS in the plan, it reworks
         its output, using the instructions + its own previous output.
       - if it's a revision pass and this agent is NOT in the plan, it
         returns {} (no state changes) so its previous output is kept.
"""

from typing import Optional

from state import PipelineState


def is_revision_pass(state: PipelineState) -> bool:
    """True once the client has rejected a draft and Agent6 has written a
    revision_plan for this pass. False on the normal first pass through
    the pipeline."""
    return state.get("validation_status") == "rejected" and bool(state.get("revision_plan"))


def get_my_revision_instruction(state: PipelineState, node_name: str) -> Optional[dict]:
    """Returns this agent's {"reason", "instructions"} entry from the
    revision_plan, or None if either this isn't a revision pass, or it is
    one but this agent isn't targeted by it -- in both cases the caller
    should pass through unchanged and keep its previous output."""
    if not is_revision_pass(state):
        return None
    return state.get("revision_plan", {}).get(node_name)