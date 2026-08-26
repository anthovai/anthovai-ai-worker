"""Self-owned Google OAuth — the no-broker path that keeps Gmail alive past the hour.

Everything here runs against a stubbed httpx; no test touches Google.
"""

from __future__ import annotations

import time
import urllib.parse

import pytest

import coworker.connectors.anthovai_google as g
from coworker.secrets import SecretStore


@pytest.fixture
def store(tmp_path):
    return SecretStore(tmp_path / "secrets.json")


class _Resp:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def _stub(monkeypatch, handler):
    import httpx

    monkeypatch.setattr(httpx, "post", lambda url, **kw: handler("POST", url, kw))
    monkeypatch.setattr(httpx, "get", lambda url, **kw: handler("GET", url, kw))


TOKENS = {"access_token": "at-1", "refresh_token": "rt-1", "expires_in": 3599}


# -- the authorization URL -----------------------------------------------------------


def test_the_auth_url_asks_for_a_refresh_token_and_carries_pkce():
    verifier, challenge = g.make_pkce()
    url = g.build_auth_url("cid", "http://127.0.0.1:1", ["openid"], "st8", challenge)
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))

    # offline + consent is the pair that makes Google return a refresh_token;
    # without it the connection silently degrades to dying hourly.
    assert q["access_type"] == "offline"
    assert q["prompt"] == "consent"
    assert q["code_challenge"] == challenge
    assert q["code_challenge_method"] == "S256"
    assert q["state"] == "st8"
    assert len(verifier) >= 43  # RFC 7636 minimum


def test_unknown_service_is_refused_before_any_browser_opens():
    with pytest.raises(ValueError, match="unknown service"):
        g.run_connect_flow("cid", "sec", ["gmail", "sheets"], open_browser=lambda u: None)


# -- token exchange ------------------------------------------------------------------


def test_exchange_failure_surfaces_googles_reason(monkeypatch):
    _stub(monkeypatch, lambda m, u, kw: _Resp(400, {"error": "invalid_grant", "error_description": "Bad code"}))

    with pytest.raises(RuntimeError, match="Bad code"):
        g.exchange_code("cid", "sec", "code", "http://127.0.0.1:1", "ver")


# -- the stored profile --------------------------------------------------------------


def test_store_connection_writes_the_shape_the_gmail_tools_read(monkeypatch, store):
    _stub(monkeypatch, lambda m, u, kw: _Resp(200, {"email": "Founder@Anthovai.com"}))

    email = g.store_connection(store, dict(TOKENS), client_id="cid", client_secret="sec", services=["gmail"])

    assert email == "founder@anthovai.com"  # normalized
    profile = store.get("gmail:account:founder@anthovai.com")
    assert profile["access_token"] == "at-1"
    assert profile["refresh_token"] == "rt-1"
    assert profile["self_owned"] is True
    assert profile.get("managed") is None  # never a broker profile
    assert profile["expires"] > time.time()
    # …and the account became the mailbox default, so tools resolve it with no arg.
    from coworker.connectors import gmail_accounts

    assert gmail_accounts.default_account(store) == "founder@anthovai.com"


def test_store_connection_can_cover_calendar_and_drive_too(monkeypatch, store):
    _stub(monkeypatch, lambda m, u, kw: _Resp(200, {"email": "f@a.com"}))

    g.store_connection(store, dict(TOKENS), client_id="cid", client_secret="sec",
                       services=["gmail", "calendar", "drive"])

    assert store.get("google_calendar:default")["self_owned"] is True
    assert store.get("google_drive:default")["self_owned"] is True


# -- refresh -------------------------------------------------------------------------


def _expired_profile(**over):
    profile = {
        "type": "oauth", "enabled": True, "account": "f@a.com",
        "access_token": "old", "refresh_token": "rt-1",
        "expires": time.time() - 10,
        "self_owned": True, "client_id": "cid", "client_secret": "sec",
    }
    profile.update(over)
    return profile


def test_refresh_renews_the_token_in_place(monkeypatch, store):
    store.put("gmail:account:f@a.com", _expired_profile())
    _stub(monkeypatch, lambda m, u, kw: _Resp(200, {"access_token": "at-2", "expires_in": 3600}))

    assert g.refresh_self_owned(store, "gmail:account:f@a.com", store.get("gmail:account:f@a.com")) is True

    fresh = store.get("gmail:account:f@a.com")
    assert fresh["access_token"] == "at-2"
    assert fresh["refresh_token"] == "rt-1"  # unrotated: keep the old one
    assert fresh["expires"] > time.time()


def test_refresh_keeps_a_rotated_refresh_token(monkeypatch, store):
    store.put("gmail:account:f@a.com", _expired_profile())
    _stub(monkeypatch, lambda m, u, kw: _Resp(200, {"access_token": "at-2", "refresh_token": "rt-2", "expires_in": 3600}))

    g.refresh_self_owned(store, "gmail:account:f@a.com", store.get("gmail:account:f@a.com"))

    assert store.get("gmail:account:f@a.com")["refresh_token"] == "rt-2"


def test_a_failed_refresh_leaves_the_profile_untouched(monkeypatch, store):
    store.put("gmail:account:f@a.com", _expired_profile())
    _stub(monkeypatch, lambda m, u, kw: _Resp(400, {"error": "invalid_grant"}))

    assert g.refresh_self_owned(store, "gmail:account:f@a.com", store.get("gmail:account:f@a.com")) is False
    assert store.get("gmail:account:f@a.com")["access_token"] == "old"


def test_refresh_without_credentials_declines_quietly(store):
    profile = _expired_profile(client_secret="")

    assert g.refresh_self_owned(store, "k", profile) is False


# -- the hook the tools actually call -------------------------------------------------


def test_ensure_fresh_renews_an_expired_self_owned_profile(monkeypatch, store):
    from coworker.cloud import ensure_fresh_connector_token
    from coworker.config import load_config

    store.put("gmail:account:f@a.com", _expired_profile())
    _stub(monkeypatch, lambda m, u, kw: _Resp(200, {"access_token": "at-hook", "expires_in": 3600}))

    ensure_fresh_connector_token(store, load_config(), "gmail", profile_key="gmail:account:f@a.com")

    assert store.get("gmail:account:f@a.com")["access_token"] == "at-hook"


def test_ensure_fresh_leaves_a_still_valid_self_owned_profile_alone(monkeypatch, store):
    from coworker.cloud import ensure_fresh_connector_token
    from coworker.config import load_config

    store.put("gmail:account:f@a.com", _expired_profile(expires=time.time() + 3600))

    def boom(*a, **kw):
        raise AssertionError("refresh must not run for a fresh token")

    _stub(monkeypatch, boom)
    ensure_fresh_connector_token(store, load_config(), "gmail", profile_key="gmail:account:f@a.com")

    assert store.get("gmail:account:f@a.com")["access_token"] == "old"
