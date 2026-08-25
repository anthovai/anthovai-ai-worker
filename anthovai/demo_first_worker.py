"""Walk the whole v0.1 slice once, end to end, and print what happened.

    User -> Anthovai Worker -> Runtime -> LLM -> Tool -> real work -> Result

Everything runs in-process against a throwaway workspace and a throwaway state
directory, so it never touches the real registry or audit database. It does call a
real model, so one provider key has to be in the environment — OPENAI_API_KEY,
ANTHROPIC_API_KEY, or GEMINI_API_KEY. The first one found is used.

    python anthovai/demo_first_worker.py
    python anthovai/demo_first_worker.py --model openai:gpt-5.6-sol
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))


def say(*parts: object) -> None:
    """print() that survives a cp1252 console. Model and tool output is arbitrary
    text; a demo must not die on an arrow character the way this one first did."""
    line = " ".join(str(part) for part in parts)
    encoding = sys.stdout.encoding or "utf-8"
    sys.stdout.write(line.encode(encoding, "replace").decode(encoding) + "\n")


# Tried in this order when --model is left alone. First provider with its key in the
# environment wins, so adding OPENAI_API_KEY is the whole setup step.
_PROVIDER_PREFERENCE = ("openai", "anthropic", "gemini")


def pick_model() -> str:
    """A model id for whichever provider has a key configured, or "" if none do.

    The id and the environment variable both come from the provider registry rather
    than being written down here, so a renamed model or key does not leave this demo
    pointing at something that no longer exists.
    """
    from coworker.providers.registry import get_descriptor

    for name in _PROVIDER_PREFERENCE:
        descriptor = get_descriptor(name)
        if descriptor is None:
            continue
        env_key = getattr(descriptor, "env_key", "") or ""
        if env_key and os.environ.get(env_key):
            return f"{name}:{descriptor.recommended_model}"
    return ""


def main() -> int:
    parser = argparse.ArgumentParser(description="Run one Anthovai worker turn.")
    parser.add_argument(
        "--model",
        default="",
        help="provider:model, e.g. openai:gpt-5.6-sol. Default: whichever provider"
        " has a key in the environment.",
    )
    parser.add_argument(
        "--task",
        default=(
            "Read handover.md in the workspace with a tool, then reply with one line:"
            " who the shift is handed to, and the one blocker they must clear first."
        ),
    )
    args = parser.parse_args()

    model = args.model or pick_model()
    if not model:
        say("No model key found in the environment. Set one of:")
        say("  OPENAI_API_KEY    (PowerShell: $env:OPENAI_API_KEY = 'sk-...')")
        say("  ANTHROPIC_API_KEY")
        say("  GEMINI_API_KEY")
        say("...then run this again. Or pass --model provider:model explicitly.")
        return 2

    workspace = Path(tempfile.mkdtemp(prefix="anthovai-demo-"))
    state = workspace / "state"
    os.environ["COWORKER_STATE_DIR"] = str(state)
    os.environ["COWORKER_API_TOKEN"] = "d" * 64  # the legacy credential, unused below

    # A small piece of "real work" to act on, so the tool call has a reason to exist.
    (workspace / "handover.md").write_text(
        "# Night shift handover\n\n"
        "Owner: ops@anthovai.com\n"
        "Next shift: parichat\n\n"
        "- Backup job finished at 03:12, verified.\n"
        "- BLOCKER: invoice export still failing on the Kaiser account,"
        " retry queue is at 41 items.\n"
        "- Slack alert channel was muted overnight; unmute before 09:00.\n",
        encoding="utf-8",
    )

    from fastapi.testclient import TestClient

    from coworker.audit import UNATTRIBUTED
    from coworker.identity import Role
    from coworker.server import SessionManager, create_app

    manager = SessionManager(workspace=workspace, model=model)
    client = TestClient(create_app(manager))

    token = manager.principal_tokens.mint(
        "ops@anthovai.com", Role.OPERATOR.value, label="demo run", ttl_seconds=600
    )
    say(f"workspace   {workspace}")
    say(f"principal   ops@anthovai.com ({Role.OPERATOR.value})")
    say(f"credential  {token[:12]}...  (expires in 10 minutes)")
    say(f"model       {model}\n")

    unauthenticated = client.get("/v1/agents")
    say(f"[gate] no credential          -> {unauthenticated.status_code}")
    authenticated = client.get("/v1/agents", headers={"x-openworker-token": token})
    say(f"[gate] principal credential   -> {authenticated.status_code}\n")

    approvals = 0
    reply = ""
    tokens_in = tokens_out = 0
    with client.websocket_connect(
        "/ws/session/anthovai-demo?agent=cowork", subprotocols=["openworker", token]
    ) as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type": "user_message", "text": args.task})
        # Every frame is {"type": …, "data": {…}} — the payload lives under "data".
        while True:
            event = ws.receive_json()
            kind = str(event.get("type") or "")
            data = event.get("data") or {}
            if "permission" in kind:
                approvals += 1
                say(f"[approval] asked for {data.get('name') or data.get('tool')}")
                ws.send_json({"type": "approval", "decision": "allow"})
            elif kind == "tool_proposed":
                say(f"[tool] {data.get('name')} {str(data.get('arguments') or '')[:70]}")
            elif kind == "tool_finished":
                say(f"[tool] {data.get('name')} -> {data.get('status')}")
            elif kind == "assistant_message":
                # Turns that only call a tool carry text=None; keep the last real one.
                reply = data.get("text") or reply
                usage = data.get("usage") or {}
                if usage:
                    tokens_in += int(usage.get("input") or 0)
                    tokens_out += int(usage.get("output") or 0)
            elif kind == "error":
                say(f"[error] {str(data)[:300]}")
                break
            elif kind in {"turn_end", "turn_done"}:
                break

    say(f"\n[result] {reply.strip() or '(no text returned)'}")
    say(f"[approvals asked] {approvals}")
    say(f"[tokens] in {tokens_in}  out {tokens_out}")

    rows = manager.audit_store.list(limit=20)
    say(f"\n[audit] {len(rows)} row(s)")
    for row in rows[:8]:
        say(
            f"  {row['principal']:<18} {row['tool']:<14} {row['stage']:<14}"
            f" {row['status']}"
        )
    gaps = manager.audit_store.list(principal=UNATTRIBUTED, limit=500)
    say(f"[audit] unattributed rows: {len(gaps)}  (P2 item 3 closes this)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
