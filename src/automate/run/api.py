"""API pública do ``runfile.py``."""

from __future__ import annotations

import threading
import typing

from automate.run.context import RunContext
from automate.run.dest import dest
from automate.run.errors import CommandError
from automate.run.pipeline import PipeStream
from automate.run.series_parallel import Composite, parallel, series
from automate.run.src import src
from automate.run.task import TaskDefinition
from automate.run.task_registry import TaskRegistry
from automate.run.transforms import filter, rename, replace, through

_registry = TaskRegistry()
_executor = None
_cmd_lock = threading.RLock()


def task(
    name=None,
    deps=None,
    *,
    options=None,
    inputs=None,
    outputs=None,
    retries: int = 0,
    timeout: float | None = None,
    cwd=None,
    env=None,
    description: str | None = None,
):
    """Registra uma função como task.

    Formas aceitas::

        @task
        def build(): ...

        @task("build", deps=["clean"])
        def _build(): ...

        @task(options={"env": "dev"}, inputs=["src/**/*"], outputs=["dist/**"])
        def deploy(env): ...
    """

    def register(fn):
        task_name = name or fn.__name__
        desc = description if description is not None else (fn.__doc__ or "").strip()
        definition = TaskDefinition(
            task_name,
            fn=fn,
            deps=list(deps or []),
            description=desc,
            options=dict(options or {}),
            inputs=list(inputs or []),
            outputs=list(outputs or []),
            retries=retries,
            timeout=timeout,
            cwd=cwd,
            env=env,
        )
        _registry.register(task_name, definition)
        fn._is_task = True
        fn._task_name = task_name
        fn._task_definition = definition
        return fn

    if callable(name):
        fn = name
        name = None
        return register(fn)

    return register


def cmd(
    command_line: str,
    *,
    check: bool = True,
    cwd=None,
    env=None,
    timeout: float | None = None,
    capture: bool = True,
):
    """Executa um comando da CLI e devolve ``{"success": bool, ...dados}``.

    Por padrão uma falha levanta :class:`CommandError`; use ``check=False`` para
    receber o dicionário com ``success=False``. ``cwd``/``env``/``timeout`` são
    aplicados ao comando da CLI (quando suportados pelo executor).
    """
    if _executor is None:
        message = "Executor não disponível (cmd() usado fora de runfile?)"
        if check:
            raise CommandError(command_line, {"error": message})
        return {"success": False, "error": message}

    kwargs = {}
    if cwd is not None:
        kwargs["cwd"] = cwd
    if env is not None:
        kwargs["env"] = env
    if timeout is not None:
        kwargs["timeout"] = timeout

    with _cmd_lock:
        # ``last_result`` é global no executor; a seção crítica evita que duas
        # tasks paralelas leiam o resultado uma da outra.
        if kwargs and hasattr(_executor, "execute_with_options"):
            output = _executor.execute_with_options(command_line, **kwargs)
        else:
            output = _executor.execute(command_line)
        success, data = _executor.last_result

    payload = dict(data or {})
    payload["success"] = bool(success)
    payload["output"] = output
    if capture:
        print(output)
    if not success and check:
        raise CommandError(command_line, payload)
    return payload


def watch(
    patterns,
    *task_refs,
    debounce: int = 200,
    ignore=None,
    initial: bool = False,
    background: bool = False,
):
    from automate.run.watcher import WatchHandle

    handle = WatchHandle(
        patterns,
        task_refs,
        debounce=debounce,
        ignore=ignore,
        initial=initial,
        registry=get_registry(),
    )
    handle.start(block=not background)
    return handle


def set_executor(executor):
    global _executor
    _executor = executor


def get_executor():
    return _executor


def get_registry() -> TaskRegistry:
    return _registry


def clear_registry():
    _registry.clear()


def run_task(
    name: str,
    *,
    context: RunContext | None = None,
    options: dict | None = None,
    dry_run: bool = False,
    continue_on_error: bool = False,
    cwd=None,
    env=None,
    event_sink=None,
    cache=None,
    max_parallel: int | None = None,
):
    """Executa uma task registrada e devolve ``(ok, contexto)``."""
    ctx = context or RunContext(
        _registry,
        dry_run=dry_run,
        continue_on_error=continue_on_error,
        options=options,
        cwd=cwd,
        env=env,
        event_sink=event_sink,
        cache=cache,
        max_parallel=max_parallel,
    )
    definition = ctx.registry.get(name)
    if definition is None:
        return False, ctx
    return bool(definition.run(ctx)), ctx


def list_tasks() -> dict[str, TaskDefinition]:
    return _registry.all()
