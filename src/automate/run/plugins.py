"""Registro e descoberta de transforms do task runner.

Transforms podem ser funções locais ou plugins instalados no grupo de entry
points ``automate.run.transforms``. O protocolo é o mesmo de ``PipeStream``:
``VinylFile -> VinylFile | None | Iterable[VinylFile]``.
"""

from __future__ import annotations

from importlib import metadata
from typing import Any, Callable

_TRANSFORMS: dict[str, Callable] = {}


def register_transform(name: str, transform: Callable | None = None):
    """Registra um transform; pode ser usado como decorator."""

    def _register(fn: Callable) -> Callable:
        _TRANSFORMS[str(name)] = fn
        return fn

    if transform is not None:
        return _register(transform)
    return _register


def unregister_transform(name: str) -> None:
    _TRANSFORMS.pop(name, None)


def register_all(mapping: dict[str, Callable]) -> None:
    _TRANSFORMS.update(mapping)


def _entry_points():
    try:
        return metadata.entry_points(group="automate.run.transforms")
    except TypeError:  # Python 3.10
        return metadata.entry_points().get("automate.run.transforms", ())


def load_entry_points() -> dict[str, Callable]:
    loaded: dict[str, Callable] = {}
    for entry in _entry_points():
        try:
            loaded[entry.name] = entry.load()
        except Exception:  # noqa: BLE001 - plugin quebrado não derruba o runner
            continue
    _TRANSFORMS.update(loaded)
    return loaded


def available_transforms() -> dict[str, Callable]:
    return dict(_TRANSFORMS)


def resolve_transform(name: str) -> Callable:
    if name not in _TRANSFORMS:
        load_entry_points()
    try:
        return _TRANSFORMS[name]
    except KeyError:
        raise KeyError(f"transform '{name}' não registrado") from None


def transform(name: str):
    """Decorator para registrar um transform nomeado."""

    return register_transform(name)


def as_transform(value: Any) -> Callable:
    return resolve_transform(value) if isinstance(value, str) else value
