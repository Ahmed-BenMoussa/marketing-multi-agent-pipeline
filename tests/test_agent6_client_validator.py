"""
Tests for Agent6 (agents/agent6_client_validator.py) -- client validation
email + revision-plan reasoning.

Covers:
  - request_validation_node: LLM composes the email successfully -> that
    subject/body is what actually gets sent.
  - request_validation_node: the LLM call fails -> falls back to the
    static template (build_fallback_email) rather than sending nothing.
  - request_validation_node: SendGrid itself fails -> EmailSendError
    propagates (a validation request that was never delivered must not
    be silently treated as "pending").
  - plan_revision_node: a valid LLM-produced plan is used as-is.
  - plan_revision_node: a plan with a hallucinated/invalid target key is
    dropped; if that leaves nothing usable, it defaults to
    agent4_generate_text rather than an empty plan.

How to run just this file:
    python -m pytest tests/test_agent6_client_validator.py -v

integrations.ollama_client.chat_json_with_fallback and
integrations.email_client.send_validation_email are the two real external
dependencies, monkeypatched directly on agent6's own imported names in
every test -- no Ollama server and no SendGrid call ever actually happens.
"""

import pytest

import agents.agent6_client_validator as agent6
from integrations.email_client import EmailSendError
from integrations.ollama_client import OllamaError

BASE_STATE = {
    "post_id": "post_123",
    "generated_text": "Decouvrez notre baklawa maison. #baklawa",
    "final_visual_url": "/static/images/client_x/generated/post_123.png",
    "context_brief": {"calendar_events": [{"name": "Journee portes ouvertes"}], "trending_topics": []},
}


def test_validation_email_uses_llm_composed_subject_and_body(monkeypatch):
    monkeypatch.setattr(
        agent6, "chat_json_with_fallback",
        lambda **kwargs: {"subject": "Votre post est pret !", "body": "Merci de valider ce post pour la Journee portes ouvertes."},
    )

    sent = {}
    monkeypatch.setattr(
        agent6, "send_validation_email",
        lambda client_email, subject, body: sent.update(client_email=client_email, subject=subject, body=body) or True,
    )

    result = agent6.request_validation_node(dict(BASE_STATE))

    assert sent["subject"] == "Votre post est pret !"
    assert "Journee portes ouvertes" in sent["body"]
    assert result == {"validation_status": "pending", "revision_plan": None}


def test_validation_email_falls_back_to_static_template_when_llm_fails(monkeypatch):
    def _llm_fails(**kwargs):
        raise OllamaError("ollama server unreachable")

    monkeypatch.setattr(agent6, "chat_json_with_fallback", _llm_fails)

    sent = {}
    monkeypatch.setattr(
        agent6, "send_validation_email",
        lambda client_email, subject, body: sent.update(subject=subject, body=body) or True,
    )

    result = agent6.request_validation_node(dict(BASE_STATE))

    # build_fallback_email's real, static subject line -- not mocked,
    # this is the actual safety net being tested.
    assert sent["subject"] == "Une nouvelle publication attend votre validation"
    assert BASE_STATE["post_id"] in sent["body"]
    assert result["validation_status"] == "pending"


def test_email_send_failure_propagates_instead_of_being_swallowed(monkeypatch):
    monkeypatch.setattr(
        agent6, "chat_json_with_fallback",
        lambda **kwargs: {"subject": "sujet", "body": "corps"},
    )

    def _sendgrid_fails(client_email, subject, body):
        raise EmailSendError("SendGrid rejected the email (status 403): unverified sender")

    monkeypatch.setattr(agent6, "send_validation_email", _sendgrid_fails)

    with pytest.raises(EmailSendError):
        agent6.request_validation_node(dict(BASE_STATE))


def test_plan_revision_uses_valid_llm_plan_as_is(monkeypatch):
    monkeypatch.setattr(
        agent6, "chat_json_with_fallback",
        lambda **kwargs: {
            "agent4_generate_text": {"reason": "ton trop formel", "instructions": "rendre le ton plus chaleureux"},
        },
    )

    state = {**BASE_STATE, "client_feedback": "Le texte est trop formel.", "selection_reasoning": "", "final_visual_url": "url"}
    result = agent6.plan_revision_node(state)

    assert result["revision_plan"] == {
        "agent4_generate_text": {"reason": "ton trop formel", "instructions": "rendre le ton plus chaleureux"},
    }


def test_plan_revision_drops_hallucinated_targets_and_defaults_when_empty(monkeypatch):
    monkeypatch.setattr(
        agent6, "chat_json_with_fallback",
        lambda **kwargs: {
            "agent99_does_not_exist": {"reason": "hallucinated", "instructions": "n'importe quoi"},
        },
    )

    state = {**BASE_STATE, "client_feedback": "Je n'aime pas ce post.", "selection_reasoning": "", "final_visual_url": "url"}
    result = agent6.plan_revision_node(state)

    # The hallucinated key is dropped; since that leaves nothing usable,
    # the safety net defaults to agent4_generate_text.
    assert list(result["revision_plan"].keys()) == ["agent4_generate_text"]
    assert result["revision_plan"]["agent4_generate_text"]["instructions"] == "Je n'aime pas ce post."
