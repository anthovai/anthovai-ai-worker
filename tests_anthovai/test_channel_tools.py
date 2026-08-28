"""The first LIVE connector tools — LINE outbound and FFmpeg local. Registry
wiring, permission posture, and implementations against stubbed HTTP/subprocess:
no test sends a message or renders a file."""

from __future__ import annotations

from pathlib import Path

import pytest

import coworker.connectors.anthovai_tools as at
from coworker.connectors.integration_tools import make_integration_tools
from coworker.connectors.tool_defs import (
    approval_for_tool,
    connector_for_tool,
    target_arg_for,
)
from coworker.secrets import SecretStore


@pytest.fixture
def secrets(tmp_path):
    store = SecretStore(tmp_path / "secrets.json")
    store.put("line:default", {"channel_access_token": "tok-line"})
    store.put("ffmpeg:default", {"path": ""})
    return store


def _tools(secrets, names):
    built = make_integration_tools(
        secrets, enabled_connectors={"line", "ffmpeg"}, enabled_tools=set(names)
    )
    return {t.__name__: t for t in built}


# -- registry wiring -----------------------------------------------------------------


def test_the_new_tools_are_registered_to_their_connectors():
    for name, connector in {
        "line_send_message": "line",
        "line_broadcast": "line",
        "line_quota": "line",
        "ffmpeg_probe": "ffmpeg",
        "ffmpeg_render": "ffmpeg",
    }.items():
        assert connector_for_tool(name) == connector, name


def test_writes_gate_and_reads_never_do():
    assert approval_for_tool("line_send_message") is True
    assert approval_for_tool("line_broadcast") is True
    assert approval_for_tool("ffmpeg_render") is True
    assert approval_for_tool("line_quota") is False
    assert approval_for_tool("ffmpeg_probe") is False


def test_only_the_single_recipient_send_can_carry_a_standing_rule():
    """§25: a rule may pin one exact recipient. Broadcast reaches everyone, so a
    standing broadcast rule must be impossible by construction."""
    assert target_arg_for("line_send_message") == "to"
    assert target_arg_for("line_broadcast") is None
    assert target_arg_for("ffmpeg_render") is None


def test_the_factory_builds_and_gates_the_tools(secrets):
    names = {"line_send_message", "line_quota", "ffmpeg_render"}
    tools = _tools(secrets, names)
    assert names <= set(tools)
    assert "line_broadcast" not in tools  # not in enabled_tools -> dropped


# -- LINE implementations (stubbed HTTP) ----------------------------------------------


def _stub_http(monkeypatch, status=200, payload=None):
    calls = []

    class _Resp:
        status_code = status

        @staticmethod
        def json():
            return payload if payload is not None else {}

        text = ""

    class _Client:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def request(self, method, url, headers=None, params=None, json=None, auth=None):
            calls.append({"method": method, "url": url, "headers": headers, "json": json})
            return _Resp()

    import httpx

    monkeypatch.setattr(httpx, "Client", _Client)
    return calls


def test_line_send_message_pushes_to_the_named_recipient(secrets, monkeypatch):
    calls = _stub_http(monkeypatch, payload={})
    tool = _tools(secrets, {"line_send_message"})["line_send_message"]

    tool(to="U1234", text="สวัสดีครับ")

    assert calls[0]["url"].endswith("/v2/bot/message/push")
    assert calls[0]["json"] == {"to": "U1234", "messages": [{"type": "text", "text": "สวัสดีครับ"}]}
    assert calls[0]["headers"]["Authorization"] == "Bearer tok-line"


def test_line_tools_fail_closed_when_not_connected(tmp_path, monkeypatch):
    calls = _stub_http(monkeypatch)
    empty = SecretStore(tmp_path / "s.json")
    tool = _tools(empty, {"line_broadcast"})["line_broadcast"]

    out = tool(text="x")

    assert "not connected" in out["error"]
    assert calls == []  # no credential, no network


# -- FFmpeg implementations (stubbed subprocess) ---------------------------------------


class _FakeProc:
    def __init__(self, returncode=0, stdout="", stderr=""):
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


def test_ffmpeg_render_builds_a_safe_argv_and_never_overwrites(secrets, monkeypatch, tmp_path):
    src = tmp_path / "in.mp4"
    src.write_bytes(b"x")
    out_path = tmp_path / "out.mp4"
    monkeypatch.setattr(at.shutil, "which", lambda n: "C:/tools/ffmpeg.exe")
    ran = {}

    def fake_run(argv, timeout=600):
        ran["argv"] = argv
        Path(argv[-1]).write_bytes(b"rendered")
        return _FakeProc(0), ""

    monkeypatch.setattr(at, "_run", fake_run)
    tool = _tools(secrets, {"ffmpeg_render"})["ffmpeg_render"]

    result = tool(input=str(src), output=str(out_path), width=1080, start="00:00:05")

    assert result["ok"] is True and result["output"] == str(out_path)
    argv = ran["argv"]
    assert argv[0] == "C:/tools/ffmpeg.exe" and argv[-1] == str(out_path)
    assert argv[argv.index("-ss") + 1] == "00:00:05"
    assert argv[argv.index("-vf") + 1] == "scale=1080:-2"

    # Existing output = refusal, and ffmpeg is never invoked again.
    ran.clear()
    again = tool(input=str(src), output=str(out_path))
    assert "already exists" in again["error"] and ran == {}


def test_ffmpeg_render_without_the_binary_names_the_fix(secrets, monkeypatch, tmp_path):
    src = tmp_path / "in.mp4"
    src.write_bytes(b"x")
    monkeypatch.setattr(at.shutil, "which", lambda n: None)
    tool = _tools(secrets, {"ffmpeg_render"})["ffmpeg_render"]

    out = tool(input=str(src), output=str(tmp_path / "o.mp4"))

    assert "connect the FFmpeg card" in out["error"]


def test_ffmpeg_probe_parses_ffprobe_json(secrets, monkeypatch, tmp_path):
    src = tmp_path / "in.mp4"
    src.write_bytes(b"x")
    monkeypatch.setattr(at, "_ffprobe_path", lambda s: "C:/tools/ffprobe.exe")
    monkeypatch.setattr(
        at, "_run", lambda argv, timeout=600: (_FakeProc(0, '{"format": {"duration": "12.5"}}'), "")
    )
    tool = _tools(secrets, {"ffmpeg_probe"})["ffmpeg_probe"]

    out = tool(path=str(src))

    assert out == {"format": {"duration": "12.5"}}
