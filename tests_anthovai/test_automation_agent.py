"""An automation is a standing job FOR a worker — the create API must honor which one.

Upstream's GUI create path hardcoded agent="cowork", which made every scheduled job
run as the generic coworker no matter which worker the founder meant. That defeats
the roster: a Client Worker job scheduled nightly would run without the Client
Worker's FAQ discipline or its approval boundaries.
"""

from __future__ import annotations

import pytest

from coworker.server import SessionManager


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setenv("COWORKER_STATE_DIR", str(tmp_path / "state"))
    return SessionManager(workspace=tmp_path)


def make(manager, **over):
    payload = {
        "title": "nightly brief",
        "instructions": "write the brief",
        "cron": "0 8 * * 1-5",
        "timezone": "Asia/Bangkok",
    }
    payload.update(over)
    return manager.create_automation(payload)


def test_an_automation_binds_to_the_worker_it_was_created_for(manager):
    res = make(manager, agent="anthovai-operations")

    assert res["ok"] is True
    assert res["task"]["agent"] == "anthovai-operations"


def test_omitting_the_agent_keeps_upstreams_default(manager):
    res = make(manager)

    assert res["ok"] is True
    assert res["task"]["agent"] == "cowork"


def test_an_unknown_agent_falls_back_rather_than_erroring(manager):
    res = make(manager, agent="no-such-worker")

    assert res["ok"] is True
    assert res["task"]["agent"] == "cowork"


def test_a_worker_that_declares_no_scheduling_is_refused_not_rebound(manager):
    """Red Team's manifest says scheduling: false — it reviews what it is handed and
    never runs unattended. Silently rebinding its job to another worker would run the
    wrong policy at 8am with nobody watching; the create must fail loudly instead."""
    res = make(manager, agent="anthovai-redteam")

    assert res["ok"] is False
    assert "schedule" in res["error"]
    # …and nothing was saved.
    assert manager.list_automations()["tasks"] == []


def test_every_scheduled_capable_worker_can_carry_a_job(manager):
    for agent in ("anthovai-operations", "anthovai-client", "anthovai-strategy"):
        res = make(manager, agent=agent, title=f"job for {agent}")
        assert res["ok"] is True, (agent, res)
        assert res["task"]["agent"] == agent

    listed = {t["title"]: t["agent"] for t in manager.list_automations()["tasks"]}
    assert listed == {
        "job for anthovai-operations": "anthovai-operations",
        "job for anthovai-client": "anthovai-client",
        "job for anthovai-strategy": "anthovai-strategy",
    }
