"""
Tests for Agent5 (agents/agent5_visual_composer.py) -- visual composition.

Covers:
  - MOCK_MODE: a placeholder visual URL is produced without any network
    dependency.
  - Real mode, tier 1: Gemini succeeds -> its bytes are written to disk,
    Hugging Face and Pillow are never touched.
  - Real mode, tier 2: Gemini fails -> Hugging Face is tried next and
    succeeds -> Pillow is never touched.
  - Real mode, tier 3: BOTH Gemini and Hugging Face fail -> falls back to
    a real Pillow text overlay on the selected image (not a mock -- an
    actual small JPEG is written via tmp_path and actually opened/
    modified/saved by the real _overlay_fallback code).
  - Revision pass: Agent5 re-runs even when only Agent4 (not Agent5
    itself) was targeted, since a new caption means the visual is stale.
  - Revision pass where NEITHER Agent5 nor its upstream (Agent3/Agent4)
    was targeted -> passes through unchanged.

How to run just this file:
    python -m pytest tests/test_agent5_visual_composer.py -v

integrations.gemini_client.generate_image_gemini and
integrations.huggingface_client.generate_image_hf are monkeypatched
directly on agent5's own imported names in every "real mode" test -- no
Gemini/Hugging Face API call ever actually happens. The Pillow fallback
test is the one exception: it intentionally exercises the REAL Pillow
code against a real (tiny, generated-on-the-fly) JPEG, since that's the
one behavior this file most needs to catch a regression in.
"""

from PIL import Image

import agents.agent5_visual_composer as agent5
from integrations.gemini_client import GeminiError
from integrations.huggingface_client import HuggingFaceError

FAKE_BRAND = {
    "client_name": "Client X",
    "tone_of_voice": "chaleureux, raffine",
    "visual_style": {"color_palette": ["#8B5E3C", "#F4E9DA"]},
}

BASE_STATE = {
    "client_id": "client_x",
    "post_id": "post_123",
    "selected_image": {"url": "img_baklawa.jpg", "tags": ["baklawa"], "metadata": {}},
    "ranked_images": [
        {"image": {"url": "img_baklawa.jpg", "tags": ["baklawa"], "metadata": {}}, "probability": 0.6},
        {"image": {"url": "img_atelier.jpg", "tags": ["atelier"], "metadata": {}}, "probability": 0.3},
    ],
    "generated_text": "Decouvrez notre baklawa maison. #baklawa",
    "context_brief": {"content_plan": {"primary_angle": "Notre nouvelle recette de baklawa"}},
}


def test_mock_mode_produces_a_placeholder_url(monkeypatch):
    monkeypatch.setattr(agent5, "MOCK_MODE", True)
    result = agent5.compose_visual_node(dict(BASE_STATE))
    assert result["final_visual_url"].endswith("_composed.jpg")


def test_real_mode_uses_gemini_when_it_succeeds(monkeypatch, tmp_path):
    monkeypatch.setattr(agent5, "MOCK_MODE", False)
    monkeypatch.setattr(agent5, "IMAGES_DIR", str(tmp_path))
    monkeypatch.setattr(agent5, "load_brand_profile", lambda client_id: FAKE_BRAND)
    monkeypatch.setattr(agent5, "generate_image_gemini", lambda prompt, paths: b"FAKE_PNG_BYTES_FROM_GEMINI")

    def _hf_should_not_be_called(prompt):
        raise AssertionError("Hugging Face must not be called when Gemini succeeds")

    monkeypatch.setattr(agent5, "generate_image_hf", _hf_should_not_be_called)

    result = agent5.compose_visual_node(dict(BASE_STATE))

    written_path = str(tmp_path / "client_x" / "generated")
    assert result["final_visual_url"].startswith("/static/images/client_x/generated/")
    import os
    files = os.listdir(written_path)
    assert len(files) == 1
    assert (tmp_path / "client_x" / "generated" / files[0]).read_bytes() == b"FAKE_PNG_BYTES_FROM_GEMINI"


def test_real_mode_falls_back_to_huggingface_when_gemini_fails(monkeypatch, tmp_path):
    monkeypatch.setattr(agent5, "MOCK_MODE", False)
    monkeypatch.setattr(agent5, "IMAGES_DIR", str(tmp_path))
    monkeypatch.setattr(agent5, "load_brand_profile", lambda client_id: FAKE_BRAND)

    def _gemini_fails(prompt, paths):
        raise GeminiError("no free quota")

    monkeypatch.setattr(agent5, "generate_image_gemini", _gemini_fails)
    monkeypatch.setattr(agent5, "generate_image_hf", lambda prompt: b"FAKE_PNG_BYTES_FROM_HF")

    result = agent5.compose_visual_node(dict(BASE_STATE))

    written_path = tmp_path / "client_x" / "generated"
    import os
    files = os.listdir(written_path)
    assert (written_path / files[0]).read_bytes() == b"FAKE_PNG_BYTES_FROM_HF"
    assert result["final_visual_url"].startswith("/static/images/client_x/generated/")


def test_real_mode_falls_back_to_pillow_overlay_when_both_cloud_calls_fail(monkeypatch, tmp_path):
    # A real, tiny source image on disk -- _overlay_fallback genuinely
    # opens and re-saves this with Pillow, it isn't mocked.
    source_image_path = tmp_path / "img_baklawa.jpg"
    Image.new("RGB", (100, 100), color=(200, 150, 100)).save(source_image_path)

    monkeypatch.setattr(agent5, "MOCK_MODE", False)
    monkeypatch.setattr(agent5, "IMAGES_DIR", str(tmp_path / "output"))
    monkeypatch.setattr(agent5, "load_brand_profile", lambda client_id: FAKE_BRAND)

    def _gemini_fails(prompt, paths):
        raise GeminiError("no free quota")

    def _hf_fails(prompt):
        raise HuggingFaceError("no HF_API_TOKEN configured")

    monkeypatch.setattr(agent5, "generate_image_gemini", _gemini_fails)
    monkeypatch.setattr(agent5, "generate_image_hf", _hf_fails)

    state = dict(BASE_STATE)
    state["selected_image"] = {"url": str(source_image_path), "tags": ["baklawa"], "metadata": {}}

    result = agent5.compose_visual_node(state)

    written_dir = tmp_path / "output" / "client_x" / "generated"
    import os
    files = os.listdir(written_dir)
    assert len(files) == 1
    # A real overlay was actually written -- it opens as a valid image
    # and keeps the original's dimensions.
    overlaid = Image.open(written_dir / files[0])
    assert overlaid.size == (100, 100)
    assert result["final_visual_url"].startswith("/static/images/client_x/generated/")


def test_revision_pass_reruns_when_only_upstream_agent4_was_targeted(monkeypatch):
    monkeypatch.setattr(agent5, "MOCK_MODE", True)
    state = {
        **BASE_STATE,
        "validation_status": "rejected",
        # Agent5 itself isn't a key here -- only Agent4 is -- but Agent5
        # must still re-run since the caption changed underneath it.
        "revision_plan": {"agent4_generate_text": {"reason": "ton", "instructions": "plus chaleureux"}},
    }
    result = agent5.compose_visual_node(state)
    assert "final_visual_url" in result


def test_revision_pass_not_targeted_and_no_upstream_change_passes_through(monkeypatch):
    monkeypatch.setattr(agent5, "MOCK_MODE", True)
    state = {
        **BASE_STATE,
        "validation_status": "rejected",
        "revision_plan": {"agent2_compose_prompt": {"reason": "angle", "instructions": "changer d'angle"}},
    }
    result = agent5.compose_visual_node(state)
    assert result == {}
