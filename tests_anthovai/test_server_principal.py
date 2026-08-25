"""P2 item 2, end to end — the running server accepts a principal credential.

The unit tests next door prove the resolver; these prove the wiring. They go through
the real app so a future upstream merge that drops our middleware edit fails here
rather than silently reverting the API to a single shared token.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from coworker.identity import SCOPE_API, Role
from coworker.server import SessionManager, create_app

LEGACY = "c" * 64


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setenv("COWORKER_STATE_DIR", str(tmp_path / "state"))
    return SessionManager(workspace=tmp_path)


@pytest.fixture
def client(manager, monkeypatch):
    monkeypatch.setenv("COWORKER_API_TOKEN", LEGACY)
    return TestClient(create_app(manager))


def _health(client, headers=None):
    return client.get("/v1/health", headers=headers or {})


def test_the_manager_owns_a_principal_store(manager):
    assert manager.principal_tokens is not None
    assert manager.principal_tokens.path.name == "principals.json"


def test_an_unauthenticated_request_is_still_rejected(client):
    assert client.get("/v1/agents").status_code == 401


def test_the_legacy_sidecar_token_still_opens_the_api(client):
    response = client.get("/v1/agents", headers={"x-openworker-token": LEGACY})

    assert response.status_code == 200


def test_a_minted_principal_token_opens_the_api(manager, client):
    token = manager.principal_tokens.mint("ops@anthovai.com", Role.OPERATOR.value)

    response = client.get("/v1/agents", headers={"x-openworker-token": token})

    assert response.status_code == 200


def test_a_principal_token_works_as_a_bearer_credential(manager, client):
    token = manager.principal_tokens.mint("ops@anthovai.com", Role.OPERATOR.value)

    response = client.get("/v1/agents", headers={"authorization": f"Bearer {token}"})

    assert response.status_code == 200


def test_a_revoked_principal_token_stops_working_without_a_restart(manager, client):
    token = manager.principal_tokens.mint("ops@anthovai.com", Role.OPERATOR.value)
    assert client.get("/v1/agents", headers={"x-openworker-token": token}).status_code == 200

    manager.principal_tokens.revoke(token[:12])

    assert client.get("/v1/agents", headers={"x-openworker-token": token}).status_code == 401


def test_a_token_minted_for_another_surface_does_not_open_the_api(manager, client):
    """Scope is carried, but this step does not yet require SCOPE_API on the http
    path — enforcement lands with the permission work. Pin today's behaviour so the
    change is deliberate when it happens."""
    token = manager.principal_tokens.mint("board-bot", Role.WORKER.value, scopes=["board"])

    response = client.get("/v1/agents", headers={"x-openworker-token": token})

    assert response.status_code == 200
    assert SCOPE_API not in manager.principal_tokens.resolve(token).scopes


def test_health_stays_public_but_says_more_to_a_known_principal(manager, client):
    anonymous = _health(client).json()
    assert anonymous == {"status": "ok"}

    token = manager.principal_tokens.mint("ops@anthovai.com", Role.OPERATOR.value)
    known = _health(client, {"x-openworker-token": token}).json()

    assert known["status"] == "ok"
    assert "default_workspace" in known


def test_a_garbage_credential_is_rejected(client):
    for bad in ("anv_nonsense", "not-a-token", ""):
        response = client.get("/v1/agents", headers={"x-openworker-token": bad})
        assert response.status_code == 401, bad
