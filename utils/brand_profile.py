"""
Shared brand-profile loader used by every agent that needs the client's
mission/vision/tone/etc. (Agent2, Agent3, Agent4, ...).

Previously each of those agents had its own private copy of this
function. Harmless while it was a one-line stub, but a real risk going
forward: if only one copy got updated to look up
brand_profiles/{client_id}.yaml for a new client, different agents in the
SAME pipeline run could silently read different brand data. One shared
loader means that can't happen.
"""

import yaml

from utils.logger import get_logger

logger = get_logger("BrandProfile")

_DEFAULT_PROFILE_PATH = "brand_profiles/client_x_brand.yaml"


def load_brand_profile(client_id: str) -> dict:
    """Looks up brand_profiles/{client_id}_brand.yaml. Falls back to the
    default sample profile if this client doesn't have one configured
    yet, so a new/unconfigured client_id degrades gracefully instead of
    crashing the pipeline."""
    path = f"brand_profiles/{client_id}_brand.yaml"
    try:
        with open(path) as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        logger.warning(f"No brand profile at {path}, falling back to {_DEFAULT_PROFILE_PATH}")
        with open(_DEFAULT_PROFILE_PATH) as f:
            return yaml.safe_load(f)
