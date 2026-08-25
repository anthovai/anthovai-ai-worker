"""P2 item 4 — an audit row says who is answerable, not just which session ran."""

from __future__ import annotations

import sqlite3

import pytest

from coworker.audit import UNATTRIBUTED, AuditStore
from coworker.identity import Role


@pytest.fixture
def store(tmp_path):
    audit = AuditStore(tmp_path / "audit.db")
    yield audit
    audit.close()


def _event(**overrides):
    event = {
        "session_id": "sess-1",
        "agent": "operations-worker",
        "workspace": "/work",
        "tool": "shell",
        "stage": "tool_result",
        "status": "ok",
        "arguments": {"command": "ls"},
    }
    event.update(overrides)
    return event


def test_a_row_names_the_principal_that_authorised_it(store):
    store.append(
        _event(principal="ops@anthovai.com", principal_role=Role.OPERATOR.value)
    )

    row = store.list()[0]
    assert row["principal"] == "ops@anthovai.com"
    assert row["principal_role"] == "operator"


def test_a_row_with_no_principal_reads_as_unattributed_never_blank(store):
    store.append(_event())

    row = store.list()[0]
    assert row["principal"] == UNATTRIBUTED
    assert row["principal"] != ""


def test_an_empty_principal_is_treated_as_unattributed(store):
    store.append(_event(principal="", principal_role=""))

    assert store.list()[0]["principal"] == UNATTRIBUTED


def test_rows_can_be_listed_by_principal(store):
    store.append(_event(principal="ops@anthovai.com", tool="shell"))
    store.append(_event(principal="founder", tool="write_file"))
    store.append(_event(principal="ops@anthovai.com", tool="read_file"))

    mine = store.list(principal="ops@anthovai.com")

    assert len(mine) == 2
    assert {row["tool"] for row in mine} == {"shell", "read_file"}


def test_the_unattributed_rows_are_findable_as_a_group(store):
    store.append(_event(principal="ops@anthovai.com"))
    store.append(_event())
    store.append(_event())

    gaps = store.list(principal=UNATTRIBUTED)

    assert len(gaps) == 2


def test_principal_narrows_alongside_the_existing_filters(store):
    store.append(_event(principal="ops@anthovai.com", session_id="a", tool="shell"))
    store.append(_event(principal="ops@anthovai.com", session_id="b", tool="shell"))

    rows = store.list(principal="ops@anthovai.com", session_id="b")

    assert len(rows) == 1
    assert rows[0]["session_id"] == "b"


def test_an_existing_database_gains_the_columns_without_losing_its_rows(tmp_path):
    """The migration path a deployed box takes: a pre-P2 audit.db keeps its history
    and every old row reads as unattributed rather than failing to load."""
    path = tmp_path / "legacy.db"
    legacy = sqlite3.connect(path)
    legacy.execute(
        """
        CREATE TABLE audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
            session_id TEXT, agent TEXT, workspace TEXT, connector TEXT,
            tool TEXT, stage TEXT, status TEXT, approval TEXT, args TEXT,
            result_preview TEXT, reason TEXT, resource TEXT
        )
        """
    )
    legacy.execute(
        "INSERT INTO audit_events (session_id, tool, args) VALUES ('old', 'shell', '{}')"
    )
    legacy.commit()
    legacy.close()

    store = AuditStore(path)
    try:
        store.append(_event(principal="ops@anthovai.com"))
        rows = store.list()

        assert len(rows) == 2
        old = [row for row in rows if row["session_id"] == "old"][0]
        assert old["principal"] == UNATTRIBUTED
        assert old["tool"] == "shell"
    finally:
        store.close()


def test_reopening_a_migrated_database_is_a_no_op(tmp_path):
    path = tmp_path / "audit.db"
    first = AuditStore(path)
    first.append(_event(principal="founder"))
    first.close()

    second = AuditStore(path)
    try:
        assert second.list()[0]["principal"] == "founder"
    finally:
        second.close()
