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

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
