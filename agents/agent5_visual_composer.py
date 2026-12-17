"""
Agent5 - Agent de composition visuelle

Creates a brand-new marketing photo for the post -- NOT a text overlay on
an existing library image. Uses Gemini's image-generation-capable model
(GEMINI_IMAGE_MODEL_NAME, "Nano Banana" family -- see
integrations/gemini_client.py and config.py) fed with:
  - Agent2's content_plan (primary_angle) for what the post is about,
  - up to AGENT5_NUM_REFERENCE_IMAGES of Agent3's ranked_images as visual
    reference (products/setting/mood -- not copied, just inspiration),
  - Agent4's caption, for tone/context only (never rendered as text in
    the image itself),
  - the brand's tone_of_voice and color_palette.

If Gemini image generation fails for any reason (no key, network, quota
-- and as of Aug 2026, Gemini's image models have effectively zero free
quota, see integrations/gemini_client.py), this falls back to Hugging
Face's free FLUX.1-schnell (integrations/huggingface_client.py) --
text-to-image only, no reference images, but still a real generated
image. Only if THAT also fails does it fall back to the old, simpler
approach: a plain Pillow text overlay on the single best-selected image.
That last resort is a real degraded result (not a "new" image), logged
clearly as such -- but it means a client never sees a blank/missing
visual just because both cloud calls had a bad day.

Revision loop (see utils/revision.py): even if Agent5 itself isn't
targeted by the revision plan, it always re-runs its composition when
Agent3 or Agent4 upstream produced a new image/text this pass -- otherwise
final_visual_url would keep showing the old image+text pair. It only
truly passes through when NEITHER it, Agent3, nor Agent4 were targeted.
"""

import os
import uuid

from config import MOCK_MODE, IMAGES_DIR, AGENT5_NUM_REFERENCE_IMAGES
from integrations.gemini_client import generate_image_gemini, GeminiError
from integrations.huggingface_client import generate_image_hf, HuggingFaceError
from state import PipelineState
from utils.brand_profile import load_brand_profile
from utils.logger import get_logger
from utils.revision import is_revision_pass, get_my_revision_instruction

logger = get_logger("Agent5_VisualComposer")

NODE_NAME = "agent5_compose_visual"

_PROMPTS_DIR = "prompts"
_OVERLAY_FONT_SIZE = 48


def _load_prompt(filename: str) -> str:
    with open(f"{_PROMPTS_DIR}/{filename}") as f:
        return f.read()


def _reference_image_paths(state: PipelineState) -> list[str]:
    """Agent3's top AGENT5_NUM_REFERENCE_IMAGES candidates, best first --
    falls back to just selected_image if ranked_images is missing/short
    (e.g. an older checkpoint from before ranked_images existed)."""
    ranked = state.get("ranked_images") or []
    paths = [entry["image"]["url"] for entry in ranked[:AGENT5_NUM_REFERENCE_IMAGES]]
    if not paths:
        paths = [state["selected_image"]["url"]]
    return paths


def _output_path(client_id: str, post_id: str) -> tuple[str, str]:
    """Where the generated/overlaid file is written, and the relative URL
    it's served at -- mirrors api/services/images_service.py's
    _relative_url convention (api/main.py mounts IMAGES_DIR at
    /static/images). A short random suffix avoids any browser/desktop-app
    caching on revisions instead of reusing the same filename."""
    out_dir = os.path.join(IMAGES_DIR, client_id, "generated")
    os.makedirs(out_dir, exist_ok=True)
    filename = f"{post_id}_{uuid.uuid4().hex[:8]}.png"
    return os.path.join(out_dir, filename), f"/static/images/{client_id}/generated/{filename}"


def _overlay_fallback(image_path: str, text: str, brand: dict, output_path: str) -> None:
    """Degraded fallback only (see module docstring): overlays the
    caption onto the single best-selected library image with Pillow, no
    generative model involved. No bundled brand font ships with this
    project (fonts/ directory), so this intentionally uses PIL's default
    bitmap font -- swap in a real .ttf here once the client provides one
    for on-brand typography."""
    from PIL import Image, ImageDraw, ImageFont

    canvas = Image.open(image_path).convert("RGB")
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", _OVERLAY_FONT_SIZE)
    except OSError:
        font = ImageFont.load_default()
    color = brand.get("visual_style", {}).get("color_palette", ["#FFFFFF"])[0]
    draw.text((40, canvas.height - 120), text, font=font, fill=color)
    canvas.save(output_path)


def compose_visual_node(state: PipelineState) -> dict:
    """LangGraph node: generates (or, on failure, overlays) the post's visual."""
    instruction = get_my_revision_instruction(state, NODE_NAME)
    upstream_changed = is_revision_pass(state) and (
        get_my_revision_instruction(state, "agent3_select_image") is not None
        or get_my_revision_instruction(state, "agent4_generate_text") is not None
    )

    if is_revision_pass(state) and instruction is None and not upstream_changed:
        logger.info("Revision pass: Agent5 not targeted and no upstream change, passing through unchanged.")
        return {}

    image = state["selected_image"]
    text = state["generated_text"]
    client_id = state["client_id"]
    post_id = state["post_id"]

    if instruction:
        logger.info(f"Running Agent5: visual composition (revision) -- {instruction['instructions']}")
    elif upstream_changed:
        logger.info("Running Agent5: visual composition (re-run because Agent3/Agent4 produced a new image/text)")
    else:
        logger.info("Running Agent5: visual composition")

    if MOCK_MODE:
        suffix = "_composed_v2.jpg" if is_revision_pass(state) else "_composed.jpg"
        mock_url = image["url"].replace(".jpg", suffix)
        logger.info(f"MOCK: would generate a new image inspired by {image['url']} -> {mock_url}")
        return {"final_visual_url": mock_url}

    brand = load_brand_profile(client_id)
    content_plan = (state.get("context_brief") or {}).get("content_plan", {})
    reference_paths = _reference_image_paths(state)
    output_path, output_url = _output_path(client_id, post_id)

    try:
        prompt = _load_prompt("agent5_visual_generation_prompt.md").format(
            num_reference_images=len(reference_paths),
            client_name=brand.get("client_name", client_id),
            tone_of_voice=brand.get("tone_of_voice", ""),
            color_palette=", ".join(brand.get("visual_style", {}).get("color_palette", [])),
            primary_angle=content_plan.get("primary_angle", ""),
            caption=text,
        )
        image_bytes = generate_image_gemini(prompt, reference_paths)
        with open(output_path, "wb") as f:
            f.write(image_bytes)
        logger.info(f"Generated new visual for post {post_id} from {len(reference_paths)} reference image(s) -> {output_url}")
    except GeminiError as exc:
        logger.warning(f"Gemini image generation failed ({exc}), trying Hugging Face fallback.")
        try:
            # Text-to-image only -- HF's free tier doesn't take Agent3's
            # reference images, only the prompt built above.
            image_bytes = generate_image_hf(prompt)
            with open(output_path, "wb") as f:
                f.write(image_bytes)
            logger.info(f"Generated new visual for post {post_id} via Hugging Face fallback -> {output_url}")
        except HuggingFaceError as hf_exc:
            logger.warning(f"Hugging Face fallback also failed ({hf_exc}), falling back to Pillow text overlay.")
            _overlay_fallback(image["url"], text, brand, output_path)
            logger.info(f"Fallback overlay written for post {post_id} -> {output_url}")

    return {"final_visual_url": output_url}
