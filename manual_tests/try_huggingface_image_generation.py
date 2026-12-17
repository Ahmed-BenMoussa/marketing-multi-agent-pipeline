"""
Manual test: calls the REAL Hugging Face image-generation fallback
(integrations.huggingface_client.generate_image_hf) and saves whatever
comes back so you can look at it.

Requires: HF_API_TOKEN set in your .env -- get one (read scope is
enough) at https://huggingface.co/settings/tokens

How to run:
    python manual_tests/try_huggingface_image_generation.py

Uses provider="auto" (see integrations/huggingface_client.py), so this
also tells you, today, which third-party provider is actually serving
HF_IMAGE_MODEL_NAME -- useful to know since providers come and go.
"""

import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import HF_API_TOKEN, HF_IMAGE_MODEL_NAME
from integrations.huggingface_client import generate_image_hf, HuggingFaceError

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output")

PROMPT = (
    "A warm, professional marketing photograph for an artisanal Tunisian "
    "pastry shop: a tray of golden baklawa dusted with pistachio, soft "
    "natural window light, wooden counter, no text or logos in the image."
)


if __name__ == "__main__":
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    print(f"Model: {HF_IMAGE_MODEL_NAME}")
    print(f"Token configured: {bool(HF_API_TOKEN)}")
    print(f"Prompt: {PROMPT}\n")
    print("Calling Hugging Face (provider=auto)... this can take 10-30s "
          "on a cold start, longer the first time a provider spins up.\n")

    try:
        image_bytes = generate_image_hf(PROMPT)
    except HuggingFaceError as exc:
        print("FAILED -- Hugging Face did not return an image.")
        print(f"Reason: {exc}")
        sys.exit(1)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = os.path.join(OUTPUT_DIR, f"huggingface_{timestamp}.png")
    with open(output_path, "wb") as f:
        f.write(image_bytes)

    print("SUCCESS")
    print(f"Saved {len(image_bytes):,} bytes to: {output_path}")
    print("Open that file to see the result.")
