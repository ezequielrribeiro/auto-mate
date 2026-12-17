"""Catálogo de comandos exposto pelo servidor MCP.

Lê os manifestos dos packs via ``core.packs.registry.discover()`` e devolve
metadados serializáveis (comando, subcomandos, ações, opções e intent). Nada de
handlers: o catálogo é barato e não importa PyYAML/sqlglot.
"""

from __future__ import annotations

from automate.packs.args import usage_lines
from automate.packs.manifest import PackManifest
from automate.plugins import check_duplicates, discover_packs

from .policy import classify, describe


def manifests() -> list[tuple[str, PackManifest]]:
    """``(id, manifesto)`` de todos os packs descobertos (todas as origens)."""
    entries = discover_packs()
    check_duplicates(entries)
    return [(entry.id, entry.manifest) for entry in entries]


def _options(options) -> list[dict]:
    return [
        {
            "name": f"--{option.name}",
            "key": option.key,
            "type": option.type,
            "required": option.required,
            "repeatable": option.repeatable,
            "choices": list(option.choices),
            "has_default": option.has_default,
            "default": option.default_value(),
            "help": option.help,
        }
        for option in options
    ]


_HOST_FLAGS = ("yes", "dry-run", "no-clipboard")


def _supports(spec, option_name: str) -> bool:
    if spec.passthrough:
        return bool(spec.accepts_host_flags and option_name in _HOST_FLAGS)
    if any(option.name == option_name for option in spec.options):
        return True
    return any(
        option.name == option_name
        for action in spec.actions
        for option in action.options
    )


def _subcommand(pack: str, name: str, spec, config: dict | None) -> dict:
    base = classify(f"/{pack}", [name], config)
    return {
        "name": name,
        "description": spec.description,
        "usage": usage_lines(pack, name, spec),
        "intent": base.intent,
        "note": base.reason,
        "passthrough": spec.passthrough,
        "actions": [
            {
                "name": action.name,
                "description": action.description,
                "options": _options(action.options),
            }
            for action in spec.actions
        ],
        "options": _options(spec.options),
        "supports_yes": _supports(spec, "yes"),
        "supports_dry_run": _supports(spec, "dry-run"),
        "supports_no_clipboard": _supports(spec, "no-clipboard"),
    }


def commands(config: dict | None = None) -> list[dict]:
    """Catálogo completo, em ordem estável de descoberta."""
    result: list[dict] = []
    for folder, manifest in manifests():
        label, note = describe(manifest.COMMAND, config)
        result.append(
            {
                "command": f"/{manifest.COMMAND}",
                "folder": folder,
                "description": manifest.DESCRIPTION,
                "intent": label,
                "note": note,
                "subcommands": [
                    _subcommand(manifest.COMMAND, name, spec, config)
                    for name, spec in manifest.SUBS.items()
                ],
            }
        )
    return result


def find(command: str, config: dict | None = None):
    """Manifesto do comando (com ou sem ``/``); ``None`` quando não existe."""
    key = str(command or "").strip().lstrip("/").lower()
    for _folder, manifest in manifests():
        if manifest.COMMAND.lower() == key:
            return manifest
    return None


def find_subcommand(manifest: PackManifest, name: str):
    return manifest.SUBS.get(str(name or "").strip().lower())


def supports(manifest: PackManifest, sub: str, option_name: str) -> bool:
    spec = find_subcommand(manifest, sub)
    return bool(spec and _supports(spec, option_name))


def is_passthrough(manifest: PackManifest, sub: str) -> bool:
    spec = find_subcommand(manifest, sub)
    return bool(spec and spec.passthrough)
