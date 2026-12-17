"""
Tests for Agent1 (agents/agent1_image_labeling.py) -- image labeling.

Covers:
  - MOCK_MODE: only genuinely new images get labeled; existing ones are
    reused from the (fake) labels CSV untouched.
  - Real mode: CLIP + Gemini tags merge into one row, Gemini's
    category/has_people win over CLIP's when both are present.
  - Real mode: Gemini failing falls back to the local Ollama vision model.
  - Real mode: both descriptive backends failing still returns CLIP-only
    tags instead of raising and killing the pipeline run.

How to run just this file:
    python -m pytest tests/test_agent1_image_labeling.py -v

Every external dependency (disk listing, the labels CSV, CLIP, Gemini,
Ollama vision) is monkeypatched right here, directly on the agent1
module's own imported names -- this file owns the input and is the only
thing that inspects the output. agents/agent1_image_labeling.py itself is
never modified to make it testable.

Two tests use a real temp image file (via tmp_path): the real code path
that falls back to Ollama vision genuinely reads image bytes off disk to
base64-encode them (see agent1._descriptive_label), so a fake/nonexistent
path would raise FileNotFoundError before the fallback logic under test
even runs.
"""

import agents.agent1_image_labeling as agent1
from integrations.gemini_client import GeminiError
from integrations.ollama_client import OllamaError


def test_mock_mode_only_labels_genuinely_new_images(monkeypatch):
    monkeypatch.setattr(agent1, "MOCK_MODE", True)
    monkeypatch.setattr(agent1, "fetch_raw_images", lambda client_id: ["a.jpg", "b.jpg"])
    # Only "b.jpg" is new -- "a.jpg" is already in the (fake) CSV below.
    monkeypatch.setattr(agent1, "diff_unlabeled", lambda client_id, filenames: ["b.jpg"])

    appended = {}
    monkeypatch.setattr(agent1, "append_labels", lambda client_id, rows: appended.setdefault("rows", rows))
    monkeypatch.setattr(
        agent1,
        "load_labels",
        lambda client_id: {
            "a.jpg": {"tags": "tradition", "category": "tradition", "dominant_colors": "vert", "has_people": "False", "source": "mock"},
            "b.jpg": {"tags": "fete", "category": "fete", "dominant_colors": "rouge", "has_people": "True", "source": "mock"},
        },
    )
    monkeypatch.setattr(agent1, "resolve_image_path", lambda client_id, name: f"/fake/{client_id}/{name}")

    result = agent1.label_images_node({"client_id": "client_x"})

    # Only the ONE new image went through the (mocked) labeling process.
    assert len(appended["rows"]) == 1
    assert appended["rows"][0]["image_name"] == "b.jpg"

    # Both images end up in the final library, correctly converted to the
    # ImageRecord shape every other agent expects.
    library = result["image_library"]
    assert {img["url"] for img in library} == {"/fake/client_x/a.jpg", "/fake/client_x/b.jpg"}
    assert all("tags" in img and "metadata" in img for img in library)


def test_mock_mode_skips_relabeling_when_nothing_new(monkeypatch):
    monkeypatch.setattr(agent1, "MOCK_MODE", True)
    monkeypatch.setattr(agent1, "fetch_raw_images", lambda client_id: ["a.jpg"])
    monkeypatch.setattr(agent1, "diff_unlabeled", lambda client_id, filenames: [])  # nothing new

    def _fail_if_called(*args, **kwargs):
        raise AssertionError("append_labels must not be called when nothing is new to label")

    monkeypatch.setattr(agent1, "append_labels", _fail_if_called)
    monkeypatch.setattr(
        agent1,
        "load_labels",
        lambda client_id: {
            "a.jpg": {"tags": "tradition", "category": "tradition", "dominant_colors": "vert", "has_people": "False", "source": "mock"},
        },
    )
    monkeypatch.setattr(agent1, "resolve_image_path", lambda client_id, name: f"/fake/{client_id}/{name}")

    result = agent1.label_images_node({"client_id": "client_x"})
    assert len(result["image_library"]) == 1


def test_real_mode_merges_clip_and_gemini_tags(monkeypatch):
    monkeypatch.setattr(agent1, "MOCK_MODE", False)
    monkeypatch.setattr(agent1, "fetch_raw_images", lambda client_id: ["photo.jpg"])
    monkeypatch.setattr(agent1, "diff_unlabeled", lambda client_id, filenames: ["photo.jpg"])
    monkeypatch.setattr(agent1, "resolve_image_path", lambda client_id, name: f"/fake/{client_id}/{name}")
    monkeypatch.setattr(agent1, "extract_dominant_colors", lambda path: ["vert", "or"])
    monkeypatch.setattr(
        agent1, "label_image_clip",
        lambda path: {"tags": ["patisserie", "vitrine"], "category": "patisserie", "has_people": False},
    )
    # Gemini succeeds here, so its result is used directly -- no real file
    # read happens on this path (label_image_gemini itself is stubbed).
    monkeypatch.setattr(
        agent1, "label_image_gemini",
        lambda path, prompt: {"tags": ["golden_hour_lighting"], "category": "artisanal", "has_people": True},
    )

    appended = {}
    monkeypatch.setattr(agent1, "append_labels", lambda client_id, rows: appended.setdefault("rows", rows))
    monkeypatch.setattr(agent1, "load_labels", lambda client_id: {row["image_name"]: row for row in appended["rows"]})

    result = agent1.label_images_node({"client_id": "client_x"})

    row = appended["rows"][0]
    assert row["source"] == "clip+gemini"
    assert set(row["tags"].split(";")) == {"patisserie", "vitrine", "golden_hour_lighting"}
    # An LLM-provided category/has_people should win over CLIP's fixed vocabulary.
    assert row["category"] == "artisanal"
    assert row["has_people"] == "True"
    assert result["image_library"][0]["metadata"]["dominant_colors"] == ["vert", "or"]


def test_real_mode_falls_back_to_ollama_vision_when_gemini_fails(monkeypatch, tmp_path):
    real_image_path = tmp_path / "photo.jpg"
    real_image_path.write_bytes(b"not a real jpeg, just needs to be openable-as-bytes for base64 encoding")

    monkeypatch.setattr(agent1, "MOCK_MODE", False)
    monkeypatch.setattr(agent1, "fetch_raw_images", lambda client_id: ["photo.jpg"])
    monkeypatch.setattr(agent1, "diff_unlabeled", lambda client_id, filenames: ["photo.jpg"])
    monkeypatch.setattr(agent1, "resolve_image_path", lambda client_id, name: str(real_image_path))
    monkeypatch.setattr(agent1, "extract_dominant_colors", lambda path: ["vert"])
    monkeypatch.setattr(
        agent1, "label_image_clip",
        lambda path: {"tags": ["patisserie"], "category": "patisserie", "has_people": False},
    )

    def _gemini_fails(path, prompt):
        raise GeminiError("simulated quota exceeded")

    monkeypatch.setattr(agent1, "label_image_gemini", _gemini_fails)
    monkeypatch.setattr(
        agent1, "chat_json_vision_with_fallback",
        lambda **kwargs: {"tags": ["marche_local"], "category": "epicerie", "has_people": True},
    )

    appended = {}
    monkeypatch.setattr(agent1, "append_labels", lambda client_id, rows: appended.setdefault("rows", rows))
    monkeypatch.setattr(agent1, "load_labels", lambda client_id: {row["image_name"]: row for row in appended["rows"]})

    agent1.label_images_node({"client_id": "client_x"})

    row = appended["rows"][0]
    assert row["source"] == "clip+ollama_vision"
    assert "marche_local" in row["tags"].split(";")


def test_real_mode_keeps_clip_only_when_both_backends_fail(monkeypatch, tmp_path):
    real_image_path = tmp_path / "photo.jpg"
    real_image_path.write_bytes(b"not a real jpeg, just needs to be openable-as-bytes for base64 encoding")

    monkeypatch.setattr(agent1, "MOCK_MODE", False)
    monkeypatch.setattr(agent1, "fetch_raw_images", lambda client_id: ["photo.jpg"])
    monkeypatch.setattr(agent1, "diff_unlabeled", lambda client_id, filenames: ["photo.jpg"])
    monkeypatch.setattr(agent1, "resolve_image_path", lambda client_id, name: str(real_image_path))
    monkeypatch.setattr(agent1, "extract_dominant_colors", lambda path: ["vert"])
    monkeypatch.setattr(
        agent1, "label_image_clip",
        lambda path: {"tags": ["patisserie"], "category": "patisserie", "has_people": False},
    )

    def _gemini_fails(path, prompt):
        raise GeminiError("no key configured")

    def _ollama_fails(**kwargs):
        raise OllamaError("ollama server unreachable")

    monkeypatch.setattr(agent1, "label_image_gemini", _gemini_fails)
    monkeypatch.setattr(agent1, "chat_json_vision_with_fallback", _ollama_fails)

    appended = {}
    monkeypatch.setattr(agent1, "append_labels", lambda client_id, rows: appended.setdefault("rows", rows))
    monkeypatch.setattr(agent1, "load_labels", lambda client_id: {row["image_name"]: row for row in appended["rows"]})

    # Must NOT raise, even though both descriptive backends failed.
    result = agent1.label_images_node({"client_id": "client_x"})

    row = appended["rows"][0]
    assert row["source"] == "clip_only"
    assert row["tags"] == "patisserie"
    assert len(result["image_library"]) == 1
