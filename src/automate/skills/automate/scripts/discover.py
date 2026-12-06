#!/usr/bin/env python
"""Descobre a instalação do Auto-Mate sem caminhos fixos.

Uso:
    python scripts/discover.py [--json]

Saída: root, python, cli, mcp, state_dir, config, overlay, agents.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path


def _expand(value: str | None) -> str | None:
    return str(Path(value).expanduser()) if value else None


def _state_dir() -> Path:
    override = os.environ.get("AUTOMATE_HOME")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "automate"


def _cli() -> list[str]:
    explicit = os.environ.get("AUTOMATE_CLI")
    if explicit:
        return [explicit]
    for name in ("auto-mate", "mate"):
        found = shutil.which(name)
        if found:
            return [found]
    return [sys.executable, "-m", "automate"]


def _mcp() -> list[str]:
    found = shutil.which("automate-mcp")
    if found:
        return [found]
    return [sys.executable, "-m", "automate.mcp"]


def _root(cli: list[str]) -> str | None:
    explicit = os.environ.get("AUTOMATE_ROOT")
    if explicit:
        return str(Path(explicit).expanduser())
    packs = os.environ.get("AUTOMATE_PACKS")
    if packs:
        return str(Path(packs).expanduser().parent)
    try:
        import automate

        return str(Path(automate.__file__).resolve().parent.parent)
    except Exception:
        return None


def discover() -> dict:
    state = _state_dir()
    config = os.environ.get("AUTOMATE_CONFIG") or str(state / "automate.json")
    overlay = str(Path(config).with_name(Path(config).stem + ".local.json"))
    agents_file = state / "agents.json"
    agents = []
    try:
        data = json.loads(agents_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            agents = list(data.values())
    except (OSError, ValueError):
        pass
    cli = _cli()
    return {
        "found": bool(
            shutil.which("auto-mate")
            or shutil.which("mate")
            or os.environ.get("AUTOMATE_CLI")
        ),
        "root": _root(cli),
        "python": _expand(os.environ.get("AUTOMATE_PYTHON")) or sys.executable,
        "cli": cli,
        "cli_display": " ".join(cli),
        "mcp": _mcp(),
        "state_dir": str(state),
        "config": config,
        "overlay": overlay,
        "agents": agents,
    }


def main(argv: list[str] | None = None) -> int:
    data = discover()
    if argv and "--json" not in argv:
        for key, value in data.items():
            print(f"{key}: {value}")
    else:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
