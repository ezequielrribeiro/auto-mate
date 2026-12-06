"""Fachada do servidor MCP nativo do Auto-Mate.

Shim de desenvolvimento. A distribuição instalada usa o entry point
``automate-mcp`` (``automate.mcp.server:main``); o código vive em
:mod:`automate.mcp.server`.

Além de inserir ``src/`` no ``sys.path``, exporta ``PYTHONPATH`` e
``AUTOMATE_PACKS`` no ambiente para que o subprocesso do CLI (``python -m
automate``) enxergue o núcleo e os packs do mesmo diretório.

Teste sem cliente MCP: ``python mcp_server.py --selftest``.
"""

import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(_ROOT, "src")

if os.path.isdir(_SRC):
    if _SRC not in sys.path:
        sys.path.insert(0, _SRC)

    parts = [item for item in os.environ.get("PYTHONPATH", "").split(os.pathsep) if item]
    if _SRC not in parts:
        os.environ["PYTHONPATH"] = os.pathsep.join([_SRC, *parts])

_PACKS = os.path.join(_ROOT, "packs")
if os.path.isdir(_PACKS):
    os.environ.setdefault("AUTOMATE_PACKS", _PACKS)

from automate.mcp.server import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
