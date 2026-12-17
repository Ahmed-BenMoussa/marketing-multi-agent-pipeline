"""
Manual test: runs the REAL Agent2 (agents.agent2_prompt_composer.compose_prompt_node)
end to end -- real calendar fetch, real Google Trends fetch, real brand
profile, real trigger_store dedup -- and prints the resulting
context_brief/content_plan.

Requires: nothing strictly required to run (everything degrades
gracefully), but calendar/trend config affects what it actually finds --
see try_calendar_events.py / try_trending_topics.py to inspect those in
isolation first.

How to run:
    python manual_tests/try_context_building.py                 # scheduler-style: empty human_brief
    python manual_tests/try_context_building.py "Une promo pour l'Aid"   # client-prompted

This uses the REAL trigger_store.db, so running the empty-human_brief
form twice in a row for the same day will show the dedup logic actually
working: the second run should report a different (or no) topic than the
first.
"""

import os
import sys
from pprint import pprint

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.agent2_prompt_composer import compose_prompt_node

if __name__ == "__main__":
    human_brief = sys.argv[1] if len(sys.argv) > 1 else ""
    client_id = "client_x"

    print(f"client_id: {client_id}")
    print(f"human_brief: {human_brief!r} {'(scheduler-style: Agent2 searches calendar/trends itself)' if not human_brief else '(client-prompted: wins outright)'}\n")

    state = {"client_id": client_id, "human_brief": human_brief}
    result = compose_prompt_node(state)

    print("\n--- context_brief ---")
    pprint(result.get("context_brief", {}))
