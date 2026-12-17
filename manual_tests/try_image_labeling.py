"""
Manual test: runs the REAL Agent1 (agents.agent1_image_labeling.label_images_node)
against your actual data/images/<client_id>/ library -- real CLIP, real
Gemini vision (or its Ollama vision fallback) -- and prints the resulting
tags for whatever images it finds.

Requires: at least one image file under data/images/<client_id>/. If
that folder is empty, this script creates one plain placeholder image so
there's something to label and the rest of the script still demonstrates
the real labeling call.

How to run:
    python manual_tests/try_image_labeling.py [client_id]
"""

import os
import sys
from pprint import pprint

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PIL import Image

from config import IMAGES_DIR, MOCK_MODE
from agents.agent1_image_labeling import label_images_node

if __name__ == "__main__":
    client_id = sys.argv[1] if len(sys.argv) > 1 else "client_x"
    client_dir = os.path.join(IMAGES_DIR, client_id)
    os.makedirs(client_dir, exist_ok=True)

    existing = [f for f in os.listdir(client_dir) if f.lower().endswith((".jpg", ".jpeg", ".png"))]
    if not existing:
        placeholder_path = os.path.join(client_dir, "_placeholder_for_manual_test.jpg")
        Image.new("RGB", (512, 512), color=(200, 150, 100)).save(placeholder_path)
        print(f"No images found in {client_dir} -- created a plain placeholder so there's something to label.")

    print(f"MOCK_MODE: {MOCK_MODE} (set MOCK_MODE=false in .env to exercise the real CLIP/Gemini/Ollama path)")
    print(f"Labeling images in: {client_dir}\n")

    result = label_images_node({"client_id": client_id})

    print(f"\n{len(result['image_library'])} image(s) in the library after labeling:\n")
    for image in result["image_library"]:
        pprint(image)
        print()
