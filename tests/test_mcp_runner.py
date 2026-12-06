"""Runner do MCP: subprocesso do CLI sem clipboard."""

from __future__ import annotations

import subprocess

from automate.mcp import runner


def test_invoke_sets_no_clipboard(monkeypatch):
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["env"] = kwargs.get("env") or {}
        return subprocess.CompletedProcess(command, 0, stdout="ok", stderr="")

    monkeypatch.setattr(runner.subprocess, "run", fake_run)

    text, is_error = runner.invoke(["doctor"], timeout=30, max_chars=1000)

    assert (text, is_error) == ("ok", False)
    assert captured["env"]["AUTOMATE_NO_CLIPBOARD"] == "1"
