"""Self-owned Google OAuth — Gmail (and friends) with no broker in the middle.

Upstream offers two ways into Google: managed OAuth through OpenWorker Cloud
(their broker holds the refresh token; currently paused for CASA verification,
and we removed the sign-in), or pasting a bare access token — which Google
expires after roughly an hour, so a manual Gmail connection quietly dies before
lunch. Neither is a way to run a company.

This module is the third way: the founder creates their OWN OAuth client in
Google Cloud Console (a Desktop-type client — loopback redirects work without
any registered domain), runs `anthovai google connect` once, approves in their
browser, and this machine holds the refresh token from then on. Tokens renew
directly against Google's token endpoint; nothing about the account ever
touches a third party.

The stored profile is shaped exactly like the managed one gmail_accounts and
the gmail tools already consume (access_token / refresh_token / expires /
account), plus `self_owned: True` and the client credentials, so the refresh
hook can renew it. Everything lands in the SecretStore, which writes user-only
files.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import secrets as _secrets
import threading
import time
import urllib.parse
from typing import Any, Optional

import httpx

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

# Scope bundles per service. Gmail gets modify (read + label) and send — enough
# for every Client/Operations/Finance job — but deliberately not full mail
# control, and nothing is requested for a service the founder didn't name.
SERVICE_SCOPES: dict[str, list[str]] = {
    "gmail": [
        "https://www.googleapis.com/auth/gmail.modify",
        "https://www.googleapis.com/auth/gmail.send",
    ],
    "calendar": ["https://www.googleapis.com/auth/calendar"],
    "drive": ["https://www.googleapis.com/auth/drive"],
}
BASE_SCOPES = ["openid", "email"]

# Where each service's profile lives — the exact keys the existing tools read.
SERVICE_PROFILE_PREFIX = {
    "gmail": "gmail:account:",
    "calendar": "google_calendar:default",
    "drive": "google_drive:default",
}


def build_auth_url(client_id: str, redirect_uri: str, scopes: list[str], state: str, challenge: str) -> str:
    return AUTH_URL + "?" + urllib.parse.urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(scopes),
            # offline + consent is what makes Google return a refresh_token —
            # without both, repeat authorizations come back access-token-only and
            # the connection is back to dying hourly.
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )


def make_pkce() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(_secrets.token_bytes(48)).rstrip(b"=").decode()
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return verifier, challenge


def exchange_code(
    client_id: str, client_secret: str, code: str, redirect_uri: str, verifier: str
) -> dict[str, Any]:
    resp = httpx.post(
        TOKEN_URL,
        data={
            "grant_type": "authorization_code",
            "client_id": client_id,
            "client_secret": client_secret,
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": verifier,
        },
        timeout=30,
    )
    data = resp.json()
    if resp.status_code != 200:
        raise RuntimeError(f"token exchange failed: {data.get('error_description') or data.get('error') or resp.status_code}")
    return data


def fetch_email(access_token: str) -> str:
    resp = httpx.get(USERINFO_URL, headers={"Authorization": f"Bearer {access_token}"}, timeout=15)
    if resp.status_code != 200:
        raise RuntimeError(f"could not read the account's email (HTTP {resp.status_code})")
    email = (resp.json().get("email") or "").strip().lower()
    if not email:
        raise RuntimeError("Google returned no email for this account")
    return email


def build_profile(
    tokens: dict[str, Any], *, email: str, client_id: str, client_secret: str
) -> dict[str, Any]:
    """The profile the existing gmail tools consume, plus what refresh needs."""
    return {
        "type": "oauth",
        "enabled": True,
        "account": email,
        "access_token": tokens["access_token"],
        "refresh_token": tokens.get("refresh_token", ""),
        "expires": time.time() + float(tokens.get("expires_in") or 3600),
        # Ours, not the broker's: the flag the refresh hook dispatches on, and the
        # client credentials renewal needs. `managed` stays absent on purpose —
        # nothing here should ever try to talk to OpenWorker Cloud.
        "self_owned": True,
        "client_id": client_id,
        "client_secret": client_secret,
    }


def refresh_self_owned(secrets_store, profile_key: str, profile: dict[str, Any]) -> bool:
    """Renew a self-owned Google profile in place. True on success; on failure the
    old profile is left untouched (the tool call will surface Google's 401, which
    names the problem better than a half-written profile would)."""
    if not (profile.get("refresh_token") and profile.get("client_id") and profile.get("client_secret")):
        return False
    try:
        resp = httpx.post(
            TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "client_id": profile["client_id"],
                "client_secret": profile["client_secret"],
                "refresh_token": profile["refresh_token"],
            },
            timeout=30,
        )
        data = resp.json()
    except Exception:
        return False
    if resp.status_code != 200 or not data.get("access_token"):
        return False
    profile = dict(profile)
    profile["access_token"] = data["access_token"]
    profile["expires"] = time.time() + float(data.get("expires_in") or 3600)
    if data.get("refresh_token"):  # rotation: keep the newest
        profile["refresh_token"] = data["refresh_token"]
    secrets_store.put(profile_key, profile)
    return True


# -- the one-time connect flow (browser + loopback) ---------------------------------


class _CodeCatcher(http.server.BaseHTTPRequestHandler):
    """Catches Google's loopback redirect and hands the code to the waiting flow."""

    result: dict[str, str] = {}
    expected_state = ""
    done = threading.Event()

    def do_GET(self):  # noqa: N802 (stdlib naming)
        query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        state = (query.get("state") or [""])[0]
        if state != self.expected_state:
            self.send_response(400)
            self.end_headers()
            self.wfile.write(b"State mismatch - close this tab and retry.")
            return
        type(self).result = {k: v[0] for k, v in query.items()}
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(
            "<h2>Anthovai Workforce</h2><p>Google account connected — you can close "
            "this tab and go back to the terminal.</p>".encode()
        )
        type(self).done.set()

    def log_message(self, *args):  # silence the default request logging
        pass


def run_connect_flow(
    client_id: str,
    client_secret: str,
    services: list[str],
    *,
    open_browser=None,
    timeout: int = 300,
) -> dict[str, Any]:
    """The interactive flow: loopback server → browser consent → code → tokens.
    Returns Google's token response. Raises with a plain sentence on any failure."""
    import webbrowser

    unknown = [s for s in services if s not in SERVICE_SCOPES]
    if unknown:
        raise ValueError(f"unknown service(s): {', '.join(unknown)} (know: {', '.join(SERVICE_SCOPES)})")
    scopes = BASE_SCOPES + [s for svc in services for s in SERVICE_SCOPES[svc]]

    server = http.server.HTTPServer(("127.0.0.1", 0), _CodeCatcher)
    port = server.server_address[1]
    redirect_uri = f"http://127.0.0.1:{port}"
    state = _secrets.token_urlsafe(16)
    verifier, challenge = make_pkce()
    _CodeCatcher.expected_state = state
    _CodeCatcher.result = {}
    _CodeCatcher.done = threading.Event()

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = build_auth_url(client_id, redirect_uri, scopes, state, challenge)
        (open_browser or webbrowser.open)(url)
        if not _CodeCatcher.done.wait(timeout):
            raise TimeoutError("no response from the browser within 5 minutes — run it again")
        result = _CodeCatcher.result
        if "error" in result:
            raise RuntimeError(f"Google refused: {result.get('error_description') or result['error']}")
        return exchange_code(client_id, client_secret, result["code"], redirect_uri, verifier)
    finally:
        server.shutdown()
        server.server_close()


def store_connection(
    secrets_store, tokens: dict[str, Any], *, client_id: str, client_secret: str, services: list[str]
) -> str:
    """Persist the profiles the tools read. Returns the account email."""
    email = fetch_email(tokens["access_token"])
    profile = build_profile(tokens, email=email, client_id=client_id, client_secret=client_secret)
    for service in services:
        prefix = SERVICE_PROFILE_PREFIX[service]
        key = prefix + email if prefix.endswith(":") else prefix
        secrets_store.put(key, dict(profile))
        if service == "gmail":
            from . import gmail_accounts

            pointer = secrets_store.get(gmail_accounts.DEFAULT_KEY) or {}
            pointer.setdefault("default_account", email)
            pointer.update({"type": "oauth", "enabled": True})
            secrets_store.put(gmail_accounts.DEFAULT_KEY, pointer)
    return email
