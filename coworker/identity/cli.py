"""`anthovai` — mint, list, and revoke Anthovai credentials on the serving machine.

Follows the shape of `ocw board token`: the credential goes to stdout alone and every
human-facing word goes to stderr, so `anthovai token mint ops@anthovai.com > .token`
writes the token and nothing else. This is the only way a credential leaves the
machine, and it prints each one exactly once — the store keeps a digest, so a lost
token is reminted, never recovered.

Runs against the registry file directly. It does not talk to a running server, so it
works before the server is up and while it is down; a mint or revoke takes effect on
the next request because `app.py` resolves against the file on every call.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Sequence

from .model import KNOWN_SCOPES, SCOPE_API, Role
from .tokens import PrincipalTokens

_TTL_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_ttl(raw: str) -> Optional[int]:
    """`900`, `30m`, `24h`, `90d` → seconds. Empty means no expiry."""
    raw = (raw or "").strip().lower()
    if not raw:
        return None
    unit = _TTL_UNITS.get(raw[-1])
    if unit is None:
        unit, digits = 1, raw
    else:
        digits = raw[:-1]
    try:
        value = int(digits)
    except ValueError:
        raise ValueError(f"could not read a duration from {raw!r} (try 30m, 24h, 90d)")
    if value <= 0:
        raise ValueError("a duration must be positive")
    return value * unit


def _store(state_dir_override: str) -> PrincipalTokens:
    from ..secrets import state_dir

    base = Path(state_dir_override).expanduser() if state_dir_override else state_dir()
    return PrincipalTokens(base / "principals.json")


def _expiry_note(raw: Optional[str], now: datetime) -> str:
    if not raw:
        return "no expiry"
    try:
        expires = datetime.fromisoformat(str(raw))
    except ValueError:
        return "unreadable expiry"
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return "EXPIRED" if now >= expires else f"expires {expires.isoformat()}"


def _cmd_mint(args) -> int:
    try:
        ttl = parse_ttl(args.ttl)
        token = _store(args.state_dir).mint(
            args.principal,
            args.role,
            scopes=args.scope or [SCOPE_API],
            label=args.label,
            ttl_seconds=ttl,
        )
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(token)  # stdout carries the credential and nothing else
    scopes = ", ".join(sorted(args.scope or [SCOPE_API]))
    print(
        f"# binds '{args.principal}' as {args.role} with scope: {scopes}",
        file=sys.stderr,
    )
    print(f"# handle for revocation: {token[:12]}", file=sys.stderr)
    print(
        "# shown once - the store keeps only a digest. Send it as"
        " 'x-openworker-token' or 'Authorization: Bearer <token>'",
        file=sys.stderr,
    )
    if ttl is None:
        print("# no expiry - revoke it by hand when it is done", file=sys.stderr)
    return 0


def _cmd_list(args) -> int:
    entries = _store(args.state_dir).entries()
    if args.json:
        print(json.dumps(entries, indent=2))
        return 0
    if not entries:
        print("no credentials", file=sys.stderr)
        return 0
    now = datetime.now(timezone.utc)
    for entry in entries:
        label = f"  ({entry['label']})" if entry.get("label") else ""
        scopes = ",".join(entry.get("scopes") or [])
        print(
            f"{entry['prefix']}  {entry['principal']:<24} {entry['role']:<9}"
            f"{scopes:<18} {_expiry_note(entry.get('expires_ts'), now)}{label}"
        )
    return 0


def _cmd_revoke(args) -> int:
    removed = _store(args.state_dir).revoke(args.prefix)
    print(f"revoked {removed} credential(s)", file=sys.stderr)
    return 0 if removed else 1  # nothing revoked is a failed intent, not a no-op


def _cmd_purge(args) -> int:
    removed = _store(args.state_dir).purge_expired()
    print(f"purged {removed} expired credential(s)", file=sys.stderr)
    return 0


def _cmd_google_connect(args) -> int:
    """One-time Google OAuth with the founder's OWN client - no broker.

    Prereq (once, ~3 minutes): console.cloud.google.com -> create a project ->
    enable the Gmail API -> OAuth consent screen (External, add yourself as a
    test user) -> Credentials -> Create OAuth client ID, type "Desktop app".
    That client id + secret is what this command takes.
    """
    from ..connectors.anthovai_google import run_connect_flow, store_connection
    from ..secrets import SecretStore

    services = [s.strip() for s in (args.services or "gmail").split(",") if s.strip()]
    try:
        tokens = run_connect_flow(args.client_id, args.client_secret, services)
        if not tokens.get("refresh_token"):
            print(
                "error: Google returned no refresh token — revoke this app's access at"
                " myaccount.google.com/permissions and run connect again",
                file=sys.stderr,
            )
            return 1
        store = SecretStore(Path(args.state_dir) / "secrets.json") if args.state_dir else SecretStore()
        email = store_connection(
            store, tokens,
            client_id=args.client_id, client_secret=args.client_secret, services=services,
        )
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"connected: {email}  services: {', '.join(services)}", file=sys.stderr)
    print("# tokens stored locally; access renews itself from now on", file=sys.stderr)
    return 0


def _workspace_root(args) -> Path:
    return Path(args.workspace).expanduser().resolve()


def _cmd_workspace_init(args) -> int:
    """Scaffold the company workspace the standing jobs read (never overwrites)."""
    from ..company_workspace import init_workspace

    root = _workspace_root(args)
    root.mkdir(parents=True, exist_ok=True)
    created, skipped = init_workspace(root)
    for rel in created:
        print(f"created: {rel}", file=sys.stderr)
    for rel in skipped:
        print(f"kept (exists): {rel}", file=sys.stderr)
    print(f"# workspace ready at {root}", file=sys.stderr)
    return 0


def _cmd_faq_list(args) -> int:
    from ..company_workspace import list_faq

    try:
        entries = list_faq(_workspace_root(args))
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if not entries:
        print("no approved entries — the Client Worker auto-sends nothing", file=sys.stderr)
        return 0
    for i, e in enumerate(entries, start=1):
        print(f"{i}. Q: {e.question}\n   A: {e.answer}")
    return 0


def _cmd_faq_add(args) -> int:
    from ..company_workspace import add_faq

    try:
        number = add_faq(_workspace_root(args), args.question, args.answer)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"approved as #{number} — the Client Worker may now send this answer", file=sys.stderr)
    return 0


def _cmd_faq_remove(args) -> int:
    from ..company_workspace import remove_faq

    try:
        victim = remove_faq(_workspace_root(args), args.number)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"removed #{args.number}: {victim.question}", file=sys.stderr)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="anthovai", description="Anthovai worker credentials."
    )
    parser.add_argument(
        "--state-dir",
        default="",
        help="registry location (default: the server's state directory)",
    )
    top = parser.add_subparsers(dest="group", required=True)
    token = top.add_parser("token", help="mint, list, and revoke credentials")
    actions = token.add_subparsers(dest="action", required=True)

    mint = actions.add_parser("mint", help="create one credential")
    mint.add_argument("principal", help="who the credential names, e.g. ops@anthovai.com")
    mint.add_argument(
        "--role",
        default=Role.WORKER.value,
        choices=[role.value for role in Role],
        help="authority: owner and operator may approve; worker and service may not",
    )
    mint.add_argument(
        "--scope",
        action="append",
        choices=sorted(KNOWN_SCOPES),
        help=f"repeatable; defaults to {SCOPE_API}",
    )
    mint.add_argument("--label", default="", help="what this credential is for")
    mint.add_argument("--ttl", default="", help="lifetime, e.g. 30m, 24h, 90d")
    mint.set_defaults(func=_cmd_mint)

    listing = actions.add_parser("list", help="show every credential")
    listing.add_argument("--json", action="store_true")
    listing.set_defaults(func=_cmd_list)

    revoke = actions.add_parser("revoke", help="revoke by display prefix")
    revoke.add_argument("prefix", help="the handle shown at mint, e.g. anv_AbCdEfGh")
    revoke.set_defaults(func=_cmd_revoke)

    purge = actions.add_parser("purge", help="drop records that have already expired")
    purge.set_defaults(func=_cmd_purge)

    google = top.add_parser("google", help="connect Google services with your own OAuth client")
    google_actions = google.add_subparsers(dest="action", required=True)
    connect = google_actions.add_parser(
        "connect",
        help="one-time browser consent; stores a self-refreshing connection",
        description=_cmd_google_connect.__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    connect.add_argument("--client-id", required=True, help="OAuth client ID (Desktop type)")
    connect.add_argument("--client-secret", required=True, help="OAuth client secret")
    connect.add_argument(
        "--services",
        default="gmail",
        help="comma-separated: gmail, calendar, drive (default: gmail)",
    )
    connect.set_defaults(func=_cmd_google_connect)

    workspace = top.add_parser(
        "workspace", help="scaffold the company workspace the standing jobs read"
    )
    ws_actions = workspace.add_subparsers(dest="action", required=True)
    ws_init = ws_actions.add_parser(
        "init",
        help="create the skeleton files (never overwrites existing ones)",
        description=_cmd_workspace_init.__doc__,
    )
    ws_init.add_argument(
        "--workspace", default="workspace", help="folder to scaffold (default: ./workspace)"
    )
    ws_init.set_defaults(func=_cmd_workspace_init)

    faq = top.add_parser(
        "faq", help="manage faq.md — the Client Worker's approved auto-send answers"
    )
    faq_actions = faq.add_subparsers(dest="action", required=True)

    faq_list = faq_actions.add_parser("list", help="show the approved entries, numbered")
    faq_list.add_argument("--workspace", default="workspace")
    faq_list.set_defaults(func=_cmd_faq_list)

    faq_add = faq_actions.add_parser(
        "add", help="approve one question/answer pair for auto-send"
    )
    faq_add.add_argument("question", help="the client question, verbatim intent")
    faq_add.add_argument("answer", help="the answer the worker may send without approval")
    faq_add.add_argument("--workspace", default="workspace")
    faq_add.set_defaults(func=_cmd_faq_add)

    faq_remove = faq_actions.add_parser(
        "remove", help="withdraw an entry by its `faq list` number"
    )
    faq_remove.add_argument("number", type=int)
    faq_remove.add_argument("--workspace", default="workspace")
    faq_remove.set_defaults(func=_cmd_faq_remove)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
