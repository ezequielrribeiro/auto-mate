"""Composição de tasks: ``series`` e ``parallel``."""

from __future__ import annotations

import concurrent.futures
import typing

from automate.run.context import RunContext, as_context
from automate.run.errors import TaskCancelled, TaskError
from automate.run.task_registry import TaskRegistry


class Composite:
    def __init__(self, kind: str, *task_refs: typing.Any):
        self.kind = kind
        self.task_refs = task_refs

    def run(self, registry_or_context=None) -> bool:
        ctx = as_context(registry_or_context)
        resolved = [_resolve_ref(ref, ctx.registry) for ref in self.task_refs]

        if self.kind == "series":
            return self._run_series(resolved, ctx)

        if self.kind == "parallel":
            return self._run_parallel(resolved, ctx)

        return True

    # ------------------------------------------------------------------ series
    def _run_series(self, resolved, ctx: RunContext) -> bool:
        ok = True
        for task_def in resolved:
            if task_def is None:
                message = "task não encontrada na série"
                if ctx.continue_on_error:
                    ctx.emit("<series>", "failed", error=message)
                    ok = False
                    continue
                raise TaskError(message)

            try:
                if not task_def.run(ctx):
                    ok = False
                    if not ctx.continue_on_error:
                        return False
            except TaskCancelled:
                raise
            except Exception as exc:  # noqa: BLE001 - continue_on_error
                if not ctx.continue_on_error:
                    raise
                ctx.emit(getattr(task_def, "name", "<composite>"), "failed", error=str(exc))
                ok = False

        return ok

    # ------------------------------------------------------------------ parallel
    def _run_parallel(self, resolved, ctx: RunContext) -> bool:
        if not resolved:
            return True

        missing = any(task_def is None for task_def in resolved)
        if missing:
            message = "task não encontrada no parallel"
            if not ctx.continue_on_error:
                raise TaskError(message)
            ctx.emit("<parallel>", "failed", error=message)

        workers = ctx.max_parallel or len(resolved)
        workers = max(1, min(workers, len(resolved)))
        ok = not missing
        errors: list[BaseException] = []
        # A pilha de execução é thread-local: o worker precisa da pilha da
        # thread que chamou o parallel para detectar ciclos (em vez de
        # deadlockar no task_lock da task que já está em execução).
        parent_stack = list(ctx.stack)

        def _run_in_worker(task_def, parent=parent_stack):
            stack = ctx.stack
            stack.clear()
            stack.extend(parent)
            try:
                return task_def.run(ctx)
            finally:
                stack.clear()

        with concurrent.futures.ThreadPoolExecutor(
            max_workers=workers, thread_name_prefix="automate-parallel"
        ) as pool:
            futures = {
                pool.submit(_run_in_worker, task_def): task_def
                for task_def in resolved
                if task_def is not None
            }

            for future in concurrent.futures.as_completed(futures):
                task_def = futures[future]
                try:
                    if not future.result():
                        ok = False
                        if ctx.fail_fast and not ctx.continue_on_error:
                            for pending in futures:
                                pending.cancel()
                            return False
                except TaskCancelled:
                    raise
                except Exception as exc:  # noqa: BLE001 - agrega e decide abaixo
                    ok = False
                    errors.append(exc)
                    ctx.emit(getattr(task_def, "name", "<composite>"), "failed", error=str(exc))
                    if ctx.fail_fast and not ctx.continue_on_error:
                        for pending in futures:
                            pending.cancel()
                        raise

        if errors and not ctx.continue_on_error:
            raise errors[0]
        return ok


def series(*task_refs: typing.Any) -> Composite:
    return Composite("series", *task_refs)


def parallel(*task_refs: typing.Any) -> Composite:
    return Composite("parallel", *task_refs)


def _resolve_ref(ref: typing.Any, registry: TaskRegistry):
    from automate.run.task import TaskDefinition

    if isinstance(ref, Composite):
        return ref
    if isinstance(ref, str):
        return registry.get(ref)
    if isinstance(ref, TaskDefinition):
        return ref
    if callable(ref) and getattr(ref, "_is_task", False):
        name = getattr(ref, "_task_name", None) or getattr(ref, "__name__", None)
        return registry.get(name) if name else None
    return None
