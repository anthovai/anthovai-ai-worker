"""P2 item 5 — only the right roles may turn the approval gate down."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coworker.identity import (
    MODE_AUTO_APPROVE,
    MODE_BYPASS_APPROVALS,
    Principal,
    Role,
    is_privileged_mode,
    may_use_mode,
    mode_refusal,
)
from coworker.permissions import Mode
from coworker.server import SessionManager, create_app

LEGACY = "f" * 64


def who(role: Role) -> Principal:
    return Principal(id=f"{role.value}@anthovai.com", role=role)


# -- the policy ---------------------------------------------------------------------


@pytest.mark.parametrize("mode", [MODE_BYPASS_APPROVALS, MODE_AUTO_APPROVE])
def test_the_two_gate_weakening_modes_are_privileged(mode):
    assert is_privileged_mode(mode) is True


@pytest.mark.parametrize("mode", ["discuss", "plan", "interactive", "custom"])
def test_every_other_mode_is_open_to_anyone(mode):
    assert is_privileged_mode(mode) is False
    assert may_use_mode(who(Role.SERVICE), mode) is True


def test_only_an_owner_may_switch_approvals_off():
    assert may_use_mode(who(Role.OWNER), MODE_BYPASS_APPROVALS) is True
    for role in (Role.OPERATOR, Role.WORKER, Role.SERVICE):
        assert may_use_mode(who(role), MODE_BYPASS_APPROVALS) is False, role


def test_the_roles_that_answer_approvals_may_enable_auto_approve():
    assert may_use_mode(who(Role.OWNER), MODE_AUTO_APPROVE) is True
    assert may_use_mode(who(Role.OPERATOR), MODE_AUTO_APPROVE) is True
    assert may_use_mode(who(Role.WORKER), MODE_AUTO_APPROVE) is False
    assert may_use_mode(who(Role.SERVICE), MODE_AUTO_APPROVE) is False


def test_a_worker_can_never_raise_its_own_autonomy():
    """The case the whole item exists for: a credential minted for an agent must not
    be able to remove the human from its own loop."""
    worker = who(Role.WORKER)

    assert may_use_mode(worker, MODE_BYPASS_APPROVALS) is False
    assert may_use_mode(worker, MODE_AUTO_APPROVE) is False


def test_an_unidentified_caller_is_allowed_because_that_is_local_dev_only():
    """None happens only when the server runs with no token at all, where every
    caller is already the machine's owner. Refusing would break that flow without
    protecting anything."""
    assert may_use_mode(None, MODE_BYPASS_APPROVALS) is True


def test_the_legacy_spelling_normalises_before_the_check():
    assert Mode("auto").value == MODE_BYPASS_APPROVALS
    assert may_use_mode(who(Role.WORKER), Mode("auto").value) is False


# -- the refusal message ------------------------------------------------------------


def test_a_refusal_says_what_is_needed_and_what_this_session_is():
    reason = mode_refusal(who(Role.WORKER), MODE_BYPASS_APPROVALS)

    assert "bypass-approvals" in reason
    assert "owner" in reason
    assert "worker" in reason


def test_an_allowed_switch_has_no_refusal_text():
    assert mode_refusal(who(Role.OWNER), MODE_BYPASS_APPROVALS) == ""
    assert mode_refusal(who(Role.SERVICE), "interactive") == ""


# -- over the socket ----------------------------------------------------------------


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setenv("COWORKER_STATE_DIR", str(tmp_path / "state"))
    return SessionManager(workspace=tmp_path)


@pytest.fixture
def client(manager, monkeypatch):
    monkeypatch.setenv("COWORKER_API_TOKEN", LEGACY)
    return TestClient(create_app(manager))


def _set_mode(client, token, session_id, mode):
    with client.websocket_connect(
        f"/ws/session/{session_id}?agent=cowork", subprotocols=["openworker", token]
    ) as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type": "set_mode", "mode": mode})
        return ws.receive_json()


def test_a_worker_credential_is_refused_over_the_socket(manager, client):
    token = manager.principal_tokens.mint("operations-worker", Role.WORKER.value)

    frame = _set_mode(client, token, "s-worker", MODE_BYPASS_APPROVALS)

    assert frame["type"] == "mode_notice"
    assert frame["data"]["title"] == "Mode not changed."
    assert "owner" in frame["data"]["text"]


def test_the_refusal_is_audited_under_the_principal_that_tried(manager, client):
    token = manager.principal_tokens.mint("operations-worker", Role.WORKER.value)

    _set_mode(client, token, "s-audit", MODE_BYPASS_APPROVALS)

    rows = manager.audit_store.list(session_id="s-audit")
    refusals = [row for row in rows if row["stage"] == "mode_refused"]
    assert len(refusals) == 1
    assert refusals[0]["principal"] == "operations-worker"
    assert refusals[0]["principal_role"] == "worker"
    assert refusals[0]["status"] == "refused"


def test_an_owner_credential_switches_the_mode(manager, client):
    token = manager.principal_tokens.mint("founder", Role.OWNER.value)

    frame = _set_mode(client, token, "s-owner", MODE_BYPASS_APPROVALS)

    assert frame["type"] != "mode_notice" or frame["data"].get("title") != "Mode not changed."
    engine = manager.get_engine("s-owner")
    assert engine.permissions.mode is Mode.BYPASS_APPROVALS


def test_the_legacy_desktop_credential_still_switches_the_mode(manager, client):
    """The desktop app holds COWORKER_API_TOKEN and resolves to an owner, so the
    existing GUI keeps working exactly as it did."""
    frame = _set_mode(client, LEGACY, "s-legacy", MODE_BYPASS_APPROVALS)

    assert frame["type"] != "mode_notice" or frame["data"].get("title") != "Mode not changed."
    assert manager.get_engine("s-legacy").permissions.mode is Mode.BYPASS_APPROVALS


def test_an_operator_may_reach_auto_approve_but_not_bypass(manager, client):
    token = manager.principal_tokens.mint("ops@anthovai.com", Role.OPERATOR.value)

    _set_mode(client, token, "s-ops", MODE_AUTO_APPROVE)
    assert manager.get_engine("s-ops").permissions.mode is Mode.AUTO_APPROVE

    frame = _set_mode(client, token, "s-ops", MODE_BYPASS_APPROVALS)
    assert frame["data"]["title"] == "Mode not changed."
    assert manager.get_engine("s-ops").permissions.mode is Mode.AUTO_APPROVE


def test_an_unprivileged_mode_is_never_blocked(manager, client):
    token = manager.principal_tokens.mint("operations-worker", Role.WORKER.value)

    _set_mode(client, token, "s-plan", "plan")

    assert manager.get_engine("s-plan").permissions.mode is Mode.PLAN
