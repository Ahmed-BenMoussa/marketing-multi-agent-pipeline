"""
Tests for integrations/meta_api_client.py -- real Facebook publishing and
scheduling logic (Instagram is still mocked, not covered here).

Covers:
  - compute_schedule_time(): today's slot is used when it's still reachable
    (outside Meta's minimum lead time), and None is returned (meaning
    "publish now instead") when today's slot has passed or is too close.
  - _resolve_local_image_path(): maps a "/static/images/..." URL back to
    the real file on disk under IMAGES_DIR.
  - publish_to_facebook(): MOCK_MODE / missing-token short-circuit, the
    real HTTP call is shaped correctly (multipart file upload, caption,
    access_token, scheduled_publish_time when applicable), a non-ok
    response raises rather than being swallowed, and the "publish now"
    fallback path omits scheduling params entirely.

How to run just this file:
    python -m pytest tests/test_meta_api_client.py -v

No real network calls are made -- requests.post is monkeypatched.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

import integrations.meta_api_client as meta_client


TZ_NAME = "Africa/Tunis"


class _FakeResponse:
    def __init__(self, ok=True, status_code=200, json_data=None, text=""):
        self.ok = ok
        self.status_code = status_code
        self._json_data = json_data or {}
        self.text = text

    def json(self):
        return self._json_data


# --- compute_schedule_time ---------------------------------------------


def test_schedule_time_used_when_slot_is_still_far_enough_ahead(monkeypatch):
    tz = ZoneInfo(TZ_NAME)
    now = datetime(2026, 8, 29, 6, 0, tzinfo=tz)  # 06:00, well before 10:00
    monkeypatch.setattr(
        meta_client,
        "datetime",
        type("_FixedDatetime", (), {"now": staticmethod(lambda tz=None: now)}),
    )

    result = meta_client.compute_schedule_time(post_time="10:00", timezone_name=TZ_NAME)

    expected = now.replace(hour=10, minute=0, second=0, microsecond=0)
    assert result == int(expected.timestamp())


def test_schedule_time_none_when_slot_already_passed(monkeypatch):
    tz = ZoneInfo(TZ_NAME)
    now = datetime(2026, 8, 29, 15, 0, tzinfo=tz)  # 15:00, after 10:00
    monkeypatch.setattr(
        meta_client,
        "datetime",
        type("_FixedDatetime", (), {"now": staticmethod(lambda tz=None: now)}),
    )

    result = meta_client.compute_schedule_time(post_time="10:00", timezone_name=TZ_NAME)

    assert result is None


def test_schedule_time_none_when_inside_minimum_lead_time(monkeypatch):
    tz = ZoneInfo(TZ_NAME)
    # 09:55 -- only 5 minutes before the 10:00 slot, under the 10-minute minimum.
    now = datetime(2026, 8, 29, 9, 55, tzinfo=tz)
    monkeypatch.setattr(
        meta_client,
        "datetime",
        type("_FixedDatetime", (), {"now": staticmethod(lambda tz=None: now)}),
    )

    result = meta_client.compute_schedule_time(post_time="10:00", timezone_name=TZ_NAME)

    assert result is None


# --- _resolve_local_image_path ------------------------------------------


def test_resolve_local_image_path_maps_static_url_to_images_dir(monkeypatch):
    monkeypatch.setattr(meta_client, "IMAGES_DIR", "data/images")

    path = meta_client._resolve_local_image_path("/static/images/client_x/generated/post_123.png")

    assert path == "data/images/client_x/generated/post_123.png"


def test_resolve_local_image_path_rejects_non_static_url():
    with pytest.raises(ValueError):
        meta_client._resolve_local_image_path("https://example.com/post_123.png")


# --- publish_to_facebook -------------------------------------------------


def test_publish_to_facebook_mock_mode_short_circuits(monkeypatch, tmp_path):
    monkeypatch.setattr(meta_client, "MOCK_MODE", True)

    def _requests_post_should_not_be_called(*args, **kwargs):
        raise AssertionError("requests.post should not be called in MOCK_MODE")

    monkeypatch.setattr(meta_client.requests, "post", _requests_post_should_not_be_called)

    result = meta_client.publish_to_facebook("page_1", "/static/images/x/y.png", "hello")

    assert result["status"] == "mock_published"


def test_publish_to_facebook_no_token_short_circuits(monkeypatch):
    monkeypatch.setattr(meta_client, "MOCK_MODE", False)
    monkeypatch.setattr(meta_client, "META_ACCESS_TOKEN", None)

    def _requests_post_should_not_be_called(*args, **kwargs):
        raise AssertionError("requests.post should not be called with no token")

    monkeypatch.setattr(meta_client.requests, "post", _requests_post_should_not_be_called)

    result = meta_client.publish_to_facebook("page_1", "/static/images/x/y.png", "hello", page_access_token=None)

    assert result["status"] == "mock_published"


def test_publish_to_facebook_real_call_schedules_when_slot_reachable(monkeypatch, tmp_path):
    monkeypatch.setattr(meta_client, "MOCK_MODE", False)
    image_dir = tmp_path / "client_x" / "generated"
    image_dir.mkdir(parents=True)
    image_file = image_dir / "post_123.png"
    image_file.write_bytes(b"fake image bytes")
    monkeypatch.setattr(meta_client, "IMAGES_DIR", str(tmp_path))

    monkeypatch.setattr(meta_client, "compute_schedule_time", lambda: 1234567890)

    captured = {}

    def _fake_post(url, data=None, files=None, timeout=None):
        captured["url"] = url
        captured["data"] = data
        captured["files"] = files
        return _FakeResponse(ok=True, json_data={"post_id": "page_1_post_1", "id": "photo_1"})

    monkeypatch.setattr(meta_client.requests, "post", _fake_post)

    result = meta_client.publish_to_facebook(
        "page_1", "/static/images/client_x/generated/post_123.png", "hello", page_access_token="tok_abc"
    )

    assert captured["url"] == f"{meta_client.GRAPH_API_BASE}/page_1/photos"
    assert captured["data"]["access_token"] == "tok_abc"
    assert captured["data"]["caption"] == "hello"
    assert captured["data"]["published"] == "false"
    assert captured["data"]["scheduled_publish_time"] == "1234567890"
    assert "source" in captured["files"]

    assert result == {
        "platform": "facebook",
        "status": "scheduled",
        "post_id": "page_1_post_1",
        "scheduled_publish_time": 1234567890,
    }


def test_publish_to_facebook_real_call_publishes_now_when_slot_unreachable(monkeypatch, tmp_path):
    monkeypatch.setattr(meta_client, "MOCK_MODE", False)
    image_dir = tmp_path / "client_x" / "generated"
    image_dir.mkdir(parents=True)
    (image_dir / "post_123.png").write_bytes(b"fake image bytes")
    monkeypatch.setattr(meta_client, "IMAGES_DIR", str(tmp_path))

    monkeypatch.setattr(meta_client, "compute_schedule_time", lambda: None)

    captured = {}

    def _fake_post(url, data=None, files=None, timeout=None):
        captured["data"] = data
        return _FakeResponse(ok=True, json_data={"id": "photo_1"})

    monkeypatch.setattr(meta_client.requests, "post", _fake_post)

    result = meta_client.publish_to_facebook(
        "page_1", "/static/images/client_x/generated/post_123.png", "hello", page_access_token="tok_abc"
    )

    assert "published" not in captured["data"]
    assert "scheduled_publish_time" not in captured["data"]
    assert result == {"platform": "facebook", "status": "published", "post_id": "photo_1"}


def test_publish_to_facebook_raises_on_non_ok_response(monkeypatch, tmp_path):
    monkeypatch.setattr(meta_client, "MOCK_MODE", False)
    image_dir = tmp_path / "client_x" / "generated"
    image_dir.mkdir(parents=True)
    (image_dir / "post_123.png").write_bytes(b"fake image bytes")
    monkeypatch.setattr(meta_client, "IMAGES_DIR", str(tmp_path))
    monkeypatch.setattr(meta_client, "compute_schedule_time", lambda: None)

    def _fake_post(url, data=None, files=None, timeout=None):
        return _FakeResponse(ok=False, status_code=400, text='{"error": "Invalid OAuth access token"}')

    monkeypatch.setattr(meta_client.requests, "post", _fake_post)

    with pytest.raises(RuntimeError):
        meta_client.publish_to_facebook(
            "page_1", "/static/images/client_x/generated/post_123.png", "hello", page_access_token="bad_token"
        )
