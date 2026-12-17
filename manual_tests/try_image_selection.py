"""
Manual test: runs the REAL Agent3 (agents.agent3_context_selector.select_image_node)
-- real sentence-transformer embeddings for the semantic ranking -- over
a small, hand-built image library, and prints the full ranking with
probabilities so you can see WHY it picked what it picked.

Requires: nothing external (the semantic model is local, downloaded on
first use by sentence-transformers). Uses a hand-built library rather
than your real data/images/ so the ranking is easy to reason about --
swap in real ImageRecords here if you want to sanity-check the real
library's ranking instead.

How to run:
    python manual_tests/try_image_selection.py
"""

import os
import sys
from pprint import pprint

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.agent3_context_selector import select_image_node

CANDIDATE_IMAGES = [
    {"url": "img_mariage_gateau.jpg", "tags": ["mariage", "gateau_evenementiel", "elegant"], "metadata": {"category": "evenementiel", "dominant_colors": ["blanc", "or"], "has_people": True}},
    {"url": "img_baklawa_plateau.jpg", "tags": ["baklawa", "fete", "pistache"], "metadata": {"category": "patisserie", "dominant_colors": ["or", "vert"], "has_people": False}},
    {"url": "img_vitrine_quotidien.jpg", "tags": ["vitrine", "quotidien", "boutique"], "metadata": {"category": "quotidien", "dominant_colors": ["marron"], "has_people": False}},
]

CONTEXT_BRIEF = {
    "mission": "Preserver un savoir-faire familial de patisserie orientale.",
    "tone_of_voice": "chaleureux, raffine",
    "calendar_events": [],
    "trending_topics": [],
    "objectifs_marketing": ["engagement"],
    "content_plan": {
        "primary_angle": "Celebrer notre baklawa pour l'Aid",
        "angle_source": "human_brief",
    },
}

if __name__ == "__main__":
    print(f"Primary angle: {CONTEXT_BRIEF['content_plan']['primary_angle']}")
    print(f"Candidates: {[img['url'] for img in CANDIDATE_IMAGES]}\n")
    print("Ranking (loading the semantic model on first run can take a few seconds)...\n")

    state = {"client_id": "client_x", "context_brief": CONTEXT_BRIEF, "image_library": CANDIDATE_IMAGES}
    result = select_image_node(state)

    print("--- ranked_images (best first) ---")
    for entry in result["ranked_images"]:
        print(f"  {entry['probability']:.1%}  {entry['image']['url']}  tags={entry['image']['tags']}")

    print(f"\n--- selected_image ---\n{result['selected_image']['url']}")
    print(f"\n--- selection_reasoning ---\n{result['selection_reasoning']}")
