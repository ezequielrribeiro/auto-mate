from automate.registry import CommandRegistry
from automate.context import CLIContext
from automate.loader import load_commands
from automate.executor import CommandExecutor


def build_executor() -> CommandExecutor:
    registry = CommandRegistry()
    executor = CommandExecutor(registry)
    context = CLIContext(registry, executor)

    load_commands(registry, context)

    return executor