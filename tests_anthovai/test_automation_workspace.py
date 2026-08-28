"""Automations and the company workspace — a department job must read the shared
company-data folder, not a per-task scratch dir that is empty forever."""

from __future__ import annotations

from pathlib import Path

import pytest

from coworker.server import SessionManager


@pytest.fixture
def manager(tmp_path, monkeypatch):
    monkeypatch.setenv("COWORKER_STATE_DIR", str(tmp_path / "state"))
    return SessionManager(workspace=tmp_path)


def _create(manager, **overrides):
    payload = {
        "title": "Sales: morning lead & follow-up sweep",
        "instructions": "Review the pipeline. End with a summary.",
        "agent": "anthovai-client",
        "cron": "0 9 * * 1-5",
    }
    payload.update(overrides)
    return manager.create_automation(payload)


def test_company_binds_to_the_shared_folder_and_scaffolds_it(manager, tmp_path):
    res = _create(manager, workspace="company")

    assert res["ok"], res
    ws = Path(res["task"]["workspace"])
    assert ws == (tmp_path / "workspace").resolve()
    # First use scaffolds the skeleton the job's instructions reference.
    assert (ws / "pipeline.md").exists()
    assert (ws / "faq.md").exists()


def test_company_never_overwrites_existing_data(manager, tmp_path):
    company = tmp_path / "workspace"
    company.mkdir()
    (company / "pipeline.md").write_text("real leads", encoding="utf-8")

    res = _create(manager, workspace="company")

    assert res["ok"], res
    assert (company / "pipeline.md").read_text(encoding="utf-8") == "real leads"


def test_an_explicit_directory_binds_verbatim(manager, tmp_path):
    other = tmp_path / "elsewhere"
    other.mkdir()

    res = _create(manager, workspace=str(other))

    assert res["ok"], res
    assert Path(res["task"]["workspace"]) == other.resolve()


def test_a_missing_directory_is_refused_not_silently_scratched(manager, tmp_path):
    res = _create(manager, workspace=str(tmp_path / "nope"))

    assert res["ok"] is False
    assert "workspace not found" in res["error"]


def test_no_workspace_keeps_upstreams_scratch_behavior(manager):
    res = _create(manager)

    assert res["ok"], res
    assert manager.is_temp_workspace(res["task"]["workspace"])


def test_update_rebinds_an_existing_job_to_the_company_folder(manager, tmp_path):
    task_id = _create(manager)["task"]["id"]

    res = manager.update_automation(task_id, {"workspace": "company"})

    assert res["ok"], res
    assert Path(res["task"]["workspace"]) == (tmp_path / "workspace").resolve()


def test_update_with_a_bogus_path_changes_nothing(manager, tmp_path):
    created = _create(manager)["task"]
    before = created["workspace"]

    res = manager.update_automation(created["id"], {"workspace": str(tmp_path / "nope")})

    assert res["ok"] is False
    after = next(t for t in manager.list_automations()["tasks"] if t["id"] == created["id"])
    assert after["workspace"] == before
