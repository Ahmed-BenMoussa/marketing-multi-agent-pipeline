"""
Agent1 - Agent de labellisation des images

Incrementally labels each client's local image dataset. A per-client CSV
(integrations/label_store.py) is the source of truth: every run diffs
"images on disk" against "rows already in the CSV" (by filename) and
labels ONLY what's new -- repeated pipeline runs never re-pay the cost
of labeling an image twice.

Labeling itself is hybrid, in two independent layers merged together per
image:

  1. CLIP zero-shot (integrations/clip_labeler.py) -- local, free,
     deterministic. Runs on EVERY new image, unconditionally. This is
     the guaranteed floor: category, a handful of vocabulary-matched
     mood tags, and has_people -- present even if both backends below
     are completely unreachable.

  2. A free-form descriptive layer, tried in order (see
     _descriptive_label below):
       a. Gemini free tier (integrations/gemini_client.py) -- best
          quality, catches things outside CLIP's fixed vocabulary
          (e.g. "harvest crates", "golden hour lighting").
       b. Ollama local vision model (integrations/ollama_client.py) --
          fallback if Gemini fails (no key, offline, rate limited, bad
          JSON). Keeps labeling fully usable with zero internet.
       c. If BOTH fail, we keep going with CLIP's tags alone rather than
          failing the whole node -- a partially-tagged image is still
          useful to Agent3; a crashed pipeline run is not.

Dominant colors are computed separately via pixel quantization
(integrations/color_extractor.py) -- cheaper and more accurate than
asking any model to name colors.

MOCK_MODE bypasses the real backends and returns fast random tags,
exactly like every other agent in this project, so `python main.py`
keeps working with zero setup -- but it still goes through the same
CSV diff, so the incremental-labeling behavior is visible even in a
demo run.
"""

import base64
import random

from config import (
    MOCK_MODE,
    AGENT1_VISION_MODEL_NAME,
    AGENT1_VISION_FALLBACK_MODEL_NAME,
)
from integrations.client_db import fetch_raw_images, resolve_image_path
from integrations.clip_labeler import label_image_clip
from integrations.color_extractor import extract_dominant_colors
from integrations.gemini_client import label_image_gemini, GeminiError
from integrations.ollama_client import chat_json_vision_with_fallback, OllamaError
from integrations.label_store import (
    diff_unlabeled,
    load_labels,
    append_labels,
    build_label_row,
    row_to_image_record,
)
from state import PipelineState
from utils.logger import get_logger

logger = get_logger("Agent1_ImageLabeling")

MOCK_TAG_POOL = [
    ["tradition", "savoir-faire", "heritage"],
    ["gourmandise", "baklawa", "raffinement"],
    ["fete", "celebration", "convivialite"],
    ["mariage", "gateau_evenementiel", "luxe"],
]

_LABELING_PROMPT_PATH = "prompts/agent1_labeling_prompt.md"


def _load_labeling_prompt() -> str:
    with open(_LABELING_PROMPT_PATH) as f:
        return f.read()


def _mock_label(image_name: str) -> dict:
    tags = random.choice(MOCK_TAG_POOL)
    logger.info(f"MOCK: labeled {image_name} -> {tags}")
    return build_label_row(
        image_name=image_name,
        tags=tags,
        category=tags[0],
        dominant_colors=["vert", "marron"],
        has_people=random.choice([True, False]),
        source="mock",
    )


def _descriptive_label(image_path: str) -> tuple[dict, str]:
    """Tries Gemini first, falls back to the local Ollama vision model.
    Returns (parsed_json, source_name). Raises only if BOTH fail --
    the caller (_label_single_image) decides how to degrade further."""
    prompt = _load_labeling_prompt()

    try:
        return label_image_gemini(image_path, prompt), "gemini"
    except GeminiError as exc:
        logger.warning(f"Gemini labeling failed for {image_path}, falling back to Ollama vision: {exc}")

    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("utf-8")

    result = chat_json_vision_with_fallback(
        system=prompt,
        user="Classify this image now, following the instructions and JSON shape exactly.",
        image_base64=image_b64,
        primary_model=AGENT1_VISION_MODEL_NAME,
        fallback_model=AGENT1_VISION_FALLBACK_MODEL_NAME,
    )
    return result, "ollama_vision"


def _label_single_image(client_id: str, image_name: str) -> dict:
    """Runs the full hybrid pass for one new image and returns a
    CSV-ready row (see integrations/label_store.build_label_row)."""
    image_path = resolve_image_path(client_id, image_name)

    # Layer 1: CLIP zero-shot -- always runs, this is the guaranteed floor.
    clip_result = label_image_clip(image_path)
    tags = set(clip_result["tags"])
    category = clip_result["category"]
    has_people = clip_result["has_people"]
    source = "clip_only"

    # Layer 2: free-form descriptive tags (Gemini -> Ollama vision fallback).
    try:
        descriptive, backend = _descriptive_label(image_path)
        tags |= set(descriptive.get("tags", []))
        # An LLM-provided category/has_people is generally more nuanced
        # than CLIP's fixed vocabulary, so prefer it when present --
        # CLIP's own values already cover the case where a key is missing.
        category = descriptive.get("category", category)
        has_people = descriptive.get("has_people", has_people)
        source = f"clip+{backend}"
    except (GeminiError, OllamaError) as exc:
        logger.warning(f"Both descriptive backends failed for {image_name}, keeping CLIP-only tags: {exc}")

    dominant_colors = extract_dominant_colors(image_path)

    logger.info(f"Labeled {image_name} -> tags={sorted(tags)}, category={category}, source={source}")
    return build_label_row(
        image_name=image_name,
        tags=sorted(tags),
        category=category,
        dominant_colors=dominant_colors,
        has_people=has_people,
        source=source,
    )


def label_images_node(state: PipelineState) -> dict:
    """LangGraph node: incrementally labels this client's image dataset
    and returns the full (existing + newly labeled) image library."""
    logger.info("Running Agent1: image labeling")
    client_id = state["client_id"]

    image_filenames = fetch_raw_images(client_id)
    to_label = diff_unlabeled(client_id, image_filenames)

    if to_label:
        if MOCK_MODE:
            new_rows = [_mock_label(name) for name in to_label]
        else:
            new_rows = [_label_single_image(client_id, name) for name in to_label]
        append_labels(client_id, new_rows)
    else:
        logger.info("Agent1: no new images to label, reusing the existing CSV.")

    all_labels = load_labels(client_id)
    image_library = [
        row_to_image_record(row, resolve_image_path(client_id, name))
        for name, row in all_labels.items()
        # Drop CSV rows for images that no longer exist on disk, rather
        # than silently feeding Agent3 candidates it can't actually open.
        if name in image_filenames
    ]

    logger.info(f"Agent1 complete: {len(image_library)} labeled image(s) in library for client '{client_id}'")
    return {"image_library": image_library}
