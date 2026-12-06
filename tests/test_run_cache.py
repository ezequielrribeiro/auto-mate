"""Testes do cache incremental de tasks."""

from __future__ import annotations

from pathlib import Path

from automate.run.api import get_registry
from automate.run.cache import TaskCache
from automate.run.context import RunContext
from automate.run.loader import load_runfile


def _load(tmp_path: Path, source: str, monkeypatch) -> None:
    (tmp_path / "runfile.py").write_text(source, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert load_runfile(None) is True


def test_task_with_inputs_and_outputs_is_skipped_when_fresh(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task(inputs=['src/**/*.txt'], outputs=['out/result.txt'])\n"
        "def build():\n"
        "    import pathlib\n"
        "    pathlib.Path('out').mkdir(exist_ok=True)\n"
        "    pathlib.Path('out/result.txt').write_text('ok')\n"
        "    pathlib.Path('runs.txt').write_text(str(int(pathlib.Path('runs.txt').read_text()) + 1) if pathlib.Path('runs.txt').exists() else '1')\n",
        monkeypatch,
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.txt").write_text("a", encoding="utf-8")

    cache = TaskCache()
    definition = get_registry().get("build")
    assert definition is not None

    assert definition.run(RunContext(get_registry(), cache=cache)) is True
    assert definition.run(RunContext(get_registry(), cache=cache)) is True
    assert (tmp_path / "runs.txt").read_text(encoding="utf-8") == "1"

    (tmp_path / "src" / "a.txt").write_text("changed", encoding="utf-8")
    assert definition.run(RunContext(get_registry(), cache=cache)) is True
    assert (tmp_path / "runs.txt").read_text(encoding="utf-8") == "2"


def test_missing_output_forces_execution(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task(inputs=['src/**/*.txt'], outputs=['out/result.txt'])\n"
        "def build():\n"
        "    import pathlib\n"
        "    pathlib.Path('out').mkdir(exist_ok=True)\n"
        "    pathlib.Path('out/result.txt').write_text('ok')\n",
        monkeypatch,
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.txt").write_text("a", encoding="utf-8")

    cache = TaskCache()
    definition = get_registry().get("build")
    assert definition.run(RunContext(get_registry(), cache=cache)) is True
    (tmp_path / "out" / "result.txt").unlink()

    assert definition.run(RunContext(get_registry(), cache=cache)) is True
    assert (tmp_path / "out" / "result.txt").is_file()


def test_failed_task_is_not_cached(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task(inputs=['src/**/*.txt'], outputs=['out/result.txt'])\n"
        "def build():\n"
        "    return False\n",
        monkeypatch,
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.txt").write_text("a", encoding="utf-8")

    cache = TaskCache()
    definition = get_registry().get("build")
    assert definition.run(RunContext(get_registry(), cache=cache)) is False
    assert "build" not in cache.data.get("tasks", {})
