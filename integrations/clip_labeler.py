"""
Local, free, zero-shot image tagging via CLIP.

CLIP embeds images and text into the same vector space, so "does this
image match this text label" becomes a plain cosine-similarity lookup --
no fine-tuning, no API, no cost, no rate limit. This is Agent1's
guaranteed baseline layer (see agents/agent1_image_labeling.py): it
always runs, on every new image, before either cloud/local LLM path is
even attempted, so Agent1 never returns a completely untagged image even
if Gemini AND Ollama are both unreachable.

The model is loaded lazily and cached at module/process level -- the
first call pays the (one-time) weight download / load cost, every call
after that reuses the already-loaded model in memory.
"""

from functools import lru_cache

from PIL import Image

from agents.agent1_vocabulary import (
    CATEGORIES,
    MOOD_TAGS,
    PEOPLE_PROMPTS,
    CLIP_PROMPT_TEMPLATE,
)
from config import CLIP_MODEL_NAME, CLIP_SCORE_THRESHOLD
from utils.logger import get_logger

logger = get_logger("ClipLabeler")


@lru_cache(maxsize=1)
def _load_model():
    """Loaded once per process and cached -- CLIP weights (~600MB for the
    base model) are not something you want to reload per image.

    torch/transformers are imported HERE, not at module level: they're
    heavy optional dependencies only needed on the real (non-MOCK_MODE)
    labeling path. Importing clip_labeler.py itself must stay cheap so
    agents/agent1_image_labeling.py can be imported -- and MOCK_MODE runs
    can work -- without either package installed."""
    import torch
    from transformers import CLIPModel, CLIPProcessor

    logger.info(f"Loading CLIP model '{CLIP_MODEL_NAME}' (first call only)...")
    model = CLIPModel.from_pretrained(CLIP_MODEL_NAME)
    processor = CLIPProcessor.from_pretrained(CLIP_MODEL_NAME)
    model.eval()
    return model, processor, torch


def _score_candidates(image: Image.Image, candidate_labels: list[str]) -> dict[str, float]:
    """Returns {label: similarity_probability} for every candidate,
    softmax-normalized across the candidate set the same way CLIP's own
    zero-shot classification examples do it."""
    model, processor, torch = _load_model()
    prompts = [CLIP_PROMPT_TEMPLATE.format(label=label) for label in candidate_labels]

    inputs = processor(text=prompts, images=image, return_tensors="pt", padding=True)
    with torch.no_grad():
        outputs = model(**inputs)
        probs = outputs.logits_per_image.softmax(dim=1)[0]

    return {label: float(prob) for label, prob in zip(candidate_labels, probs)}


def label_image_clip(image_path: str) -> dict:
    """Runs the full CLIP zero-shot pass for one image: best category,
    every mood tag scoring above CLIP_SCORE_THRESHOLD, and a
    people/no-people call. Deliberately does NOT catch exceptions -- a
    missing/corrupt image file should surface immediately rather than
    silently produce a fake result; the caller (agents/agent1_image_labeling.py)
    decides how to handle that."""
    with Image.open(image_path) as img:
        img = img.convert("RGB")

        category_scores = _score_candidates(img, CATEGORIES)
        best_category = max(category_scores, key=category_scores.get)

        mood_scores = _score_candidates(img, MOOD_TAGS)
        matched_tags = [
            tag
            for tag, score in sorted(mood_scores.items(), key=lambda kv: kv[1], reverse=True)
            if score >= CLIP_SCORE_THRESHOLD
        ]
        # Guarantee at least one tag even if nothing crosses the
        # threshold -- an empty tag list would make Agent3's scoring
        # blind to this image no matter how relevant it actually is.
        if not matched_tags:
            matched_tags = [max(mood_scores, key=mood_scores.get)]

        people_scores = _score_candidates(img, list(PEOPLE_PROMPTS.values()))
        has_people = people_scores[PEOPLE_PROMPTS[True]] > people_scores[PEOPLE_PROMPTS[False]]

    logger.info(f"CLIP labeled {image_path} -> category={best_category}, tags={matched_tags}")
    return {
        "category": best_category,
        "tags": matched_tags,
        "has_people": has_people,
    }
