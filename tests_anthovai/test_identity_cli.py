"""The credential CLI — the only way a token leaves the machine."""

from __future__ import annotations

import json

import pytest

from coworker.identity import PrincipalTokens, Role
from coworker.identity.cli import main, parse_ttl
from private_paths import assert_private_to_current_user


@pytest.fixture
def state(tmp_path):
    return tmp_path / "state"


def run(state, *argv):
    return main(["--state-dir", str(state), *argv])


def store_for(state):
    return PrincipalTokens(state / "principals.json")


# -- mint --------------------------------------------------------------------------


def test_mint_prints_the_token_alone_on_stdout(state, capsys):
    assert run(state, "token", "mint", "ops@anthovai.com") == 0

    captured = capsys.readouterr()
    token = captured.out.strip()
    assert token.startswith("anv_")
    assert captured.out.count("\n") == 1  # nothing else is on stdout
    assert store_for(state).resolve(token).id == "ops@anthovai.com"


def test_the_explanation_goes_to_stderr_so_stdout_stays_pipeable(state, capsys):
    run(state, "token", "mint", "ops@anthovai.com", "--role", "operator")

    captured = capsys.readouterr()
    assert "shown once" in captured.err
    assert "handle for revocation" in captured.err
    assert captured.out.strip() not in captured.err  # the token is never echoed twice


def test_mint_defaults_to_a_worker_with_api_scope(state, capsys):
    run(state, "token", "mint", "operations-worker")

    principal = store_for(state).resolve(capsys.readouterr().out.strip())
    assert principal.role is Role.WORKER
    assert principal.scopes == frozenset({"api"})
    assert principal.may_approve is False


def test_scopes_are_repeatable(state, capsys):
    run(state, "token", "mint", "bot", "--scope", "api", "--scope", "board")

    principal = store_for(state).resolve(capsys.readouterr().out.strip())
    assert principal.scopes == frozenset({"api", "board"})


def test_a_ttl_is_recorded(state, capsys):
    run(state, "token", "mint", "nightly", "--role", "service", "--ttl", "24h")

    entry = store_for(state).entries()[0]
    assert entry["expires_ts"] is not None


def test_an_invalid_ttl_fails_without_minting(state, capsys):
    assert run(state, "token", "mint", "nightly", "--ttl", "soon") == 1

    assert "could not read a duration" in capsys.readouterr().err
    assert store_for(state).entries() == []


def test_a_refused_combination_reports_and_mints_nothing(state, capsys):
    assert run(state, "token", "mint", "ops", "--role", "operator", "--scope", "admin") == 1

    assert "admin scope" in capsys.readouterr().err
    assert store_for(state).entries() == []


def test_the_registry_the_cli_creates_is_private(state, capsys):
    run(state, "token", "mint", "ops@anthovai.com")

    assert_private_to_current_user(state / "principals.json")


# -- list --------------------------------------------------------------------------


def test_list_shows_each_credential_with_its_handle(state, capsys):
    run(state, "token", "mint", "ops@anthovai.com", "--role", "operator", "--label", "laptop")
    capsys.readouterr()

    assert run(state, "token", "list") == 0

    out = capsys.readouterr().out
    assert "ops@anthovai.com" in out
    assert "operator" in out
    assert "(laptop)" in out
    assert "no expiry" in out


def test_list_json_is_machine_readable_and_carries_no_digest(state, capsys):
    run(state, "token", "mint", "ops@anthovai.com")
    capsys.readouterr()

    run(state, "token", "list", "--json")

    entries = json.loads(capsys.readouterr().out)
    assert entries[0]["principal"] == "ops@anthovai.com"
    assert not any("digest" in key or len(str(value)) == 64 for key, value in entries[0].items())


def test_an_empty_registry_says_so_on_stderr(state, capsys):
    assert run(state, "token", "list") == 0

    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no credentials" in captured.err


def test_an_expired_credential_is_flagged_in_the_listing(state, capsys):
    store_for(state).mint("nightly", Role.SERVICE.value, ttl_seconds=1)
    import time

    time.sleep(1.1)
    run(state, "token", "list")

    assert "EXPIRED" in capsys.readouterr().out


# -- revoke and purge --------------------------------------------------------------


def test_revoke_takes_the_handle_from_the_listing(state, capsys):
    run(state, "token", "mint", "ops@anthovai.com")
    token = capsys.readouterr().out.strip()

    assert run(state, "token", "revoke", token[:12]) == 0
    assert store_for(state).resolve(token) is None


def test_revoking_nothing_is_a_failure_not_a_quiet_success(state, capsys):
    assert run(state, "token", "revoke", "anv_nosuchone") == 1

    assert "revoked 0" in capsys.readouterr().err


def test_purge_drops_only_the_expired(state, capsys):
    store = store_for(state)
    store.mint("nightly", Role.SERVICE.value, ttl_seconds=1)
    live = store.mint("founder", Role.OWNER.value)
    import time

    time.sleep(1.1)

    assert run(state, "token", "purge") == 0
    assert "purged 1" in capsys.readouterr().err
    assert store.resolve(live) is not None


# -- duration parsing ---------------------------------------------------------------


@pytest.mark.parametrize(
    "raw,seconds",
    [("", None), ("900", 900), ("30s", 30), ("30m", 1800), ("24h", 86400), ("90d", 7776000)],
)
def test_durations_read_the_way_they_are_written(raw, seconds):
    assert parse_ttl(raw) == seconds


@pytest.mark.parametrize("raw", ["soon", "-5m", "0", "m"])
def test_a_duration_that_makes_no_sense_is_refused(raw):
    with pytest.raises(ValueError):
        parse_ttl(raw)
