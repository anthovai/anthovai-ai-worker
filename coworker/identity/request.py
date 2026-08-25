"""Turning what a request presents into who it is.

The server used to answer one question — "does this match `COWORKER_API_TOKEN`?" —
and a boolean cannot be written into an audit row or checked against an approval.
These helpers answer "who is this?" instead, and return `None` when the answer is
nobody.

Two credential families share one header on purpose. Anthovai credentials are
recognised by their `anv_` marker and resolved against the principal store; anything
else falls back to a constant-time comparison with the legacy machine-local sidecar
token, so a desktop build that knows nothing about principals keeps working exactly
as before. Compat is a stage, not a destination — see LEGACY_SIDECAR_PRINCIPAL.

Nothing here imports FastAPI: the functions take a header mapping and a string, so
they can be tested without standing up an app, and so the wiring in
`coworker/server/app.py` stays small enough to re-apply after an upstream merge.
"""

from __future__ import annotations

import secrets as _secrets
from datetime import datetime
from typing import Mapping, Optional

from .model import KNOWN_SCOPES, Principal, Role
from .tokens import PrincipalTokens

TOKEN_HEADER = "x-openworker-token"  # kept from upstream so existing clients still work
BEARER_PREFIX = "bearer "
ANTHOVAI_TOKEN_MARKER = "anv_"

# What the legacy `COWORKER_API_TOKEN` resolves to. It is modelled as an owner holding
# every scope because that is what it already grants today — writing it down as a
# principal makes the privilege visible in audit rows instead of implicit, and gives
# the eventual cutover a single symbol to delete.
LEGACY_SIDECAR_PRINCIPAL = Principal(
    id="local-sidecar",
    role=Role.OWNER,
    scopes=frozenset(KNOWN_SCOPES),
    label="COWORKER_API_TOKEN (compat)",
)


def is_anthovai_token(value: str) -> bool:
    return bool(value) and value.startswith(ANTHOVAI_TOKEN_MARKER)


def credential_from_headers(headers: Mapping[str, str]) -> str:
    """The credential a request presents, from either the sidecar header or a bearer.

    `Authorization: Bearer …` is accepted because that is what every non-browser client
    reaches for, and because `/v1/board` already speaks it — one header shape across the
    API beats two conventions that differ by endpoint.
    """
    presented = (headers.get(TOKEN_HEADER) or "").strip()
    if presented:
        return presented
    authorization = (headers.get("authorization") or "").strip()
    if authorization.lower().startswith(BEARER_PREFIX):
        return authorization[len(BEARER_PREFIX) :].strip()
    return ""


def credentials_from_websocket_protocols(raw: str) -> list[str]:
    """Candidate credentials from a `Sec-WebSocket-Protocol` header.

    A browser cannot set headers on a websocket handshake, so the token rides in the
    subprotocol list alongside real subprotocol names. Every part is a candidate; the
    resolver decides which one — if any — is a credential.
    """
    return [part.strip() for part in (raw or "").split(",") if part.strip()]


def resolve_credential(
    presented: str,
    *,
    tokens: Optional[PrincipalTokens] = None,
    legacy_token: str = "",
    required_scope: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Optional[Principal]:
    """The principal behind one presented credential, or None.

    None for unknown, expired, out-of-scope, and malformed alike: a caller learns that
    its credential did not work, never which part of it was wrong.
    """
    presented = (presented or "").strip()
    if not presented:
        return None

    if is_anthovai_token(presented):
        if tokens is None:
            return None
        return tokens.resolve(presented, required_scope=required_scope, now=now)

    if legacy_token and _secrets.compare_digest(presented, legacy_token):
        # The legacy token predates scopes and carries all of them, so a scope
        # requirement can only fail here if the requirement is not a real scope.
        if required_scope is not None and required_scope not in KNOWN_SCOPES:
            return None
        return LEGACY_SIDECAR_PRINCIPAL

    return None


def resolve_any_credential(
    candidates: list[str],
    *,
    tokens: Optional[PrincipalTokens] = None,
    legacy_token: str = "",
    required_scope: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Optional[Principal]:
    """First candidate that resolves to somebody — for the websocket subprotocol list."""
    for candidate in candidates:
        principal = resolve_credential(
            candidate,
            tokens=tokens,
            legacy_token=legacy_token,
            required_scope=required_scope,
            now=now,
        )
        if principal is not None:
            return principal
    return None
