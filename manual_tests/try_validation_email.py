"""
Manual test: composes the REAL Agent6 validation email
(agents.agent6_client_validator.request_validation_node) -- a real call
to your local Ollama server to write the subject/body -- and PRINTS it.

By default this does NOT send a real email (SendGrid is monkeypatched
to just capture and print what would be sent). Pass --send you@example.com
if you actually want to receive it via SendGrid.

Requires: Ollama running locally with AGENT6_MODEL_NAME (and ideally
AGENT6_FALLBACK_MODEL_NAME) pulled -- see config.py. --send additionally
requires SENDGRID_API_KEY / SENDGRID_FROM_EMAIL configured.

How to run:
    python manual_tests/try_validation_email.py
    python manual_tests/try_validation_email.py --send you@example.com
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agents.agent6_client_validator as agent6
from integrations.email_client import EmailSendError

STATE = {
    "post_id": "manual_test_post",
    "generated_text": "Decouvrez notre nouvelle recette de baklawa a la pistache, faite avec amour. #baklawa #patisserietunisienne",
    "final_visual_url": "/static/images/client_x/generated/manual_test_post.png",
    "context_brief": {
        "calendar_events": [{"name": "Journee portes ouvertes"}],
        "trending_topics": ["#tunisianpastry"],
    },
}

if __name__ == "__main__":
    send_to = None
    if len(sys.argv) >= 3 and sys.argv[1] == "--send":
        send_to = sys.argv[2]

    captured = {}
    real_send = agent6.send_validation_email

    def _capture_or_send(client_email, subject, body):
        captured["client_email"], captured["subject"], captured["body"] = client_email, subject, body
        if send_to:
            print(f"Actually sending via SendGrid to {send_to}...")
            return real_send(send_to, subject, body)
        return True

    agent6.send_validation_email = _capture_or_send

    try:
        result = agent6.request_validation_node(dict(STATE))
    except EmailSendError as exc:
        print("FAILED -- SendGrid rejected the send.")
        print(f"Reason: {exc}")
        sys.exit(1)
    finally:
        agent6.send_validation_email = real_send

    print("--- subject ---")
    print(captured["subject"])
    print("\n--- body ---")
    print(captured["body"])
    print(f"\nvalidation_status: {result['validation_status']}")
    print("(--send was not passed, so nothing was actually emailed)" if not send_to else "(sent for real via SendGrid)")
