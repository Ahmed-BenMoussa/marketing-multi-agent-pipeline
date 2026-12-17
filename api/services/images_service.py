"""
Service backing the 'Galerie' (image library) sidebar feature.

Combines two existing, independent sources -- deliberately not merged
into one module, same separation Agent1 itself relies on:
  - integrations/client_db.py: what image FILES exist on disk right now
  - integrations/label_store.py: which of them Agent1 has already
    labeled, and with what tags (the per-client CSV)

An image can exist on disk without being labeled yet (just uploaded,
Agent1 hasn't run since) -- list_images() surfaces that explicitly via
is_labeled=False rather than hiding the image or crashing.
"""

import os

from config import IMAGES_DIR
from integrations.client_db import fetch_raw_images, resolve_image_path, _VALID_EXTENSIONS
from integrations.label_store import load_labels
from utils.logger import get_logger

logger = get_logger("ImagesService")


class ImageUploadError(Exception):
    """Raised on a rejected upload (bad extension, name collision, empty
    file). Callers (api/routes/images_routes.py) turn this into a 422."""


def _relative_url(client_id: str, image_name: str) -> str:
    """Path-only URL (no host) -- api/main.py mounts IMAGES_DIR at
    /static/images, and the desktop app prefixes this with its own
    API_BASE_URL (see shared/config.js). Keeping the backend host out of
    this means the same data works whether the API is on localhost or a
    real host later."""
    return f"/static/images/{client_id}/{image_name}"


def list_images(client_id: str) -> list[dict]:
    """Every image currently on disk for this client, each annotated with
    its label data if Agent1 has already processed it."""
    filenames = fetch_raw_images(client_id)
    labels = load_labels(client_id)

    images = []
    for name in filenames:
        row = labels.get(name)
        if row:
            images.append({
                "image_name": name,
                "url": _relative_url(client_id, name),
                "tags": [t for t in row["tags"].split(";") if t],
                "category": row.get("category") or None,
                "dominant_colors": [c for c in row["dominant_colors"].split(";") if c],
                "has_people": row["has_people"].lower() == "true" if row.get("has_people") else None,
                "is_labeled": True,
            })
        else:
            images.append({
                "image_name": name,
                "url": _relative_url(client_id, name),
                "tags": [],
                "category": None,
                "dominant_colors": [],
                "has_people": None,
                "is_labeled": False,
            })

    logger.info(f"Listed {len(images)} image(s) for client '{client_id}' ({len(labels)} labeled)")
    return images


def upload_image(client_id: str, filename: str, content: bytes) -> dict:
    """Saves a new image into this client's folder (same location Agent1
    reads from -- integrations/client_db.py). Does NOT label it here:
    labeling happens the next time the pipeline's Agent1 node runs, so
    the newly uploaded file shows up as is_labeled=False until then."""
    if not content:
        raise ImageUploadError("Uploaded file is empty")

    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if f".{ext}" not in _VALID_EXTENSIONS:
        raise ImageUploadError(
            f"Unsupported file type '.{ext}'. Allowed: {', '.join(_VALID_EXTENSIONS)}"
        )

    directory = os.path.join(IMAGES_DIR, client_id)
    os.makedirs(directory, exist_ok=True)

    dest_path = resolve_image_path(client_id, filename)
    if os.path.exists(dest_path):
        raise ImageUploadError(f"An image named '{filename}' already exists for this client")

    with open(dest_path, "wb") as f:
        f.write(content)

    logger.info(f"Uploaded new image '{filename}' for client '{client_id}' ({len(content)} bytes)")
    return {"image_name": filename, "url": _relative_url(client_id, filename)}