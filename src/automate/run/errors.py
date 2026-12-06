"""Erros do task runner.

O contrato é simples: uma task que retorna ``False`` falha; uma task que lança
exceção falha e preserva o erro. ``TaskError`` é a base para os erros que o
runner entende e sabe reportar com contexto.
"""

from __future__ import annotations

from typing import Any


class TaskError(RuntimeError):
    """Falha de execução de uma task."""

    def __init__(self, message: str, *, task: str | None = None, data: Any = None):
        super().__init__(message)
        self.task = task
        self.data = data


class TaskFailed(TaskError):
    """Task retornou ``False`` ou não pode ser executada."""


class TaskCycleError(TaskError):
    """Ciclo de dependências entre tasks."""


class TaskTimeoutError(TaskError):
    """Task excedeu o timeout configurado."""


class TaskCancelled(TaskError):
    """Execução cancelada pelo usuário."""


class CommandError(TaskError):
    """Comando da CLI executado por ``cmd()`` falhou."""

    def __init__(self, command: str, data: dict | None = None):
        message = (data or {}).get("error") or f"comando falhou: {command}"
        super().__init__(message, data=data)
        self.command = command
