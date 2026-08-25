"""Cross-platform assertion for "only this user can read that file".

Upstream's `test_standalone_server_token_file_is_user_only` asserts
`st_mode & 0o777 == 0o600`, which can never hold on Windows — Windows has no mode
bits, and `coworker/secrets.py` correctly expresses the same intent there with an
ACL instead. The test fails on Windows even though the code is right, which is the
worst kind of red: it trains you to ignore it.

Our tests assert the intent on whichever platform they run on.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

_ACE = re.compile(r"(\S+):\(")  # "DOMAIN\user:(F)" — the drive colon is never before "("


def accounts_with_access(path: Path) -> set[str]:
    """Every account named in the file's ACL (Windows) — POSIX callers use `mode_bits`."""
    out = subprocess.run(
        ["icacls", str(path)], capture_output=True, text=True, check=False
    ).stdout
    body = out.split("Successfully processed")[0]
    return {match.group(1) for match in _ACE.finditer(body)}


def current_windows_account() -> str:
    user = os.environ.get("USERNAME", "")
    domain = os.environ.get("USERDOMAIN", "")
    return f"{domain}\\{user}" if domain else user


def assert_private_to_current_user(path: Path) -> None:
    """Fail unless `path` is readable only by the user running the tests."""
    if os.name == "nt":
        granted = accounts_with_access(path)
        expected = current_windows_account()
        assert granted == {expected}, (
            f"{path} is reachable by {sorted(granted)}, expected only {expected!r}"
        )
        return
    assert (path.stat().st_mode & 0o777) == 0o600, oct(path.stat().st_mode & 0o777)
