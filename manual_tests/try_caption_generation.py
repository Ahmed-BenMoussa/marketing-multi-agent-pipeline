"""
Manual test: runs the REAL Agent4 (agents.agent4_text_generator.generate_text_node)
-- a real call to your local Ollama server -- and prints the caption it
writes.

Requires: Ollama running locally with AGENT4_MODEL_NAME (and ideally
AGENT4_FALLBACK_MODEL_NAME) pulled -- see config.py. If MOCK_MODE is on
or Ollama isn't reachable, this will show you that failure directly
(agent4 raises rather than silently guessing a caption -- see the module
docstring in agents/agent4_text_generator.py).

How to run:
    python manual_tests/try_caption_generation.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import MOCK_MODE, AGENT4_MODEL_NAME, AGENT4_FALLBACK_MODEL_NAME
from agents.agent4_text_generator import generate_text_node
from integrations.ollama_client import OllamaError

STATE = {
    "client_id": "client_x",
    "post_id": "manual_test_post",
    "selected_image": {"url": "img_baklawa.jpg", "tags": ["baklawa", "atelier", "pistache"], "metadata": {}},
    "context_brief": {
        "mission": "Preserver un savoir-faire familial de patisserie orientale.",
        "vision": "Devenir la reference du fait-maison en Tunisie.",
        "tone_of_voice": "chaleureux, raffine, fier de son heritage familial",
        "language": "francais",
        "content_plan": {
            "primary_angle": "Notre nouvelle recette de baklawa a la pistache",
            "angle_source": "human_brief",
            "call_to_action": "Venez la decouvrir en boutique cette semaine !",
            "suggested_hashtags": ["#baklawa", "#patisserietunisienne", "#faitmaison"],
        },
    },
}

if __name__ == "__main__":
    print(f"MOCK_MODE: {MOCK_MODE}")
    print(f"Primary model: {AGENT4_MODEL_NAME} / fallback: {AGENT4_FALLBACK_MODEL_NAME}\n")

    try:
        result = generate_text_node(STATE)
    except OllamaError as exc:
        print("FAILED -- both the primary and fallback Ollama models failed.")
        print(f"Reason: {exc}")
        sys.exit(1)

    print("--- generated caption ---")
    print(result["generated_text"])
