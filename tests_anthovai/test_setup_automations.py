"""The standing-job roster installer — every department gets its scheduled job,
installed OFF, bound to the right worker, idempotently."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "anthovai"))

from setup_automations import DEFAULT_JOBS, install, remove  # noqa: E402

from coworker.server import SessionManager  # noqa: E402


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setenv("COWORKER_STATE_DIR", str(tmp_path / "state"))
    return SessionManager(workspace=tmp_path)


def tasks(manager):
    return manager.list_automations()["tasks"]


def test_every_named_department_has_a_job():
    agents = {job["agent"] for job in DEFAULT_JOBS}
    # ฝ่ายขาย, แอดมิน, การตลาด, ฝ่ายบุคคล, ผู้พัฒนา(บั๊ก), บัญชี — plus strategy.
    assert agents == {
        "anthovai-client",
        "anthovai-operations",
        "anthovai-marketing",
        "anthovai-hr",
        "anthovai-support",
        "anthovai-finance",
        "anthovai-strategy",
    }


def test_no_job_targets_a_worker_that_refuses_scheduling():
    assert not any(job["agent"] == "anthovai-redteam" for job in DEFAULT_JOBS)


def test_install_creates_every_job_disabled_and_bound(manager):
    actions = install(manager, DEFAULT_JOBS)

    assert all(a.startswith("installed (disabled):") for a in actions), actions
    installed = tasks(manager)
    assert len(installed) == len(DEFAULT_JOBS)
    for task in installed:
        assert task["enabled"] is False, f"{task['title']} was installed ARMED"
        # A disabled job has no next_run by design — the store only schedules armed
        # tasks. What must survive is the cron, so enabling later just works.
        assert task["next_run"] is None
    by_title = {t["title"]: t for t in installed}
    for job in DEFAULT_JOBS:
        assert by_title[job["title"]]["agent"] == job["agent"]

    # Flipping one on computes its next run from the retained schedule.
    first = installed[0]
    manager.update_automation(first["id"], {"enabled": True})
    armed = next(t for t in tasks(manager) if t["id"] == first["id"])
    assert armed["enabled"] is True and armed["next_run"]


def test_reinstall_is_idempotent(manager):
    install(manager, DEFAULT_JOBS)

    actions = install(manager, DEFAULT_JOBS)

    assert all(a.startswith("skip (exists):") for a in actions)
    assert len(tasks(manager)) == len(DEFAULT_JOBS)


def test_reinstall_fills_only_the_gap(manager):
    install(manager, DEFAULT_JOBS)
    victim = tasks(manager)[0]
    manager.delete_automation(victim["id"])

    actions = install(manager, DEFAULT_JOBS)

    installed = [a for a in actions if a.startswith("installed")]
    assert len(installed) == 1 and victim["title"] in installed[0]
    assert len(tasks(manager)) == len(DEFAULT_JOBS)


def test_remove_takes_out_only_our_jobs(manager):
    install(manager, DEFAULT_JOBS)
    manager.create_automation(
        {"title": "founder's own job", "instructions": "x", "cron": "0 6 * * *"}
    )

    remove(manager, DEFAULT_JOBS)

    remaining = tasks(manager)
    assert [t["title"] for t in remaining] == ["founder's own job"]


def test_instructions_end_with_a_human_readable_summary_requirement():
    """A scheduled run nobody reads is indistinguishable from no run — every job's
    instructions must tell the worker to end with a summary."""
    for job in DEFAULT_JOBS:
        assert "end with" in job["instructions"].lower(), job["title"]
