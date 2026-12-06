"""Dependências de runtime por pack, instaladas com ``uv``.

Um pack declara ``runtime: "uv"`` e um ``requirements.txt``. O ``/pack install``
instala as dependências no interpretador do próprio CLI com
``uv pip install --python <sys.executable>``. Não há mais venv por pack:
:func:`pack_python` devolve o interpretador do CLI, que já enxerga os módulos
instalados.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

from automate import paths, uv
from automate.bootstrap.runtime import BootstrapError

MARKER = "deps.json"
ENV_WHEELHOUSE = "AUTOMATE_WHEELHOUSE"


def deps_dir(command: str) -> Path:
    return paths.packs_store_dir() / command


def pack_deps_dir(command: str) -> Path:
    return deps_dir(command)


def pack_python(command: str) -> str:
    """Interpretador do CLI, pronto para ``subprocess``."""
    return sys.executable


def python_path(command: str) -> Path:
    """Compatibilidade: o interpretador do pack é o do CLI."""
    return Path(sys.executable)


def installed(command: str) -> bool:
    return marker_path(command).is_file()


def marker_path(command: str) -> Path:
    return deps_dir(command) / MARKER


def requirements_fingerprint(requirements: str | Path | None) -> str:
    path = Path(requirements) if requirements else None
    if path is None or not path.is_file():
        return "missing"
    return hashlib.sha256(path.read_bytes()).hexdigest()


def current(command: str, requirements: str | Path | None = None) -> bool:
    """O marker existe e corresponde ao requirements atual?"""
    if not installed(command):
        return False
    try:
        data = json.loads(marker_path(command).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return data.get("requirements_sha") == requirements_fingerprint(requirements)


def status(command: str, requirements: str | Path | None = None) -> dict:
    return {
        "command": command,
        "deps": str(deps_dir(command)),
        "python": sys.executable,
        "installed": installed(command),
        "current": current(command, requirements),
    }


def create_deps(
    command: str,
    requirements: str | Path | None,
    *,
    python: str | None = None,
    offline: bool = False,
) -> Path:
    """Instala o ``requirements.txt`` no interpretador do CLI com uv."""
    del python  # mantido na assinatura por compatibilidade; o alvo é o CLI
    path = Path(requirements) if requirements else None
    if path is not None and path.is_file():
        try:
            uv.pip_install(
                sys.executable,
                path,
                offline=offline,
                wheelhouse=os.environ.get(ENV_WHEELHOUSE),
            )
        except uv.UvError as exc:
            raise BootstrapError(
                f"falha ao instalar as dependências do /{command}: {exc}"
            ) from exc

    target = deps_dir(command)
    target.mkdir(parents=True, exist_ok=True)
    marker = {
        "command": command,
        "requirements": str(path) if path else "",
        "requirements_sha": requirements_fingerprint(path),
        "python": sys.version.split()[0],
        "executable": sys.executable,
        "uv": uv.version(),
        "created_at": int(time.time()),
    }
    marker_path(command).write_text(
        json.dumps(marker, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return target


def ensure_deps(
    command: str,
    requirements: str | Path | None,
    *,
    python: str | None = None,
    offline: bool = False,
    force: bool = False,
) -> Path:
    """Garante as dependências do pack; reutiliza quando o marker está atual."""
    if not force and current(command, requirements):
        return deps_dir(command)
    try:
        return create_deps(command, requirements, python=python, offline=offline)
    except BootstrapError:
        raise
    except uv.UvError as exc:
        raise BootstrapError(
            f"falha ao preparar as dependências do /{command}: {exc}"
        ) from exc


def remove_deps(command: str) -> None:
    marker_path(command).unlink(missing_ok=True)


# Compatibilidade interna: chamadas antigas continuam funcionando, mas o
# runtime agora instala no interpretador do CLI.
venv_dir = deps_dir
create_venv = create_deps
ensure_venv = ensure_deps
remove_venv = remove_deps
pack_venv_dir = pack_deps_dir


__all__ = [
    "MARKER",
    "create_deps",
    "create_venv",
    "current",
    "deps_dir",
    "ensure_deps",
    "ensure_venv",
    "installed",
    "marker_path",
    "pack_deps_dir",
    "pack_python",
    "pack_venv_dir",
    "python_path",
    "remove_deps",
    "remove_venv",
    "requirements_fingerprint",
    "status",
    "venv_dir",
]
