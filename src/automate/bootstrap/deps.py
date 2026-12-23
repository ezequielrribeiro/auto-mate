"""Dependências base do núcleo e verificação de presença."""

from __future__ import annotations

import importlib

# Espelha as dependências de [project] no pyproject.toml; um teste garante que
# não divirjam (tests/test_bootstrap.py).
BASE_REQUIREMENTS = (
    "textual==8.2.7",
    "rich==15.0.0",
    "platformdirs==4.10.0",
    "watchdog==6.0.0",
)

_MODULES = ("platformdirs", "rich", "textual", "watchdog")


def missing_modules() -> list[str]:
    """Módulos base que não importam no interpretador atual."""
    missing: list[str] = []
    for name in _MODULES:
        try:
            importlib.import_module(name)
        except Exception:  # noqa: BLE001 - qualquer falha conta como ausente
            missing.append(name)
    return missing
