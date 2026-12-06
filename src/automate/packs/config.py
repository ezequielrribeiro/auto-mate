"""Configuração única dos packs: ``automate.json`` + overlay local.

JSON puro (stdlib) para não adicionar PyYAML ao CLI base; o ``mapper.yaml`` é
específico do plugin do mapper e continua isolado no venv dele.

Precedência: ``path`` explícito → ``AUTOMATE_CONFIG`` → state dir do usuário
(``AUTOMATE_HOME``). O overlay ``automate.local.json`` (não versionado) é
aplicado por merge profundo de mapeamentos.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from automate import paths

DEFAULT_FILENAME = paths.CONFIG_NAME
LOCAL_SUFFIX = paths.LOCAL_SUFFIX


def config_path(path: str | None = None) -> Path:
    return paths.config_file(path)


def local_path(path: Path) -> Path:
    """``automate.json`` -> ``automate.local.json``."""
    return path.with_name(f"{path.stem}{LOCAL_SUFFIX}")


def _read(path: Path) -> dict | None:
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def merge(base: dict, overlay: dict) -> dict:
    """Merge profundo de mapeamentos; valores escalares/listas do overlay vencem."""
    result = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def load_config(path: str | None = None) -> dict:
    """Configuração efetiva (base + overlay local); ``{}`` quando não existe."""
    target = config_path(path)
    data = _read(target) or {}
    overlay = _read(local_path(target))
    if overlay:
        data = merge(data, overlay)
    data.setdefault("version", 1)
    return data


def _node(config: dict, key: str) -> dict:
    value = config.get(key)
    return value if isinstance(value, dict) else {}


def _compose_path(value) -> str | None:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        candidate = value.get("compose") or value.get("path")
        return candidate if isinstance(candidate, str) else None
    return None


def _environments(node) -> dict[str, str]:
    if not isinstance(node, dict):
        return {}
    result: dict[str, str] = {}
    for name, value in node.items():
        compose = _compose_path(value)
        if isinstance(name, str) and compose:
            result[name] = compose
    return result


def docker_environments(
    config: dict | None = None, path: str | None = None
) -> dict[str, str]:
    """Ambientes do ``/docker env`` (``docker.environments``)."""
    config = load_config(path) if config is None else config
    return _environments(_node(config, "docker").get("environments"))


def desktop_workspaces(
    config: dict | None = None, path: str | None = None
) -> dict:
    """Workspaces do ``/desktop apps --workspace`` (``desktop.workspaces``)."""
    config = load_config(path) if config is None else config
    node = _node(config, "desktop").get("workspaces")
    return node if isinstance(node, dict) else {}


def desktop_metrics_file(
    config: dict | None = None, path: str | None = None
) -> str | None:
    """Arquivo de métricas do ``/desktop metrics`` (``desktop.metrics_file``)."""
    config = load_config(path) if config is None else config
    value = _node(config, "desktop").get("metrics_file")
    return value if isinstance(value, str) and value else None


def desktop_apps(config: dict | None = None, path: str | None = None) -> dict:
    """Apps do ``/desktop apps --app`` (``desktop.apps``)."""
    config = load_config(path) if config is None else config
    node = _node(config, "desktop").get("apps")
    return node if isinstance(node, dict) else {}


def _write(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return path


def set_docker_environments(
    environments: dict[str, str],
    path: str | None = None,
    *,
    force: bool = False,
) -> tuple[Path, bool]:
    """Grava ``docker.environments`` no overlay local (dado da máquina).

    Devolve ``(caminho, gravado)``; sem ``force`` e com a seção preenchida,
    devolve ``(caminho, False)`` sem tocar no arquivo.
    """
    target = local_path(config_path(path))
    data = _read(target) or {}

    docker = data.get("docker")
    docker = dict(docker) if isinstance(docker, dict) else {}

    current = docker.get("environments")
    if isinstance(current, dict) and current and not force:
        return target, False

    docker["environments"] = dict(environments)
    data["docker"] = docker
    _write(target, data)
    return target, True


def set_section(
    section: str,
    values: dict,
    path: str | None = None,
    *,
    force: bool = False,
) -> tuple[Path, bool]:
    """Grava uma seção arbitrária no overlay local (merge profundo).

    Devolve ``(caminho do overlay, gravado)``. Sem ``force`` e com a seção já
    preenchida, devolve ``(caminho, False)`` sem tocar no arquivo.
    """
    target = local_path(config_path(path))
    data = _read(target) or {}

    current = data.get(section)
    if isinstance(current, dict) and current and not force:
        return target, False

    base = current if isinstance(current, dict) else {}
    data[section] = merge(base, values)
    _write(target, data)
    return target, True
