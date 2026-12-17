"""
Shared state passed between every node (agent) in the LangGraph pipeline.

In LangGraph, state is a single dict-like object that flows through the graph.
Each agent node receives the current state and returns a partial dict of updates
-- LangGraph merges that into the overall state automatically.
"""

from typing import TypedDict, Optional, List, Literal, Dict, Any


class ImageRecord(TypedDict):
    url: str
    tags: List[str]
    metadata: Dict[str, Any]


class PipelineState(TypedDict):
    # --- identifiers ---
    post_id: str
    client_id: str

    # --- Agent1: Labellisation d'images ---
    image_library: List[ImageRecord]

    # --- Agent2: Composition elaboree du prompt ---
    human_brief: Optional[str]           # free-text instructions from the human/marketer
    context_brief: Optional[Dict[str, Any]]  # merged: human + calendar + editorial calendar + social trends

    # --- Agent3: Contextualisation et selection ---
    # Top 5 candidates Agent3 ranked, each {"image": ImageRecord, "probability": float}
    # (probabilities sum to 1 across the WHOLE library, not just these 5 --
    # see agents/agent3_context_selector.py). selected_image is always
    # ranked_images[0]["image"] -- kept as its own field so Agent4/5/6
    # don't need to know ranked_images exists.
    ranked_images: Optional[List[Dict[str, Any]]]
    selected_image: Optional[ImageRecord]
    selection_reasoning: Optional[str]

    # --- Agent4: Generation de contenu textuel ---
    generated_text: Optional[str]

    # --- Agent5: Composition visuelle ---
    final_visual_url: Optional[str]

    # --- Agent6: Validation client ---
    validation_status: Optional[Literal["pending", "approved", "rejected"]]
    client_feedback: Optional[str]

    # --- Agent6: revision plan (built only after a client rejection) ---
    # Maps a producer agent's node name -> {"reason": str, "instructions": str}.
    # Only agents present as keys here are expected to redo their work on
    # the next pass through agent2-agent5; everyone else passes through
    # unchanged. See utils/revision.py for how agents read this.
    revision_plan: Optional[Dict[str, Dict[str, str]]]

    # --- Agent7: Publication multicanal ---
    publish_results: Optional[Dict[str, Any]]