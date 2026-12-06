"""Portabilidade do MCP: shim exporta o ambiente e o servidor sobe sem Rich."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _clean_env(tmp_path: Path) -> dict:
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in {"PYTHONPATH", "AUTOMATE_PACKS", "AUTOMATE_CONFIG"}
    }
    env["AUTOMATE_HOME"] = str(tmp_path / "home")
    return env


def test_shim_selftest_works_without_env(tmp_path):
    env = _clean_env(tmp_path)
    process = subprocess.run(
        [sys.executable, str(ROOT / "mcp_server.py"), "--selftest"],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )

    assert process.returncode == 0, process.stderr
    assert "automate_execute" in process.stdout
    first, _ = json.JSONDecoder().raw_decode(process.stdout)
    assert first["result"]["serverInfo"]["name"] == "automate"


def test_mcp_server_imports_without_rich(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.mkdir()
    (blocker / "rich.py").write_text(
        "raise ImportError('rich bloqueado no teste')\n", encoding="utf-8"
    )
    env = _clean_env(tmp_path)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(blocker), str(ROOT / "src"), *([os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else [])]
    )
    env["AUTOMATE_PACKS"] = str(ROOT / "packs")

    process = subprocess.run(
        [
            sys.executable,
            "-c",
            "import automate.mcp.server; print('mcp-ok')",
        ],
        cwd=str(tmp_path),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120,
    )

    assert process.returncode == 0, process.stderr
    assert "mcp-ok" in process.stdout
