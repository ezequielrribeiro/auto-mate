"""Testes comportamentais do task runner (``automate.run``)."""

from __future__ import annotations

from pathlib import Path

import pytest

from automate.run import api
from automate.run.api import cmd, get_registry
from automate.run.context import RunContext, cancel_run, clear_cancel
from automate.run.errors import CommandError, TaskCycleError, TaskTimeoutError
from automate.run.loader import load_runfile


def _load(tmp_path: Path, source: str, monkeypatch) -> None:
    (tmp_path / "runfile.py").write_text(source, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    assert load_runfile(None) is True


def _run(name: str, **kwargs) -> bool:
    definition = get_registry().get(name)
    assert definition is not None, name
    return bool(definition.run(RunContext(get_registry(), **kwargs)))


def test_task_returning_false_fails(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task\n"
        "def fails():\n"
        "    return False\n",
        monkeypatch,
    )

    assert _run("fails") is False


def test_series_stops_on_false(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task, series\n\n"
        "@task\n"
        "def fails():\n"
        "    return False\n\n"
        "@task\n"
        "def after():\n"
        "    open('after.txt', 'w').write('x')\n\n"
        "@task\n"
        "def flow():\n"
        "    return series('fails', 'after')\n",
        monkeypatch,
    )

    assert _run("flow") is False
    assert not (tmp_path / "after.txt").exists()


def test_series_continues_when_configured(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task, series\n\n"
        "@task\n"
        "def fails():\n"
        "    return False\n\n"
        "@task\n"
        "def after():\n"
        "    open('after.txt', 'w').write('x')\n\n"
        "@task\n"
        "def flow():\n"
        "    return series('fails', 'after')\n",
        monkeypatch,
    )

    assert _run("flow", continue_on_error=True) is False
    assert (tmp_path / "after.txt").exists()


def test_parallel_propagates_exception(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task, parallel\n\n"
        "@task\n"
        "def boom():\n"
        "    raise RuntimeError('falhou')\n\n"
        "@task\n"
        "def ok():\n"
        "    return True\n\n"
        "@task\n"
        "def flow():\n"
        "    return parallel('ok', 'boom')\n",
        monkeypatch,
    )

    with pytest.raises(RuntimeError, match="falhou"):
        _run("flow")


def test_parallel_false_fails(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task, parallel\n\n"
        "@task\n"
        "def fails():\n"
        "    return False\n\n"
        "@task\n"
        "def ok():\n"
        "    return True\n\n"
        "@task\n"
        "def flow():\n"
        "    return parallel('ok', 'fails')\n",
        monkeypatch,
    )

    assert _run("flow") is False


def test_dependencies_are_deduplicated(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "counter = []\n\n"
        "@task\n"
        "def base():\n"
        "    counter.append(1)\n\n"
        "@task(deps=['base'])\n"
        "def left():\n"
        "    pass\n\n"
        "@task(deps=['base'])\n"
        "def right():\n"
        "    pass\n\n"
        "@task(deps=['left', 'right'])\n"
        "def top():\n"
        "    pass\n",
        monkeypatch,
    )

    assert _run("top") is True
    module = __import__("runfile_module")
    assert module.counter == [1]


def test_dependency_cycle_is_reported(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task(deps=['b'])\n"
        "def a():\n"
        "    pass\n\n"
        "@task(deps=['a'])\n"
        "def b():\n"
        "    pass\n",
        monkeypatch,
    )

    with pytest.raises(TaskCycleError, match="ciclo"):
        _run("a")


def test_nested_composites(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task, series, parallel\n\n"
        "@task\n"
        "def a():\n"
        "    open('a.txt', 'w').write('a')\n\n"
        "@task\n"
        "def b():\n"
        "    open('b.txt', 'w').write('b')\n\n"
        "@task\n"
        "def c():\n"
        "    open('c.txt', 'w').write('c')\n\n"
        "@task\n"
        "def flow():\n"
        "    return series(series('a', 'b'), parallel('c'))\n",
        monkeypatch,
    )

    assert _run("flow") is True
    assert all((tmp_path / f"{name}.txt").is_file() for name in "abc")


def test_pipeline_returned_by_task_is_consumed(tmp_path, monkeypatch):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "a.txt").write_text("a", encoding="utf-8")
    _load(
        tmp_path,
        "from automate.run import task, src, dest\n\n"
        "@task\n"
        "def build():\n"
        "    return src('in/*.txt').pipe(dest('out'))\n",
        monkeypatch,
    )

    assert _run("build") is True
    assert (tmp_path / "out" / "a.txt").read_text(encoding="utf-8") == "a"


def test_async_task_is_awaited(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task\n"
        "async def async_task():\n"
        "    open('async.txt', 'w').write('ok')\n"
        "    return True\n",
        monkeypatch,
    )

    assert _run("async_task") is True
    assert (tmp_path / "async.txt").read_text(encoding="utf-8") == "ok"


def test_async_exception_is_propagated(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task\n"
        "async def async_task():\n"
        "    raise RuntimeError('async falhou')\n",
        monkeypatch,
    )

    with pytest.raises(RuntimeError, match="async falhou"):
        _run("async_task")


def test_task_timeout(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task(timeout=0.05)\n"
        "def slow():\n"
        "    import time\n"
        "    time.sleep(0.5)\n",
        monkeypatch,
    )

    import time

    started = time.monotonic()
    with pytest.raises(TaskTimeoutError, match="excedeu"):
        _run("slow")
    assert time.monotonic() - started < 0.4


def test_task_retries(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "attempts = []\n\n"
        "@task(retries=1)\n"
        "def flaky():\n"
        "    attempts.append(1)\n"
        "    if len(attempts) == 1:\n"
        "        raise RuntimeError('primeira')\n"
        "    return True\n",
        monkeypatch,
    )

    assert _run("flaky") is True
    assert __import__("runfile_module").attempts == [1, 1]


def test_async_parallel(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task, parallel\n\n"
        "@task\n"
        "async def a():\n"
        "    open('a.txt', 'w').write('a')\n\n"
        "@task\n"
        "async def b():\n"
        "    open('b.txt', 'w').write('b')\n\n"
        "@task\n"
        "def flow():\n"
        "    return parallel('a', 'b')\n",
        monkeypatch,
    )

    assert _run("flow") is True
    assert (tmp_path / "a.txt").is_file()
    assert (tmp_path / "b.txt").is_file()


def test_global_cancel_stops_next_task(tmp_path, monkeypatch):
    _load(
        tmp_path,
        "from automate.run import task\n\n"
        "@task\n"
        "def touch():\n"
        "    open('touch.txt', 'w').write('x')\n",
        monkeypatch,
    )
    cancel_run()
    try:
        with pytest.raises(Exception, match="cancelada"):
            _run("touch")
    finally:
        clear_cancel()


def test_cmd_failure_raises_by_default(monkeypatch):
    class FakeExecutor:
        last_result = (False, {"error": "falhou"})

        def execute(self, line):
            return "saida"

    monkeypatch.setattr(api, "_executor", FakeExecutor())

    with pytest.raises(CommandError, match="falhou"):
        cmd("/qualquer")

    result = cmd("/qualquer", check=False)
    assert result["success"] is False
    assert result["output"] == "saida"


def test_cmd_passes_execution_options(monkeypatch):
    class FakeExecutor:
        last_result = (True, None)
        received = None

        def execute_with_options(self, line, **kwargs):
            self.received = kwargs
            return "ok"

    fake = FakeExecutor()
    monkeypatch.setattr(api, "_executor", fake)

    cmd("/qualquer", cwd=".", env={"A": "b"}, timeout=2)

    assert fake.received == {"cwd": ".", "env": {"A": "b"}, "timeout": 2}


def test_cmd_does_not_overwrite_success(monkeypatch):
    class FakeExecutor:
        last_result = (True, {"success": False, "value": 1})

        def execute(self, line):
            return "ok"

    monkeypatch.setattr(api, "_executor", FakeExecutor())

    assert cmd("/qualquer", check=False)["success"] is True
