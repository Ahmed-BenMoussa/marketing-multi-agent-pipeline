"""
Free Hugging Face image-generation client for Agent5's second-tier
fallback (see agents/agent5_visual_composer.py).

Unlike integrations/gemini_client.py and integrations/ollama_client.py,
this deliberately uses the official `huggingface_hub` package instead of
plain `requests`. Reason: HF explicitly documents that text-to-image has
NO standard response shape across its third-party inference providers
(fal-ai, together, nscale, replicate, etc.) -- each returns something
different. Hand-rolling REST here means picking one provider by URL and
breaking the moment THAT specific provider stops serving the model (which
is exactly what just happened: HF's own free "hf-inference" provider
narrowed to mostly CPU-only tasks and dropped FLUX). huggingface_hub's
InferenceClient with provider="auto" lets HF route to whichever provider
currently serves HF_IMAGE_MODEL_NAME and normalizes the result to a
PIL.Image for us either way.

Why this tier exists at all: Gemini's image models currently have
effectively zero free API quota (see integrations/gemini_client.py's
GeminiError messages -- Google's own error reports
`generate_content_free_tier_input_token_count` limit: 0). HF's free
monthly Inference Provider credits are a real, no-card-needed free tier
by comparison. Trade-off: text-to-image only, no reference images --
Agent3's selected images aren't used here, only the text prompt. If this
ALSO fails, Agent5 falls back one more level to a plain Pillow overlay.
"""

import io

from huggingface_hub import InferenceClient
from huggingface_hub.errors import HfHubHTTPError

from config import HF_API_TOKEN, HF_IMAGE_MODEL_NAME
from utils.logger import get_logger

logger = get_logger("HuggingFaceClient")


class HuggingFaceError(Exception):
    """Raised when the Hugging Face inference call is unreachable,
    unauthenticated, out of free credits, or no provider currently
    serves HF_IMAGE_MODEL_NAME. Callers (see
    agents/agent5_visual_composer.py) catch this and fall back further
    to a Pillow text overlay -- it must never propagate and kill the
    pipeline run."""


def generate_image_hf(prompt: str) -> bytes:
    """Sends a text prompt to HF_IMAGE_MODEL_NAME via HF's "auto"
    provider routing, returns the raw PNG bytes of the generated image.
    Raises HuggingFaceError on any failure."""
    if not HF_API_TOKEN:
        raise HuggingFaceError("HF_API_TOKEN is not configured")

    client = InferenceClient(provider="auto", api_key=HF_API_TOKEN)

    try:
        image = client.text_to_image(prompt, model=HF_IMAGE_MODEL_NAME)
    except HfHubHTTPError as exc:
        raise HuggingFaceError(f"Hugging Face image generation failed: {exc}") from exc
    except Exception as exc:  # network errors, provider-side surprises, etc.
        raise HuggingFaceError(f"Hugging Face image generation failed: {exc}") from exc

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
