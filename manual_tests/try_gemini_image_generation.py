"""
Manual test: calls the REAL Gemini image-generation API
(integrations.gemini_client.generate_image_gemini) and saves whatever
comes back so you can look at it.

Requires: GEMINI_API_KEY set in your .env (see .env.example).

How to run:
    python manual_tests/try_gemini_image_generation.py

As of Aug 2026 Gemini's image models have effectively zero free API
quota (see integrations/gemini_client.py's GeminiError messages) -- this
script is exactly how you'd verify that for yourself: if it fails, the
real HTTP 429 body from Google is printed in full, not swallowed.
"""

import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image

from config import GEMINI_API_KEY, GEMINI_IMAGE_MODEL_NAME
from integrations.gemini_client import generate_image_gemini, GeminiError

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")

PROMPT = (
    "A warm, professional marketing photograph for an artisanal Tunisian "
    "pastry shop: a tray of golden baklawa dusted with pistachio, soft "
    "natural window light, wooden counter, no text or logos in the image."
)


def _make_placeholder_reference_image() -> str:
    """No real reference image is required for this script to prove the
    API call itself works -- a plain generated placeholder is enough."""
    path = os.path.join(OUTPUT_DIR, "_placeholder_reference.jpg")
    Image.new("RGB", (512, 512), color=(139, 94, 60)).save(path)
    return path


if __name__ == "__main__":
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print(f"Model: {GEMINI_IMAGE_MODEL_NAME}")
    print(f"API key configured: {bool(GEMINI_API_KEY)}")
    print(f"Prompt: {PROMPT}\n")

    reference_path = _make_placeholder_reference_image()
    print(f"Using placeholder reference image: {reference_path}")
    print("Calling Gemini...\n")

    try:
        image_bytes = generate_image_gemini(PROMPT, [reference_path])
    except GeminiError as exc:
        print("FAILED -- Gemini did not return an image.")
        print(f"Reason: {exc}")
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(OUTPUT_DIR, f"gemini_{timestamp}.png")
    with open(output_path, "wb") as f:
        f.write(image_bytes)

    print("SUCCESS")
    print(f"Saved {len(image_bytes):,} bytes to: {output_path}")
    print("Open that file to see the result.")
