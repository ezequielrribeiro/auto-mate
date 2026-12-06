"""Superfície pública para packs. Estável dentro de ``API_VERSION``.

Só o que está aqui pode ser importado por um pack; o resto é interno.
"""

from automate.command import Command, CommandResult
from automate.packs.args import Action, ArgError, Args, Option
from automate.packs.helpers.proc import ps_launch, run_capture
from automate.packs.manifest import PackManifest, SubCommand
from automate.packs.runtime import pack_deps_dir, pack_python
from automate.paths import pack_state_dir, state_dir
from automate.result_block import copy_to_clipboard, format_result, new_id
from automate.security.redact import redact_secrets, redact_source, redact_text
from automate.version import API_VERSION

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
    "pack_deps_dir",
    "pack_python",
    "pack_state_dir",
    "ps_launch",
    "redact_secrets",
    "redact_source",
    "redact_text",
    "run_capture",
    "state_dir",
]
