"""Anthovai media & editing connectors — Frame.io, Runway, HeyGen, Cloudinary,
FFmpeg, DaVinci Resolve, CapCut.

The video/content-editing side of the studio's marketing work. Same "declared
support" state as the Thai channels: each available card stores a credential and
verifies it before keeping it; the edit/render/upload tools arrive when a tool
is wired live.

Two kinds of card live here. Cloud connectors (Frame.io, Runway, HeyGen,
Cloudinary) validate a pasted token against the platform's whoami endpoint.
LOCAL-APP connectors (FFmpeg, DaVinci Resolve) validate by finding the program
on this computer — the founder wanted the free editing stack, and the free
stack is local software, not paid APIs. CapCut is the editor Thai creators
actually use, but it has no public API and no scripting interface — its card
is declared-unavailable (the same honest state upstream uses for Descript).

Kept out of upstream's descriptors.py for merge hygiene: this file is ours
entirely; descriptors.py only carries the import hook.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from .descriptors import (
    ConnectorDescriptor,
    Field,
    ValidationResult,
    _validate_whoami,
    register_descriptor,
)


def _validate_frameio(creds: dict) -> ValidationResult:
    # A developer token can always read its own account.
    return _validate_whoami(
        "GET",
        "https://api.frame.io/v2/me",
        headers={"Authorization": f"Bearer {creds.get('access_token', '')}"},
        identity=lambda d: d.get("name") or d.get("email") or "connected",
    )


def _validate_runway(creds: dict) -> ValidationResult:
    # The org endpoint proves the key and shows the credit balance in one call.
    return _validate_whoami(
        "GET",
        "https://api.dev.runwayml.com/v1/organization",
        headers={
            "Authorization": f"Bearer {creds.get('api_key', '')}",
            "X-Runway-Version": "2024-11-06",
        },
        identity=lambda d: f"credits {d.get('creditBalance', '?')}",
    )


def _validate_heygen(creds: dict) -> ValidationResult:
    # No user-identity endpoint — name the account by the key's tail (the
    # amplitude precedent) plus the quota the call proves.
    key = str(creds.get("api_key", ""))
    return _validate_whoami(
        "GET",
        "https://api.heygen.com/v2/user/remaining_quota",
        headers={"X-Api-Key": key},
        identity=lambda d, k=key: f"key …{k[-6:]} · quota {d['data']['remaining_quota']}",
    )


def _validate_cloudinary(creds: dict) -> ValidationResult:
    import base64 as _b64

    cloud = str(creds.get("cloud_name", "")).strip()
    pair = f"{creds.get('api_key', '')}:{creds.get('api_secret', '')}"
    return _validate_whoami(
        "GET",
        f"https://api.cloudinary.com/v1_1/{cloud}/usage",
        headers={"Authorization": "Basic " + _b64.b64encode(pair.encode()).decode()},
        identity=lambda d, c=cloud: f"cloud {c}",
    )


# -- local-app validators: the credential is the program itself --------------------


def _validate_ffmpeg(creds: dict) -> ValidationResult:
    """Find ffmpeg (given path, or PATH lookup) and prove it runs."""
    path = (creds.get("path") or "").strip() or shutil.which("ffmpeg")
    if not path or not Path(path).exists():
        return ValidationResult(
            False,
            error="ffmpeg not found — install it (Windows: winget install Gyan.FFmpeg) "
            "or paste the full path to ffmpeg.exe",
        )
    try:
        proc = subprocess.run(
            [path, "-version"], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return ValidationResult(False, error=str(exc))
    first = (proc.stdout or "").splitlines()[0] if proc.stdout else ""
    if proc.returncode != 0 or not first.startswith("ffmpeg version"):
        return ValidationResult(False, error=f"{path} did not answer as ffmpeg")
    parts = first.split()
    version = parts[2] if len(parts) > 2 else "?"
    return ValidationResult(True, identity=f"ffmpeg {version}")


def _resolve_candidates() -> list[Path]:
    """Standard DaVinci Resolve install locations per platform."""
    program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
    return [
        Path(program_files) / "Blackmagic Design" / "DaVinci Resolve" / "Resolve.exe",
        Path("/Applications/DaVinci Resolve/DaVinci Resolve.app"),
        Path("/opt/resolve/bin/resolve"),
    ]


def _validate_resolve(creds: dict) -> ValidationResult:
    override = (creds.get("path") or "").strip()
    if override:
        p = Path(override).expanduser()
        if not p.exists():
            return ValidationResult(False, error=f"nothing at {override}")
        return ValidationResult(True, identity=f"found: {p}")
    found = next((p for p in _resolve_candidates() if p.exists()), None)
    if found is None:
        return ValidationResult(
            False,
            error="DaVinci Resolve not found in the standard install locations — "
            "paste the path to Resolve.exe if it lives elsewhere",
        )
    return ValidationResult(True, identity=f"found: {found}")


ANTHOVAI_MEDIA_DESCRIPTORS: list[ConnectorDescriptor] = [
    ConnectorDescriptor(
        name="ffmpeg",
        title="FFmpeg",
        icon="▦",
        blurb="The free editing engine — cut, resize, subtitle, and transcode every channel's variant, scriptably.",
        auth="token",
        two_way=False,
        brand_color="#007808",
        logo="ffmpeg",
        aliases=("ตัดต่ออัตโนมัติ", "transcode", "encode"),
        fields=[
            Field(
                "path",
                "Path to ffmpeg",
                required=False,
                help="Leave blank to auto-detect from PATH; paste the full ffmpeg.exe path otherwise.",
            ),
        ],
        instructions=[
            "Install FFmpeg — on Windows: winget install Gyan.FFmpeg, then reopen the app.",
            "Leave the path blank (auto-detect) or paste the full path to ffmpeg.exe.",
            "Validation runs `ffmpeg -version` locally — nothing leaves this computer.",
            "Once connected, workers can inspect files and render cut/scaled variants (one clip out to FB/IG/TikTok/YouTube sizes) — renders ask for approval and never overwrite.",
        ],
        validate=_validate_ffmpeg,
    ),
    ConnectorDescriptor(
        name="resolve",
        title="DaVinci Resolve",
        icon="◍",
        blurb="Free NLE with an official scripting API — timelines and renders driven from files.",
        auth="token",
        two_way=False,
        brand_color="#233a51",
        logo="davinciresolve",
        aliases=("davinci", "ดาวินชี", "ตัดต่อ"),
        fields=[
            Field(
                "path",
                "Path to Resolve",
                required=False,
                help="Leave blank to auto-detect the standard install location.",
            ),
        ],
        instructions=[
            "Install DaVinci Resolve (the free edition is fine) from blackmagicdesign.com.",
            "Leave the path blank — validation looks in the standard install locations.",
            "Free edition honestly: external control needs Resolve STUDIO; on the free edition workers can only prepare scripts into Resolve's Scripts menu for you to run from Workspace → Scripts inside the app.",
            "Timeline/render tools arrive when the media pipeline is wired live.",
        ],
        validate=_validate_resolve,
    ),
    ConnectorDescriptor(
        name="frameio",
        title="Frame.io",
        icon="▤",
        blurb="Video review and delivery — clients comment on cuts, versions stay tracked.",
        auth="token",
        two_way=False,
        brand_color="#5b53ff",
        logo="frameio",
        aliases=("frame.io", "รีวิววิดีโอ"),
        fields=[
            Field(
                "access_token",
                "Developer token",
                secret=True,
                help="Token from developer.frame.io → Tokens (asset + comment scopes).",
            ),
        ],
        instructions=[
            "Sign in at developer.frame.io and create a token with asset and comment scopes.",
            "Paste it below — validation confirms which account it belongs to.",
            "Review links and comment digests arrive when the media tools are wired live.",
        ],
        validate=_validate_frameio,
    ),
    ConnectorDescriptor(
        name="runway",
        title="Runway",
        icon="◫",
        blurb="AI video generation and editing via the Runway API.",
        auth="token",
        two_way=False,
        brand_color="#181818",
        logo="runway",
        aliases=("runwayml", "gen-3", "gen-4"),
        fields=[
            Field(
                "api_key",
                "API key",
                secret=True,
                help="Key from dev.runwayml.com — usage bills per credit.",
            ),
        ],
        instructions=[
            "Create an API key at dev.runwayml.com (this is the paid API, separate from the app plan).",
            "Paste it below — validation shows the org's remaining credits.",
            "Generation tools arrive when the media pipeline is wired live.",
        ],
        validate=_validate_runway,
    ),
    ConnectorDescriptor(
        name="heygen",
        title="HeyGen",
        icon="◭",
        blurb="AI avatar and talking-head videos — marketing clips without a camera.",
        auth="token",
        two_way=False,
        brand_color="#6f42f5",
        logo="heygen",
        aliases=("avatar video", "เฮย์เจน"),
        fields=[
            Field(
                "api_key",
                "API key",
                secret=True,
                help="From app.heygen.com → Settings → API — quota bills per video minute.",
            ),
        ],
        instructions=[
            "Open app.heygen.com → Settings → API and copy the API key (API access needs a paid plan).",
            "Paste it below — validation shows the remaining quota.",
            "Video-generation tools arrive when the media pipeline is wired live.",
        ],
        validate=_validate_heygen,
    ),
    ConnectorDescriptor(
        name="cloudinary",
        title="Cloudinary",
        icon="◔",
        blurb="Media processing — resize, transcode, and host every channel's variant of one asset.",
        auth="token",
        two_way=False,
        brand_color="#3448c5",
        logo="cloudinary",
        aliases=("media", "แปลงไฟล์"),
        fields=[
            Field("cloud_name", "Cloud name", help="The cloud name shown on your Cloudinary dashboard."),
            Field("api_key", "API key", secret=True),
            Field("api_secret", "API secret", secret=True),
        ],
        instructions=[
            "Open the Cloudinary console dashboard — cloud name, API key, and API secret are on the front page.",
            "Paste all three below — validation reads the account's usage summary.",
            "Upload and transform tools arrive when the media pipeline is wired live.",
        ],
        validate=_validate_cloudinary,
    ),
    ConnectorDescriptor(
        name="capcut",
        title="CapCut",
        icon="▥",
        blurb="The editor Thai creators actually cut in — no public API yet, so no connection yet.",
        auth="none",
        two_way=False,
        fields=[],
        instructions=[],
        available=False,
        brand_color="#0f0f0f",
        logo="capcut",
        aliases=("แคปคัท", "ตัดต่อ"),
    ),
]


def register_all() -> None:
    for descriptor in ANTHOVAI_MEDIA_DESCRIPTORS:
        register_descriptor(descriptor)
    register_catalog_copy()


def register_catalog_copy() -> None:
    """Pre-connect About / Access copy, injected like the channel module's — the
    Access bullets state what each card can do TODAY (store and verify a
    credential; no media tools yet)."""
    from . import catalog_copy

    catalog_copy.ABOUT.update(
        {
            "ffmpeg": "Connect FFmpeg — the free, scriptable editing engine. "
            "Validation finds the program on this computer and runs "
            "`ffmpeg -version`; then workers can inspect media files and "
            "render cut/scaled variants (one approved clip out to each "
            "channel's size), always into a NEW file.",
            "resolve": "Connect DaVinci Resolve on this computer. Validation "
            "finds the install; the free edition lets workers prepare scripts "
            "you run from inside Resolve, while Resolve Studio unlocks full "
            "external control. Timeline and render tools arrive when the "
            "media pipeline is wired live.",
            "frameio": "Connect your Frame.io account for client video review. "
            "Verifies the token and names the account now; review-link and "
            "comment tools arrive when the media pipeline is wired live.",
            "runway": "Connect the Runway API for AI video generation. Verifies "
            "the key and shows remaining credits now; generation tools arrive "
            "when the media pipeline is wired live.",
            "heygen": "Connect HeyGen for AI avatar videos. Verifies the key and "
            "shows remaining quota now; video tools arrive when the media "
            "pipeline is wired live.",
            "cloudinary": "Connect Cloudinary for media processing and hosting. "
            "Verifies the credentials against your cloud now; upload and "
            "transform tools arrive when the media pipeline is wired live.",
            "capcut": "CapCut has no public API for projects or exports, so "
            "there is nothing honest to connect yet. The card exists so the "
            "catalog reflects the studio's real toolchain; it activates the "
            "day CapCut ships an API.",
        }
    )
    catalog_copy.ACCESS.update(
        {
            "ffmpeg": [
                "Finds ffmpeg on this computer and runs `ffmpeg -version` — nothing leaves the machine.",
                "Stores only the program path.",
                "Can inspect media files (read, never gates) and render new variants "
                "(asks for approval; never overwrites an existing file).",
            ],
            "resolve": [
                "Finds the DaVinci Resolve install on this computer — nothing leaves the machine.",
                "Stores only the program path.",
                "No timeline or render tools yet — it cannot touch any project.",
            ],
            "frameio": [
                "Verifies the developer token and shows which account it belongs to.",
                "Stores the credential on this computer only.",
                "No asset or comment tools yet — it cannot read or post anything.",
            ],
            "runway": [
                "Verifies the API key and reads the org's credit balance.",
                "Stores the credential on this computer only.",
                "No generation tools yet — it cannot create or spend anything.",
            ],
            "heygen": [
                "Verifies the API key and reads the remaining quota.",
                "Stores the credential on this computer only.",
                "No video tools yet — it cannot create or spend anything.",
            ],
            "cloudinary": [
                "Verifies cloud name, key, and secret against the usage endpoint.",
                "Stores the credentials on this computer only.",
                "No upload or transform tools yet — it cannot touch any asset.",
            ],
            "capcut": [
                "Nothing — CapCut exposes no public API to connect to.",
            ],
        }
    )
