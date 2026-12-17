"""
Tests for Agent4 (agents/agent4_text_generator.py) -- caption generation.

Covers:
  - MOCK_MODE: a caption is produced without any network dependency.
  - Real mode: a successful Ollama call becomes generated_text, with
    surrounding quotes/whitespace cleaned up.
  - Real mode: both the primary and fallback Ollama models failing RAISES
    (agent4 has no silent fallback to a guessed caption -- see the
    module docstring in agents/agent4_text_generator.py).
  - Revision pass: the previous caption + revision instructions actually
    reach the prompt sent to Ollama.
  - Revision pass where Agent4 isn't targeted -> passes through unchanged.

How to run just this file:
    python -m pytest tests/test_agent4_text_generator.py -v

integrations.ollama_client.chat_with_fallback is the only real external
dependency and is monkeypatched directly on agent4's own imported name in
every "real mode" test -- no Ollama server needs to be running.
"""

import pytest

import agents.agent4_text_generator as agent4
from integrations.ollama_client import OllamaError

FAKE_BRAND = {
    "mission": "Preserver un savoir-faire familial de patisserie orientale.",
    "vision": "Devenir la reference du fait-maison en Tunisie.",
    "tone_of_voice": "chaleureux, raffine",
    "language": "francais",
}

BASE_STATE = {
    "client_id": "client_x",
    "post_id": "post_123",
    "selected_image": {"url": "img_baklawa.jpg", "tags": ["baklawa", "atelier"], "metadata": {}},
    "context_brief": {
        "mission": FAKE_BRAND["mission"],
        "vision": FAKE_BRAND["vision"],
        "tone_of_voice": FAKE_BRAND["tone_of_voice"],
        "language": FAKE_BRAND["language"],
        "content_plan": {
            "primary_angle": "Notre nouvelle recette de baklawa",
            "angle_source": "human_brief",
            "call_to_action": "Venez le decouvrir en boutique !",
            "suggested_hashtags": ["#baklawa", "#tunisie"],
        },
    },
}


def test_mock_mode_produces_a_caption(monkeypatch):
    monkeypatch.setattr(agent4, "MOCK_MODE", True)
    result = agent4.generate_text_node(dict(BASE_STATE))
    assert result["generated_text"]
    assert "baklawa" in result["generated_text"]


def test_real_mode_returns_cleaned_ollama_output(monkeypatch):
    monkeypatch.setattr(agent4, "MOCK_MODE", False)
    monkeypatch.setattr(agent4, "load_brand_profile", lambda client_id: FAKE_BRAND)
    # Ollama models sometimes wrap the caption in quotes -- must be stripped.
    monkeypatch.setattr(
        agent4, "chat_with_fallback",
        lambda **kwargs: '"Decouvrez notre baklawa maison, fait avec amour. #baklawa #tunisie"',
    )

    result = agent4.generate_text_node(dict(BASE_STATE))

    assert result["generated_text"] == "Decouvrez notre baklawa maison, fait avec amour. #baklawa #tunisie"


def test_raises_when_both_ollama_models_fail(monkeypatch):
    monkeypatch.setattr(agent4, "MOCK_MODE", False)
    monkeypatch.setattr(agent4, "load_brand_profile", lambda client_id: FAKE_BRAND)

    def _both_models_fail(**kwargs):
        raise OllamaError("All Ollama models failed.")

    monkeypatch.setattr(agent4, "chat_with_fallback", _both_models_fail)

    with pytest.raises(OllamaError):
        agent4.generate_text_node(dict(BASE_STATE))


def test_revision_pass_includes_previous_caption_and_instructions_in_prompt(monkeypatch):
    monkeypatch.setattr(agent4, "MOCK_MODE", False)
    monkeypatch.setattr(agent4, "load_brand_profile", lambda client_id: FAKE_BRAND)

    captured = {}

    def _capture_system_prompt(**kwargs):
        captured["system"] = kwargs["system"]
        return "Nouvelle version, plus chaleureuse. #baklawa #tunisie"

    monkeypatch.setattr(agent4, "chat_with_fallback", _capture_system_prompt)

    state = {
        **BASE_STATE,
        "generated_text": "Ancienne legende trop formelle.",
        "validation_status": "rejected",
        "revision_plan": {"agent4_generate_text": {"reason": "trop formel", "instructions": "Rendre le ton plus chaleureux et familial."}},
    }
    result = agent4.generate_text_node(state)

    assert result["generated_text"] == "Nouvelle version, plus chaleureuse. #baklawa #tunisie"
    assert "Ancienne legende trop formelle." in captured["system"]
    assert "Rendre le ton plus chaleureux et familial." in captured["system"]


def test_revision_pass_not_targeted_passes_through_unchanged():
    state = {
        **BASE_STATE,
        "generated_text": "Texte deja valide par ailleurs.",
        "validation_status": "rejected",
        "revision_plan": {"agent3_select_image": {"reason": "mauvaise image", "instructions": "en choisir une autre"}},
    }
    result = agent4.generate_text_node(state)
    assert result == {}
