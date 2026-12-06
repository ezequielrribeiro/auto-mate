"""Caminhos do runtime: o pacote é read-only; o estado é do usuário."""

from __future__ import annotations

import os
import sys
import warnings
from pathlib import Path

try:
    from platformdirs import user_data_dir
except ImportError:  # bootstrap antes das dependências base
    def user_data_dir(appname, appauthor=None):  # type: ignore[misc]
        if os.name == "nt":
            base = os.environ.get("LOCALAPPDATA") or str(
                Path.home() / "AppData" / "Local"
            )
        elif sys.platform == "darwin":
            base = str(Path.home() / "Library" / "Application Support")
        else:
            base = os.environ.get("XDG_DATA_HOME") or str(
                Path.home() / ".local" / "share"
            )
        return os.path.join(base, appname)

APP_NAME = "automate"
CONFIG_NAME = "automate.json"
LOCAL_SUFFIX = ".local.json"
_ENV_HOME = "AUTOMATE_HOME"
_ENV_CONFIG = "AUTOMATE_CONFIG"


def package_dir() -> Path:
    """Diretório do pacote (``.../automate``)."""
    return Path(__file__).resolve().parent


def app_dir() -> Path:
    """Pai do pacote (``src/`` em dev, ``site-packages`` instalado)."""
    return package_dir().parent


def state_dir() -> Path:
    """Estado do usuário; ``AUTOMATE_HOME`` vence (testes/CI)."""
    override = os.environ.get(_ENV_HOME)
    if override:
        return Path(override).expanduser()
    return Path(user_data_dir(APP_NAME, appauthor=False))


def ensure_state_dir() -> Path:
    path = state_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def example_file() -> Path:
    """Template versionado que o ``migrate`` copia na primeira execução."""
    return package_dir() / "automate.example.json"


def config_file(explicit: str | os.PathLike | None = None) -> Path:
    """``--config`` → env → ``state_dir`` → (legado) ao lado do pacote."""
    if explicit:
        return Path(explicit)

    env = os.environ.get(_ENV_CONFIG)
    if env:
        return Path(env)

    user = state_dir() / CONFIG_NAME
    if user.exists():
        return user

    legacy = app_dir() / CONFIG_NAME
    if legacy.exists():
        warnings.warn(
            f"config junto ao pacote está obsoleto; mova para {user}",
            DeprecationWarning,
            stacklevel=3,
        )
        return legacy

    return user


def packs_store_dir() -> Path:
    """Pacotes de plugin instalados sem pip (W2)."""
    return state_dir() / "packs"


def pack_state_dir(name: str) -> Path:
    """Dados de um pack (knowledge, runs, logs)."""
    return state_dir() / "workspace" / name


def runtime_dir() -> Path:
    """Venv e marker das dependências do núcleo (W6)."""
    return state_dir() / "runtime"
