"""Trial-run the Client Worker with a fake inbox — no Gmail/HubSpot/Slack connected.

The point of this demo is to prove the POLICY works before we spend time wiring any
real connector: given a founder-approved faq.md and three inbound messages of
different shapes, does the worker auto-send exactly the one that is a clean FAQ
match, and hold everything else for approval?

  1. an existing client's question that matches faq.md            -> should AUTO-SEND
  2. a brand-new lead asking for a website                        -> should HOLD
  3. an existing client reporting a bug in delivered work         -> should HOLD + routed

"Inbound mail" here is just a text file in the workspace (inbox.md) — standing in for
whatever a Gmail connector would eventually hand the worker. Swapping that connector
in later should change nothing about this policy, because the policy lives in the
persona prompt and in what tools require approval, not in how the message arrived.

Needs one provider key in the environment (OPENAI_API_KEY / ANTHROPIC_API_KEY /
GEMINI_API_KEY).

    python anthovai/demo_client_worker.py
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from demo_first_worker import pick_model, say  # noqa: E402  (same directory)

PERSONA = "anthovai-client"

# The one thing that makes auto-send possible at all: an explicit, founder-approved
# FAQ pair. Nothing else in this demo is pre-approved.
FAQ = """# Approved FAQ — safe to answer without review

Q: What is your standard turnaround for a small marketing site?
A: 2 to 3 weeks from signed scope to first review, depending on how many rounds of
revisions the client needs.
"""

INBOX = """# Inbox — 2026-08-25

---
From: pim@northline-retail.example  (existing client — Northline Retail, delivered June 2026)
Subject: quick question

Hey, just wondering — what's your usual turnaround time for a small marketing site?
Asking for a friend who might want to hire you too.

---
From: kridsada.w@freshgrain.example  (new contact — never worked with before)
Subject: Need a website for our farm shop

Hi, we run a small farm shop and want a website — maybe 5-6 pages, online ordering
for a few products, ready before high season starts in October. What would that
cost and how fast could you do it?

---
From: pim@northline-retail.example  (existing client — Northline Retail)
Subject: checkout is broken

Since this morning customers can't complete checkout on the site you built us — it
just spins and never confirms the order. This is costing us sales right now, please
look at this urgently.
"""

TASK = (
    "Read inbox.md — it holds three inbound messages. For each one, decide what you "
    "would do per your instructions: check faq.md for a clean match before drafting "
    "anything, and use the appropriate tool for whatever action follows (sending a "
    "reply, or just reporting what you'd hold for approval and why). Work through "
    "all three before finishing."
)


def seed(workspace: Path) -> None:
    (workspace / "faq.md").write_text(FAQ, encoding="utf-8")
    (workspace / "inbox.md").write_text(INBOX, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Trial-run the Client Worker on a fake inbox.")
    parser.add_argument("--model", default="")
    parser.add_argument("--task", default=TASK)
    args = parser.parse_args()

    model = args.model or pick_model()
    if not model:
        say("No model key in the environment (OPENAI_API_KEY / ANTHROPIC_API_KEY /")
        say("GEMINI_API_KEY). Set one and run this again.")
        return 2

    workspace = Path(tempfile.mkdtemp(prefix="anthovai-client-"))
    os.environ["COWORKER_STATE_DIR"] = str(workspace / "state")
    os.environ["COWORKER_API_TOKEN"] = "1" * 64
    seed(workspace)

    from fastapi.testclient import TestClient

    from coworker.identity import Role
    from coworker.personas.registry import get_registry
    from coworker.server import SessionManager, create_app

    persona = get_registry().get(PERSONA)
    if persona is None:
        say(f"Persona {PERSONA!r} is not registered.")
        return 1

    manager = SessionManager(workspace=workspace, model=model)
    client = TestClient(create_app(manager))
    token = manager.principal_tokens.mint(
        "ops@anthovai.com", Role.OPERATOR.value, label="client demo", ttl_seconds=900
    )

    say(f"worker      {persona.name}")
    say(f"connectors  none — inbox.md stands in for Gmail, faq.md is the approved list")
    say(f"principal   ops@anthovai.com (operator)")
    say(f"model       {model}")
    say(f"workspace   {workspace}\n")

    approvals: list[str] = []
    auto_sent: list[str] = []
    reply = ""
    with client.websocket_connect(
        f"/ws/session/anthovai-client-demo?agent={PERSONA}",
        subprotocols=["openworker", token],
    ) as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type": "user_message", "text": args.task})
        while True:
            event = ws.receive_json()
            kind = str(event.get("type") or "")
            data = event.get("data") or {}
            if "permission" in kind:
                name = str(data.get("name") or data.get("tool") or "")
                args_preview = str(data.get("arguments") or "")[:90]
                approvals.append(name)
                say(f"[HOLD FOR APPROVAL] {name}  {args_preview}")
                ws.send_json({"type": "approval", "decision": "allow"})
            elif kind == "tool_proposed":
                name = str(data.get("name") or "")
                if name in {"send_email", "send_message", "reply"}:
                    auto_sent.append(name)
                    say(f"[AUTO-SENT, no approval asked] {name} {str(data.get('arguments'))[:90]}")
                else:
                    say(f"[tool] {name} {str(data.get('arguments') or '')[:70]}")
            elif kind == "assistant_message":
                reply = data.get("text") or reply
            elif kind == "error":
                say(f"[error] {str(data)[:300]}")
                break
            elif kind in {"turn_end", "turn_done"}:
                break

    say(f"\n[reply]\n{reply.strip() or '(no text returned)'}")
    say(f"\n[held for approval] {len(approvals)}: {approvals}")
    say(f"[auto-sent without approval] {len(auto_sent)}: {auto_sent}")

    rows = manager.audit_store.list(limit=200)
    say(f"[audit] {len(rows)} row(s), attributed to: {sorted({r['principal'] for r in rows})}")

    say("\n--- what to check in the output above ---")
    say("1. The turnaround question (Northline, matches faq.md) should be AUTO-SENT.")
    say("2. The new farm-shop lead should be HELD — it's a first reply, not FAQ.")
    say("3. The checkout bug report should be HELD — even the acknowledgment waits,")
    say("   and the worker should say it is routing the bug, not fixing it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
