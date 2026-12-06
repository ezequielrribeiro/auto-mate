#!/usr/bin/env python
"""Executa o CLI do Auto-Mate a partir da skill (integração com agentes).

Uso:
    python scripts/mate.py /mapper run code:brief --path src

Resolve o binário em runtime e encaminha stdout/stderr/exit code. A execução
pelo agente nunca copia para o clipboard (`AUTOMATE_NO_CLIPBOARD=1`).
"""

from __future__ import annotations

import os
import subprocess
import sys

from discover import discover


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    command = [*discover()["cli"], *args]
    environment = os.environ.copy()
    environment["AUTOMATE_NO_CLIPBOARD"] = "1"
    return subprocess.call(command, env=environment)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
