"""Integrações opcionais do task runner com outros packs.

O objetivo é expor helpers finos para o mapper sem acoplar o runner ao pack:
a chamada continua passando pelo executor e pela política de comandos.
"""

from __future__ import annotations

import os
import shlex
from typing import Any

from automate.run.api import cmd


def _quote(value: Any) -> str:
    """Cita um valor para ``CommandParser`` (shlex não-posix no Windows)."""
    text = str(value)
    if os.name == "nt":
        # O lexer do parser não entende `\"` como escape: aspas duplas dentro
        # do valor quebrariam (ou injetariam) a linha — melhor recusar.
        if '"' in text:
            raise ValueError(
                "valor com aspas duplas não é suportado em parâmetros do /mapper no Windows"
            )
        if not text or any(ch.isspace() for ch in text):
            return f'"{text}"'
        return text
    return shlex.quote(text)


def mapper_run(
    task: str,
    *,
    project: str | None = None,
    check: bool = True,
    **params: Any,
) -> dict:
    """Executa ``/mapper run <task>`` com parâmetros tipados simples."""
    parts = ["/mapper", "run", _quote(task)]
    if project:
        parts.extend(["--project", _quote(project)])
    for key, value in params.items():
        if value is None or value is False:
            continue
        flag = "--" + key.replace("_", "-")
        if value is True:
            parts.append(flag)
        else:
            parts.extend([flag, _quote(value)])
    return cmd(" ".join(parts), check=check)


def mapper_skeleton(*, project: str | None = None, check: bool = True) -> dict:
    return mapper_run("code:skeleton", project=project, check=check)


def mapper_verify(*, project: str | None = None, check: bool = True) -> dict:
    return mapper_run("knowledge:verify", project=project, check=check)


def mapper_brief(
    *,
    project: str | None = None,
    path: str | None = None,
    symbol: str | None = None,
    table: str | None = None,
    budget: int | None = None,
    check: bool = True,
) -> dict:
    return mapper_run(
        "code:brief",
        project=project,
        check=check,
        path=path,
        symbol=symbol,
        table=table,
        budget=budget,
    )
