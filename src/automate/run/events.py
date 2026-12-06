"""Log estruturado (JSONL) de execuções do task runner."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from automate.run.context import TaskEvent


class JsonlEventLogger:
    """Grava cada evento como uma linha JSON em ``state/workspace/dev/runs``."""

    def __init__(self, path: str | Path | None = None):
        if path is None:
            try:
                from automate.paths import pack_state_dir

                root = pack_state_dir("dev") / "runs"
            except Exception:  # noqa: BLE001 - sem platformdirs, usa o projeto
                root = Path.cwd() / ".automate" / "runs"
            stamp = time.strftime("%Y%m%d-%H%M%S")
            path = root / f"{stamp}-{os.getpid()}.jsonl"
        self.path = Path(path)
        self._ready = False

    def _ensure(self) -> None:
        if self._ready:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._ready = True

    def __call__(self, event: TaskEvent) -> None:
        try:
            self._ensure()
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event.as_dict(), ensure_ascii=False) + "\n")
        except OSError:
            pass

    def close(self) -> None:
        self._ready = False


class CompositeSink:
    def __init__(self, *sinks):
        self.sinks = [sink for sink in sinks if sink is not None]

    def __call__(self, event: TaskEvent) -> None:
        for sink in self.sinks:
            try:
                sink(event)
            except Exception:  # noqa: BLE001
                pass
