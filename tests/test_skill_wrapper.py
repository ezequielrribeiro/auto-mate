"""Wrapper da skill: execução pelo agente não usa clipboard."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "src" / "automate" / "skills" / "automate" / "scripts"


def _load():
    if str(SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIR))
    spec = importlib.util.spec_from_file_location("skill_mate", SCRIPT_DIR / "mate.py")
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def test_wrapper_disables_clipboard(monkeypatch):
    module = _load()
    monkeypatch.setattr(module, "discover", lambda: {"cli": ["auto-mate"]})
    captured = {}

    def fake_call(command, env=None):
        captured["command"] = command
        captured["env"] = env or {}
        return 0

    monkeypatch.setattr(module.subprocess, "call", fake_call)

    assert module.main(["/doctor"]) == 0
    assert captured["command"] == ["auto-mate", "/doctor"]
    assert captured["env"]["AUTOMATE_NO_CLIPBOARD"] == "1"
