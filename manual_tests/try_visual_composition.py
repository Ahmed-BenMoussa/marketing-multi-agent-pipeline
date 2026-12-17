"""
Manual test: runs the REAL Agent5 (agents.agent5_visual_composer.compose_visual_node)
-- the full 3-tier chain (Gemini -> Hugging Face -> Pillow overlay), no
mocking at any tier -- and saves whichever result actually comes back.

Requires: nothing strictly required to run -- that's the point, it shows
you which tier your current config actually lands on today (Gemini, HF,
or the Pillow overlay), and why, from the real log lines.

How to run:
    python manual_tests/try_visual_composition.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image

from config import MOCK_MODE, IMAGES_DIR
from agents.agent5_visual_composer import compose_visual_node

CLIENT_ID = "client_x"
POST_ID = "manual_test_post"


def _ensure_placeholder_reference_images() -> list[dict]:
    """Uses your real data/images/<client_id>/ if it has anything;
    otherwise creates two plain placeholders so Agent5 has something to
    use as reference images either way. Returns plain ImageRecord dicts
    (not wrapped in a ranked_images entry -- that wrapping happens below,
    where the state is actually built)."""
    client_dir = os.path.join(IMAGES_DIR, CLIENT_ID)
    os.makedirs(client_dir, exist_ok=True)
    existing = [f for f in os.listdir(client_dir) if f.lower().endswith((".jpg", ".jpeg", ".png"))]
    if not existing:
        for i, color in enumerate([(200, 150, 100), (150, 100, 60)]):
            Image.new("RGB", (512, 512), color=color).save(os.path.join(client_dir, f"_placeholder_{i}.jpg"))
        existing = [f for f in os.listdir(client_dir) if f.startswith("_placeholder_")]
        print(f"No images found in {client_dir} -- created {len(existing)} plain placeholder(s).")

    paths = [os.path.join(client_dir, f) for f in existing[:2]]
    return [{"url": p, "tags": ["patisserie"], "metadata": {}} for p in paths]


if __name__ == "__main__":
    print(f"MOCK_MODE: {MOCK_MODE} (set MOCK_MODE=false in .env to exercise the real Gemini/HF/Pillow chain)\n")

    candidate_images = _ensure_placeholder_reference_images()
    state = {
        "client_id": CLIENT_ID,
        "post_id": POST_ID,
        "selected_image": candidate_images[0],
        "ranked_images": [{"image": img, "probability": 1.0 / len(candidate_images)} for img in candidate_images],
        "generated_text": "Decouvrez notre baklawa maison, faite avec amour. #baklawa #patisserietunisienne",
        "context_brief": {"content_plan": {"primary_angle": "Notre nouvelle recette de baklawa"}},
    }

    print("Composing visual (watch the log lines above to see which tier is used)...\n")
    result = compose_visual_node(state)

    print("\n--- final_visual_url ---")
    print(result["final_visual_url"])

    if not MOCK_MODE and result["final_visual_url"].startswith("/static/images/"):
        local_path = os.path.join(IMAGES_DIR, result["final_visual_url"][len("/static/images/"):])
        print(f"\nSaved to: {local_path}")
        print("Open that file to see the result.")
