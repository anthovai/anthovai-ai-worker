"""The company workspace scaffold and faq.md management — the files every
standing job reads, and the one file whose format gates auto-send."""

from __future__ import annotations

import pytest

from coworker.company_workspace import (
    SCAFFOLD,
    add_faq,
    init_workspace,
    list_faq,
    parse_faq,
    remove_faq,
)
from coworker.identity.cli import main as cli_main


@pytest.fixture
def ws(tmp_path):
    init_workspace(tmp_path)
    return tmp_path


# -- scaffold ------------------------------------------------------------------


def test_init_creates_every_department_file(tmp_path):
    created, skipped = init_workspace(tmp_path)

    assert sorted(created) == sorted(SCAFFOLD)
    assert skipped == []
    for rel in SCAFFOLD:
        assert (tmp_path / rel).exists(), rel


def test_every_standing_job_data_file_is_in_the_scaffold():
    """The 9 jobs' instructions name their data sources — each must have a home."""
    for rel in (
        "faq.md",          # Client: auto-send gate
        "pipeline.md",     # Sales sweeps + Strategy report
        "clients.md",      # communication & follow-up sweep
        "operations.md",   # daily operations brief
        "projects.md",     # delivery state, bug context
        "content-calendar.md",  # weekly content plan
        "hiring.md",       # applicant screening sweep
        "bugs.md",         # bug report triage
        "finance.md",      # receivables & deadline check
    ):
        assert rel in SCAFFOLD, rel


def test_reinit_never_overwrites_the_founders_data(ws):
    """A re-run after real use must be a no-op: an existing file is data."""
    pipeline = ws / "pipeline.md"
    pipeline.write_text("real leads live here", encoding="utf-8")

    created, skipped = init_workspace(ws)

    assert created == []
    assert sorted(skipped) == sorted(SCAFFOLD)
    assert pipeline.read_text(encoding="utf-8") == "real leads live here"


# -- faq.md --------------------------------------------------------------------


def test_the_template_example_is_not_an_approved_entry(ws):
    """The scaffold ships a format example inside an HTML comment. Zero entries
    must parse — an example that auto-sends would be a forged approval."""
    assert list_faq(ws) == []


def test_add_then_list_round_trips(ws):
    add_faq(ws, "ราคาเว็บไซต์เริ่มต้นเท่าไหร่", "เริ่มต้น 30,000 บาท ขึ้นกับขอบเขตงานครับ")
    add_faq(ws, "ใช้เวลาทำนานแค่ไหน", "โดยทั่วไป 4–6 สัปดาห์หลังยืนยันขอบเขต")

    entries = list_faq(ws)

    assert [e.question for e in entries] == [
        "ราคาเว็บไซต์เริ่มต้นเท่าไหร่",
        "ใช้เวลาทำนานแค่ไหน",
    ]
    assert entries[0].answer == "เริ่มต้น 30,000 บาท ขึ้นกับขอบเขตงานครับ"


def test_a_duplicate_question_is_refused(ws):
    add_faq(ws, "เวลาทำการ", "จ–ศ 9:00–18:00")

    with pytest.raises(ValueError, match="already approved"):
        add_faq(ws, "เวลาทำการ", "ตลอด 24 ชั่วโมง")


def test_an_empty_half_is_refused(ws):
    with pytest.raises(ValueError):
        add_faq(ws, "  ", "answer")
    with pytest.raises(ValueError):
        add_faq(ws, "question", "")


def test_remove_takes_out_only_the_named_entry_and_keeps_the_header(ws):
    add_faq(ws, "คำถามหนึ่ง", "คำตอบหนึ่ง")
    add_faq(ws, "คำถามสอง", "คำตอบสอง")

    victim = remove_faq(ws, 1)

    assert victim.question == "คำถามหนึ่ง"
    survivors = list_faq(ws)
    assert [e.question for e in survivors] == ["คำถามสอง"]
    text = (ws / "faq.md").read_text(encoding="utf-8")
    # The rules header and the comment example survive the rebuild.
    assert text.startswith("# FAQ ที่อนุมัติแล้ว")
    assert "<!-- ตัวอย่าง format" in text


def test_remove_out_of_range_is_an_error_not_a_silent_noop(ws):
    add_faq(ws, "q", "a")

    with pytest.raises(ValueError, match="no entry #5"):
        remove_faq(ws, 5)


def test_faq_before_init_names_the_fix(tmp_path):
    with pytest.raises(FileNotFoundError, match="workspace init"):
        list_faq(tmp_path)


def test_parse_ignores_comments_but_reads_multiline_answers():
    text = (
        "# header\n"
        "<!--\n## Q: commented out\nA: never approved\n-->\n"
        "## Q: real question\n"
        "A: line one\nline two\n"
    )

    entries = parse_faq(text)

    assert len(entries) == 1
    assert entries[0].question == "real question"
    assert entries[0].answer == "line one\nline two"


# -- the CLI wires it all up ---------------------------------------------------


def test_cli_workspace_init_and_faq_flow(tmp_path, capsys):
    ws = str(tmp_path / "company")

    assert cli_main(["workspace", "init", "--workspace", ws]) == 0
    assert cli_main(["faq", "add", "เวลาทำการ", "จ–ศ 9:00–18:00", "--workspace", ws]) == 0
    assert cli_main(["faq", "list", "--workspace", ws]) == 0

    out = capsys.readouterr().out
    assert "1. Q: เวลาทำการ" in out

    assert cli_main(["faq", "remove", "1", "--workspace", ws]) == 0
    assert cli_main(["faq", "add", "", "", "--workspace", ws]) == 1
