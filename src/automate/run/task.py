"""Definição de uma task do runfile."""

from __future__ import annotations

import asyncio
import contextlib
import inspect
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from pathlib import Path
from typing import Any, Callable

from automate.run.context import RunContext, as_context
from automate.run.errors import (
    TaskCancelled,
    TaskCycleError,
    TaskFailed,
    TaskTimeoutError,
)
from automate.run.options import TaskOption, coerce_options, normalize_options
from automate.run.task_registry import TaskRegistry

_ENV_LOCK = threading.RLock()


@contextlib.contextmanager
def _working_directory(path: Path | str | None):
    if path is None:
        yield
        return
    previous = Path.cwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(previous)


@contextlib.contextmanager
def _environment(updates: dict[str, str] | None):
    if not updates:
        yield
        return
    previous = {key: os.environ.get(key) for key in updates}
    os.environ.update({str(key): str(value) for key, value in updates.items()})
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _run_awaitable(awaitable):
    """Executa uma coroutine a partir de código síncrono."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(awaitable)

    # Já existe um loop nesta thread (TUI): executa em uma thread dedicada.
    result: dict[str, Any] = {}

    def _runner():
        try:
            result["value"] = asyncio.run(awaitable)
        except BaseException as exc:  # noqa: BLE001 - repassa para a thread atual
            result["error"] = exc

    thread = threading.Thread(target=_runner, name="automate-awaitable")
    thread.start()
    thread.join()
    if "error" in result:
        raise result["error"]
    return result.get("value")


class TaskDefinition:
    """Task registrada no runfile.

    ``run`` aceita um :class:`RunContext` ou, por compatibilidade, um
    :class:`TaskRegistry`.
    """

    def __init__(
        self,
        name: str,
        fn: Callable | None = None,
        deps: list[str] | None = None,
        description: str = "",
        *,
        options: dict[str, Any] | None = None,
        inputs: list[str] | tuple[str, ...] | None = None,
        outputs: list[str] | tuple[str, ...] | None = None,
        retries: int = 0,
        timeout: float | None = None,
        cwd: str | Path | None = None,
        env: dict[str, str] | None = None,
    ):
        self.name = name
        self.fn = fn
        self.deps = deps or []
        self.description = description
        self.options: dict[str, TaskOption] = normalize_options(options)
        self.inputs = list(inputs or [])
        self.outputs = list(outputs or [])
        self.retries = max(0, int(retries or 0))
        self.timeout = timeout
        self.cwd = cwd
        self.env = dict(env) if env else None

    # ------------------------------------------------------------------ execução
    def run(self, registry_or_context=None) -> bool:
        ctx = as_context(registry_or_context)
        return self._run(ctx)

    def _run(self, ctx: RunContext) -> bool:
        ctx.check_cancel()

        if self.name in ctx.stack:
            chain = " -> ".join([*ctx.stack, self.name])
            raise TaskCycleError(f"ciclo de dependências: {chain}", task=self.name)

        with ctx.task_lock(self.name):
            if ctx.is_done(self.name):
                return ctx.completed[self.name]

            ctx.stack.append(self.name)
            started = time.monotonic()
            ctx.emit(self.name, "started")
            try:
                for dep_name in self.deps:
                    dep = ctx.registry.get(dep_name)
                    if dep is None:
                        raise TaskFailed(
                            f"dependência '{dep_name}' não encontrada para task '{self.name}'",
                            task=self.name,
                            data={"dependency": dep_name},
                        )
                    if not dep._run(ctx):
                        ctx.mark_done(self.name, False)
                        ctx.emit(
                            self.name,
                            "failed",
                            duration=time.monotonic() - started,
                            error=f"dependência '{dep_name}' falhou",
                        )
                        return False

                if ctx.dry_run:
                    ctx.mark_done(self.name, True)
                    ctx.emit(self.name, "skipped", details={"reason": "dry-run"})
                    return True

                if self._is_cached(ctx):
                    ctx.mark_done(self.name, True)
                    ctx.emit(self.name, "skipped", details={"reason": "cache"})
                    return True

                result = self._execute(ctx)
                ok = self._consume(result, ctx)
                ctx.mark_done(self.name, ok)
                duration = time.monotonic() - started
                if ok:
                    ctx.emit(self.name, "success", duration=duration)
                    if ctx.cache is not None:
                        try:
                            ctx.cache.record(
                                self, duration, ok=True, options=ctx.options
                            )
                        except Exception:  # noqa: BLE001 - cache não derruba a task
                            pass
                else:
                    self._invalidate_cache(ctx)
                    ctx.emit(
                        self.name,
                        "failed",
                        duration=time.monotonic() - started,
                        error="task retornou False",
                    )
                return ok
            except TaskCancelled:
                self._invalidate_cache(ctx)
                ctx.mark_done(self.name, False)
                ctx.emit(
                    self.name,
                    "failed",
                    duration=time.monotonic() - started,
                    error="cancelada",
                )
                raise
            except Exception as exc:
                self._invalidate_cache(ctx)
                ctx.mark_done(self.name, False)
                ctx.emit(
                    self.name,
                    "failed",
                    duration=time.monotonic() - started,
                    error=str(exc),
                )
                raise
            finally:
                if ctx.stack and ctx.stack[-1] == self.name:
                    ctx.stack.pop()
                elif self.name in ctx.stack:
                    ctx.stack.remove(self.name)

    def _is_cached(self, ctx: RunContext) -> bool:
        if ctx.cache is None or not self.inputs:
            return False
        try:
            return bool(ctx.cache.is_fresh(self, options=ctx.options))
        except Exception:  # noqa: BLE001 - cache nunca impede a execução
            return False

    def _invalidate_cache(self, ctx: RunContext) -> None:
        if ctx.cache is None:
            return
        try:
            ctx.cache.invalidate(self.name)
        except Exception:  # noqa: BLE001 - cache nunca derruba a task
            pass

    def _execute(self, ctx: RunContext):
        attempts = self.retries + 1
        last_error: Exception | None = None

        for attempt in range(1, attempts + 1):
            ctx.check_cancel()
            try:
                return self._execute_once(ctx)
            except TaskCancelled:
                raise
            except TaskTimeoutError:
                # A thread do worker pode continuar viva: não disparar uma
                # segunda execução concorrente da mesma task.
                raise
            except Exception as exc:  # noqa: BLE001 - retry controlado
                last_error = exc
                if attempt >= attempts:
                    raise
                delay = min(2 ** (attempt - 1), 5)
                ctx.emit(
                    self.name,
                    "retry",
                    error=str(exc),
                    details={"attempt": attempt, "delay_s": delay},
                )
                if delay:
                    time.sleep(delay)

        if last_error is not None:  # pragma: no cover - defensivo
            raise last_error
        raise TaskFailed(f"task '{self.name}' não produziu resultado", task=self.name)

    def _execute_once(self, ctx: RunContext):
        cwd = self._task_cwd(ctx)
        env = self._task_env(ctx)

        def run():
            # cwd/env são globais no processo; quando uma task os define, a
            # execução é serializada para não corromper tarefas paralelas. O
            # lock e a troca de cwd/env ficam no próprio worker: se houver
            # timeout, o worker mantém o lock até terminar de verdade.
            lock = _ENV_LOCK if (cwd is not None or env) else contextlib.nullcontext()
            with lock:
                with _working_directory(cwd), _environment(env):
                    return self._call(ctx)

        if self.timeout and self.timeout > 0:
            return self._call_with_timeout(run)
        return run()

    def _task_cwd(self, ctx: RunContext) -> Path | None:
        raw = self.cwd if self.cwd is not None else ctx.cwd
        if raw is None:
            return None
        if self.cwd is None:
            # `ctx.cwd` já é relativo ao cwd do processo; não prefixar de novo.
            return Path(raw)
        path = Path(self.cwd)
        if path.is_absolute():
            return path
        base = Path(ctx.cwd).resolve() if ctx.cwd is not None else Path.cwd()
        return base / path

    def _task_env(self, ctx: RunContext) -> dict[str, str] | None:
        merged = dict(ctx.env or {})
        if self.env:
            merged.update(self.env)
        return merged or None

    def _call_with_timeout(self, call):
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="automate-task")
        future = pool.submit(call)
        try:
            result = future.result(timeout=self.timeout)
        except FuturesTimeoutError:
            future.cancel()
            pool.shutdown(wait=False, cancel_futures=True)
            raise TaskTimeoutError(
                f"task '{self.name}' excedeu {self.timeout:g}s",
                task=self.name,
            ) from None
        except Exception:
            pool.shutdown(wait=False, cancel_futures=True)
            raise
        pool.shutdown(wait=True)
        return result

    def _call(self, ctx: RunContext):
        if self.fn is None:
            raise TaskFailed(f"task '{self.name}' não possui função", task=self.name)

        kwargs = self._call_kwargs(ctx)
        result = self.fn(**kwargs)
        if inspect.isawaitable(result):
            try:
                if self.timeout and self.timeout > 0:
                    result = _run_awaitable(
                        asyncio.wait_for(result, timeout=self.timeout)
                    )
                else:
                    result = _run_awaitable(result)
            except (TimeoutError, asyncio.TimeoutError):
                raise TaskTimeoutError(
                    f"task '{self.name}' excedeu {self.timeout:g}s",
                    task=self.name,
                ) from None
        return result

    def default_option_values(self) -> dict[str, Any]:
        return {
            name: option.default_value()
            for name, option in self.options.items()
            if option.has_default
        }

    def coerce_options(self, raw: dict[str, Any]) -> dict[str, Any]:
        return coerce_options(raw, self.options)

    def _call_kwargs(self, ctx: RunContext) -> dict[str, Any]:
        try:
            signature = inspect.signature(self.fn)
        except (TypeError, ValueError):  # pragma: no cover - builtins
            return {}

        accepts_kwargs = any(
            param.kind is inspect.Parameter.VAR_KEYWORD
            for param in signature.parameters.values()
        )

        available = self.default_option_values()
        for name, value in ctx.options.items():
            spec = self.options.get(name)
            if spec is None:
                available[name] = value
                continue
            try:
                available[name] = spec.coerce(value)
            except ValueError as exc:
                raise TaskFailed(str(exc), task=self.name) from None

        for name, option in self.options.items():
            if option.required and name not in available:
                raise TaskFailed(
                    f"parâmetro obrigatório ausente para task '{self.name}': --{name}",
                    task=self.name,
                )

        kwargs: dict[str, Any] = {}
        for name, param in signature.parameters.items():
            if param.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue
            if name in available:
                kwargs[name] = available[name]

        if accepts_kwargs:
            for name, value in available.items():
                kwargs.setdefault(name, value)

        return kwargs

    def _consume(self, result, ctx: RunContext) -> bool:
        from automate.run.pipeline import PipeStream
        from automate.run.series_parallel import Composite

        if inspect.isawaitable(result):
            result = _run_awaitable(result)

        if isinstance(result, Composite):
            return bool(result.run(ctx))

        if isinstance(result, PipeStream):
            # Consome o pipeline: sem isso ``return src(...).pipe(dest(...))``
            # não escreveria nada, pois PipeStream é preguiçoso.
            for _ in result:
                pass
            return True

        if isinstance(result, dict) and "success" in result:
            return bool(result["success"])

        if result is False:
            return False

        return True
