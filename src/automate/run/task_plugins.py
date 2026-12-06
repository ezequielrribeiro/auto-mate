"""Descoberta de tasks distribuídas em packs.

Packs podem publicar tasks no grupo de entry points ``automate.run.tasks``.
O objeto carregado pode ser:

- uma função ``register(registry)``;
- um objeto com método ``register(registry)``;
- um módulo com dicionário ``TASKS`` (nome -> TaskDefinition) ou funções
  decoradas com ``@task``.
"""

from __future__ import annotations

from importlib import metadata

from automate.run.task_registry import TaskRegistry


def _entry_points():
    try:
        return metadata.entry_points(group="automate.run.tasks")
    except TypeError:  # Python 3.10
        return metadata.entry_points().get("automate.run.tasks", ())


def load_task_plugins(registry: TaskRegistry) -> list[str]:
    loaded: list[str] = []
    for entry in _entry_points():
        try:
            obj = entry.load()
        except Exception:  # noqa: BLE001 - plugin quebrado não derruba o runner
            continue

        try:
            if hasattr(obj, "register") and callable(obj.register):
                obj.register(registry)
            elif callable(obj):
                obj(registry)
            elif isinstance(obj, dict):
                for name, definition in obj.items():
                    registry.register(name, definition)
            else:
                tasks = getattr(obj, "TASKS", None)
                if isinstance(tasks, dict):
                    for name, definition in tasks.items():
                        registry.register(name, definition)
                else:
                    continue
            loaded.append(entry.name)
        except Exception:  # noqa: BLE001
            continue
    return loaded
