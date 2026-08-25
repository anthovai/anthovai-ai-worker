"""P2 item 2 — a request resolves to a principal, and the legacy token still works."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from coworker.identity import (
    LEGACY_SIDECAR_PRINCIPAL,
    SCOPE_ADMIN,
    SCOPE_API,
    SCOPE_BOARD,
    PrincipalTokens,
    Role,
    credential_from_headers,
    credentials_from_websocket_protocols,
    is_anthovai_token,
    resolve_any_credential,
    resolve_credential,
)

LEGACY = "a" * 64
NOW = datetime(2026, 8, 25, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def store(tmp_path):
    return PrincipalTokens(tmp_path / "principals.json")


# -- reading the credential off a request -----------------------------------------


def test_the_sidecar_header_is_read_first():
    headers = {"x-openworker-token": "anv_from-header", "authorization": "Bearer other"}

    assert credential_from_headers(headers) == "anv_from-header"


def test_a_bearer_authorization_is_accepted():
    assert credential_from_headers({"authorization": "Bearer anv_abc"}) == "anv_abc"
    assert credential_from_headers({"authorization": "bearer anv_abc"}) == "anv_abc"


def test_a_request_with_no_credential_reads_as_empty():
    assert credential_from_headers({}) == ""
    assert credential_from_headers({"x-openworker-token": "   "}) == ""
    assert credential_from_headers({"authorization": "Basic abc"}) == ""


def test_websocket_protocols_split_into_candidates():
    raw = "openworker, anv_abc ,"

    assert credentials_from_websocket_protocols(raw) == ["openworker", "anv_abc"]
    assert credentials_from_websocket_protocols("") == []


def test_anthovai_tokens_are_recognisable_by_their_marker():
    assert is_anthovai_token("anv_abc") is True
    assert is_anthovai_token(LEGACY) is False
    assert is_anthovai_token("") is False


# -- compat: the legacy sidecar token ---------------------------------------------


def test_the_legacy_token_still_authenticates_and_names_a_principal(store):
    principal = resolve_credential(LEGACY, tokens=store, legacy_token=LEGACY)

    assert principal == LEGACY_SIDECAR_PRINCIPAL
    assert principal.may_approve is True
    assert principal.may_grant is True


def test_the_legacy_token_carries_every_scope(store):
    for scope in (SCOPE_API, SCOPE_BOARD, SCOPE_ADMIN):
        assert (
            resolve_credential(
                LEGACY, tokens=store, legacy_token=LEGACY, required_scope=scope
            )
            is not None
        )


def test_a_wrong_legacy_token_is_nobody(store):
    assert resolve_credential("b" * 64, tokens=store, legacy_token=LEGACY) is None


def test_with_no_legacy_token_configured_the_legacy_path_never_matches(store):
    assert resolve_credential(LEGACY, tokens=store, legacy_token="") is None
    assert resolve_credential("", tokens=store, legacy_token="") is None


# -- anthovai credentials ---------------------------------------------------------


def test_an_anthovai_token_resolves_to_its_own_principal(store):
    token = store.mint("ops@anthovai.com", Role.OPERATOR.value)

    principal = resolve_credential(token, tokens=store, legacy_token=LEGACY)

    assert principal.id == "ops@anthovai.com"
    assert principal.role is Role.OPERATOR
    assert principal.may_grant is False


def test_an_anthovai_token_is_never_compared_against_the_legacy_token(store):
    """An `anv_` credential is resolved by the store or not at all — otherwise a
    revoked principal token could still ride in on a legacy comparison."""
    token = store.mint("ops@anthovai.com")
    store.revoke(token[:12])

    assert resolve_credential(token, tokens=store, legacy_token=token) is None


def test_scope_is_enforced_for_anthovai_credentials(store):
    token = store.mint("board-bot", Role.WORKER.value, scopes=[SCOPE_BOARD])

    assert (
        resolve_credential(
            token, tokens=store, legacy_token=LEGACY, required_scope=SCOPE_BOARD
        )
        is not None
    )
    assert (
        resolve_credential(
            token, tokens=store, legacy_token=LEGACY, required_scope=SCOPE_API
        )
        is None
    )


def test_an_expired_credential_is_nobody(store):
    token = store.mint("nightly", Role.SERVICE.value, ttl_seconds=60, now=NOW)

    assert (
        resolve_credential(token, tokens=store, now=NOW + timedelta(seconds=30))
        is not None
    )
    assert (
        resolve_credential(token, tokens=store, now=NOW + timedelta(minutes=5)) is None
    )


def test_without_a_store_an_anthovai_token_cannot_resolve():
    assert resolve_credential("anv_whatever", tokens=None, legacy_token=LEGACY) is None


# -- websocket candidate lists ----------------------------------------------------


def test_the_credential_is_found_among_real_subprotocol_names(store):
    token = store.mint("ops@anthovai.com", Role.OPERATOR.value)
    candidates = credentials_from_websocket_protocols(f"openworker, {token}")

    principal = resolve_any_credential(candidates, tokens=store, legacy_token=LEGACY)

    assert principal.id == "ops@anthovai.com"


def test_a_protocol_list_with_no_credential_resolves_to_nobody(store):
    candidates = credentials_from_websocket_protocols("openworker, json")

    assert resolve_any_credential(candidates, tokens=store, legacy_token=LEGACY) is None


def test_the_legacy_token_still_works_over_a_websocket(store):
    candidates = credentials_from_websocket_protocols(f"openworker,{LEGACY}")

    assert (
        resolve_any_credential(candidates, tokens=store, legacy_token=LEGACY)
        == LEGACY_SIDECAR_PRINCIPAL
    )
