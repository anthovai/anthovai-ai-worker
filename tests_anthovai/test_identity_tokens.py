"""P2 item 1 — the credential store binds a token to a principal, server-side."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from coworker.identity import (
    SCOPE_ADMIN,
    SCOPE_API,
    SCOPE_BOARD,
    Principal,
    PrincipalTokens,
    Role,
)
from private_paths import assert_private_to_current_user

NOW = datetime(2026, 8, 25, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def store(tmp_path):
    return PrincipalTokens(tmp_path / "principals.json")


def test_mint_returns_a_usable_token_that_resolves_to_its_principal(store):
    token = store.mint("ops@anthovai.com", Role.OPERATOR.value, label="laptop")

    assert token.startswith("anv_")
    principal = store.resolve(token)
    assert principal == Principal(
        id="ops@anthovai.com",
        role=Role.OPERATOR,
        scopes=frozenset({SCOPE_API}),
        label="laptop",
        token_prefix=token[:12],
    )


def test_the_registry_never_holds_the_plaintext(store):
    token = store.mint("ops@anthovai.com")

    raw = store.path.read_text(encoding="utf-8")
    assert token not in raw
    assert token[4:] not in raw  # nor the body without the "anv_" marker
    # …but the record itself is there, keyed by digest.
    assert list(json.loads(raw).values())[0]["principal"] == "ops@anthovai.com"


def test_the_registry_is_private_to_the_user_that_wrote_it(store):
    store.mint("ops@anthovai.com")

    assert_private_to_current_user(store.path)


def test_an_unknown_token_resolves_to_nobody(store):
    store.mint("ops@anthovai.com")

    assert store.resolve("anv_not-a-real-token") is None
    assert store.resolve("") is None


def test_two_mints_for_one_identity_are_independent_credentials(store):
    first = store.mint("ops@anthovai.com", Role.OPERATOR.value, label="laptop")
    second = store.mint("ops@anthovai.com", Role.OPERATOR.value, label="ci")

    assert first != second
    store.revoke(second[:12])

    assert store.resolve(first) is not None
    assert store.resolve(second) is None


def test_revoke_reports_how_many_it_removed_and_ignores_an_empty_prefix(store):
    token = store.mint("ops@anthovai.com")

    assert store.revoke("") == 0
    assert store.revoke("anv_nope") == 0
    assert store.revoke(token[:12]) == 1
    assert store.resolve(token) is None


# -- scopes -----------------------------------------------------------------------


def test_a_credential_only_opens_the_surfaces_it_was_minted_for(store):
    token = store.mint("board-bot", Role.WORKER.value, scopes=[SCOPE_BOARD])

    assert store.resolve(token, required_scope=SCOPE_BOARD) is not None
    assert store.resolve(token, required_scope=SCOPE_API) is None


def test_an_unknown_scope_fails_at_mint_rather_than_minting_a_dud(store):
    with pytest.raises(ValueError, match="unknown scope"):
        store.mint("ops@anthovai.com", scopes=["api", "bord"])

    assert store.entries() == []


def test_an_empty_scope_set_is_refused(store):
    with pytest.raises(ValueError, match="at least one scope"):
        store.mint("ops@anthovai.com", scopes=[])


def test_only_an_owner_may_hold_the_admin_scope(store):
    with pytest.raises(ValueError, match="admin scope"):
        store.mint("ops@anthovai.com", Role.OPERATOR.value, scopes=[SCOPE_ADMIN])

    token = store.mint("founder", Role.OWNER.value, scopes=[SCOPE_API, SCOPE_ADMIN])
    assert store.resolve(token, required_scope=SCOPE_ADMIN) is not None


# -- roles ------------------------------------------------------------------------


def test_a_worker_can_never_approve_or_grant(store):
    token = store.mint("operations-worker", Role.WORKER.value)

    principal = store.resolve(token)
    assert principal.may_approve is False
    assert principal.may_grant is False


def test_a_service_credential_has_no_approval_authority(store):
    principal = store.resolve(store.mint("nightly-report", Role.SERVICE.value))

    assert principal.may_approve is False


def test_an_operator_approves_but_does_not_grant(store):
    principal = store.resolve(store.mint("ops@anthovai.com", Role.OPERATOR.value))

    assert principal.may_approve is True
    assert principal.may_grant is False


def test_an_owner_approves_and_grants(store):
    principal = store.resolve(store.mint("founder", Role.OWNER.value))

    assert principal.may_approve is True
    assert principal.may_grant is True


def test_an_unknown_role_fails_at_mint(store):
    with pytest.raises(ValueError):
        store.mint("ops@anthovai.com", "superuser")


def test_a_hand_edited_role_fails_closed_instead_of_crashing(store):
    token = store.mint("ops@anthovai.com", Role.OPERATOR.value)
    records = json.loads(store.path.read_text(encoding="utf-8"))
    digest = next(iter(records))
    records[digest]["role"] = "superuser"
    store.path.write_text(json.dumps(records), encoding="utf-8")

    assert store.resolve(token) is None


def test_an_identity_is_required(store):
    with pytest.raises(ValueError, match="principal_id is required"):
        store.mint("   ")


# -- expiry -----------------------------------------------------------------------


def test_a_credential_stops_working_once_its_ttl_passes(store):
    token = store.mint("nightly-report", Role.SERVICE.value, ttl_seconds=3600, now=NOW)

    assert store.resolve(token, now=NOW + timedelta(minutes=59)) is not None
    assert store.resolve(token, now=NOW + timedelta(hours=1)) is None


def test_a_credential_without_a_ttl_does_not_expire(store):
    token = store.mint("founder", Role.OWNER.value, now=NOW)

    assert store.resolve(token, now=NOW + timedelta(days=3650)) is not None


def test_a_non_positive_ttl_is_refused(store):
    with pytest.raises(ValueError, match="ttl_seconds"):
        store.mint("nightly-report", ttl_seconds=0)


def test_an_unparseable_expiry_fails_closed(store):
    token = store.mint("nightly-report", ttl_seconds=3600, now=NOW)
    records = json.loads(store.path.read_text(encoding="utf-8"))
    records[next(iter(records))]["expires_ts"] = "whenever"
    store.path.write_text(json.dumps(records), encoding="utf-8")

    assert store.resolve(token) is None


def test_purge_expired_clears_the_dead_records_but_keeps_the_live_ones(store):
    dead = store.mint("old-job", Role.SERVICE.value, ttl_seconds=60, now=NOW)
    live = store.mint("founder", Role.OWNER.value, now=NOW)

    assert store.purge_expired(now=NOW + timedelta(hours=1)) == 1
    assert len(store.entries()) == 1
    assert store.resolve(live) is not None
    assert store.resolve(dead) is None


# -- storage ----------------------------------------------------------------------


def test_a_missing_or_corrupt_registry_reads_as_empty(tmp_path):
    missing = PrincipalTokens(tmp_path / "nope.json")
    assert missing.entries() == []
    assert missing.resolve("anv_whatever") is None

    corrupt = PrincipalTokens(tmp_path / "corrupt.json")
    corrupt.path.write_text("{not json", encoding="utf-8")
    assert corrupt.entries() == []

    # …and minting over the corrupt file recovers rather than raising.
    token = corrupt.mint("founder", Role.OWNER.value)
    assert corrupt.resolve(token) is not None


def test_entries_are_listed_oldest_first_without_any_digest(store):
    store.mint("first", Role.OWNER.value, now=NOW)
    store.mint("second", Role.WORKER.value, now=NOW + timedelta(minutes=1))

    listed = store.entries()
    assert [entry["principal"] for entry in listed] == ["first", "second"]
    for entry in listed:
        assert set(entry) == {
            "principal",
            "role",
            "scopes",
            "label",
            "prefix",
            "created_ts",
            "expires_ts",
        }
