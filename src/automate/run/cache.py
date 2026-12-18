"""Cache incremental simples para tasks com ``inputs``/``outputs``.

O cache mora em ``.automate/run-cache.json`` no diretório do runfile. A
fingerprint padrão usa ``size`` + ``mtime_ns``; a opção ``hash`` inclui SHA-256
para quem precisa de precisão maior.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from automate.run.globs import expand_braces, resolve_files, split_patterns


def _options_key(options) -> dict:
    """Representação estável das opções para compor a chave do cache."""
    try:
        return json.loads(
            json.dumps(options or {}, sort_keys=True, default=str, ensure_ascii=False)
        )
    except (TypeError, ValueError):
        return {"__repr__": repr(options)}


def _file_fingerprint(path: Path, *, use_hash: bool) -> dict[str, Any]:
    stat = path.stat()
    data: dict[str, Any] = {
        "size": stat.st_size,
        "mtime_ns": stat.st_mtime_ns,
    }
    if use_hash:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        data["sha256"] = digest.hexdigest()
    return data


class TaskCache:
    def __init__(
        self,
        root: str | Path | None = None,
        *,
        enabled: bool = True,
        use_hash: bool = False,
        path: str | Path | None = None,
    ):
        self.root = Path(root or Path.cwd()).resolve()
        self.enabled = enabled
        self.use_hash = use_hash
        self.path = Path(path) if path is not None else self.root / ".automate" / "run-cache.json"
        self.data: dict[str, Any] = {"version": 1, "tasks": {}}
        self._load()

    def _load(self) -> None:
        if not self.enabled or not self.path.is_file():
            return
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(payload, dict) and isinstance(payload.get("tasks"), dict):
            self.data = payload

    def fingerprint(self, patterns: str | list[str]) -> dict[str, Any]:
        files = resolve_files(patterns, cwd=self.root)
        result: dict[str, Any] = {}
        for path in files:
            if not path.is_file():
                continue
            try:
                key = path.resolve().relative_to(self.root).as_posix()
            except ValueError:
                key = Path(os.path.relpath(path, self.root)).as_posix()
            result[key] = _file_fingerprint(path, use_hash=self.use_hash)
        return result

    def outputs_exist(self, patterns: str | list[str]) -> bool:
        """Todos os padrões positivos de output precisam casar com algo."""
        if not patterns:
            return True
        positives, negatives = split_patterns(patterns)
        if not positives:
            return True
        negative_patterns = [f"!{item}" for item in negatives]
        for item in positives:
            for expanded in expand_braces(item):
                if not resolve_files([expanded, *negative_patterns], cwd=self.root):
                    return False
        return True

    def is_fresh(self, task, options=None) -> bool:
        if not self.enabled or not task.inputs:
            return False
        record = self.data.get("tasks", {}).get(task.name)
        if not isinstance(record, dict):
            return False
        if not record.get("ok", True):
            return False
        if not self.outputs_exist(task.outputs):
            return False
        if options is not None and record.get("options") != _options_key(options):
            return False
        return record.get("inputs") == self.fingerprint(task.inputs)

    def record(self, task, duration: float = 0.0, ok: bool = True, options=None) -> None:
        if not self.enabled or not task.inputs:
            return
        entry = {
            "inputs": self.fingerprint(task.inputs),
            "outputs": list(task.outputs),
            "duration_ms": round(duration * 1000, 1),
            "ok": bool(ok),
            "updated_at": time.time(),
        }
        if options is not None:
            entry["options"] = _options_key(options)
        self.data.setdefault("tasks", {})[task.name] = entry
        self.save()

    def invalidate(self, task_name: str | None = None) -> None:
        if task_name is None:
            self.data["tasks"] = {}
        else:
            self.data.get("tasks", {}).pop(task_name, None)
        self.save()

    def save(self) -> None:
        if not self.enabled:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(
                json.dumps(self.data, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            os.replace(temporary, self.path)
        except OSError:
            pass
