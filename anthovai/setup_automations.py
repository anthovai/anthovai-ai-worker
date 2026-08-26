"""Install the standing-job roster: one scheduled automation per department, DISABLED.

Every job is created switched off. They appear in the Automations surface with their
schedule retained (next-run stays empty until armed — the store only schedules
enabled tasks), so the founder sees the whole automated company at a glance and
nothing fires until a human flips each one on. That is deliberate: with
no connectors wired yet, an enabled job would burn a model call at 08:00 against an
empty scratch workspace and report nothing.

Run against the live state (the server picks changes up without a restart):

    python anthovai/setup_automations.py            # install all, disabled
    python anthovai/setup_automations.py --list     # show what would be installed
    python anthovai/setup_automations.py --remove   # remove previously installed jobs

Idempotent: jobs are matched by title, so re-running installs only what is missing.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

# One entry per department the founder named. Times are Asia/Bangkok; every
# instruction tells the worker to END with a summary a human can act on, because a
# scheduled run nobody reads is indistinguishable from no run at all.
TZ = "Asia/Bangkok"

DEFAULT_JOBS: list[dict] = [
    {
        "agent": "anthovai-client",  # ฝ่ายขาย
        "title": "Sales: morning lead & follow-up sweep",
        "cron": "0 9 * * 1-5",
        "instructions": (
            "Review the lead pipeline and inbound inquiries. Flag every lead with no "
            "activity for 3+ days with a suggested follow-up, draft replies for new "
            "inquiries per your FAQ rules, and end with a one-screen summary: new "
            "leads, stalled leads, drafts awaiting approval."
        ),
    },
    {
        "agent": "anthovai-client",  # ปิดการขาย
        "title": "Sales: afternoon deal-closing sweep",
        "cron": "0 15 * * 1-5",
        "instructions": (
            "Review every deal at proposal or negotiation stage. Draft the nudge for "
            "each deal awaiting the prospect's decision, prepare the quote or proposal "
            "for any deal that is ready for one, and flag deals past their expected "
            "close date with a recommended next move. All drafts are held for the "
            "founder's approval. End with the closing table: deal, stage, next move, "
            "draft status."
        ),
    },
    {
        "agent": "anthovai-client",  # คุยงาน / ตามงานลูกค้า
        "title": "Client: communication & follow-up sweep",
        "cron": "0 13 * * 1-5",
        "instructions": (
            "Sweep active client threads for anything unanswered. Draft a reply for "
            "every waiting message (confirmed FAQ matches may go out per your standing "
            "rules; everything else is held for approval), extract any commitment made "
            "— delivery dates, promised follow-ups — into the commitments list, and "
            "flag commitments coming due this week. End with the communication "
            "summary: threads answered, drafts held, commitments due."
        ),
    },
    {
        "agent": "anthovai-operations",  # แอดมิน
        "title": "Admin: daily operations brief",
        "cron": "0 8 * * 1-5",
        "instructions": (
            "Read the workspace's operational files (inbox log, task lists, project "
            "notes). Produce today's brief: what arrived, what is overdue, what "
            "needs a decision. Exceptions first, one line each; end with the single "
            "most urgent item."
        ),
    },
    {
        "agent": "anthovai-marketing",  # การตลาด
        "title": "Marketing: weekly content plan",
        "cron": "0 10 * * 1",
        "instructions": (
            "Review the content calendar and last week's performance data in the "
            "workspace. Draft next week's posts for each active channel (Facebook, "
            "Instagram, LINE, TikTok as applicable), flag calendar slots with no "
            "draft, and end with the list of drafts awaiting approval."
        ),
    },
    {
        "agent": "anthovai-hr",  # ฝ่ายบุคคล
        "title": "HR: applicant screening sweep",
        "cron": "0 9 * * 1-5",
        "instructions": (
            "Screen any new applications in the workspace against the open role's "
            "written requirements. For each: verdict (match / partial / no-match / "
            "unclear) with evidence, suggested interview questions for what the CV "
            "left unproven. Keep candidate personal data out of the summary. End "
            "with the shortlist and what awaits the founder's decision."
        ),
    },
    {
        "agent": "anthovai-support",  # ผู้พัฒนา — triage บั๊ก
        "title": "Support: bug report triage",
        "cron": "0 8,13 * * 1-5",
        "instructions": (
            "Sweep for new bug reports on delivered projects. For each: reproduce on "
            "paper, rate severity with one line of why, diagnose as far as the "
            "materials allow, and propose the concrete fix for the founder to apply. "
            "Draft (do not send) client acknowledgments. Critical reports go first "
            "and loud. End with the triage table: report, severity, status."
        ),
    },
    {
        "agent": "anthovai-finance",  # บัญชี
        "title": "Finance: receivables & deadline check",
        "cron": "0 9 * * 1",
        "instructions": (
            "Review invoices and receivables in the workspace. Flag anything newly "
            "overdue with a drafted (unsent) reminder, reconcile any disagreement "
            "between sources as a finding, and list upcoming Thai filing deadlines "
            "(ภ.พ.30, ภ.ง.ด.3/53) with what each needs prepared. End with the "
            "five-line money picture."
        ),
    },
    {
        "agent": "anthovai-strategy",  # แผน/กลยุทธ์
        "title": "Strategy: Friday pipeline & capacity report",
        "cron": "0 17 * * 5",
        "instructions": (
            "Read the week's pipeline, delivery, and finance data in the workspace. "
            "Report: pipeline value with source, capacity used vs ceiling, the one "
            "decision the founder should make next week, and the risk if it's wrong. "
            "Cite every number's file; if data is missing, name it instead of estimating. "
            "End with the decision line and its risk."
        ),
    },
]


def _manager(state_dir: str | None):
    import os

    if state_dir:
        os.environ["COWORKER_STATE_DIR"] = state_dir
    from coworker.server import SessionManager

    return SessionManager()


def install(manager, jobs: list[dict]) -> list[str]:
    """Create missing jobs (matched by title), disabled. Returns actions taken."""
    existing = {t["title"] for t in manager.list_automations()["tasks"]}
    actions = []
    for job in jobs:
        if job["title"] in existing:
            actions.append(f"skip (exists): {job['title']}")
            continue
        res = manager.create_automation(
            {
                "title": job["title"],
                "instructions": job["instructions"],
                "agent": job["agent"],
                "cron": job["cron"],
                "timezone": TZ,
            }
        )
        if not res.get("ok"):
            actions.append(f"FAILED: {job['title']} — {res.get('error')}")
            continue
        task_id = res["task"]["id"]
        # Installed off. The founder enables each one deliberately, when its data
        # source exists — an automation nobody armed must never fire.
        manager.update_automation(task_id, {"enabled": False})
        actions.append(f"installed (disabled): {job['title']} -> {job['agent']}")
    return actions


def remove(manager, jobs: list[dict]) -> list[str]:
    titles = {job["title"] for job in jobs}
    actions = []
    for task in manager.list_automations()["tasks"]:
        if task["title"] in titles:
            manager.delete_automation(task["id"])
            actions.append(f"removed: {task['title']}")
    return actions or ["nothing to remove"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Install the Anthovai standing-job roster (disabled).")
    parser.add_argument("--state-dir", default=None, help="state directory (default: the real one)")
    parser.add_argument("--list", action="store_true", help="show the roster without installing")
    parser.add_argument("--remove", action="store_true", help="remove previously installed jobs")
    args = parser.parse_args()

    if args.list:
        for job in DEFAULT_JOBS:
            print(f"{job['cron']:>14}  {job['agent']:<22} {job['title']}")
        return 0

    manager = _manager(args.state_dir)
    actions = remove(manager, DEFAULT_JOBS) if args.remove else install(manager, DEFAULT_JOBS)
    for line in actions:
        print(line)
    return 1 if any(a.startswith("FAILED") for a in actions) else 0


if __name__ == "__main__":
    raise SystemExit(main())
