"""
Agent7 - Agent de publication multicanal

Des validation, adapte la publication aux formats specifiques de Facebook
et Instagram, programme et diffuse le contenu, peut suivre les performances.
"""

import yaml
from integrations.meta_api_client import publish_to_facebook, publish_to_instagram
from state import PipelineState
from utils.logger import get_logger

logger = get_logger("Agent7_Publisher")


def _load_brand_profile(client_id: str) -> dict:
    with open("brand_profiles/client_x_brand.yaml") as f:
        return yaml.safe_load(f)


def _real_token_or_none(value: str | None) -> str | None:
    """brand_profiles ship with "REPLACE_ME" placeholders -- treat that
    (or anything blank) as "not configured" so publish_to_facebook falls
    back to the global META_ACCESS_TOKEN instead of trying to auth with
    the literal placeholder string."""
    if not value or value.strip().upper() == "REPLACE_ME":
        return None
    return value


def publish_node(state: PipelineState) -> dict:
    """LangGraph node: publishes the approved visual+caption to FB and Instagram."""
    logger.info("Running Agent7: multichannel publishing")

    brand = _load_brand_profile(state["client_id"])
    accounts = brand["social_accounts"]

    fb_result = publish_to_facebook(
        page_id=accounts["facebook_page_id"],
        visual_url=state["final_visual_url"],
        caption=state["generated_text"],
        # REPLACE_ME/missing falls back to the global META_ACCESS_TOKEN
        # inside meta_api_client.publish_to_facebook -- see brand_profiles/
        # client_x_brand.yaml.
        page_access_token=_real_token_or_none(accounts.get("facebook_page_access_token")),
    )
    ig_result = publish_to_instagram(
        business_id=accounts["instagram_business_id"],
        visual_url=state["final_visual_url"],
        caption=state["generated_text"],
    )

    results = {"facebook": fb_result, "instagram": ig_result}
    logger.info(f"Publish results: {results}")
    return {"publish_results": results}
