"""Diagnóstico do núcleo: Python, uv, state dir, config, packs e runtime."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from automate import paths, uv, version
from automate.bootstrap.deps import missing_modules
from automate.bootstrap.runtime import MIN_PYTHON


def _check(checks: list[dict], status: str, label: str, detail: str = "") -> None:
    checks.append({"status": status, "label": label, "detail": detail})


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="auto-mate doctor")
    parser.add_argument("--json", action="store_true", help="saída em JSON")
    args = parser.parse_args(argv)

    checks: list[dict] = []

    python_ok = sys.version_info >= MIN_PYTHON
    _check(
        checks,
        "ok" if python_ok else "fail",
        "python",
        sys.version.split()[0]
        + ("" if python_ok else f" (exige {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+)"),
    )

    uv_info = uv.doctor_info()
    _check(
        checks,
        "ok" if uv_info["available"] else "warn",
        "uv",
        uv_info["version"] or "ausente (rode install.ps1 ou instale o uv)",
    )
    _check(
        checks,
        "ok" if uv_info["cli"] else "warn",
        "auto-mate",
        uv_info["cli"] or "binário não encontrado no PATH",
    )
    _check(
        checks,
        "ok" if uv_info["mcp"] else "warn",
        "automate-mcp",
        uv_info["mcp"] or "binário não encontrado no PATH",
    )

    state = paths.state_dir()
    try:
        state.mkdir(parents=True, exist_ok=True)
        probe = state / ".write-test"
        probe.write_text("x", encoding="utf-8")
        probe.unlink()
        _check(checks, "ok", "state dir", str(state))
    except OSError as exc:
        _check(checks, "fail", "state dir", f"{state}: {exc}")

    config = paths.config_file()
    _check(
        checks,
        "ok" if config.is_file() else "warn",
        "config",
        str(config) if config.is_file() else f"ausente ({config}); rode: auto-mate migrate",
    )

    try:
        from automate.plugins import check_duplicates, discover_packs

        entries = discover_packs()
        check_duplicates(entries)
        _check(checks, "ok", "packs", f"{len(entries)} descoberto(s)")
    except Exception as exc:  # noqa: BLE001 - diagnóstico nunca derruba
        _check(checks, "fail", "packs", str(exc))

    missing = missing_modules()
    _check(
        checks,
        "ok" if not missing else "fail",
        "dependências base",
        "ok" if not missing else ", ".join(missing),
    )

    try:
        from automate.integration.skills import installed_agents

        agents = installed_agents()
        _check(
            checks,
            "ok" if agents else "warn",
            "agentes",
            ", ".join(f"{item['id']}={item['path']}" for item in agents)
            or "nenhuma skill instalada; rode: auto-mate setup",
        )
    except Exception as exc:  # noqa: BLE001
        _check(checks, "warn", "agentes", str(exc))

    _check(checks, "ok", "versão", version.__version__)

    if args.json:
        print(json.dumps(checks, indent=2, ensure_ascii=False))
    else:
        for item in checks:
            print(f"[{item['status']:<4}] {item['label']}: {item['detail']}")

    return 0 if all(item["status"] != "fail" for item in checks) else 1
