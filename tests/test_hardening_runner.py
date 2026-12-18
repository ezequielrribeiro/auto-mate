"""Regressões do runner: globs, cwd, parallel, timeout e watcher."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from automate.command import Command
from automate.executor import CommandExecutor
from automate.registry import CommandRegistry
from automate.run.api import get_registry
from automate.run.context import RunContext
from automate.run.errors import TaskCycleError
from automate.run.globs import resolve_files
from automate.run.loader import load_runfile
from automate.run.src import src


def _load(tmp_path: Path, source: str, monkeypatch) -> None:
    (tmp_path / "runfile.py").write_text(source, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert load_runfile(None) is True


def test_negation_with_relative_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src" / "vendor").mkdir(parents=True)
    (tmp_path / "src" / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "src" / "vendor" / "b.txt").write_text("b", encoding="utf-8")

    files = resolve_files(["src/**/*.txt", "!src/vendor/**"], cwd=".")
    assert [path.name for path in files] == ["a.txt"]

    vinyls = list(src(["src/**/*.txt", "!src/vendor/**"], cwd="."))
    assert [vinyl.relative.as_posix() for vinyl in vinyls] == ["a.txt"]


def test_ignore_with_relative_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src" / "vendor").mkdir(parents=True)
    (tmp_path / "src" / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "src" / "vendor" / "b.txt").write_text("b", encoding="utf-8")

    files = resolve_files("src/**/*.txt", cwd=".", ignore=["src/vendor/**"])
    assert [path.name for path in files] == ["a.txt"]


def test_src_preserves_symlink_flag(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "real.txt"
    target.write_text("x", encoding="utf-8")
    links = tmp_path / "links"
    links.mkdir()
    link = links / "alias.txt"
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("criar symlink exige privilégio neste ambiente")

    files = list(src("links/**/*.txt"))
    assert len(files) == 1
    assert files[0].is_symlink is True


def test_src_with_braces_uses_common_base(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "lib").mkdir()
    (tmp_path / "src" / "a.js").write_text("a", encoding="utf-8")
    (tmp_path / "lib" / "b.js").write_text("b", encoding="utf-8")

    files = list(src("{src,lib}/*.js"))

    assert sorted(vinyl.relative.as_posix() for vinyl in files) == [
        "lib/b.js",
        "src/a.js",
    ]


def test_task_cwd_relative_is_not_duplicated(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task\n"
        "def build():\n"
        "    import pathlib\n"
        "    pathlib.Path('marker.txt').write_text('ok')\n",
        monkeypatch,
    )
    (tmp_path / "sub").mkdir()

    definition = get_registry().get("build")
    assert definition.run(RunContext(get_registry(), cwd="sub")) is True
    assert (tmp_path / "sub" / "marker.txt").is_file()


def test_parallel_missing_task_with_continue_on_error_fails(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task, parallel\n\n"
        "@task\n"
        "def ok():\n"
        "    return True\n\n"
        "@task\n"
        "def flow():\n"
        "    return parallel('ok', 'nao_existe')\n",
        monkeypatch,
    )

    definition = get_registry().get("flow")
    assert definition.run(RunContext(get_registry(), continue_on_error=True)) is False


def test_parallel_self_cycle_raises_instead_of_deadlocking(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task, parallel\n\n"
        "@task\n"
        "def a():\n"
        "    return parallel('a')\n",
        monkeypatch,
    )

    definition = get_registry().get("a")
    with pytest.raises(TaskCycleError):
        definition.run(RunContext(get_registry()))


def test_timeout_worker_does_not_overwrite_last_result():
    class Slow(Command):
        name = "slow"
        description = "lento"

        def execute(self, args):
            time.sleep(0.3)
            return True, {"ok": True}

    registry = CommandRegistry()
    slow = Slow()
    registry.register("/slow", slow)
    executor = CommandExecutor(registry)

    output = executor.execute_with_options("/slow", timeout=0.05)
    expected = (False, {"error": "timeout após 0.05s"})
    assert "excedeu" in output
    assert executor.last_result == expected

    time.sleep(0.5)
    assert executor.last_result == expected


def test_watch_enqueue_uses_stored_root(tmp_path, monkeypatch):
    from automate.run.watcher import WatchHandle

    monkeypatch.chdir(tmp_path)
    handle = WatchHandle("src/**/*.txt", ())
    other = tmp_path / "other"
    other.mkdir()
    monkeypatch.chdir(other)

    handle.enqueue(str(tmp_path / "src" / "a.txt"), "modified")
    handle.enqueue(str(tmp_path / "node_modules" / "x.txt"), "modified")

    items = []
    while not handle._queue.empty():
        items.append(handle._queue.get_nowait())
    assert [path for path, _event in items] == [str(tmp_path / "src" / "a.txt")]
