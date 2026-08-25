"""P2 item 3 — the identity that opened the socket reaches the audit row."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coworker.audit import UNATTRIBUTED
from coworker.identity import Principal, Role
from coworker.server import SessionManager, create_app

LEGACY = "e" * 64


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setenv("COWORKER_STATE_DIR", str(tmp_path / "state"))
    return SessionManager(workspace=tmp_path)


@pytest.fixture
def client(manager, monkeypatch):
    monkeypatch.setenv("COWORKER_API_TOKEN", LEGACY)
    return TestClient(create_app(manager))


def _event(**overrides):
    event = {"session_id": "s1", "tool": "read_file", "stage": "tool_finished", "status": "ok"}
    event.update(overrides)
    return event


# -- the binding itself -------------------------------------------------------------


def test_a_session_starts_with_nobody_bound(manager):
    assert manager.principal_for("s1") is None


def test_binding_names_the_driver_of_a_session(manager):
    principal = Principal(id="ops@anthovai.com", role=Role.OPERATOR)

    manager.bind_principal("s1", principal)

    assert manager.principal_for("s1") is principal


def test_binding_nobody_clears_rather_than_keeping_the_last_holder(manager):
    manager.bind_principal("s1", Principal(id="ops@anthovai.com", role=Role.OPERATOR))

    manager.bind_principal("s1", None)

    assert manager.principal_for("s1") is None


def test_sessions_do_not_share_a_principal(manager):
    manager.bind_principal("s1", Principal(id="ops@anthovai.com", role=Role.OPERATOR))
    manager.bind_principal("s2", Principal(id="founder", role=Role.OWNER))

    assert manager.principal_for("s1").id == "ops@anthovai.com"
    assert manager.principal_for("s2").id == "founder"


# -- stamping -----------------------------------------------------------------------


def test_the_sink_stamps_the_bound_principal_onto_every_event(manager):
    manager.bind_principal("s1", Principal(id="ops@anthovai.com", role=Role.OPERATOR))

    manager._audit_sink_for("s1")(_event())

    row = manager.audit_store.list()[0]
    assert row["principal"] == "ops@anthovai.com"
    assert row["principal_role"] == "operator"


def test_an_unbound_session_still_writes_but_reads_as_unattributed(manager):
    manager._audit_sink_for("s1")(_event())

    assert manager.audit_store.list()[0]["principal"] == UNATTRIBUTED


def test_the_principal_is_read_at_write_time_not_when_the_engine_was_built(manager):
    """The sink is created once per engine and sessions outlive a socket. Binding
    after the sink exists must still land, or a reconnect would audit under the
    identity that happened to be first."""
    sink = manager._audit_sink_for("s1")

    manager.bind_principal("s1", Principal(id="ops@anthovai.com", role=Role.OPERATOR))
    sink(_event())

    assert manager.audit_store.list()[0]["principal"] == "ops@anthovai.com"


def test_a_reconnect_under_a_different_credential_re_attributes(manager):
    sink = manager._audit_sink_for("s1")
    manager.bind_principal("s1", Principal(id="ops@anthovai.com", role=Role.OPERATOR))
    sink(_event(tool="read_file"))

    manager.bind_principal("s1", Principal(id="founder", role=Role.OWNER))
    sink(_event(tool="write_file"))

    by_tool = {row["tool"]: row["principal"] for row in manager.audit_store.list()}
    assert by_tool == {"read_file": "ops@anthovai.com", "write_file": "founder"}


def test_an_event_that_already_names_a_principal_is_not_overwritten(manager):
    manager.bind_principal("s1", Principal(id="ops@anthovai.com", role=Role.OPERATOR))

    manager._audit_sink_for("s1")(_event(principal="nightly-job"))

    assert manager.audit_store.list()[0]["principal"] == "nightly-job"


def test_the_sink_does_not_mutate_the_event_the_engine_handed_it(manager):
    manager.bind_principal("s1", Principal(id="ops@anthovai.com", role=Role.OPERATOR))
    event = _event()

    manager._audit_sink_for("s1")(event)

    assert "principal" not in event


# -- the socket ---------------------------------------------------------------------


def test_opening_a_session_socket_binds_the_credential_holder(manager, client):
    token = manager.principal_tokens.mint("ops@anthovai.com", Role.OPERATOR.value)

    with client.websocket_connect(
        "/ws/session/bound?agent=cowork", subprotocols=["openworker", token]
    ) as ws:
        assert ws.receive_json()["type"] == "ready"

    principal = manager.principal_for("bound")
    assert principal is not None
    assert principal.id == "ops@anthovai.com"
    assert principal.role is Role.OPERATOR


def test_the_legacy_credential_binds_the_compat_principal(manager, client):
    with client.websocket_connect(
        "/ws/session/legacy?agent=cowork", subprotocols=["openworker", LEGACY]
    ) as ws:
        assert ws.receive_json()["type"] == "ready"

    assert manager.principal_for("legacy").id == "local-sidecar"


def test_a_socket_that_never_authenticates_binds_nobody(manager, client):
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/session/nope?agent=cowork") as ws:
            ws.receive_json()

    assert manager.principal_for("nope") is None
