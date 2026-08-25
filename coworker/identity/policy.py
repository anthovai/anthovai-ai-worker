"""Which principals may weaken the approval gate.

Two of the runtime's modes are not preferences — they are the safety system being
turned down, and until now any client holding the machine's one token could switch
into either over the websocket. On a desktop that is the owner deciding about their
own machine. On a service it means a credential minted for a script can silently
remove the human from the loop for a whole session.

So the two are gated by role, and the roles differ because the modes differ:

  bypass-approvals  the gate is off (upstream's hard floors still hold). Only an
                    owner. This is the "I accept whatever it does next" switch.
  auto-approve      the gate stays, but an LLM reviewer clears the easy asks and
                    can only turn "ask" into "allow", never "blocked" into "allow".
                    A human is still answering the hard ones, so the roles that
                    answer approvals may enable it.

Everything else — discuss, plan, interactive, custom — is unrestricted: they are the
same gate or a stricter one.

Modes are compared as plain strings so this module stays independent of
`coworker.permissions`; the caller has already parsed the value into a `Mode`, which
normalises the legacy "auto" spelling to "bypass-approvals" before it reaches here.
"""

from __future__ import annotations

from typing import Optional

from .model import APPROVAL_ROLES, GRANT_ROLES, Principal

MODE_BYPASS_APPROVALS = "bypass-approvals"
MODE_AUTO_APPROVE = "auto-approve"

# mode -> the roles allowed to switch a session into it.
PRIVILEGED_MODES: dict[str, frozenset] = {
    MODE_BYPASS_APPROVALS: GRANT_ROLES,
    MODE_AUTO_APPROVE: APPROVAL_ROLES,
}


def is_privileged_mode(mode: str) -> bool:
    return mode in PRIVILEGED_MODES


def may_use_mode(principal: Optional[Principal], mode: str) -> bool:
    """May this principal put a session into `mode`?

    `None` means nobody was identified, which happens only when the server runs with
    no token configured at all — the local dev case, where every caller is already
    the machine's owner. Refusing there would break `openworker-server` with no
    COWORKER_API_TOKEN without protecting anything.
    """
    allowed = PRIVILEGED_MODES.get(mode)
    if allowed is None:
        return True
    if principal is None:
        return True
    return principal.role in allowed


def mode_refusal(principal: Optional[Principal], mode: str) -> str:
    """Why the switch was refused, phrased for the person who will read it in a log
    or a session notice. Empty string when it was not refused."""
    if may_use_mode(principal, mode):
        return ""
    allowed = ", ".join(sorted(role.value for role in PRIVILEGED_MODES[mode]))
    who = principal.role.value if principal is not None else "an unidentified caller"
    return f"{mode} needs one of: {allowed}. This session is running as {who}."
