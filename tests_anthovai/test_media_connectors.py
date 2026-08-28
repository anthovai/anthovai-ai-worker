"""The Anthovai media & editing connectors (Frame.io / Runway / HeyGen /
Cloudinary, plus the declared-only CapCut) — structure verified, validators
exercised against a stubbed HTTP layer so no test calls a real platform."""

from __future__ import annotations

import pytest

import coworker.connectors.anthovai_media as media
from coworker.connectors.descriptors import get_descriptor, list_descriptors

AVAILABLE = ("frameio", "runway", "heygen", "cloudinary", "ffmpeg", "resolve")


# -- catalog presence ---------------------------------------------------------------


@pytest.mark.parametrize("name", AVAILABLE + ("capcut",))
def test_the_connector_is_in_the_catalog(name):
    descriptor = get_descriptor(name)
    assert descriptor is not None, f"{name} is not registered"
    assert descriptor in list_descriptors()


@pytest.mark.parametrize("name", AVAILABLE)
def test_every_secret_field_is_marked_secret(name):
    for field in get_descriptor(name).fields:
        if "token" in field.key or "secret" in field.key or field.key == "api_key":
            assert field.secret, f"{name}.{field.key} holds a credential but is not secret"


@pytest.mark.parametrize("name", AVAILABLE)
def test_declared_support_has_instructions_and_a_validator(name):
    descriptor = get_descriptor(name)
    assert descriptor.two_way is False
    assert len(descriptor.instructions) >= 3
    assert descriptor.validate is not None


def test_capcut_is_declared_but_honestly_unconnectable():
    """CapCut has no public API: the card must exist (the catalog reflects the
    real toolchain) and must NOT pretend to accept a credential."""
    capcut = get_descriptor("capcut")
    assert capcut.available is False
    assert capcut.fields == []
    assert capcut.validate is None


def test_thai_aliases_are_searchable():
    assert "แคปคัท" in get_descriptor("capcut").aliases
    assert "รีวิววิดีโอ" in get_descriptor("frameio").aliases


def test_the_marketing_worker_recommends_the_editing_stack():
    from coworker.personas.registry import get_registry

    manifest = get_registry().get("anthovai-marketing").manifest
    recommended = {r.ref for r in manifest.recommends}
    assert {"canva", "frameio", "heygen", "cloudinary"} <= recommended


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


def test_frameio_validator_names_the_account(monkeypatch):
    calls = _stub_http(
        monkeypatch, "api.frame.io/v2/me", 200, {"name": "Anthovai Studio", "email": "e@x.com"}
    )

    result = media._validate_frameio({"access_token": "tok-f"})

    assert result.ok is True
    assert result.identity == "Anthovai Studio"
    assert calls["headers"]["Authorization"] == "Bearer tok-f"


def test_runway_validator_pins_the_api_version_header(monkeypatch):
    calls = _stub_http(
        monkeypatch, "api.dev.runwayml.com/v1/organization", 200, {"creditBalance": 1250}
    )

    result = media._validate_runway({"api_key": "key-r"})

    assert result.ok is True
    assert result.identity == "credits 1250"
    # The versioned API rejects calls without this header — easy to lose silently.
    assert calls["headers"]["X-Runway-Version"] == "2024-11-06"


def test_heygen_validator_uses_heygens_own_header(monkeypatch):
    calls = _stub_http(
        monkeypatch, "api.heygen.com/v2/user/remaining_quota", 200,
        {"error": None, "data": {"remaining_quota": 60}},
    )

    result = media._validate_heygen({"api_key": "key-heygen"})

    assert result.ok is True
    assert result.identity == "key …heygen · quota 60"
    # HeyGen uses X-Api-Key, not Authorization: Bearer.
    assert calls["headers"]["X-Api-Key"] == "key-heygen"


def test_cloudinary_validator_sends_basic_auth_for_the_named_cloud(monkeypatch):
    import base64

    calls = _stub_http(monkeypatch, "api.cloudinary.com/v1_1/anthovai/usage", 200, {"plan": "free"})

    result = media._validate_cloudinary(
        {"cloud_name": "anthovai", "api_key": "k", "api_secret": "s"}
    )

    assert result.ok is True
    assert result.identity == "cloud anthovai"
    expected = "Basic " + base64.b64encode(b"k:s").decode()
    assert calls["headers"]["Authorization"] == expected


# -- local-app validators: the credential is the program itself ---------------------


class _FakeProc:
    def __init__(self, returncode=0, stdout=""):
        self.returncode, self.stdout = returncode, stdout


def test_ffmpeg_validator_finds_the_binary_and_reads_its_version(monkeypatch):
    monkeypatch.setattr(media.shutil, "which", lambda name: "C:/tools/ffmpeg.exe")
    monkeypatch.setattr(media.Path, "exists", lambda self: True)
    ran = {}

    def fake_run(argv, capture_output=None, text=None, timeout=None):
        ran["argv"] = argv
        return _FakeProc(0, "ffmpeg version 7.1-essentials Copyright (c) 2000-2026\n")

    monkeypatch.setattr(media.subprocess, "run", fake_run)

    result = media._validate_ffmpeg({})

    assert result.ok is True
    assert result.identity == "ffmpeg 7.1-essentials"
    assert ran["argv"] == ["C:/tools/ffmpeg.exe", "-version"]


def test_ffmpeg_missing_names_the_fix_instead_of_crashing(monkeypatch):
    monkeypatch.setattr(media.shutil, "which", lambda name: None)

    result = media._validate_ffmpeg({})

    assert result.ok is False
    assert "winget install" in result.error


def test_ffmpeg_rejects_a_binary_that_is_not_ffmpeg(monkeypatch):
    monkeypatch.setattr(media.Path, "exists", lambda self: True)
    monkeypatch.setattr(
        media.subprocess, "run", lambda *a, **k: _FakeProc(0, "definitely not it\n")
    )

    result = media._validate_ffmpeg({"path": "C:/tools/other.exe"})

    assert result.ok is False
    assert "did not answer as ffmpeg" in result.error


def test_resolve_validator_finds_a_standard_install(monkeypatch, tmp_path):
    exe = tmp_path / "Resolve.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(media, "_resolve_candidates", lambda: [exe])

    result = media._validate_resolve({})

    assert result.ok is True
    assert str(exe) in result.identity


def test_resolve_not_installed_fails_with_guidance(monkeypatch):
    monkeypatch.setattr(media, "_resolve_candidates", lambda: [])

    result = media._validate_resolve({})

    assert result.ok is False
    assert "not found" in result.error


def test_resolve_honors_an_explicit_path(tmp_path):
    exe = tmp_path / "custom" / "Resolve.exe"
    exe.parent.mkdir()
    exe.write_bytes(b"")

    ok = media._validate_resolve({"path": str(exe)})
    bad = media._validate_resolve({"path": str(tmp_path / "nope.exe")})

    assert ok.ok is True and str(exe) in ok.identity
    assert bad.ok is False and "nothing at" in bad.error


def test_local_app_instructions_state_the_free_edition_limit():
    """The free-Resolve limitation must be on the card, not discovered after purchase
    of nothing: external control needs Studio; free = scripts run inside the app."""
    text = " ".join(get_descriptor("resolve").instructions)
    assert "STUDIO" in text
    assert "free edition" in text


def test_a_rejected_key_fails_with_the_platforms_error_not_a_crash(monkeypatch):
    _stub_http(monkeypatch, "api.frame.io", 401, {"message": "token expired"})

    result = media._validate_frameio({"access_token": "bad"})

    assert result.ok is False
    assert "token expired" in (result.error or "")
