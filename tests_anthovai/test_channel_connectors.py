"""The Anthovai channel connectors (LINE / Facebook / Instagram / TikTok / YouTube / X) —
declared support, verified structurally, with the validators exercised against a
stubbed HTTP layer so no test ever calls a real platform."""

from __future__ import annotations

import pytest

import coworker.connectors.anthovai_channels as channels
from coworker.connectors.descriptors import get_descriptor, list_descriptors

CHANNELS = ("line", "facebook", "instagram", "tiktok", "youtube", "x")


# -- catalog presence ---------------------------------------------------------------


@pytest.mark.parametrize("name", CHANNELS)
def test_the_channel_is_in_the_catalog(name):
    descriptor = get_descriptor(name)
    assert descriptor is not None, f"{name} is not registered"
    assert descriptor in list_descriptors()


@pytest.mark.parametrize("name", CHANNELS)
def test_the_channel_is_first_party_not_experimental(name):
    # These are core Thai-business channels, not use-at-your-own-risk extras: they
    # must not be hidden behind the experimental setting.
    assert get_descriptor(name).experimental is False


@pytest.mark.parametrize("name", CHANNELS)
def test_every_secret_field_is_marked_secret(name):
    """A token field that is not marked secret gets echoed in the UI and logs."""
    for field in get_descriptor(name).fields:
        if "token" in field.key or "secret" in field.key:
            assert field.secret, f"{name}.{field.key} holds a credential but is not secret"


@pytest.mark.parametrize("name", CHANNELS)
def test_declared_support_is_outbound_off_until_wired(name):
    """two_way=False is the 'supported but not live' state: the card exists, a
    credential can be stored and verified, and no inbound listener pretends to run."""
    descriptor = get_descriptor(name)
    assert descriptor.two_way is False
    assert descriptor.channels is False


@pytest.mark.parametrize("name", CHANNELS)
def test_each_channel_has_setup_instructions_and_a_validator(name):
    descriptor = get_descriptor(name)
    assert len(descriptor.instructions) >= 3
    assert descriptor.validate is not None


def test_thai_aliases_are_searchable():
    """The catalog typeahead matches aliases; a Thai founder types เฟส or ไลน์."""
    assert "ไลน์" in get_descriptor("line").aliases
    assert "เฟส" in get_descriptor("facebook").aliases
    assert "ไอจี" in get_descriptor("instagram").aliases
    assert "ติ๊กต๊อก" in get_descriptor("tiktok").aliases
    assert "ยูทูป" in get_descriptor("youtube").aliases
    assert "ทวิตเตอร์" in get_descriptor("x").aliases


# -- the client worker recommends the channels it will live on ----------------------


def test_the_client_worker_recommends_the_thai_channels():
    from coworker.personas.registry import get_registry

    manifest = get_registry().get("anthovai-client").manifest
    recommended = {r.ref for r in manifest.recommends}
    assert {"line", "facebook", "instagram", "tiktok"} <= recommended
    # line and facebook are core — that is where the leads actually arrive.
    tiers = {r.ref: r.tier for r in manifest.recommends}
    assert tiers["line"] == "core"
    assert tiers["facebook"] == "core"


# -- validators, without touching a real platform -----------------------------------


class _FakeResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def _stub_http(monkeypatch, expect_url_part: str, status: int, payload: dict):
    calls = {}

    def fake_request(method, url, headers=None, json=None, timeout=None):
        calls["method"], calls["url"], calls["headers"] = method, url, headers or {}
        assert expect_url_part in url, f"validator called {url}, expected {expect_url_part}"
        return _FakeResponse(status, payload)

    import httpx

    monkeypatch.setattr(httpx, "request", fake_request)
    return calls


def test_line_validator_reads_bot_info_and_reports_the_bot_identity(monkeypatch):
    calls = _stub_http(
        monkeypatch, "api.line.me/v2/bot/info", 200,
        {"basicId": "@anthovai", "displayName": "Anthovai OA"},
    )

    result = channels._validate_line({"channel_access_token": "tok-123"})

    assert result.ok is True
    assert result.identity == "@anthovai (Anthovai OA)"
    assert calls["headers"]["Authorization"] == "Bearer tok-123"


def test_facebook_validator_identifies_the_page(monkeypatch):
    _stub_http(
        monkeypatch, "graph.facebook.com", 200, {"name": "Anthovai Studio", "id": "42"}
    )

    result = channels._validate_facebook_page({"page_access_token": "tok"})

    assert result.ok is True
    assert result.identity == "Anthovai Studio (page 42)"


def test_instagram_validator_uses_the_ig_user_id_in_the_url(monkeypatch):
    _stub_http(
        monkeypatch, "graph.facebook.com/v21.0/17841400000000", 200, {"username": "anthovai.studio"}
    )

    result = channels._validate_instagram(
        {"access_token": "tok", "ig_user_id": "17841400000000"}
    )

    assert result.ok is True
    assert result.identity == "@anthovai.studio"


def test_tiktok_validator_sends_the_token_in_tiktoks_own_header(monkeypatch):
    calls = _stub_http(
        monkeypatch, "business-api.tiktok.com", 200,
        {"data": {"display_name": "anthovai"}},
    )

    result = channels._validate_tiktok({"access_token": "tok-tt"})

    assert result.ok is True
    assert result.identity == "anthovai"
    # TikTok uses Access-Token, not Authorization: Bearer — easy to get wrong silently.
    assert calls["headers"]["Access-Token"] == "tok-tt"


def test_youtube_validator_names_the_channel_from_mine_true(monkeypatch):
    calls = _stub_http(
        monkeypatch, "googleapis.com/youtube/v3/channels", 200,
        {"items": [{"snippet": {"title": "Anthovai Studio"}}]},
    )

    result = channels._validate_youtube({"access_token": "tok-yt"})

    assert result.ok is True
    assert result.identity == "Anthovai Studio"
    assert calls["headers"]["Authorization"] == "Bearer tok-yt"
    # mine=true is what makes one call prove both the token and the channel.
    assert "mine=true" in calls["url"]


def test_x_validator_identifies_the_account(monkeypatch):
    _stub_http(
        monkeypatch, "api.x.com/2/users/me", 200,
        {"data": {"id": "1", "name": "Anthovai", "username": "anthovai_th"}},
    )

    result = channels._validate_x({"access_token": "tok-x"})

    assert result.ok is True
    assert result.identity == "@anthovai_th"


def test_the_marketing_worker_recommends_the_content_channels():
    from coworker.personas.registry import get_registry

    manifest = get_registry().get("anthovai-marketing").manifest
    recommended = {r.ref for r in manifest.recommends}
    assert {"facebook", "instagram", "tiktok", "youtube", "x"} <= recommended


def test_a_rejected_token_fails_with_the_platforms_error_not_a_crash(monkeypatch):
    _stub_http(
        monkeypatch, "api.line.me", 401, {"message": "invalid channel access token"}
    )

    result = channels._validate_line({"channel_access_token": "bad"})

    assert result.ok is False
    assert "invalid channel access token" in (result.error or "")


def test_a_network_failure_fails_closed(monkeypatch):
    import httpx

    def boom(*a, **k):
        raise OSError("no route to host")

    monkeypatch.setattr(httpx, "request", boom)

    result = channels._validate_facebook_page({"page_access_token": "tok"})

    assert result.ok is False
    assert result.identity is None
