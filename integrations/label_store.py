"""
CSV-backed label store for Agent1's incremental image labeling.

Schema (one row per image, header included):
  image_name, tags, category, dominant_colors, has_people, source, labeled_at

`tags` and `dominant_colors` are ';'-joined since CSV has no native list
type. `source` records which backend produced the descriptive layer
(clip_only / clip+gemini / clip+ollama_vision) -- useful for auditing tag
quality later without needing separate logs.

The whole point of this module: Agent1 should only ever pay the cost of
labeling an image ONCE. Every subsequent pipeline run just diffs "images
on disk" against "rows already in this CSV, by filename" and labels the
difference -- see diff_unlabeled().
"""

import csv
import os
from datetime import datetime, timezone

from config import LABELS_DIR
from state import ImageRecord
from utils.logger import get_logger

logger = get_logger("LabelStore")

_FIELDNAMES = ["image_name", "tags", "category", "dominant_colors", "has_people", "source", "labeled_at"]


def _csv_path(client_id: str) -> str:
    return os.path.join(LABELS_DIR, f"{client_id}_labels.csv")


def load_labels(client_id: str) -> dict[str, dict]:
    """Returns {image_name: row_dict} for every image already labeled for
    this client. Empty dict if the CSV doesn't exist yet (first run ever
    for this client)."""
    path = _csv_path(client_id)
    if not os.path.exists(path):
        return {}

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return {row["image_name"]: row for row in reader}


def append_labels(client_id: str, new_rows: list[dict]) -> None:
    """Appends newly-labeled rows to this client's CSV, creating the file
    (with header) on the very first write. No-ops if there's nothing new
    -- callers don't need to guard the empty-list case themselves."""
    if not new_rows:
        return

    os.makedirs(LABELS_DIR, exist_ok=True)
    path = _csv_path(client_id)
    file_exists = os.path.exists(path)

    with open(path, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=_FIELDNAMES)
        if not file_exists:
            writer.writeheader()
        writer.writerows(new_rows)

    logger.info(f"Appended {len(new_rows)} new label row(s) to {path}")


def build_label_row(
    image_name: str,
    tags: list[str],
    category: str,
    dominant_colors: list[str],
    has_people: bool,
    source: str,
) -> dict:
    """Turns the in-memory labeling result for one image into a CSV-ready
    row matching _FIELDNAMES exactly."""
    return {
        "image_name": image_name,
        "tags": ";".join(tags),
        "category": category,
        "dominant_colors": ";".join(dominant_colors),
        "has_people": str(bool(has_people)),
        "source": source,
        "labeled_at": datetime.now(timezone.utc).isoformat(),
    }


def row_to_image_record(row: dict, image_path: str) -> ImageRecord:
    """Turns a CSV row back into the ImageRecord shape every other agent
    (Agent3 in particular) already expects -- see state.py."""
    return ImageRecord(
        url=image_path,
        tags=[t for t in row["tags"].split(";") if t],
        metadata={
            "category": row["category"],
            "dominant_colors": [c for c in row["dominant_colors"].split(";") if c],
            "has_people": row["has_people"].lower() == "true",
            "source": row.get("source", "unknown"),
        },
    )


def diff_unlabeled(client_id: str, image_filenames: list[str]) -> list[str]:
    """The core incremental-labeling check: diffs images-on-disk against
    rows-already-in-the-CSV BY FILENAME (not just a count comparison), so
    a deleted+re-added image or a same-count-different-content edge case
    is still handled correctly instead of silently skipped or mislabeled."""
    labeled = load_labels(client_id)
    unlabeled = [name for name in image_filenames if name not in labeled]

    if unlabeled:
        logger.info(f"{len(unlabeled)} new unlabeled image(s) for client '{client_id}': {unlabeled}")
    else:
        logger.info(
            f"No new images for client '{client_id}' -- labels CSV already up to date "
            f"({len(labeled)} total)."
        )

    return unlabeled
