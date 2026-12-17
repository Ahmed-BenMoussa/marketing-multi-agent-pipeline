"""
Extracts a small set of human-readable dominant colors from an image.

Deliberately NOT folded into integrations/clip_labeler.py: CLIP is good
at semantic content ("a vineyard", "a cheese platter") but mediocre at
exact color naming, since color words compete poorly against object
words in its embedding space. Pixel-level quantization against a fixed
named palette is faster, free, fully deterministic, and more accurate
for this one specific field.
"""

from collections import Counter

from PIL import Image

# Small fixed palette mapped to representative (R, G, B). Keeps Agent1's
# output vocabulary stable and matchable in Agent3's tag-overlap scoring,
# instead of raw hex codes nobody will ever search for.
NAMED_PALETTE = {
    "rouge": (200, 30, 30),
    "vert": (60, 140, 60),
    "bleu": (40, 90, 180),
    "jaune": (230, 200, 40),
    "orange": (230, 130, 40),
    "marron": (120, 80, 50),
    "beige": (220, 200, 170),
    "blanc": (245, 245, 245),
    "noir": (25, 25, 25),
    "gris": (130, 130, 130),
    "rose": (230, 150, 180),
}


def _closest_named_color(rgb: tuple[int, int, int]) -> str:
    r, g, b = rgb
    best_name, best_dist = "gris", float("inf")
    for name, (nr, ng, nb) in NAMED_PALETTE.items():
        dist = (r - nr) ** 2 + (g - ng) ** 2 + (b - nb) ** 2
        if dist < best_dist:
            best_dist = dist
            best_name = name
    return best_name


def extract_dominant_colors(image_path: str, top_n: int = 3) -> list[str]:
    """Downsamples the image, buckets every pixel to the nearest named
    color, and returns the top_n most frequent names (most dominant
    first, no duplicates -- Counter keys are already unique)."""
    with Image.open(image_path) as img:
        img = img.convert("RGB")
        # Color estimation doesn't need full resolution -- downsampling
        # keeps this fast even on large source images.
        img.thumbnail((80, 80))
        pixels = list(img.getdata())

    counts = Counter(_closest_named_color(p) for p in pixels)
    ranked = [name for name, _ in counts.most_common()]

    return ranked[:top_n]
