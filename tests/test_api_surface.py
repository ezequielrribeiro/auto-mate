"""Contrato público do SDK: nomes exportados e ausência de deps pesadas."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_api_exporta_o_contrato():
    from automate import api

    for name in api.__all__:
        assert getattr(api, name, None) is not None, name


def test_api_nao_puxa_deps_pesadas():
    code = (
        "import sys; import automate.api; "
        "heavy = [m for m in ('yaml', 'sqlglot', 'pyperclip') if m in sys.modules]; "
        "assert not heavy, heavy"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    subprocess.run([sys.executable, "-c", code], check=True, env=env, cwd=ROOT)
