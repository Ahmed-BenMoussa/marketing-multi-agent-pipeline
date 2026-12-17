"""
Manual test: runs the REAL Agent6 revision-planning path
(agents.agent6_client_validator.plan_revision_node) -- a real call to
your local Ollama server reasoning over a client's rejection feedback --
and prints the revision_plan it produces.

Requires: Ollama running locally with AGENT6_MODEL_NAME (and ideally
AGENT6_FALLBACK_MODEL_NAME) pulled -- see config.py.

How to run:
    python manual_tests/try_revision_plan.py "Le texte est trop formel, je n'aime pas cette image"

If no feedback is given on the command line, a default example is used.
"""

import os
import sys
from pprint import pprint

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import AGENT6_MODEL_NAME, AGENT6_FALLBACK_MODEL_NAME
from agents.agent6_client_validator import plan_revision_node

DEFAULT_FEEDBACK = (
    "Le texte est beaucoup trop formel pour notre marque, on dirait un "
    "communique de presse. L'image aussi ne correspond pas du tout a "
    "l'ambiance familiale qu'on recherche."
)

STATE = {
    "post_id": "manual_test_post",
    "generated_text": "Notre etablissement est heureux de vous presenter sa nouvelle gamme de patisseries orientales.",
    "final_visual_url": "/static/images/client_x/generated/manual_test_post.png",
    "context_brief": {"calendar_events": [], "trending_topics": []},
}

if __name__ == "__main__":
    feedback = " ".join(sys.argv[1:]) or DEFAULT_FEEDBACK
    print(f"Primary model: {AGENT6_MODEL_NAME} / fallback: {AGENT6_FALLBACK_MODEL_NAME}")
    print(f"Client feedback: {feedback!r}\n")

    state = {**STATE, "client_feedback": feedback}
    result = plan_revision_node(state)

    print("\n--- revision_plan ---")
    pprint(result["revision_plan"])
