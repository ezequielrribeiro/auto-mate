"""Contexto de execução compartilhado pelas tasks.

O contexto concentra o estado de uma execução (deps já concluídas, pilha para
detectar ciclos, eventos, opções, cache e cancelamento). Ele é passado para
``TaskDefinition.run`` e ``Composite.run``; a API pública continua aceitando um
``TaskRegistry`` para compatibilidade.
"""

from __future__ import annotations

import contextvars
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from automate.run.errors import TaskCancelled

_ACTIVE_CONTEXT = contextvars.ContextVar("automate_active_run", default=None)
_GLOBAL_CANCEL = threading.Event()


def cancel_run() -> None:
    """Cancela a execução corrente na próxima checagem de contexto."""
    _GLOBAL_CANCEL.set()


def clear_cancel() -> None:
    _GLOBAL_CANCEL.clear()


def is_cancelled() -> bool:
    return _GLOBAL_CANCEL.is_set()


def get_active_context() -> "RunContext | None":
    return _ACTIVE_CONTEXT.get()


def set_active_context(context: "RunContext"):
    return _ACTIVE_CONTEXT.set(context)


def reset_active_context(token) -> None:
    _ACTIVE_CONTEXT.reset(token)


@dataclass
class TaskEvent:
    """Evento de ciclo de vida de uma task."""

    task: str
    status: str  # started | success | failed | skipped | retry
    duration: float = 0.0
    error: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        data = {
            "task": self.task,
            "status": self.status,
            "duration_ms": round(self.duration * 1000, 1),
        }
        if self.error:
            data["error"] = self.error
        data.update(self.details)
        return data


EventSink = Callable[[TaskEvent], None]


class RunContext:
    """Estado de uma execução do runner."""

    def __init__(
        self,
        registry,
        *,
        dry_run: bool = False,
        continue_on_error: bool = False,
        fail_fast: bool = True,
        options: dict[str, Any] | None = None,
        cwd=None,
        env: dict[str, str] | None = None,
        event_sink: EventSink | None = None,
        cache=None,
        max_parallel: int | None = None,
        logger=None,
    ):
        self.registry = registry
        self.dry_run = dry_run
        self.continue_on_error = continue_on_error
        self.fail_fast = fail_fast
        self.options = dict(options or {})
        self.cwd = cwd
        self.env = dict(env) if env else None
        self.event_sink = event_sink
        self.cache = cache
        self.logger = logger
        self.max_parallel = max_parallel
        self.events: list[TaskEvent] = []
        self.completed: dict[str, bool] = {}
        self.results: dict[str, Any] = {}
        self._locks: dict[str, threading.RLock] = {}
        self._locks_guard = threading.Lock()
        self._local = threading.local()
        self._cancel = threading.Event()
        self._started_at = time.monotonic()

    # ------------------------------------------------------------------ estado
    @property
    def stack(self) -> list[str]:
        """Pilha de execução da thread atual (detecção de ciclo)."""
        stack = getattr(self._local, "stack", None)
        if stack is None:
            stack = []
            self._local.stack = stack
        return stack

    def task_lock(self, name: str) -> threading.RLock:
        with self._locks_guard:
            lock = self._locks.get(name)
            if lock is None:
                lock = threading.RLock()
                self._locks[name] = lock
            return lock

    def is_done(self, name: str) -> bool:
        return name in self.completed

    def mark_done(self, name: str, ok: bool) -> None:
        with self._locks_guard:
            self.completed[name] = bool(ok)

    # ------------------------------------------------------------------ eventos
    def emit(
        self,
        task: str,
        status: str,
        *,
        duration: float = 0.0,
        error: str = "",
        **details: Any,
    ) -> TaskEvent:
        event = TaskEvent(
            task=task,
            status=status,
            duration=duration,
            error=error,
            details=dict(details),
        )
        self.events.append(event)
        if self.event_sink is not None:
            try:
                self.event_sink(event)
            except Exception:  # noqa: BLE001 - progresso nunca derruba a task
                pass
        return event

    # ------------------------------------------------------------------ cancel
    def cancel(self) -> None:
        self._cancel.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def check_cancel(self) -> None:
        if self.cancelled or _GLOBAL_CANCEL.is_set():
            raise TaskCancelled("execução cancelada", task=self.stack[-1] if self.stack else None)

    # ------------------------------------------------------------------ resumo
    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._started_at

    def summary(self) -> dict[str, Any]:
        return {
            "success": all(self.completed.values()) if self.completed else True,
            "completed": dict(self.completed),
            "events": [event.as_dict() for event in self.events],
            "duration_ms": round(self.elapsed * 1000, 1),
        }


def as_context(registry_or_context) -> RunContext:
    """Aceita ``TaskRegistry`` ou ``RunContext`` e devolve um contexto."""
    if isinstance(registry_or_context, RunContext):
        return registry_or_context
    return RunContext(registry_or_context)
