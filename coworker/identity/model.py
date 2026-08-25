"""Who a request is, in data form.

Upstream's trust unit is the machine: one `COWORKER_API_TOKEN` in the environment,
and whoever presents it is "the user" (`coworker/server/app.py`). That works for a
desktop sidecar and cannot work for a service — there is nothing to attribute an
approval to, nothing to revoke short of restarting the process, and no way to say
that one caller may switch approvals off while another may not.

`Principal` is the missing subject. It carries three separable things:

  role   — what authority the caller has (may it approve? may it grant?)
  scopes — which surfaces the credential itself opens
  id     — who to name in the audit row

Role and scope are deliberately not the same axis. An owner minting a narrow
read-only token for a script should not have to demote the owner to do it; the
scope set bounds the credential, the role bounds the authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Role(str, Enum):
    OWNER = "owner"  # may grant and revoke credentials; may use privileged modes
    OPERATOR = "operator"  # a human who runs workers and answers approval asks
    WORKER = "worker"  # an agent identity — never approves its own asks
    SERVICE = "service"  # machine-to-machine; no approval authority at all


# Roles allowed to answer an approval ask. A worker that could clear its own
# approval would make the whole gate decorative, so the set is roles, not scopes:
# no credential may hand approval authority to an agent identity.
APPROVAL_ROLES = frozenset({Role.OWNER, Role.OPERATOR})

# Roles allowed to mint or revoke credentials for others.
GRANT_ROLES = frozenset({Role.OWNER})

SCOPE_API = "api"  # the session/chat/tool HTTP + websocket surface
SCOPE_BOARD = "board"  # the `/v1/board` team surface
SCOPE_ADMIN = "admin"  # credential management, tenant settings

KNOWN_SCOPES = frozenset({SCOPE_API, SCOPE_BOARD, SCOPE_ADMIN})


@dataclass(frozen=True)
class Principal:
    """The resolved identity behind one request. Built by the token store from a
    server-side record — never from anything the client said about itself."""

    id: str
    role: Role
    scopes: frozenset[str] = frozenset()
    label: str = ""
    token_prefix: str = ""  # display handle for revocation; not a secret

    @property
    def may_approve(self) -> bool:
        return self.role in APPROVAL_ROLES

    @property
    def may_grant(self) -> bool:
        return self.role in GRANT_ROLES

    def has_scope(self, scope: str) -> bool:
        return scope in self.scopes
