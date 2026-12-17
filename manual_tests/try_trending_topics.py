"""
Manual test: calls the REAL Google Trends fetch
(integrations.social_trends_client.get_trending_topics) and prints
whatever comes back.

Requires: nothing to configure -- pytrends is unofficial/keyless. Does
require network access and Google Trends being reachable/not rate-
limiting you at the moment.

How to run:
    python manual_tests/try_trending_topics.py [sector]

Example:
    python manual_tests/try_trending_topics.py patisserie

If this prints an empty list with warnings logged above it, that's the
graceful-degradation path working as designed (see
integrations/social_trends_client.py's module docstring) -- it means
Google Trends itself failed/rate-limited, not that this script is broken.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from integrations.social_trends_client import get_trending_topics

if __name__ == "__main__":
    sector = sys.argv[1] if len(sys.argv) > 1 else "patisserie"
    print(f"Fetching trending topics for sector: '{sector}'\n")

    topics = get_trending_topics(sector=sector)

    print(f"\nResult: {len(topics)} topic(s)")
    if topics:
        for i, topic in enumerate(topics, start=1):
            print(f"  {i}. {topic}")
    else:
        print("  (none -- see the warning logs above for why)")
