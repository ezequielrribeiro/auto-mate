"""Testes do watch do task runner."""

from __future__ import annotations

import time

from automate.run.api import get_registry
from automate.run.globs import matches
from automate.run.loader import load_runfile
from automate.run.watcher import DEFAULT_IGNORE, WatchHandle, stop_all


def _wait_for(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_glob_matching(tmp_path):
    assert matches("src/a.txt", "src/**/*.txt", tmp_path)
    assert matches("src/sub/a.txt", "src/**/*.txt", tmp_path)
    assert not matches("out/a.txt", "src/**/*.txt", tmp_path)
    assert matches("src/vendor/a.txt", "src/vendor/**", tmp_path)
    assert matches("src/a.pyc", "*.pyc", tmp_path)


def test_default_ignore_covers_build_dirs(tmp_path):
    assert matches("dist/a.js", DEFAULT_IGNORE, tmp_path)
    assert matches(".git/config", DEFAULT_IGNORE, tmp_path)
    assert not matches("src/a.js", DEFAULT_IGNORE, tmp_path)


def test_watch_runs_initial_and_on_change(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runfile.py").write_text(
        "from automate.run import task\n\n"
        "@task\n"
        "def bump():\n"
        "    with open('count.txt', 'a', encoding='utf-8') as handle:\n"
        "        handle.write('x')\n",
        encoding="utf-8",
    )
    assert load_runfile(None) is True
    (tmp_path / "input.txt").write_text("a", encoding="utf-8")

    handle = WatchHandle(
        "**/*.txt",
        ("bump",),
        debounce=30,
        initial=True,
        registry=get_registry(),
    )
    try:
        handle.start(block=False)
        assert _wait_for(lambda: (tmp_path / "count.txt").exists())
        assert handle.status()["runs"] >= 1

        (tmp_path / "input.txt").write_text("b", encoding="utf-8")
        assert _wait_for(
            lambda: len((tmp_path / "count.txt").read_text(encoding="utf-8")) >= 2
        )
    finally:
        handle.stop()
        stop_all()


def test_watch_ignores_unmatched_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "runfile.py").write_text(
        "from automate.run import task\n\n"
        "@task\n"
        "def bump():\n"
        "    open('count.txt', 'a').write('x')\n",
        encoding="utf-8",
    )
    assert load_runfile(None) is True
    (tmp_path / "input.txt").write_text("a", encoding="utf-8")

    handle = WatchHandle(
        "src/**/*.txt",
        ("bump",),
        debounce=20,
        initial=False,
        registry=get_registry(),
    )
    try:
        handle.start(block=False)
        (tmp_path / "input.txt").write_text("b", encoding="utf-8")
        time.sleep(0.3)
        assert not (tmp_path / "count.txt").exists()
    finally:
        handle.stop()
        stop_all()
