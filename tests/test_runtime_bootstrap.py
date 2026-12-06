"""Runtime: verificação de Python/deps e diagnóstico do uv."""

from __future__ import annotations

from pathlib import Path

import pytest

from automate.bootstrap import deps, runtime

ROOT = Path(__file__).resolve().parents[1]


def test_base_requirements_match_pyproject():
    tomllib = pytest.importorskip("tomllib")
    with (ROOT / "pyproject.toml").open("rb") as fh:
        data = tomllib.load(fh)

    assert list(deps.BASE_REQUIREMENTS) == data["project"]["dependencies"]


def test_ensure_runtime_is_noop_with_deps(monkeypatch):
    monkeypatch.setattr(runtime, "missing_modules", lambda: [])
    runtime.ensure_runtime([])


def test_ensure_runtime_reports_missing_deps(monkeypatch):
    monkeypatch.setattr(runtime, "missing_modules", lambda: ["rich"])
    with pytest.raises(runtime.BootstrapError, match="uv sync"):
        runtime.ensure_runtime([])


def test_runtime_status_reports_uv(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path))
    status = runtime.runtime_status()
    assert "uv" in status
    assert "python" in status
    assert status["state"] == str(tmp_path)
