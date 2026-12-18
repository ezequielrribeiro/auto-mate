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


def test_missing_one_of_multiple_outputs_forces_execution(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task(inputs=['src/**/*.txt'], outputs=['out/a.txt', 'out/b.txt'])\n"
        "def build():\n"
        "    import pathlib\n"
        "    pathlib.Path('out').mkdir(exist_ok=True)\n"
        "    pathlib.Path('out/a.txt').write_text('a')\n"
        "    pathlib.Path('out/b.txt').write_text('b')\n"
        "    runs = pathlib.Path('runs.txt')\n"
        "    runs.write_text(str(int(runs.read_text()) + 1) if runs.exists() else '1')\n",
        monkeypatch,
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.txt").write_text("a", encoding="utf-8")

    cache = TaskCache()
    definition = get_registry().get("build")
    assert definition.run(RunContext(get_registry(), cache=cache)) is True
    (tmp_path / "out" / "b.txt").unlink()

    assert cache.outputs_exist(["out/a.txt", "out/b.txt"]) is False
    assert definition.run(RunContext(get_registry(), cache=cache)) is True
    assert (tmp_path / "out" / "b.txt").is_file()
    assert (tmp_path / "runs.txt").read_text(encoding="utf-8") == "2"


def test_failure_invalidates_previous_fresh_record(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task(inputs=['src/**/*.txt'], outputs=['out/result.txt'])\n"
        "def build():\n"
        "    import pathlib\n"
        "    if pathlib.Path('fail.flag').exists():\n"
        "        return False\n"
        "    pathlib.Path('out').mkdir(exist_ok=True)\n"
        "    pathlib.Path('out/result.txt').write_text('ok')\n",
        monkeypatch,
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.txt").write_text("a", encoding="utf-8")

    cache = TaskCache()
    definition = get_registry().get("build")
    assert definition.run(RunContext(get_registry(), cache=cache)) is True
    assert "build" in cache.data["tasks"]

    (tmp_path / "fail.flag").write_text("x", encoding="utf-8")
    (tmp_path / "src" / "a.txt").write_text("changed", encoding="utf-8")
    assert definition.run(RunContext(get_registry(), cache=cache)) is False
    assert "build" not in cache.data["tasks"]


def test_cache_key_includes_task_options(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task(options={'env': 'dev'}, inputs=['src/**/*.txt'], outputs=['out/result.txt'])\n"
        "def build(env):\n"
        "    import pathlib\n"
        "    pathlib.Path('out').mkdir(exist_ok=True)\n"
        "    pathlib.Path('out/result.txt').write_text(env)\n"
        "    runs = pathlib.Path('runs.txt')\n"
        "    runs.write_text(str(int(runs.read_text()) + 1) if runs.exists() else '1')\n",
        monkeypatch,
    )
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.txt").write_text("a", encoding="utf-8")

    cache = TaskCache()
    definition = get_registry().get("build")
    assert definition.run(RunContext(get_registry(), cache=cache, options={"env": "dev"})) is True
    assert definition.run(RunContext(get_registry(), cache=cache, options={"env": "dev"})) is True
    assert (tmp_path / "runs.txt").read_text(encoding="utf-8") == "1"

    assert definition.run(RunContext(get_registry(), cache=cache, options={"env": "prod"})) is True
    assert (tmp_path / "runs.txt").read_text(encoding="utf-8") == "2"
    assert (tmp_path / "out" / "result.txt").read_text(encoding="utf-8") == "prod"
