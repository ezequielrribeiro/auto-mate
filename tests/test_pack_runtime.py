"""Dependências de runtime por pack (``state/packs/<command>/deps.json``)."""

import json
import sys
from pathlib import Path

import pytest

from automate.packs import runtime


def test_paths_ficam_no_state(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path))

    assert runtime.deps_dir("demo") == tmp_path / "packs" / "demo"
    assert runtime.pack_deps_dir("demo") == runtime.deps_dir("demo")
    assert runtime.pack_python("demo") == sys.executable
    assert runtime.python_path("demo") == Path(sys.executable)


def test_current_exige_marker_atualizado(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path))
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("pyperclip\n", encoding="utf-8")

    assert runtime.current("demo", requirements) is False

    runtime.marker_path("demo").parent.mkdir(parents=True)
    runtime.marker_path("demo").write_text(
        json.dumps(
            {"requirements_sha": runtime.requirements_fingerprint(requirements)}
        ),
        encoding="utf-8",
    )
    assert runtime.current("demo", requirements) is True

    requirements.write_text("sqlglot\n", encoding="utf-8")
    assert runtime.current("demo", requirements) is False


def test_ensure_nao_reinstala_quando_esta_atual(monkeypatch):
    monkeypatch.setattr(
        runtime, "current", lambda command, requirements=None: True
    )
    monkeypatch.setattr(
        runtime, "create_deps", lambda *a, **k: pytest.fail("não deveria reinstalar")
    )

    runtime.ensure_deps("demo", None)


def test_remove_deps(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path))
    runtime.marker_path("demo").parent.mkdir(parents=True)
    runtime.marker_path("demo").write_text("{}", encoding="utf-8")

    runtime.remove_deps("demo")

    assert not runtime.marker_path("demo").exists()


def test_create_deps_uses_uv_pip_install(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path))
    requirements = tmp_path / "requirements.txt"
    requirements.write_text("sqlglot\n", encoding="utf-8")
    calls = {}

    def fake_install(python, reqs, **kwargs):
        calls["install"] = (str(python), str(reqs), kwargs)

    monkeypatch.setattr(runtime.uv, "pip_install", fake_install)
    monkeypatch.setattr(runtime.uv, "version", lambda: "0.13")

    target = runtime.create_deps("demo", requirements)

    assert target == tmp_path / "packs" / "demo"
    assert calls["install"][0] == sys.executable
    assert calls["install"][1] == str(requirements)
    assert runtime.installed("demo") is True
