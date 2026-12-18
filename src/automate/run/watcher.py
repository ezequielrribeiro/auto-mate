"""Watch mode do task runner.

O watcher usa ``watchdog`` para observar arquivos, mas roda as tasks em uma
thread de trabalho com fila e coalescência. Isso evita o problema clássico de
executar builds dentro da thread de eventos e perder/duplicar mudanças.
"""

from __future__ import annotations

import queue
import threading
import time
import typing
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from automate.run.context import RunContext
from automate.run.globs import matches
from automate.run.task_registry import TaskRegistry

_ACTIVE: dict[int, "WatchHandle"] = {}
_ACTIVE_LOCK = threading.Lock()


def active_handles() -> list["WatchHandle"]:
    with _ACTIVE_LOCK:
        return list(_ACTIVE.values())


def stop_all() -> None:
    for handle in active_handles():
        handle.stop()


DEFAULT_IGNORE = (
    ".git/**",
    ".hg/**",
    ".svn/**",
    ".venv/**",
    "venv/**",
    "node_modules/**",
    "__pycache__/**",
    "*.pyc",
    "*.pyo",
    "dist/**",
    "build/**",
    "runs/**",
    ".automate/**",
)


class _Handler(FileSystemEventHandler):
    def __init__(self, handle: "WatchHandle"):
        self.handle = handle

    def on_created(self, event):  # noqa: D401 - watchdog API
        if not event.is_directory:
            self.handle.enqueue(event.src_path, "created")

    def on_modified(self, event):
        if not event.is_directory:
            self.handle.enqueue(event.src_path, "modified")

    def on_moved(self, event):
        if not event.is_directory:
            self.handle.enqueue(event.dest_path, "moved")

    def on_deleted(self, event):
        if not event.is_directory:
            self.handle.enqueue(event.src_path, "deleted")


class WatchHandle:
    """Handle de um watch em execução."""

    def __init__(
        self,
        patterns: typing.Union[str, list[str]],
        task_refs: tuple[typing.Any, ...],
        *,
        debounce: int = 200,
        ignore: typing.Union[str, list[str], None] = None,
        initial: bool = False,
        registry: TaskRegistry | None = None,
        event_sink=None,
        max_parallel: int | None = None,
    ):
        self.patterns = [patterns] if isinstance(patterns, str) else list(patterns)
        self.task_refs = task_refs
        self.debounce = max(0.0, debounce / 1000.0)
        self.ignore = list(DEFAULT_IGNORE)
        if ignore:
            self.ignore.extend([ignore] if isinstance(ignore, str) else list(ignore))
        self.initial = initial
        self.registry = registry
        self.event_sink = event_sink
        self.max_parallel = max_parallel

        self._queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self._stop = threading.Event()
        self._observer: Observer | None = None
        self._worker: threading.Thread | None = None
        self._started_at = 0.0
        self._last_event = ""
        self._runs = 0
        self._errors = 0
        self._lock = threading.RLock()
        # Raiz fixa do watch: `Path.cwd()` é global e muda durante tasks com cwd.
        self._root = Path.cwd().resolve()

    # ------------------------------------------------------------------ estado
    @property
    def running(self) -> bool:
        return bool(self._worker and self._worker.is_alive() and not self._stop.is_set())

    def status(self) -> dict:
        return {
            "running": self.running,
            "patterns": list(self.patterns),
            "ignore": list(self.ignore),
            "debounce_ms": round(self.debounce * 1000),
            "tasks": [
                getattr(ref, "_task_name", None)
                or getattr(ref, "__name__", None)
                or str(ref)
                for ref in self.task_refs
            ],
            "runs": self._runs,
            "errors": self._errors,
            "last_event": self._last_event,
            "uptime_s": round(time.monotonic() - self._started_at, 1)
            if self._started_at
            else 0,
        }

    # ------------------------------------------------------------------ início
    def start(self, *, block: bool = True) -> "WatchHandle":
        if self.running:
            if block:
                self.join()
            return self

        cwd = self._root = Path.cwd().resolve()
        self._started_at = time.monotonic()
        self._stop.clear()

        if self.initial:
            self._run_batch([], "initial")

        self._worker = threading.Thread(
            target=self._work, name="automate-watch", daemon=True
        )
        self._worker.start()

        observer = Observer()
        observer.schedule(_Handler(self), str(cwd), recursive=True)
        observer.start()
        self._observer = observer
        with _ACTIVE_LOCK:
            _ACTIVE[id(self)] = self
        self._emit(f"watch ativo: {', '.join(self.patterns)}")

        if block:
            try:
                self.join()
            except KeyboardInterrupt:
                self.stop()
        return self

    def join(self, timeout: float | None = None) -> None:
        if self._worker is not None:
            self._worker.join(timeout)
        elif self._observer is not None:
            self._observer.join(timeout)

    def stop(self) -> None:
        self._stop.set()
        with _ACTIVE_LOCK:
            _ACTIVE.pop(id(self), None)
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=5)
            except Exception:  # noqa: BLE001
                pass
            self._observer = None
        if self._worker is not None:
            self._worker.join(timeout=5)
            self._worker = None
        self._emit("watch encerrado")

    # ------------------------------------------------------------------ eventos
    def enqueue(self, path: str, event: str) -> None:
        if self._stop.is_set():
            return
        cwd = self._root
        try:
            candidate = Path(path)
        except (TypeError, ValueError):
            return
        if self.ignore and matches(candidate, self.ignore, cwd):
            return
        if not matches(candidate, self.patterns, cwd):
            return
        self._last_event = event
        self._queue.put((str(candidate), event))

    def _work(self) -> None:
        while not self._stop.is_set():
            try:
                first = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue

            batch = [first]
            deadline = time.monotonic() + self.debounce
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                try:
                    batch.append(self._queue.get(timeout=remaining))
                except queue.Empty:
                    break

            # Drena eventos que chegaram durante o debounce.
            while True:
                try:
                    batch.append(self._queue.get_nowait())
                except queue.Empty:
                    break

            paths = sorted({item[0] for item in batch})
            self._run_batch(paths, batch[-1][1])

    def _run_batch(self, paths: list[str], event: str) -> None:
        with self._lock:
            self._runs += 1
            label = paths[0] if len(paths) == 1 else f"{len(paths)} arquivo(s)"
            self._emit(f"mudança ({event}): {label}")
            context = RunContext(
                self.registry,
                event_sink=self.event_sink,
                max_parallel=self.max_parallel,
            )
            for ref in self.task_refs:
                definition = _resolve(ref, self.registry)
                if definition is None:
                    self._errors += 1
                    self._emit(f"task não encontrada: {ref!r}")
                    continue
                try:
                    if not definition.run(context):
                        self._errors += 1
                        self._emit(f"task falhou: {definition.name}")
                except Exception as exc:  # noqa: BLE001 - watch continua vivo
                    self._errors += 1
                    self._emit(f"erro em {definition.name}: {exc}")

    def _emit(self, message: str) -> None:
        line = f"[run:watch] {message}"
        try:
            from automate.packs.progress import publish

            if publish(line):
                return
        except Exception:  # noqa: BLE001
            pass
        print(line)


def _resolve(ref, registry: TaskRegistry):
    from automate.run.series_parallel import _resolve_ref

    if registry is None:
        from automate.run.api import get_registry

        registry = get_registry()
    return _resolve_ref(ref, registry)


# Compatibilidade com o nome antigo.
Watcher = WatchHandle
