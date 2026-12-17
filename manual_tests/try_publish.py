"""
Manual test: runs Agent7 (agents.agent7_publisher.publish_node) and shows
what it would post to Facebook + Instagram.

By default this does NOT call the real Meta Graph API -- it prints the
exact page/business id + visual URL + caption each platform WOULD
receive. Pass --live to actually publish for real.

Requires (only for --live): real Meta credentials configured (see
integrations/meta_api_client.py) and social_accounts set in
brand_profiles/client_x_brand.yaml.

How to run:
    python manual_tests/try_publish.py            # dry run, prints only
    python manual_tests/try_publish.py --live      # ACTUALLY publishes
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agents.agent7_publisher as agent7

STATE = {
    "client_id": "client_x",
    "final_visual_url": "/static/images/client_x/generated/manual_test_post.png",
    "generated_text": "Decouvrez notre nouvelle recette de baklawa a la pistache, faite avec amour. #baklawa #patisserietunisienne",
}

if __name__ == "__main__":
    live = "--live" in sys.argv

    if not live:
        real_facebook = agent7.publish_to_facebook
        real_instagram = agent7.publish_to_instagram

        def _dry_run_facebook(page_id, visual_url, caption, page_access_token=None):
            print(f"[DRY RUN] Would publish to Facebook page '{page_id}':")
            print(f"    visual_url: {visual_url}")
            print(f"    caption: {caption}")
            print(f"    page_access_token: {'<set>' if page_access_token else '<none, would fall back to META_ACCESS_TOKEN>'}")
            return {"platform": "facebook", "status": "dry_run"}

        def _dry_run_instagram(business_id, visual_url, caption):
            print(f"[DRY RUN] Would publish to Instagram business account '{business_id}':")
            print(f"    visual_url: {visual_url}")
            print(f"    caption: {caption}")
            return {"platform": "instagram", "status": "dry_run"}

        agent7.publish_to_facebook = _dry_run_facebook
        agent7.publish_to_instagram = _dry_run_instagram
    else:
        print("--live passed: THIS WILL ACTUALLY CALL THE META GRAPH API.\n")

    result = agent7.publish_node(dict(STATE))

    if not live:
        agent7.publish_to_facebook = real_facebook
        agent7.publish_to_instagram = real_instagram

    print("\n--- publish_results ---")
    print(result["publish_results"])
