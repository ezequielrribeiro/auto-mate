"""Verificação do runtime uv.

O Auto-Mate não cria mais ``state/runtime/venv`` nem re-executa com pip. O
núcleo é instalado por ``uv tool install``; este módulo só valida o Python e as
dependências e informa como corrigir um checkout incompleto.
"""

from __future__ import annotations

import sys

from automate import paths, uv
from automate.bootstrap.deps import missing_modules

MIN_PYTHON = (3, 10)
ENV_NO_BOOTSTRAP = "AUTOMATE_NO_BOOTSTRAP"


class BootstrapError(RuntimeError):
    """Runtime incompatível ou incompleto."""


def runtime_status() -> dict:
    """Estado do runtime para ``doctor`` (uv, Python e binários)."""
    uv_info = uv.doctor_info()
    return {
        "uv": uv_info,
        "python": sys.version.split()[0],
        "state": str(paths.state_dir()),
        "ready": not missing_modules(),
    }


def ensure_runtime(argv: list[str] | None = None) -> None:
    """Valida o interpretador; não instala nada silenciosamente.

    A instalação é responsabilidade do ``install.ps1``/``auto-mate setup``.
    Em um checkout de desenvolvimento, use ``uv sync --extra dev``.
    """
    if sys.version_info < MIN_PYTHON:
        raise BootstrapError(
            "o Auto-Mate exige Python 3.10+ "
            f"(atual: {sys.version.split()[0]})"
        )

    missing = missing_modules()
    if missing:
        raise BootstrapError(
            "dependências base ausentes: "
            + ", ".join(missing)
            + ". Rode o instalador ou, no checkout, `uv sync --extra dev`."
        )
