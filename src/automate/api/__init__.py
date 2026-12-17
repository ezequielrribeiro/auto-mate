"""Superfície pública para packs. Estável dentro de ``API_VERSION``.

Só o que está aqui pode ser importado por um pack; o resto é interno.
"""

import shlex

from automate.command import Command, CommandResult
from automate.packs.args import Action, ArgError, Args, Option
from automate.packs.helpers.proc import ps_launch, run_capture
from automate.packs.manifest import PackManifest, SubCommand
from automate.packs.runtime import pack_deps_dir, pack_python
from automate.paths import pack_state_dir, state_dir
from automate.result_block import copy_to_clipboard, format_result, new_id
from automate.security.redact import redact_secrets, redact_source, redact_text
from automate.version import API_VERSION


def pack_config(section: str | None = None):
    """Configuração efetiva (base + overlay local), ou uma seção dela."""
    from automate.packs.config import load_config

    data = load_config()
    if section is None:
        return data
    value = data.get(str(section))
    return value if isinstance(value, dict) else {}


def run_command(argv) -> tuple[bool, dict | None, str]:
    """Executa outro comando do CLI e devolve ``(sucesso, dados, saída)``."""
    from automate.factory import build_executor

    if isinstance(argv, str):
        args = shlex.split(argv)
    else:
        args = [str(item) for item in argv]
    executor = build_executor()
    output = executor.execute_args(args)
    ok, data = executor.last_result
    return bool(ok), data, output if isinstance(output, str) else str(output or "")


__all__ = [
    "API_VERSION",
    "Action",
    "ArgError",
    "Args",
    "Command",
    "CommandResult",
    "Option",
    "PackManifest",
    "SubCommand",
    "copy_to_clipboard",
    "format_result",
    "new_id",
    "pack_config",
    "pack_deps_dir",
    "pack_python",
    "run_command",
    "pack_state_dir",
    "ps_launch",
    "redact_secrets",
    "redact_source",
    "redact_text",
    "run_capture",
    "state_dir",
]
