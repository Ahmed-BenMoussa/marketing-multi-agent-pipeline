"""
Tests for Agent3 (agents/agent3_context_selector.py) -- context-based
image ranking/selection.

Covers:
  - Normal ranking: semantic + keyword scores blend into probabilities
    that sum to 1 across the whole candidate pool, sorted descending.
  - The semantic model failing falls back to keyword-only scoring instead
    of crashing the node.
  - Revision pass where Agent3 IS targeted: every image from the previous
    top-N is excluded before re-ranking (not just the one that was
    actually picked).
  - Revision pass where Agent3 is NOT targeted: passes through unchanged.

How to run just this file:
    python -m pytest tests/test_agent3_context_selector.py -v

integrations.semantic_ranker.semantic_similarities is the only real
external dependency (a local sentence-transformer model) and is
monkeypatched directly on agent3's own imported name in every test, so no
model ever actually loads.
"""

import agents.agent3_context_selector as agent3


def _image(url: str, tags: list[str], category: str = "patisserie") -> dict:
    return {
        "url": url,
        "tags": tags,
        "metadata": {"category": category, "dominant_colors": ["vert", "or"], "has_people": False},
    }


def _context_brief(primary_angle: str) -> dict:
    return {
        "mission": "Preserver un savoir-faire familial.",
        "tone_of_voice": "chaleureux",
        "calendar_events": [],
        "trending_topics": [],
        "objectifs_marketing": ["engagement"],
        "content_plan": {"primary_angle": primary_angle, "angle_source": "human_brief"},
    }


def test_ranks_by_blended_semantic_and_keyword_score(monkeypatch):
    candidates = [
        _image("img_a.jpg", ["mariage", "gateau_evenementiel"]),
        _image("img_b.jpg", ["baklawa", "fete"]),
        _image("img_c.jpg", ["vitrine", "quotidien"]),
    ]
    # Fake embedding similarities: img_b is the clear best semantic match.
    monkeypatch.setattr(agent3, "semantic_similarities", lambda query, docs: [0.2, 0.9, 0.1])
    monkeypatch.setattr(agent3, "load_brand_profile", lambda client_id: {"objectifs_marketing": ["engagement"]})

    state = {
        "client_id": "client_x",
        "context_brief": _context_brief("Celebrer la fete du baklawa"),
        "image_library": candidates,
    }
    result = agent3.select_image_node(state)

    ranked = result["ranked_images"]
    probabilities = [entry["probability"] for entry in ranked]
    assert abs(sum(probabilities) - 1.0) < 1e-6
    assert ranked == sorted(ranked, key=lambda e: e["probability"], reverse=True)
    assert result["selected_image"]["url"] == "img_b.jpg"
    assert "img_b.jpg" in result["selection_reasoning"]


def test_falls_back_to_keyword_only_when_semantic_model_unavailable(monkeypatch):
    candidates = [
        _image("img_a.jpg", ["mariage"]),
        _image("img_b.jpg", ["baklawa", "fete"]),
    ]

    def _semantic_unavailable(query, docs):
        raise RuntimeError("sentence-transformers not installed")

    monkeypatch.setattr(agent3, "semantic_similarities", _semantic_unavailable)
    monkeypatch.setattr(agent3, "load_brand_profile", lambda client_id: {"objectifs_marketing": []})

    state = {
        "client_id": "client_x",
        # "baklawa" and "fete" both appear in the angle -- img_b should
        # win purely on keyword overlap once semantic scoring is disabled.
        "context_brief": _context_brief("Notre baklawa en fete"),
        "image_library": candidates,
    }
    result = agent3.select_image_node(state)

    assert result["selected_image"]["url"] == "img_b.jpg"


def test_revision_pass_excludes_every_previously_shown_image(monkeypatch):
    candidates = [
        _image("img_a.jpg", ["mariage"]),
        _image("img_b.jpg", ["baklawa"]),
        _image("img_c.jpg", ["fete"]),
    ]
    monkeypatch.setattr(agent3, "semantic_similarities", lambda query, docs: [1.0] * len(docs))
    monkeypatch.setattr(agent3, "load_brand_profile", lambda client_id: {"objectifs_marketing": []})

    state = {
        "client_id": "client_x",
        "context_brief": _context_brief("Une nouvelle idee de post"),
        "image_library": candidates,
        "validation_status": "rejected",
        "revision_plan": {"agent3_select_image": {"reason": "mauvaise image", "instructions": "choisir autre chose"}},
        # Previous pass had shown img_a and img_b in its top-N (not just
        # the one that was picked) -- both must be excluded now.
        "ranked_images": [
            {"image": candidates[0], "probability": 0.6},
            {"image": candidates[1], "probability": 0.4},
        ],
    }
    result = agent3.select_image_node(state)

    assert result["selected_image"]["url"] == "img_c.jpg"
    assert all(entry["image"]["url"] == "img_c.jpg" for entry in result["ranked_images"])


def test_revision_pass_not_targeted_passes_through_unchanged():
    state = {
        "client_id": "client_x",
        "context_brief": _context_brief("peu importe"),
        "image_library": [_image("img_a.jpg", ["mariage"])],
        "validation_status": "rejected",
        "revision_plan": {"agent4_generate_text": {"reason": "ton", "instructions": "plus chaleureux"}},
    }
    result = agent3.select_image_node(state)
    assert result == {}
