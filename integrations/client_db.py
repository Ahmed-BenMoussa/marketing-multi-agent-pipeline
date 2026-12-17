"""
Local image dataset access for Agent1 (the 'Data base client' source in
the diagram). Each client has a folder of raw images on disk; this
module's only job is to list what's there.

Labeling state lives separately in integrations/label_store.py -- this
module only ever answers "what image files currently exist for this
client", never "which of them are already labeled". Keeping that split
is what makes the incremental diff in label_store.diff_unlabeled()
possible.
"""

import os

from config import IMAGES_DIR, MOCK_MODE
from utils.logger import get_logger

logger = get_logger("ClientDB")

_VALID_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")


def _client_images_dir(client_id: str) -> str:
    return os.path.join(IMAGES_DIR, client_id)


def fetch_raw_images(client_id: str) -> list[str]:
    """Returns the filenames (NOT full paths) of every raw image
    currently in this client's folder, sorted for a stable/deterministic
    order run to run. Filenames -- not full paths -- are what
    integrations/label_store.py keys the CSV by, so the dataset can be
    moved between machines/environments without invalidating labels.
    """
    if MOCK_MODE:
        logger.info(f"MOCK_MODE: returning sample image filenames for client {client_id}")
        return ["img_vendanges_01.jpg", "img_atelier_fromage.jpg", "img_marche_local.jpg"]

    directory = _client_images_dir(client_id)
    if not os.path.isdir(directory):
        logger.warning(f"No image directory found for client '{client_id}' at {directory}")
        return []

    filenames = sorted(
        f for f in os.listdir(directory) if f.lower().endswith(_VALID_EXTENSIONS)
    )
    logger.info(f"Found {len(filenames)} image(s) on disk for client '{client_id}'")
    return filenames


def resolve_image_path(client_id: str, image_name: str) -> str:
    """Full path Agent1 actually opens/reads when labeling one image."""
    return os.path.join(_client_images_dir(client_id), image_name)
