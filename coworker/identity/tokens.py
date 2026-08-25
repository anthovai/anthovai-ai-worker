"""Credential store: a token resolves to a `Principal`, server-side.

The shape follows `coworker/teams/tokens.py` (`BoardTokens`), which already got the
hard parts right — the client never states its own identity, only the sha256 is kept
so a leaked registry leaks nothing usable, and revocation is per-credential by
display prefix. This store generalises that from the board surface to every surface,
and adds the two things a service needs that a desktop sidecar did not:

  scopes  — one credential does not have to open every door
  expiry  — a credential that stops working without anyone remembering to revoke it

One deliberate change from upstream: the registry is written through
`coworker.secrets.write_private_text`, so it lands with a user-only ACL on Windows
and 0600 on POSIX. `BoardTokens._save` writes with a plain `write_text`; the file
holds only digests, so that is not a leak, but the mint timestamps and actor names
in it are still an inventory of who has access, and this store keeps them private.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from ..secrets import write_private_text
from .model import KNOWN_SCOPES, SCOPE_ADMIN, SCOPE_API, Principal, Role

# Greppable in a config file, meaningless to guess.
_TOKEN_PREFIX = "anv_"
_PREFIX_LEN = 12  # display handle: "anv_" + 8 chars of the body


class PrincipalTokens:
    """File-backed, hash-only credential registry. Safe to share across threads."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser()
        self._lock = threading.Lock()

    # -- writes -------------------------------------------------------------------
    def mint(
        self,
        principal_id: str,
        role: str = Role.WORKER.value,
        *,
        scopes: Iterable[str] = (SCOPE_API,),
        label: str = "",
        ttl_seconds: Optional[int] = None,
        now: Optional[datetime] = None,
    ) -> str:
        """Create a credential for one identity; returns the plaintext ONCE.

        Raises before writing anything if the identity, role, or scope set is invalid —
        a typo in a scope name would otherwise mint a credential that silently opens
        nothing, and the failure would surface later as a confusing 403.
        """
        principal_id = (principal_id or "").strip()
        if not principal_id:
            raise ValueError("principal_id is required")

        role_value = Role(role)  # ValueError on an unknown role, at mint not at use

        scope_set = frozenset(str(s).strip() for s in scopes if str(s).strip())
        if not scope_set:
            raise ValueError("at least one scope is required")
        unknown = scope_set - KNOWN_SCOPES
        if unknown:
            raise ValueError(f"unknown scope(s): {', '.join(sorted(unknown))}")
        if SCOPE_ADMIN in scope_set and role_value is not Role.OWNER:
            raise ValueError("the admin scope may only be minted for an owner")

        if ttl_seconds is not None and ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive when given")

        issued = now or datetime.now(timezone.utc)
        expires = (
            issued + timedelta(seconds=ttl_seconds) if ttl_seconds is not None else None
        )

        token = _TOKEN_PREFIX + secrets.token_urlsafe(32)
        with self._lock:
            entries = self._load()
            entries[_digest(token)] = {
                "principal": principal_id,
                "role": role_value.value,
                "scopes": sorted(scope_set),
                "label": label,
                "prefix": token[:_PREFIX_LEN],
                "created_ts": issued.isoformat(),
                "expires_ts": expires.isoformat() if expires else None,
            }
            self._save(entries)
        return token

    def revoke(self, prefix: str) -> int:
        """Revoke every credential whose display prefix matches; returns the count."""
        prefix = (prefix or "").strip()
        if not prefix:
            return 0
        with self._lock:
            entries = self._load()
            keep = {
                key: entry
                for key, entry in entries.items()
                if not str(entry.get("prefix", "")).startswith(prefix)
            }
            removed = len(entries) - len(keep)
            if removed:
                self._save(keep)
        return removed

    def purge_expired(self, *, now: Optional[datetime] = None) -> int:
        """Drop expired records. Resolution already refuses them; this is hygiene, so
        the registry does not grow into a list of credentials nobody can use."""
        moment = now or datetime.now(timezone.utc)
        with self._lock:
            entries = self._load()
            keep = {k: e for k, e in entries.items() if not _is_expired(e, moment)}
            removed = len(entries) - len(keep)
            if removed:
                self._save(keep)
        return removed

    # -- reads --------------------------------------------------------------------
    def resolve(
        self,
        token: str,
        *,
        required_scope: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> Optional[Principal]:
        """The identity behind a token, or None if it is unknown, expired, or does not
        carry `required_scope`. One None for every failure on purpose: a caller holding
        a bad credential learns that it did not work, not which part of it was wrong."""
        if not token:
            return None
        with self._lock:
            entry = self._load().get(_digest(token))
        if entry is None:
            return None
        if _is_expired(entry, now or datetime.now(timezone.utc)):
            return None

        scopes = frozenset(entry.get("scopes") or ())
        if required_scope is not None and required_scope not in scopes:
            return None

        try:
            role = Role(entry["role"])
        except (KeyError, ValueError):
            return None  # a hand-edited registry should fail closed, not crash

        return Principal(
            id=str(entry.get("principal") or ""),
            role=role,
            scopes=scopes,
            label=str(entry.get("label") or ""),
            token_prefix=str(entry.get("prefix") or ""),
        )

    def entries(self) -> list[dict[str, Any]]:
        """Every record, oldest first. Digests are not included — there is nothing here
        that helps an attacker who reads it, and nothing that reconstructs a token."""
        with self._lock:
            return sorted(
                (dict(entry) for entry in self._load().values()),
                key=lambda entry: str(entry.get("created_ts") or ""),
            )

    # -- storage ------------------------------------------------------------------
    def _load(self) -> dict[str, dict[str, Any]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def _save(self, entries: dict[str, dict[str, Any]]) -> None:
        write_private_text(self.path, json.dumps(entries, indent=2) + "\n")


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _is_expired(entry: dict[str, Any], moment: datetime) -> bool:
    raw = entry.get("expires_ts")
    if not raw:
        return False
    try:
        expires = datetime.fromisoformat(str(raw))
    except ValueError:
        return True  # an unparseable expiry fails closed
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    return moment >= expires
