"""
Free-tier Google Gemini vision client (plain REST via `requests` -- no
extra SDK dependency, kept consistent with integrations/ollama_client.py's
pattern rather than pulling in another provider SDK).

This is Agent1's primary descriptive-tagging backend: noticeably better
caption quality than a small local model, and still free -- Google AI
Studio (https://aistudio.google.com/apikey) issues free API keys with a
rate-limited daily/per-minute quota, no credit card required. See
integrations/ollama_client.py's chat_json_vision_with_fallback for what
Agent1 falls back to if this fails.
"""

import base64
import json
import requests

from config import GEMINI_API_KEY,GEMINI_API_KEY_IMAGE, GEMINI_MODEL_NAME, GEMINI_REQUEST_TIMEOUT, GEMINI_IMAGE_MODEL_NAME
from utils.logger import get_logger

logger = get_logger("GeminiClient")

_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"

_MIME_TYPES = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
}


class GeminiError(Exception):
    """Raised when Gemini is unreachable, unauthenticated, rate-limited,
    or returns something unexpected. Shared by both callers below:
    agents/agent1_image_labeling.py catches this and falls back to
    Ollama; agents/agent5_visual_composer.py catches this and falls back
    to a Pillow text overlay. Never let it propagate and kill a run.

    On a 429, the exception message includes Google's actual response
    body (which quota metric was hit -- RPM, RPD, or "billing required
    for this model" -- are different problems with different fixes), so
    check the log line itself rather than assuming "free tier exceeded."
    """


def _guess_mime_type(image_path: str) -> str:
    ext = image_path.rsplit(".", 1)[-1].lower()
    return _MIME_TYPES.get(ext, "image/jpeg")


def label_image_gemini(image_path: str, prompt: str) -> dict:
    """Sends one image + the labeling prompt to Gemini, returns the
    parsed JSON tag object. Raises GeminiError on any failure (network,
    missing/invalid key, HTTP 429 quota exceeded, unparsable response) --
    never returns a partial or guessed result."""
    if not GEMINI_API_KEY:
        raise GeminiError("GEMINI_API_KEY is not configured")

    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode("utf-8")

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": _guess_mime_type(image_path), "data": image_b64}},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.2,
            "response_mime_type": "application/json",
        },
    }

    url = f"{_API_BASE}/{GEMINI_MODEL_NAME}:generateContent?key={GEMINI_API_KEY}"

    try:
        response = requests.post(url, json=payload, timeout=GEMINI_REQUEST_TIMEOUT)
    except requests.RequestException as exc:
        raise GeminiError(f"Gemini request failed: {exc}") from exc

    if response.status_code == 429:
        raise GeminiError(f"Gemini rate limit/quota exceeded (HTTP 429): {response.text[:500]}")
    if not response.ok:
        raise GeminiError(f"Gemini returned HTTP {response.status_code}: {response.text[:300]}")

    data = response.json()
    try:
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)
    except (KeyError, IndexError, json.JSONDecodeError) as exc:
        raise GeminiError(f"Could not parse Gemini response: {exc} -- raw: {data}") from exc


def generate_image_gemini(prompt: str, reference_image_paths: list[str]) -> bytes:
    """Agent5's real image generation (see agents/agent5_visual_composer.py):
    sends a text prompt plus a handful of reference images (Agent3's top
    picks) to GEMINI_IMAGE_MODEL_NAME -- one of Google's "Nano Banana"
    image-capable models on the same generateContent endpoint used above,
    just with response_modalities including IMAGE -- and returns the raw
    bytes of the ONE generated image.

    Raises GeminiError on any failure (network, missing/invalid key, HTTP
    429 quota exceeded, or a response with no image part). Agent5 catches
    this and falls back to a plain Pillow text-overlay -- it must never
    propagate and kill the pipeline run."""
    if not GEMINI_API_KEY_IMAGE:
        raise GeminiError("GEMINI_API_KEY_IMAGE is not configured")

    parts = [{"text": prompt}]
    for image_path in reference_image_paths:
        with open(image_path, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode("utf-8")
        parts.append({"inline_data": {"mime_type": _guess_mime_type(image_path), "data": image_b64}})

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"response_modalities": ["TEXT", "IMAGE"]},
    }

    url = f"{_API_BASE}/{GEMINI_IMAGE_MODEL_NAME}:generateContent?key={GEMINI_API_KEY_IMAGE}"

    try:
        response = requests.post(url, json=payload, timeout=GEMINI_REQUEST_TIMEOUT)
    except requests.RequestException as exc:
        raise GeminiError(f"Gemini image request failed: {exc}") from exc

    if response.status_code == 429:
        raise GeminiError(f"Gemini image rate limit/quota exceeded (HTTP 429): {response.text[:500]}")
    if not response.ok:
        raise GeminiError(f"Gemini image generation returned HTTP {response.status_code}: {response.text[:300]}")

    data = response.json()
    try:
        parts_out = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError) as exc:
        raise GeminiError(f"Could not parse Gemini image response: {exc} -- raw: {data}") from exc

    # The response mixes a text part (Gemini often narrates what it made)
    # and an image part -- we only want the latter. Google's JSON mapping
    # renders this camelCase (inlineData/mimeType) even though the
    # request itself used snake_case above; check both defensively.
    for part in parts_out:
        inline = part.get("inlineData") or part.get("inline_data")
        if inline and inline.get("data"):
            return base64.b64decode(inline["data"])

    raise GeminiError(f"Gemini image response contained no image part -- raw: {data}")
