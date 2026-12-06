"""Sinks de progresso compartilhados entre o host e os packs.

A TUI registra um sink; os packs publicam linhas. O núcleo não importa pack
nenhum — este é o ponto de encontro.
"""

from __future__ import annotations

_SINKS: list = []


def set_sink(callback) -> None:
    if callback not in _SINKS:
        _SINKS.append(callback)


def clear_sink(callback=None) -> None:
    if callback is None:
        _SINKS.clear()
    elif callback in _SINKS:
        _SINKS.remove(callback)


def sinks() -> tuple:
    return tuple(_SINKS)


def publish(line: str) -> bool:
    """Entrega a linha a todos os sinks; ``True`` se algum consumiu."""
    if not line:
        return False
    delivered = False
    for sink in tuple(_SINKS):
        try:
            sink(line)
            delivered = True
        except Exception:  # noqa: BLE001 - progresso nunca derruba a tarefa
            pass
    return delivered
