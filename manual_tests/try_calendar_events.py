"""
Manual test: calls the REAL calendar fetch
(integrations.context_signals.get_merged_calendar_events) -- the
client's own calendar_store.db entries merged with Google Calendar public
holidays -- and prints whatever comes back.

Requires: a populated calendar_store (client events) and/or Google
Calendar API access configured for public holidays -- see
integrations/google_calendar_client.py / integrations/context_signals.py
for what's needed. Missing config degrades to an empty list rather than
crashing, same as it does inside the real pipeline.

How to run:
    python manual_tests/try_calendar_events.py [client_id]

Example:
    python manual_tests/try_calendar_events.py client_x
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from integrations.context_signals import get_merged_calendar_events

if __name__ == "__main__":
    client_id = sys.argv[1] if len(sys.argv) > 1 else "client_x"
    print(f"Fetching calendar events for client: '{client_id}'\n")

    client_events, public_events = get_merged_calendar_events(client_id)

    print(f"Client-specific events ({len(client_events)}):")
    for e in client_events:
        print(f"  - {e.get('date')}: {e.get('name')}")
    if not client_events:
        print("  (none)")

    print(f"\nPublic holiday / editorial calendar events ({len(public_events)}):")
    for e in public_events:
        print(f"  - {e.get('date')}: {e.get('name')}")
    if not public_events:
        print("  (none)")
