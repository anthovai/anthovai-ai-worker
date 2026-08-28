"""Anthovai connector tools — the first LIVE wiring: LINE outbound + FFmpeg local.

Priority order the founder set: LINE (where Thai clients actually are) first,
FFmpeg (the free editing engine) second, Facebook next. Everything here follows
the same two-artifact contract as upstream connector tools: a catalog entry
(name/kind/target_arg — `anthovai_tool_defs`) and an implementation with a JSON
schema (`make_anthovai_tools`). Both are appended into upstream's registries by
two-line hooks, so an upstream fetch never merges against this file.

Safety posture, same as the roster's:
- every write tool gates on approval by its registry kind (§36); only
  `line_send_message` declares a target_arg, so a §25 standing rule can pin it
  to ONE exact recipient — broadcast can never be standing-allowed.
- LINE stays two_way=False: these are outbound tools; inbound needs the webhook
  listener, which does not exist yet and is not pretended to.
- FFmpeg runs as an argv list (never a shell string), with model-supplied paths
  passed through as literal arguments.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

_LINE = "https://api.line.me/v2/bot"


def anthovai_tool_defs(tool_def_cls) -> tuple:
    """Catalog entries. Takes the ConnectorToolDef class as an argument so this
    module never imports tool_defs (which imports us mid-module)."""
    return (
        tool_def_cls(
            "line",
            "line_send_message",
            "Push message",
            "write",
            "Send a text message to one LINE user/group/room by its id.",
            target_arg="to",
        ),
        tool_def_cls(
            "line",
            "line_broadcast",
            "Broadcast",
            "write",
            "Broadcast a text message to every follower of the Official Account.",
        ),
        tool_def_cls(
            "line",
            "line_quota",
            "Check quota",
            "read",
            "Read this month's message quota and how much is used.",
        ),
        tool_def_cls(
            "ffmpeg",
            "ffmpeg_probe",
            "Inspect media",
            "read",
            "Read a local media file's format, duration, and streams.",
        ),
        tool_def_cls(
            "ffmpeg",
            "ffmpeg_render",
            "Render variant",
            "write",
            "Cut/scale a local clip into a new output file (per-channel sizes).",
        ),
    )


def _ffmpeg_path(secrets) -> str | None:
    profile = secrets.get("ffmpeg:default") or {}
    return (profile.get("path") or "").strip() or shutil.which("ffmpeg")


def _ffprobe_path(secrets) -> str | None:
    ffmpeg = _ffmpeg_path(secrets)
    if ffmpeg:
        sibling = Path(ffmpeg).with_name(
            "ffprobe.exe" if ffmpeg.lower().endswith(".exe") else "ffprobe"
        )
        if sibling.exists():
            return str(sibling)
    return shutil.which("ffprobe")


def _run(argv: list[str], timeout: int = 600) -> tuple[subprocess.CompletedProcess | None, str]:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout), ""
    except (OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)


def make_anthovai_tools(
    secrets,
    _attach: Callable[..., Any],
    _schema: Callable[..., dict[str, Any]],
    _profile: Callable[..., tuple],
    _request: Callable[..., dict[str, Any]],
    _bearer_headers: Callable[[str], dict[str, str]],
) -> list:
    """Tool implementations, built with upstream's own helpers (passed in from
    make_integration_tools so this module tracks upstream refactors for free)."""
    tools: list = []

    # -- LINE (outbound only until the webhook listener exists) --------------------

    def line_send_message(to: str, text: str) -> dict[str, Any]:
        profile, err = _profile(secrets, "line", "channel_access_token")
        if err:
            return err
        return _request(
            "POST",
            f"{_LINE}/message/push",
            headers=_bearer_headers(profile["channel_access_token"]),
            json={"to": to, "messages": [{"type": "text", "text": text}]},
        ) or {"ok": True}

    line_send_message.__name__ = "line_send_message"
    tools.append(
        _attach(
            line_send_message,
            _schema(
                "line_send_message",
                "Send a text message to one LINE user, group, or room by its id "
                "(U…/C…/R…). Client-facing: drafts wait for approval unless a "
                "standing rule pins this exact recipient.",
                {
                    "to": {"type": "string", "description": "LINE user/group/room id"},
                    "text": {"type": "string"},
                },
                ["to", "text"],
            ),
            caps=["line", "write"],
        )
    )

    def line_broadcast(text: str) -> dict[str, Any]:
        profile, err = _profile(secrets, "line", "channel_access_token")
        if err:
            return err
        return _request(
            "POST",
            f"{_LINE}/message/broadcast",
            headers=_bearer_headers(profile["channel_access_token"]),
            json={"messages": [{"type": "text", "text": text}]},
        ) or {"ok": True}

    line_broadcast.__name__ = "line_broadcast"
    tools.append(
        _attach(
            line_broadcast,
            _schema(
                "line_broadcast",
                "Broadcast a text message to EVERY follower of the Official Account. "
                "Always asks for approval — there is no standing rule for broadcast.",
                {"text": {"type": "string"}},
                ["text"],
            ),
            caps=["line", "write"],
        )
    )

    def line_quota() -> dict[str, Any]:
        profile, err = _profile(secrets, "line", "channel_access_token")
        if err:
            return err
        headers = _bearer_headers(profile["channel_access_token"])
        quota = _request("GET", f"{_LINE}/message/quota", headers=headers)
        used = _request("GET", f"{_LINE}/message/quota/consumption", headers=headers)
        return {"quota": quota, "used": used}

    line_quota.__name__ = "line_quota"
    tools.append(
        _attach(
            line_quota,
            _schema(
                "line_quota",
                "This month's LINE message quota and consumption so far.",
                {},
                [],
            ),
            caps=["line", "read"],
        )
    )

    # -- FFmpeg (local, free) -------------------------------------------------------

    def ffmpeg_probe(path: str) -> dict[str, Any]:
        probe = _ffprobe_path(secrets)
        if not probe:
            return {"error": "ffprobe not found — connect the FFmpeg card first"}
        if not Path(path).exists():
            return {"error": f"no file at {path}"}
        proc, err = _run(
            [probe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
            timeout=60,
        )
        if err:
            return {"error": err}
        if proc.returncode != 0:
            return {"error": (proc.stderr or "ffprobe failed").strip()[-500:]}
        try:
            return json.loads(proc.stdout or "{}")
        except ValueError:
            return {"error": "ffprobe returned unreadable output"}

    ffmpeg_probe.__name__ = "ffmpeg_probe"
    tools.append(
        _attach(
            ffmpeg_probe,
            _schema(
                "ffmpeg_probe",
                "Read a local media file's format, duration, and streams (ffprobe).",
                {"path": {"type": "string", "description": "local media file path"}},
                ["path"],
            ),
            caps=["ffmpeg", "read"],
        )
    )

    def ffmpeg_render(
        input: str,
        output: str,
        width: int = 0,
        height: int = 0,
        start: str = "",
        duration: str = "",
    ) -> dict[str, Any]:
        ffmpeg = _ffmpeg_path(secrets)
        if not ffmpeg:
            return {"error": "ffmpeg not found — connect the FFmpeg card first"}
        if not Path(input).exists():
            return {"error": f"no file at {input}"}
        if Path(output).exists():
            return {"error": f"{output} already exists — pick a new output path"}
        argv = [ffmpeg, "-hide_banner", "-nostdin", "-i", input]
        if start:
            argv += ["-ss", start]
        if duration:
            argv += ["-t", duration]
        if width or height:
            # -2 keeps the unspecified side even-numbered, as encoders demand.
            argv += ["-vf", f"scale={int(width) or -2}:{int(height) or -2}"]
        argv += [output]
        proc, err = _run(argv)
        if err:
            return {"error": err}
        if proc.returncode != 0 or not Path(output).exists():
            return {"error": (proc.stderr or "ffmpeg failed").strip()[-500:]}
        return {"ok": True, "output": output, "bytes": Path(output).stat().st_size}

    ffmpeg_render.__name__ = "ffmpeg_render"
    tools.append(
        _attach(
            ffmpeg_render,
            _schema(
                "ffmpeg_render",
                "Cut and/or scale a local clip into a NEW output file — e.g. one "
                "approved clip out to each channel's size. Never overwrites.",
                {
                    "input": {"type": "string", "description": "source file path"},
                    "output": {"type": "string", "description": "new output file path"},
                    "width": {"type": "integer", "description": "target width px (0 = keep aspect)"},
                    "height": {"type": "integer", "description": "target height px (0 = keep aspect)"},
                    "start": {"type": "string", "description": "trim start, e.g. 00:00:05"},
                    "duration": {"type": "string", "description": "clip length, e.g. 00:00:30"},
                },
                ["input", "output"],
            ),
            caps=["ffmpeg", "write"],
        )
    )

    return tools
