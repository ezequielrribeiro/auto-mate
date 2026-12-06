"""Confirmação de tarefas de escrita: gancho do host (TUI) para os packs.

Sem handler registrado, o pack cai no ``input()`` do terminal.
"""

from __future__ import annotations

_HANDLER = None


def set_confirm_handler(handler) -> None:
    """``handler(task, params, preview) -> bool`` ou ``None`` para o padrão."""
    global _HANDLER
    _HANDLER = handler


def get_confirm_handler():
    return _HANDLER
