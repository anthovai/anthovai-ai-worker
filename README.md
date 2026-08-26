# Anthovai Workforce

**Intelligence engineered.**

AI workers that run a company's recurring work — reading, checking, triaging,
planning, reporting — while a person keeps the decisions and does the delivery
work itself. Built by [Anthovai](https://www.kaiserklowns.group/houses/Anthovai),
the technology house of Kaiser Klowns.

This repository is a fork of [andrewyng/openworker](https://github.com/andrewyng/openworker)
(MIT), which provides the agent runtime, tools, MCP support, connectors, and the
desktop shell. What Anthovai adds on top is the product layer: per-person
credentials with roles and revocation, an audit trail where every row names who is
answerable, role-gated permission modes a worker cannot weaken for itself, our own
worker roster, and the Workforce UI. Upstream is tracked as the `upstream` git
remote; our layer is written to merge cleanly against it.

## The workers

| Worker | Job | Can reach outside the company? |
|---|---|---|
| **Operations** | Recurring office work — read, check, summarise, report | Drafts only; sending waits for a person |
| **Client** | Find and qualify leads, keep existing clients answered | Auto-send **only** for founder-approved FAQ entries (`faq.md`); everything else waits |
| **Strategy** | Turn pipeline / finance / delivery state into a decidable plan | No — no messaging capability at all |
| **Marketing** | Content calendar and post drafts for FB/IG/LINE/TikTok | Drafts only; a person publishes |
| **HR** | Screen applicants, coordinate interviews, prep onboarding | Drafts only; people decisions stay with people |
| **Support** | Triage delivered-project bugs to a diagnosis and proposed fix | Drafts only; the founder ships the fix |
| **Finance** | Invoices, receivables, expense categorization, Thai tax calendar | Drafts only; every baht that moves is a human decision |
| **Red Team** | Adversarially review the other workers' plans before use | No — no connectors, no messaging, no scheduling |

Every worker starts in interactive mode, holds no shell/git access, and cannot
switch its own session into `bypass-approvals` or `auto-approve` — those are
role-gated to human owner/operator credentials (see `coworker/identity/`).

## Quick start (development)

```bash
# Python 3.12 venv + the server
py -3.12 -m venv .venv
./.venv/Scripts/python.exe -m pip install -e ".[dev]"

# credentials — the only way a token leaves the machine
./.venv/Scripts/anthovai.exe token mint you@example.com --role operator --ttl 24h

# API server (terminal 1), then the UI (terminal 2)
./.venv/Scripts/openworker-server.exe --cwd . --port 8765
cd surfaces/gui && npm install && npm run dev   # → http://localhost:1420
```

Set one model key in the environment first: `OPENAI_API_KEY`,
`ANTHROPIC_API_KEY`, or `GEMINI_API_KEY`.

To give workers a real mailbox, connect Google with your own OAuth client —
no broker, tokens stay on this machine and refresh themselves
(see `anthovai/google-setup.md`):

```bash
./.venv/Scripts/anthovai.exe google connect --client-id "..." --client-secret "..."
```

Trial runs that exercise a worker end-to-end without connecting any external
system live in `anthovai/demo_*.py`.

## Tests

```bash
./.venv/Scripts/python.exe -m pytest -q            # full suite (upstream + ours)
./.venv/Scripts/python.exe -m pytest tests_anthovai -q   # our layer only
cd surfaces/gui && npm test                        # UI
```

Our tests live in `tests_anthovai/` — separate from upstream's `tests/` so a
fetch never merges against them.

## Documentation

Decision records live in `anthovai/`:

- `brand.md` — naming, tagline, what is and isn't ours to rename
- `P1-foundation.md` — the fork, license inventory, toolchain
- `P2-trust-model.md` — identity, roles, audit attribution, mode gating
- `P3-workforce-roster.md` — the worker roster, scope, and boundaries

## Status

Beta, like upstream. The workers and their safety boundaries are built and
tested; no external connector (Gmail, HubSpot, Slack, …) is wired up yet, so the
workers reason over files in a workspace rather than live systems.

## License

MIT — see [LICENSE](LICENSE). Original work © 2024 Andrew Ng (OpenWorker);
Anthovai's additions © 2026 Anthovai / Kaiser Klowns, under the same license.
