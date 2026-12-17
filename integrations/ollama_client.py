"""
Thin wrapper around a local Ollama server (see config.py for the base URL
and timeout). Used by Agent6 for both of its LLM calls: writing the
context-aware validation email, and reasoning over rejection feedback to
build the revision plan.

Kept deliberately generic (no Agent6-specific logic here) so it's reusable
if other agents move to local models later. All model selection is passed
in by the caller -- see config.AGENT6_MODEL_NAME / AGENT6_FALLBACK_MODEL_NAME.
"""

import json

import requests

from config import OLLAMA_BASE_URL, OLLAMA_REQUEST_TIMEOUT
from utils.logger import get_logger

logger = get_logger("OllamaClient")


class OllamaError(Exception):
    """Raised when Ollama is unreachable, a model isn't available, or the
    response can't be used (empty content, invalid JSON when JSON was
    requested)."""


def _chat_once(
    model: str, system: str, user: str, want_json: bool, images: list[str] | None = None
) -> str:
    user_message = {"role": "user", "content": user}
    if images:
        # Ollama's multimodal chat format: base64-encoded image strings
        # attached directly to the user message, no separate endpoint.
        user_message["images"] = images

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            user_message,
        ],
        "stream": False,
    }
    if want_json:
        # Ollama's structured-output mode: constrains the model to emit
        # syntactically valid JSON.
        payload["format"] = "json"

    try:
        response = requests.post(
            f"{OLLAMA_BASE_URL}/api/chat", json=payload, timeout=OLLAMA_REQUEST_TIMEOUT
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        raise OllamaError(f"Ollama request failed for model '{model}': {exc}") from exc

    data = response.json()
    content = (data.get("message") or {}).get("content")
    if not content:
        raise OllamaError(f"Ollama returned no content for model '{model}': {data}")
    return content


def _models_to_try(primary_model: str, fallback_model: str | None) -> list[str]:
    if fallback_model and fallback_model != primary_model:
        return [primary_model, fallback_model]
    return [primary_model]


def chat_with_fallback(
    system: str,
    user: str,
    primary_model: str,
    fallback_model: str | None = None,
) -> str:
    """Plain-text chat completion. Tries primary_model first, then
    fallback_model on any failure. Raises OllamaError if every model
    fails -- callers decide for themselves whether that should propagate
    or degrade to a non-LLM default."""
    last_error: Exception | None = None
    for model in _models_to_try(primary_model, fallback_model):
        try:
            logger.info(f"Calling Ollama model '{model}'...")
            return _chat_once(model, system, user, want_json=False)
        except OllamaError as exc:
            logger.warning(f"Model '{model}' failed: {exc}")
            last_error = exc

    raise OllamaError(f"All Ollama models failed. Last error: {last_error}")


def chat_json_with_fallback(
    system: str,
    user: str,
    primary_model: str,
    fallback_model: str | None = None,
) -> dict:
    """Same as chat_with_fallback, but parses the response as JSON. A
    model producing unparsable output also triggers the fallback (not
    just network/availability failures)."""
    last_error: Exception | None = None
    for model in _models_to_try(primary_model, fallback_model):
        try:
            logger.info(f"Calling Ollama model '{model}' (JSON mode)...")
            raw = _chat_once(model, system, user, want_json=True)
            return json.loads(raw)
        except (OllamaError, json.JSONDecodeError) as exc:
            logger.warning(f"Model '{model}' failed or returned invalid JSON: {exc}")
            last_error = exc

    raise OllamaError(f"All Ollama models failed to produce valid JSON. Last error: {last_error}")


def chat_json_vision_with_fallback(
    system: str,
    user: str,
    image_base64: str,
    primary_model: str,
    fallback_model: str | None = None,
) -> dict:
    """Same as chat_json_with_fallback, but attaches one base64-encoded
    image to the user message -- for vision-capable local models (e.g.
    moondream, llava) pulled via `ollama pull <model>`. Used by Agent1
    (agents/agent1_image_labeling.py) as the fully-offline fallback when
    Gemini is unreachable or rate-limited."""
    last_error: Exception | None = None
    for model in _models_to_try(primary_model, fallback_model):
        try:
            logger.info(f"Calling Ollama vision model '{model}' (JSON mode)...")
            raw = _chat_once(model, system, user, want_json=True, images=[image_base64])
            return json.loads(raw)
        except (OllamaError, json.JSONDecodeError) as exc:
            logger.warning(f"Vision model '{model}' failed or returned invalid JSON: {exc}")
            last_error = exc

    raise OllamaError(f"All Ollama vision models failed. Last error: {last_error}")