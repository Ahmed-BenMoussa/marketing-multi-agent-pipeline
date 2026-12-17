"""
Agent3 - Agent de contextualisation et de selection

Takes Agent2's context_brief (mission/vision/tone/calendar/trends, and
above all content_plan.primary_angle -- the single angle Agent2 already
prioritized) and every labeled image from Agent1's CSV, and ranks them by
how related they are to that context. Returns the top AGENT3_TOP_N
candidates, each with a genuine probability (softmax across the WHOLE
library, not just the returned slice -- see _rank_images below).

Two signals are combined per image:
  1. Semantic similarity (integrations/semantic_ranker.py) -- embeds the
     context and each image's tag-based pseudo-caption with a small free
     sentence-transformer model, and compares them by meaning rather than
     exact string overlap. This is the primary signal (weighted higher):
     it catches relatedness a keyword match would miss entirely (e.g. a
     Valentine's Day angle relating to a "mariage"-tagged image).
  2. Keyword/tag overlap (the original Agent3 logic) -- kept as a smaller
     additive boost, since an exact tag match (a trend hashtag, an event
     name) is still a very strong signal worth reinforcing on top of pure
     embedding similarity.

If the semantic model can't load (package not installed, first-download
network failure, etc.), Agent3 falls back to keyword-only ranking rather
than failing the whole pipeline -- same "never crash, degrade instead"
pattern as every other integration in this project.

Revision loop (see utils/revision.py): if the client rejected because
they didn't like the chosen image, Agent6 targets this node in its
revision_plan. On that pass, every image that was in the PREVIOUS top-5
(not just the one actually picked) is excluded before re-ranking, so a
rejection surfaces genuinely different candidates instead of resurfacing
near-duplicates of what was already shown.
"""

from config import (
    AGENT3_SEMANTIC_WEIGHT,
    AGENT3_KEYWORD_WEIGHT,
    AGENT3_SOFTMAX_TEMPERATURE,
    AGENT3_TOP_N,
)
from integrations.semantic_ranker import semantic_similarities
from state import PipelineState, ImageRecord
from utils.brand_profile import load_brand_profile
from utils.logger import get_logger
from utils.revision import is_revision_pass, get_my_revision_instruction

logger = get_logger("Agent3_ContextSelector")

NODE_NAME = "agent3_select_image"


def _build_context_query(context_brief: dict) -> str:
    """One natural-language string capturing 'what this post should be
    about', for the semantic model to embed. Deliberately does NOT dump
    the full raw calendar_events/trending_topics lists in -- Agent2
    already did the work of picking the ONE angle that matters
    (content_plan.primary_angle); re-adding everything else would just
    dilute the embedding with noise. The angle is repeated so it
    dominates the embedding over the brand-flavor context appended after it."""
    content_plan = context_brief.get("content_plan") or {}
    primary_angle = content_plan.get("primary_angle", "")
    tone = context_brief.get("tone_of_voice", "")
    mission = context_brief.get("mission", "")

    return f"{primary_angle}. {primary_angle}. Ton : {tone}. Mission de la marque : {mission}"


def _build_image_caption(image: ImageRecord) -> str:
    """The per-image text the query gets compared against -- everything
    Agent1 already extracted, joined into one short pseudo-caption."""
    metadata = image.get("metadata", {})
    category = metadata.get("category", "")
    colors = metadata.get("dominant_colors", [])
    tags = ", ".join(image["tags"])
    parts = [p for p in [category, tags, ", ".join(colors)] if p]
    return ". ".join(parts)


def _keyword_score(image: ImageRecord, context_brief: dict, fallback_objectives: list[str]) -> float:
    """The original Agent3 logic: additive score for exact tag hits
    against calendar events, trends, and objectives. Kept as the
    deterministic half of the final blend."""
    score = 0.0
    event_keywords = " ".join(e["name"].lower() for e in context_brief.get("calendar_events", []))
    trend_keywords = " ".join(t.lower() for t in context_brief.get("trending_topics", []))
    objectives = context_brief.get("objectifs_marketing") or fallback_objectives
    objective_keywords = " ".join(objectives)
    primary_angle = (context_brief.get("content_plan") or {}).get("primary_angle", "").lower()

    for tag in image["tags"]:
        tag_lower = tag.lower()
        if tag_lower in primary_angle:
            score += 3.0
        if tag_lower in event_keywords:
            score += 2.0
        if tag_lower in trend_keywords:
            score += 1.5
        if tag_lower in objective_keywords:
            score += 1.0

    return score


def _normalize(values: list[float]) -> list[float]:
    """Min-max normalize to [0, 1] across the candidate pool. Guards
    against a zero-width range (every value equal, e.g. all zero) rather
    than dividing by zero."""
    lo, hi = min(values), max(values)
    if hi - lo < 1e-9:
        return [0.0 for _ in values]
    return [(v - lo) / (hi - lo) for v in values]


def _softmax(values: list[float], temperature: float) -> list[float]:
    """Turns raw combined scores into real probabilities summing to 1.
    Lower temperature -> more peaked (the best match dominates); higher
    -> flatter (the top few are closer together)."""
    import math

    scaled = [v / temperature for v in values]
    m = max(scaled)
    exps = [math.exp(v - m) for v in scaled]  # subtract max for numerical stability
    total = sum(exps)
    return [e / total for e in exps]


def _rank_images(candidates: list[ImageRecord], context_brief: dict, fallback_objectives: list[str]) -> list[dict]:
    """Scores every candidate, returns them ALL sorted by probability
    descending -- caller slices the top N. Softmax runs over every
    candidate (not just the eventual top N) so each returned probability
    is meaningful relative to the whole library, not just the slice."""
    query = _build_context_query(context_brief)
    captions = [_build_image_caption(img) for img in candidates]

    try:
        semantic_scores = semantic_similarities(query, captions)
    except Exception as exc:
        logger.warning(f"Semantic ranking unavailable, falling back to keyword-only scoring: {exc}")
        semantic_scores = [0.0] * len(candidates)
        semantic_weight, keyword_weight = 0.0, 1.0
    else:
        semantic_weight, keyword_weight = AGENT3_SEMANTIC_WEIGHT, AGENT3_KEYWORD_WEIGHT

    keyword_scores_raw = [_keyword_score(img, context_brief, fallback_objectives) for img in candidates]
    keyword_scores = _normalize(keyword_scores_raw)

    combined = [
        semantic_weight * sem + keyword_weight * kw
        for sem, kw in zip(semantic_scores, keyword_scores)
    ]
    probabilities = _softmax(combined, AGENT3_SOFTMAX_TEMPERATURE)

    ranked = sorted(
        [{"image": img, "probability": p} for img, p in zip(candidates, probabilities)],
        key=lambda entry: entry["probability"],
        reverse=True,
    )
    return ranked


def select_image_node(state: PipelineState) -> dict:
    """LangGraph node: ranks every labeled image against context, keeps
    the top AGENT3_TOP_N with their probabilities."""
    instruction = get_my_revision_instruction(state, NODE_NAME)

    if is_revision_pass(state) and instruction is None:
        logger.info("Revision pass: Agent3 not targeted by the revision plan, passing through unchanged.")
        return {}

    logger.info("Running Agent3: context-based image ranking" + (" (revision)" if instruction else ""))

    context_brief = state["context_brief"]
    fallback_objectives = (
        [] if context_brief.get("objectifs_marketing") else load_brand_profile(state["client_id"]).get("objectifs_marketing", [])
    )
    candidates = state["image_library"]

    if instruction:
        logger.info(f"Applying revision instructions: {instruction['instructions']}")
        # Exclude every image shown in the PREVIOUS top-N, not just the
        # one that was actually picked -- otherwise re-ranking could
        # resurface a near-duplicate of what the client already rejected.
        previously_shown = {entry["image"]["url"] for entry in (state.get("ranked_images") or [])}
        remaining = [img for img in candidates if img["url"] not in previously_shown]
        candidates = remaining or candidates

    ranked = _rank_images(candidates, context_brief, fallback_objectives)
    top_n = ranked[:AGENT3_TOP_N]
    best = top_n[0]

    reasoning = (
        f"Selected '{best['image']['url']}' (probability={best['probability']:.2f}) out of "
        f"{len(ranked)} candidate(s), blending semantic similarity to the context with tag overlap."
    )
    if instruction:
        reasoning += f" Re-selected after client feedback: {instruction['reason']}"
    logger.info(reasoning)
    logger.info(
        "Top %d: %s",
        len(top_n),
        [(e["image"]["url"], round(e["probability"], 3)) for e in top_n],
    )

    return {
        "ranked_images": top_n,
        "selected_image": best["image"],
        "selection_reasoning": reasoning,
    }
