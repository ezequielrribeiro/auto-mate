"""Despacho de ``/<pack> <sub> ...``."""

from __future__ import annotations

import sys

from automate.command import Command
from automate.packs.args import ArgError, parse, usage_line, usage_lines
from automate.packs.manifest import PackManifest, SubCommand

_HELP_TOKENS = ("--help", "-h", "help")


def _escape(text: str) -> str:
    """Escapa markup do Rich sob demanda.

    O servidor MCP importa este módulo sem as dependências base; manter o
    import de ``rich`` no topo impediria o servidor de iniciar em um Python
    "pelado". Só a execução do pack (com o venv completo) precisa do Rich.
    """
    from rich.markup import escape

    return escape(text)


def _wants_help(rest: list[str]) -> bool:
    """``--help``/``-h`` em qualquer posição, ou ``help`` sozinho."""
    return rest == ["help"] or any(token in ("--help", "-h") for token in rest)


class PackCommand(Command):
    """Um ``Command`` por pack: roteia o subcomando para o handler lazy."""

    owns_help = True

    def __init__(self, manifest: PackManifest):
        super().__init__()
        self.manifest = manifest
        self.name = manifest.COMMAND
        self.description = manifest.DESCRIPTION

    # ------------------------------------------------------------------ help
    def _sub_usage(self, sub: str, spec: SubCommand) -> str:
        lines = [_escape(line) for line in usage_lines(self.name, sub, spec)]
        if spec.description:
            lines.append(f"  {_escape(spec.description)}")
        if spec.default_action:
            lines.append(f"  padrão: {_escape(spec.default_action)}")
        return "\n".join(lines)

    def get_usage(self) -> str:
        lines = [_escape(f"/{self.name} - {self.description}"), "", "Uso:"]
        for sub, spec in self.manifest.SUBS.items():
            for line in usage_lines(self.name, sub, spec):
                lines.append(f"  {_escape(line)}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ exec
    def platform_error(self) -> str | None:
        platform = self.manifest.PLATFORM
        if platform and sys.platform != platform:
            return (
                f"o pack /{self.name} exige a plataforma '{platform}' "
                f"(atual: '{sys.platform}')"
            )
        return None

    def _error_usage(self, sub: str, spec: SubCommand, rest: list[str]) -> str:
        action = None
        if spec.actions and rest and not rest[0].startswith("-"):
            names = {item.name for item in spec.actions}
            if rest[0] in names:
                action = rest[0]
        if action:
            return usage_line(self.name, sub, spec, action)
        return usage_lines(self.name, sub, spec)[0]

    def execute(self, args):
        error = self.platform_error()
        if error:
            print(f"[red]{error}[/red]")
            return False, {"error": error, "platform": self.manifest.PLATFORM}

        if not args:
            print(self.get_usage())
            return False, {
                "error": "informe um subcomando",
                "subcommands": sorted(self.manifest.SUBS),
            }

        sub, rest = args[0], args[1:]

        if sub in _HELP_TOKENS:
            print(self.get_usage())
            return True, {"help": True}

        spec = self.manifest.SUBS.get(sub)
        if spec is None:
            print(f"[red]subcomando desconhecido: {_escape(sub)}[/red]")
            print(self.get_usage())
            return False, {
                "error": f"subcomando desconhecido: {sub}",
                "subcommands": sorted(self.manifest.SUBS),
            }

        if _wants_help(rest):
            print(self._sub_usage(sub, spec))
            return True, {"help": True}

        try:
            parsed = parse(spec, list(rest)) if not spec.passthrough else None
        except ArgError as exc:
            print(f"[red]{_escape(exc.message)}[/red]")
            print(self._sub_usage(sub, spec))
            return False, exc.payload(self._error_usage(sub, spec, list(rest)))

        if spec.passthrough:
            result = spec.load()(self, list(rest))
        else:
            result = spec.load()(self, parsed)

        if result is None:  # contrato defensivo do executor
            return True, None
        return result
