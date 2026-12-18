"""Manifesto declarativo de um pack de comando.

Um pack é um domínio (``docker``, ``web``, ``dev``...) exposto como **um** comando:
``/<COMMAND> <sub>``. O manifesto é composto apenas por constantes; os handlers
ficam em módulos separados e só são importados quando o subcomando é executado.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from importlib import import_module
from typing import Callable

# Mesmo contrato de ``automate.plugins.schema.COMMAND_RE`` (sem import cruzado
# para evitar ciclo): minúsculas, dígitos e hífen, começando por letra.
COMMAND_RE = re.compile(r"^[a-z][a-z0-9-]*$")


@dataclass(frozen=True)
class SubCommand:
    """Um subcomando do pack e o handler que o implementa.

    ``target`` usa o formato ``modulo.completo:funcao``; o import é feito em
    :meth:`load`, mantendo ``/help`` e o dropdown da TUI leves.

    ``usage`` é um override documental: quando vazio, o usage é gerado de
    ``actions``/``options``. ``default_action`` só vale para subcomandos com ações.

    ``passthrough`` entrega a ``argv`` crua ao handler, sem schema: é o escape
    hatch para packs cujo catálogo de parâmetros é dinâmico (ex.: tarefas do
    mapper). Nesse modo ``usage`` é obrigatório e não há ``options``/``actions``.
    ``accepts_host_flags`` declara que o handler passthrough aceita as opções
    globais do host (``--yes``/``--dry-run``/``--no-clipboard``).
    """

    usage: str
    target: str
    description: str = ""
    actions: tuple[Action, ...] = ()
    options: tuple[Option, ...] = ()
    default_action: str | None = None
    passthrough: bool = False
    accepts_host_flags: bool = False

    def __post_init__(self) -> None:
        if not self.target:
            raise ValueError("subcomando sem target")

        if self.passthrough:
            if not self.usage:
                raise ValueError("subcomando passthrough exige usage")
            if self.options or self.actions:
                raise ValueError(
                    "passthrough não combina com options/actions"
                )
        elif self.accepts_host_flags:
            raise ValueError("accepts_host_flags exige passthrough")
        elif not self.options and not self.actions:
            raise ValueError(
                "subcomando sem schema (informe options ou actions)"
            )

        names: list[str] = []
        for action in self.actions:
            if action.name in names:
                raise ValueError(f"ação duplicada: {action.name}")
            names.append(action.name)

        if self.default_action and self.default_action not in names:
            raise ValueError(
                f"default_action {self.default_action!r} não existe em {names}"
            )

        general = [option.name for option in self.options]
        if len(general) != len(set(general)):
            raise ValueError("opção duplicada no schema do subcomando")

        for action in self.actions:
            own = [option.name for option in action.options]
            if len(own) != len(set(own)):
                raise ValueError(f"opção duplicada na ação {action.name!r}")
            clash = sorted(set(general) & set(own))
            if clash:
                raise ValueError(
                    f"ação {action.name!r} repete opção do subcomando: {clash}"
                )

    def load(self) -> Callable:
        module_path, _, attr = self.target.partition(":")
        if not module_path or not attr:
            raise ValueError(
                f"target inválido: {self.target!r} (use 'modulo.completo:funcao')"
            )
        return getattr(import_module(module_path), attr)


@dataclass(frozen=True)
class PackManifest:
    """Contrato de um pack.

    A validação acontece na construção: um manifesto inconsistente falha antes de
    qualquer comando ser registrado.
    """

    COMMAND: str
    DESCRIPTION: str
    SUBS: dict[str, SubCommand]
    PLATFORM: str | None = None
    EXTRAS: tuple[str, ...] = ()
    CONFIG_SECTION: str | None = None

    def __post_init__(self) -> None:
        if not COMMAND_RE.match(self.COMMAND or ""):
            raise ValueError(
                f"COMMAND inválido: {self.COMMAND!r} (use [a-z][a-z0-9-]*)"
            )

        if not self.SUBS:
            raise ValueError(f"pack {self.COMMAND}: nenhum subcomando declarado")

        for sub in self.SUBS:
            if not sub or sub != sub.strip().lower() or sub.startswith("-"):
                raise ValueError(
                    f"pack {self.COMMAND}: subcomando inválido: {sub!r}"
                )
            spec = self.SUBS[sub]
            if not isinstance(spec, SubCommand):
                raise ValueError(
                    f"pack {self.COMMAND}: subcomando {sub!r} não é SubCommand"
                )
