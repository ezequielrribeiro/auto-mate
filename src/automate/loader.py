"""Registro de comandos: builtins do SDK + packs descobertos."""

from automate.commands import BUILTIN_COMMANDS
from automate.plugins import load_packs


def load_commands(registry, context):
    for command_class in BUILTIN_COMMANDS:
        command = command_class()
        command.context = context
        name = command.name
        if not name.startswith("/"):
            name = f"/{name}"
        registry.register(name, command)

    load_packs(registry, context)
