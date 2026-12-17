"""
Agent4 - Agent de generation de contenu textuel

Produit un texte original et engageant coherent avec le contexte, l'image
selectionnee, et le ton/identite de marque du client. Runs entirely on the
local Ollama server (see config.py: AGENT4_MODEL_NAME / AGENT4_FALLBACK_MODEL_NAME,
and integrations/ollama_client.py) -- same primary/fallback pattern as
Agent6, no cloud API key needed.

If both the primary and fallback Ollama models fail, this raises rather
than silently degrading to a guessed caption -- same "visible failure"
choice as Agent6's plan_revision_node, since a rejected/absent caption
should never be published without anyone noticing.

Revision loop (see utils/revision.py): the most common rejection target.
When Agent6 targets this node, the function re-generates the caption
considering both the revision instructions and the previous caption
(passed in as context so the rewrite is a genuine revision, not a
disconnected new draft).
"""

from config import MOCK_MODE, AGENT4_MODEL_NAME, AGENT4_FALLBACK_MODEL_NAME
from integrations.ollama_client import chat_with_fallback, OllamaError
from state import PipelineState
from utils.brand_profile import load_brand_profile
from utils.logger import get_logger
from utils.revision import is_revision_pass, get_my_revision_instruction

logger = get_logger("Agent4_TextGenerator")

NODE_NAME = "agent4_generate_text"

_PROMPTS_DIR = "prompts"


def _load_prompt(filename: str) -> str:
    with open(f"{_PROMPTS_DIR}/{filename}") as f:
        return f.read()


def _clean_caption(raw: str) -> str:
    """Local models sometimes wrap output in quotes or stray whitespace --
    strip that without touching the actual wording."""
    text = raw.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in ("\"", "'"):
        text = text[1:-1].strip()
    return text


def generate_text_node(state: PipelineState) -> dict:
    """LangGraph node: writes (or revises) the caption for the selected image."""
    instruction = get_my_revision_instruction(state, NODE_NAME)

    if is_revision_pass(state) and instruction is None:
        logger.info("Revision pass: Agent4 not targeted by the revision plan, passing through unchanged.")
        return {}

    logger.info("Running Agent4: text generation" + (" (revision)" if instruction else ""))

    context_brief = state["context_brief"]
    # Agent2 already embeds brand identity straight into context_brief --
    # this fallback only matters if that's somehow missing (e.g. a
    # checkpoint from before this change).
    if context_brief.get("mission"):
        brand = {
            "mission": context_brief["mission"],
            "vision": context_brief["vision"],
            "tone_of_voice": context_brief.get("content_plan", {}).get("suggested_tone") or context_brief["tone_of_voice"],
            "language": context_brief.get("language") or "francais",
            "client_id": state["client_id"],
        }
    else:
        loaded = load_brand_profile(state["client_id"])
        brand = {**loaded, "language": loaded.get("language") or "francais"}

    content_plan = context_brief.get("content_plan", {})
    image = state["selected_image"]

    if MOCK_MODE:
        hashtags = " ".join(content_plan.get("suggested_hashtags") or [f"#{brand.get('client_id', '')}"])
        if instruction:
            previous_caption = state.get("generated_text", "")
            logger.info(f"Applying revision instructions: {instruction['instructions']}")
            logger.info(f"Previous caption being revised: {previous_caption}")
            caption = (
                f"(Version revisee) {content_plan.get('primary_angle', '')} -- chaque {image['tags'][0]} "
                f"raconte une histoire, revisitee suite a votre retour : \"{state.get('client_feedback', '')}\". "
                f"{content_plan.get('call_to_action', '')} {hashtags}"
            )
        else:
            caption = (
                f"{content_plan.get('primary_angle', 'Decouvrez nos creations')} : chaque {image['tags'][0]} "
                f"raconte une histoire. {content_plan.get('call_to_action', '')} {hashtags}"
            )
        logger.info(f"MOCK: generated caption -> {caption}")
        return {"generated_text": caption}

    context_summary = (
        f"Angle principal: {content_plan.get('primary_angle')} "
        f"(source: {content_plan.get('angle_source')}). "
        f"Appel a l'action suggere: {content_plan.get('call_to_action')}. "
        f"Hashtags suggeres: {', '.join(content_plan.get('suggested_hashtags', []))}."
    )

    system_prompt = _load_prompt("agent4_text_generation_prompt.md").format(
        mission=brand["mission"],
        vision=brand["vision"],
        tone_of_voice=brand["tone_of_voice"],
        language=brand["language"],
        context_summary=context_summary,
        image_description=", ".join(image["tags"]),
    )

    if instruction:
        logger.info(f"Applying revision instructions: {instruction['instructions']}")
        system_prompt += (
            f"\n\nThis is a REVISION of a previous caption, not a fresh draft.\n"
            f"Previous caption: {state.get('generated_text')}\n"
            f"Revision instructions: {instruction['instructions']}"
        )

    raw_caption = chat_with_fallback(
        system=system_prompt,
        user="Write the caption now, following the instructions exactly.",
        primary_model=AGENT4_MODEL_NAME,
        fallback_model=AGENT4_FALLBACK_MODEL_NAME,
    )

    caption = _clean_caption(raw_caption)
    if not caption:
        raise OllamaError("Ollama returned an empty caption after cleanup.")

    logger.info(f"Generated caption -> {caption}")
    return {"generated_text": caption}
