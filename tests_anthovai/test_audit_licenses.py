"""The license classifier behind `anthovai/audit_licenses.py` — the part that must
not wave a copyleft license through on the strength of its permissive half."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "anthovai"))

from audit_licenses import audit, classify  # noqa: E402


@pytest.mark.parametrize(
    "text",
    ["MIT", "BSD-3-Clause", "Apache Software License", "MIT License; OSI Approved", "ISC"],
)
def test_permissive_passes(text):
    assert classify(text) == "permissive"


@pytest.mark.parametrize(
    "text",
    [
        "GPL-3.0-only",
        "GNU Lesser General Public License v3 (LGPLv3)",
        "Mozilla Public License 2.0 (MPL 2.0)",
        # The trap: a dual expression must be flagged, not passed on its MIT half.
        "MIT AND GPL-2.0-or-later",
    ],
)
def test_copyleft_is_flagged_even_inside_a_dual_expression(text):
    assert classify(text) == "copyleft"


def test_missing_metadata_is_unknown_not_silently_permissive():
    assert classify("") == "unknown"
    assert classify("Proprietary") == "unknown"


def test_audit_walks_the_real_venv_and_dedupes():
    rows = audit()

    assert len(rows) > 20  # a real venv, not an empty stub
    names = [r["name"].lower() for r in rows]
    assert len(names) == len(set(names))
    assert all(r["verdict"] in {"permissive", "copyleft", "unknown"} for r in rows)
