"""Anthovai identity layer: a request has a principal, not just a token.

Added for Anthovai P2. Nothing upstream imports this package, so it fetches and
merges cleanly; wiring it into the request path is P2 item 2.
"""

from .model import (
    APPROVAL_ROLES,
    GRANT_ROLES,
    KNOWN_SCOPES,
    SCOPE_ADMIN,
    SCOPE_API,
    SCOPE_BOARD,
    Principal,
    Role,
)
from .policy import (
    MODE_AUTO_APPROVE,
    MODE_BYPASS_APPROVALS,
    PRIVILEGED_MODES,
    is_privileged_mode,
    may_use_mode,
    mode_refusal,
)
from .request import (
    LEGACY_SIDECAR_PRINCIPAL,
    TOKEN_HEADER,
    credential_from_headers,
    credentials_from_websocket_protocols,
    is_anthovai_token,
    resolve_any_credential,
    resolve_credential,
)
from .tokens import PrincipalTokens

__all__ = [
    "MODE_AUTO_APPROVE",
    "MODE_BYPASS_APPROVALS",
    "PRIVILEGED_MODES",
    "is_privileged_mode",
    "may_use_mode",
    "mode_refusal",
    "LEGACY_SIDECAR_PRINCIPAL",
    "TOKEN_HEADER",
    "credential_from_headers",
    "credentials_from_websocket_protocols",
    "is_anthovai_token",
    "resolve_any_credential",
    "resolve_credential",
    "APPROVAL_ROLES",
    "GRANT_ROLES",
    "KNOWN_SCOPES",
    "SCOPE_ADMIN",
    "SCOPE_API",
    "SCOPE_BOARD",
    "Principal",
    "PrincipalTokens",
    "Role",
]
