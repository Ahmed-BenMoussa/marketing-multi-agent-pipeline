"""
Tests for Agent7 (agents/agent7_publisher.py) -- multichannel publishing.

Covers:
  - publish_node calls both publish_to_facebook and publish_to_instagram
    with the correct page/business ids, visual URL, and caption, and
    combines both results under "facebook"/"instagram" keys.
  - A failure from either platform propagates rather than being silently
    swallowed (Agent7 has no fallback -- a failed publish must be visible).

How to run just this file:
    python -m pytest tests/test_agent7_publisher.py -v

integrations.meta_api_client.publish_to_facebook/publish_to_instagram are
the real external dependency and are monkeypatched directly on agent7's
own imported names in every test -- no real Meta Graph API call ever
happens. The brand-profile loader is also monkeypatched so this test
doesn't depend on brand_profiles/client_x_brand.yaml's exact contents.
"""

import pytest

import agents.agent7_publisher as agent7

FAKE_BRAND = {
    "social_accounts": {
        "facebook_page_id": "fb_page_999",
        "facebook_page_access_token": "fake_page_token_abc",
        "instagram_business_id": "ig_biz_888",
    }
}

BASE_STATE = {
    "client_id": "client_x",
    "final_visual_url": "/static/images/client_x/generated/post_123.png",
    "generated_text": "Decouvrez notre baklawa maison. #baklawa",
}


def test_publishes_to_both_platforms_with_correct_arguments(monkeypatch):
    monkeypatch.setattr(agent7, "_load_brand_profile", lambda client_id: FAKE_BRAND)

    calls = {}

    def _fake_facebook(page_id, visual_url, caption, page_access_token=None):
        calls["facebook"] = (page_id, visual_url, caption, page_access_token)
        return {"platform": "facebook", "status": "published", "post_id": "fb_1"}

    def _fake_instagram(business_id, visual_url, caption):
        calls["instagram"] = (business_id, visual_url, caption)
        return {"platform": "instagram", "status": "published", "post_id": "ig_1"}

    monkeypatch.setattr(agent7, "publish_to_facebook", _fake_facebook)
    monkeypatch.setattr(agent7, "publish_to_instagram", _fake_instagram)

    result = agent7.publish_node(dict(BASE_STATE))

    assert calls["facebook"] == (
        "fb_page_999",
        BASE_STATE["final_visual_url"],
        BASE_STATE["generated_text"],
        "fake_page_token_abc",
    )
    assert calls["instagram"] == ("ig_biz_888", BASE_STATE["final_visual_url"], BASE_STATE["generated_text"])
    assert result["publish_results"]["facebook"]["post_id"] == "fb_1"
    assert result["publish_results"]["instagram"]["post_id"] == "ig_1"


def test_facebook_failure_propagates_instead_of_being_swallowed(monkeypatch):
    monkeypatch.setattr(agent7, "_load_brand_profile", lambda client_id: FAKE_BRAND)

    def _facebook_fails(page_id, visual_url, caption, page_access_token=None):
        raise RuntimeError("Meta Graph API returned an error")

    monkeypatch.setattr(agent7, "publish_to_facebook", _facebook_fails)
    monkeypatch.setattr(agent7, "publish_to_instagram", lambda **kwargs: {"platform": "instagram", "status": "published"})

    with pytest.raises(RuntimeError):
        agent7.publish_node(dict(BASE_STATE))


def test_replace_me_placeholder_token_falls_back_to_none(monkeypatch):
    """A brand profile that hasn't had its facebook_page_access_token
    filled in yet ships with the literal string "REPLACE_ME" -- publish_node
    must not pass that through as if it were a real token (meta_api_client
    treats page_access_token=None as "fall back to global META_ACCESS_TOKEN
    / MOCK_MODE", see integrations/meta_api_client.publish_to_facebook)."""
    brand_with_placeholder = {
        "social_accounts": {
            "facebook_page_id": "fb_page_999",
            "facebook_page_access_token": "REPLACE_ME",
            "instagram_business_id": "ig_biz_888",
        }
    }
    monkeypatch.setattr(agent7, "_load_brand_profile", lambda client_id: brand_with_placeholder)

    calls = {}

    def _fake_facebook(page_id, visual_url, caption, page_access_token=None):
        calls["token"] = page_access_token
        return {"platform": "facebook", "status": "published", "post_id": "fb_1"}

    monkeypatch.setattr(agent7, "publish_to_facebook", _fake_facebook)
    monkeypatch.setattr(agent7, "publish_to_instagram", lambda **kwargs: {"platform": "instagram", "status": "published"})

    agent7.publish_node(dict(BASE_STATE))

    assert calls["token"] is None
