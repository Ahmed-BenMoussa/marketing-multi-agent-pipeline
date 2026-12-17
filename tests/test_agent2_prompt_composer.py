"""
Tests for Agent2 (agents/agent2_prompt_composer.py) -- prompt composition
and, since the scheduler/pipeline split, the "is there anything new to
post about" decision itself.

Covers:
  - human_brief present always wins outright (angle_source="human_brief"),
    no calendar/trend dedup check needed.
  - human_brief empty + a genuinely new event today -> picks it and marks
    it used in trigger_store.
  - human_brief empty + that same event already used -> falls through to
    the next-priority signal (or to NO_NEW_TOPIC if nothing else exists).
  - human_brief empty + nothing available at all -> the NO_NEW_TOPIC
    sentinel content_plan (graph/pipeline_graph.py routes this straight
    to END).
  - Revision pass where Agent2 isn't targeted -> passes through unchanged.

How to run just this file:
    python -m pytest tests/test_agent2_prompt_composer.py -v

External dependencies (Google Calendar, Google Trends, the brand profile
YAML) are monkeypatched directly on agent2's own imported names. The one
real piece of infrastructure exercised on purpose is trigger_store itself
(a plain sqlite file) -- pointed at a throwaway tmp_path DB per test via
monkeypatching trigger_store.store.DB_PATH, so the dedup logic under test
is real, not re-implemented as a mock.
"""

from datetime import date

import agents.agent2_prompt_composer as agent2
import trigger_store.store as trigger_store_module

FAKE_BRAND = {
    "mission": "Preserver un savoir-faire familial de patisserie orientale.",
    "vision": "Devenir la reference du fait-maison en Tunisie.",
    "tone_of_voice": "chaleureux, raffine",
    "objectifs_marketing": ["engagement"],
    "secteur": "patisserie",
}


def _patch_common(monkeypatch, tmp_path, client_events=(), public_events=(), trending_topics=()):
    """Shared plumbing every test in this file needs -- kept as a plain
    helper function (not a fixture) so each test still reads top-to-bottom
    with its own explicit setup, just without repeating boilerplate."""
    monkeypatch.setattr(trigger_store_module, "DB_PATH", str(tmp_path / "trigger_store_test.db"))
    trigger_store_module.init_db()
    monkeypatch.setattr(agent2, "load_brand_profile", lambda client_id: FAKE_BRAND)
    monkeypatch.setattr(agent2, "get_merged_calendar_events", lambda client_id: (list(client_events), list(public_events)))
    monkeypatch.setattr(agent2, "get_trending_topics", lambda sector: list(trending_topics))


def test_human_brief_always_wins_outright(monkeypatch, tmp_path):
    today = date.today().isoformat()
    # Even with a client event happening TODAY, an explicit human_brief
    # must take priority -- no search, no dedup check.
    _patch_common(
        monkeypatch, tmp_path,
        client_events=[{"name": "Anniversaire boutique", "date": today}],
    )

    state = {"client_id": "client_x", "human_brief": "  Promouvoir notre nouvelle recette de baklawa  "}
    result = agent2.compose_prompt_node(state)

    content_plan = result["context_brief"]["content_plan"]
    assert content_plan["angle_source"] == "human_brief"
    assert content_plan["primary_angle"] == "Promouvoir notre nouvelle recette de baklawa"
    # Still fetched for Agent3/Agent6's downstream use, even though the
    # angle itself didn't come from them.
    assert result["context_brief"]["calendar_events"]


def test_scheduler_run_picks_new_event_today_and_marks_it_used(monkeypatch, tmp_path):
    today = date.today().isoformat()
    _patch_common(
        monkeypatch, tmp_path,
        client_events=[{"name": "Journee portes ouvertes", "date": today}],
    )

    state = {"client_id": "client_x", "human_brief": ""}
    result = agent2.compose_prompt_node(state)

    content_plan = result["context_brief"]["content_plan"]
    assert content_plan["angle_source"] == "client_calendar"
    assert content_plan["primary_angle"] == "Journee portes ouvertes"

    # The dedup record now exists for real, in the temp trigger_store DB.
    assert trigger_store_module.has_been_used("client_x", f"event:Journee portes ouvertes:{today}")


def test_already_used_event_falls_through_to_next_priority(monkeypatch, tmp_path):
    today = date.today().isoformat()
    _patch_common(
        monkeypatch, tmp_path,
        client_events=[{"name": "Journee portes ouvertes", "date": today}],
        trending_topics=["#tunisianpastry"],
    )
    # Simulate a previous tick already having used this exact event.
    trigger_store_module.mark_used("client_x", f"event:Journee portes ouvertes:{today}", "client_calendar", "Journee portes ouvertes")

    state = {"client_id": "client_x", "human_brief": ""}
    result = agent2.compose_prompt_node(state)

    content_plan = result["context_brief"]["content_plan"]
    assert content_plan["angle_source"] == "trend"
    assert content_plan["primary_angle"] == "#tunisianpastry"


def test_nothing_new_returns_no_new_topic_sentinel(monkeypatch, tmp_path):
    _patch_common(monkeypatch, tmp_path)  # no events, no trends at all

    state = {"client_id": "client_x", "human_brief": ""}
    result = agent2.compose_prompt_node(state)

    content_plan = result["context_brief"]["content_plan"]
    assert content_plan["angle_source"] == agent2.NO_NEW_TOPIC
    assert content_plan["primary_angle"] == ""


def test_revision_pass_not_targeted_passes_through_unchanged(monkeypatch, tmp_path):
    _patch_common(monkeypatch, tmp_path)

    state = {
        "client_id": "client_x",
        "human_brief": "",
        "validation_status": "rejected",
        "revision_plan": {"agent4_generate_text": {"reason": "tone", "instructions": "plus chaleureux"}},
    }
    result = agent2.compose_prompt_node(state)

    # Agent2 isn't in the revision_plan -> no state changes at all, the
    # previous context_brief (already in the checkpoint) is kept as-is.
    assert result == {}
