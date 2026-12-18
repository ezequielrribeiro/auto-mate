"""Testes de ``ps_launch`` (sem shell) e validação de ``PackManifest``."""

import base64
import sys

import pytest

from automate.packs.helpers import proc
from automate.packs.manifest import PackManifest, SubCommand


def test_ps_launch_uses_encoded_command_without_shell(monkeypatch):
    captured = {}

    def fake_popen(argv, **kwargs):
        captured["argv"] = argv
        captured["kwargs"] = kwargs

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(proc.subprocess, "Popen", fake_popen)

    command = 'echo x " & calc & "'
    assert proc.ps_launch(command, width=80, height=25) is True

    argv = captured["argv"]
    assert isinstance(argv, list)
    assert argv[:2] == ["powershell", "-NoProfile"]
    assert "-NoExit" in argv
    assert "-EncodedCommand" in argv
    script = base64.b64decode(argv[-1]).decode("utf-16-le")
    assert command in script
    assert "Host.Size(80,25)" in script
    assert "shell" not in captured["kwargs"]


def test_ps_launch_ignores_non_numeric_size(monkeypatch):
    captured = {}

    def fake_popen(argv, **kwargs):
        captured["argv"] = argv

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(proc.subprocess, "Popen", fake_popen)

    assert proc.ps_launch("echo ok", width="1); calc; (", height=2) is True
    script = base64.b64decode(captured["argv"][-1]).decode("utf-16-le")
    assert "calc" not in script
    assert "Host.Size" not in script


def test_ps_launch_outside_windows_returns_false(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    assert proc.ps_launch("echo ok") is False


def _sub() -> SubCommand:
    return SubCommand("[x]", "modulo:funcao", passthrough=True)


def test_pack_manifest_accepts_valid_command():
    manifest = PackManifest(COMMAND="dev", DESCRIPTION="x", SUBS={"run": _sub()})
    assert manifest.COMMAND == "dev"


@pytest.mark.parametrize("command", ["../evil", "Dev", "a_b", "a b", "a/b", "a:b", ""])
def test_pack_manifest_rejects_invalid_command(command):
    with pytest.raises(ValueError, match="COMMAND inválido"):
        PackManifest(COMMAND=command, DESCRIPTION="x", SUBS={"run": _sub()})
