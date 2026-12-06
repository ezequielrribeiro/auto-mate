"""Parsing e validação declarativa dos parâmetros dos packs.

O schema fica no manifesto (:mod:`core.packs.manifest`); este módulo só interpreta
``argv`` segundo ele, converte tipos e devolve :class:`Args`. Nenhum handler deve
converter tipo, validar obrigatório ou imprimir *usage*.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

_MISSING = object()

TYPES = ("str", "int", "float", "bool", "path", "url", "list")

_BOOL_TRUE = {"true", "1", "yes", "on", "y"}
_BOOL_FALSE = {"false", "0", "no", "off", "n"}

# ``kind`` de :class:`ArgError`.
MISSING_REQUIRED = "missing_required"
MISSING_VALUE = "missing_value"
INVALID_VALUE = "invalid_value"
UNKNOWN_OPTION = "unknown_option"
INVALID_ACTION = "invalid_action"
UNEXPECTED_ARGUMENT = "unexpected_argument"


def normalize(name: str) -> str:
    """``root-dir`` (CLI) -> ``root_dir`` (dict)."""
    return name.replace("-", "_")


@dataclass(frozen=True)
class Option:
    """Uma opção nomeada (``--nome valor``).

    O nome usa kebab-case na CLI e vira snake_case no dict entregue ao handler.
    """

    name: str
    type: str = "str"
    required: bool = False
    default: Any = _MISSING
    choices: tuple[str, ...] = ()
    repeatable: bool = False
    metavar: str = "valor"
    help: str = ""

    def __post_init__(self) -> None:
        name = self.name
        if (
            not name
            or name.startswith("-")
            or "_" in name
            or name != name.strip().lower()
            or not all(ch.isalnum() or ch == "-" for ch in name)
        ):
            raise ValueError(f"opção inválida: {name!r} (use kebab-case)")

        if self.type not in TYPES:
            raise ValueError(
                f"opção --{name}: tipo inválido {self.type!r} "
                f"(use um de {', '.join(TYPES)})"
            )

        if self.type == "list" and not self.repeatable:
            object.__setattr__(self, "repeatable", True)

        if self.required and self.default is not _MISSING:
            raise ValueError(
                f"opção --{name}: obrigatória não pode ter default"
            )

        if self.choices and self.type != "str":
            raise ValueError(f"opção --{name}: choices exige type='str'")

        if (
            self.choices
            and self.default is not _MISSING
            and self.default not in self.choices
        ):
            raise ValueError(
                f"opção --{name}: default {self.default!r} fora de choices"
            )

    @property
    def key(self) -> str:
        return normalize(self.name)

    @property
    def has_default(self) -> bool:
        return self.default is not _MISSING

    def default_value(self) -> Any:
        """Valor padrão serializável (``None`` quando não há default)."""
        return None if self.default is _MISSING else self.default

    def render(self) -> str:
        flag = f"--{self.name}"
        if self.type == "bool":
            token = flag
        elif self.type == "list":
            token = f"{flag} <{self.metavar}>"
            return token if self.required else f"[{token}]..."
        else:
            token = f"{flag} <{self.metavar}>"
        return token if self.required else f"[{token}]"


@dataclass(frozen=True)
class Action:
    """Uma ação (verbo) do subcomando e as opções válidas só para ela."""

    name: str
    description: str = ""
    options: tuple[Option, ...] = ()

    def __post_init__(self) -> None:
        if (
            not self.name
            or self.name.startswith("-")
            or self.name != self.name.strip().lower()
            or " " in self.name
        ):
            raise ValueError(f"ação inválida: {self.name!r}")


class ArgError(Exception):
    """Falha de parsing/validação, com payload pronto para o executor."""

    def __init__(self, kind: str, message: str, **extra: Any):
        super().__init__(message)
        self.kind = kind
        self.message = message
        self.extra = extra

    def payload(self, usage: str | None = None) -> dict:
        data: dict[str, Any] = {
            "error": self.message,
            "kind": self.kind,
            **self.extra,
        }
        if usage:
            data["usage"] = usage
        return data


class Args(Mapping[str, Any]):
    """Valores já validados, acessíveis por nome (snake_case)."""

    def __init__(self, action: str | None, values: dict, raw: list[str]):
        self.action = action
        self.raw = list(raw)
        self._values = values

    def __getitem__(self, key: str) -> Any:
        return self._values[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __repr__(self) -> str:  # pragma: no cover - conveniência de debug
        return f"Args(action={self.action!r}, values={self._values!r})"


def _effective_options(spec, action: str | None) -> tuple[Option, ...]:
    options = list(getattr(spec, "options", ()) or ())
    if action:
        for item in getattr(spec, "actions", ()) or ():
            if item.name == action:
                options.extend(item.options)
                break

    seen: set[str] = set()
    for option in options:
        if option.name in seen:
            raise ValueError(f"opção duplicada no schema: --{option.name}")
        seen.add(option.name)
    return tuple(options)


def _take_action(spec, argv: list[str]) -> str | None:
    actions = tuple(getattr(spec, "actions", ()) or ())
    if not actions:
        return None

    names = [item.name for item in actions]
    if argv and not argv[0].startswith("-"):
        name = argv.pop(0)
        if name not in names:
            raise ArgError(
                INVALID_ACTION,
                f"ação desconhecida: {name}",
                action=name,
                actions=names,
            )
        return name

    default = getattr(spec, "default_action", None)
    if default:
        if default not in names:
            raise ValueError(f"default_action inválida: {default!r}")
        return default

    raise ArgError(
        INVALID_ACTION,
        f"informe uma ação: {'|'.join(names)}",
        actions=names,
    )


def _coerce_scalar(option: Option, raw: Any) -> Any:
    if option.type == "bool":
        if isinstance(raw, bool):
            return raw
        text = str(raw).strip().lower()
        if text in _BOOL_TRUE:
            return True
        if text in _BOOL_FALSE:
            return False
        raise ArgError(
            INVALID_VALUE,
            f"valor inválido para --{option.name}: {raw!r} (use true/false)",
            option=f"--{option.name}",
            value=raw,
        )

    if option.type == "int":
        try:
            return int(str(raw).strip())
        except (TypeError, ValueError):
            raise ArgError(
                INVALID_VALUE,
                f"valor inválido para --{option.name}: {raw!r} (inteiro esperado)",
                option=f"--{option.name}",
                value=raw,
            ) from None

    if option.type == "float":
        try:
            return float(str(raw).strip())
        except (TypeError, ValueError):
            raise ArgError(
                INVALID_VALUE,
                f"valor inválido para --{option.name}: {raw!r} (número esperado)",
                option=f"--{option.name}",
                value=raw,
            ) from None

    value = str(raw)
    if option.choices and value not in option.choices:
        raise ArgError(
            INVALID_VALUE,
            f"valor inválido para --{option.name}: {value!r} "
            f"(use {', '.join(option.choices)})",
            option=f"--{option.name}",
            value=value,
            choices=list(option.choices),
        )
    return value


def _coerce_list(option: Option, raw: Any) -> list[str]:
    parts = raw if isinstance(raw, (list, tuple)) else str(raw).split(",")
    return [str(part) for part in parts if str(part) != ""]


def _coerce(option: Option, raw: Any) -> Any:
    if option.type == "list":
        return _coerce_list(option, raw)
    return _coerce_scalar(option, raw)


def parse(spec, argv: list[str]) -> Args:
    """Interpreta ``argv`` segundo ``spec`` (SubCommand ou equivalente)."""
    original = list(argv)
    raw = list(argv)
    action = _take_action(spec, raw)
    options = _effective_options(spec, action)
    by_name = {option.name: option for option in options}

    values: dict[str, Any] = {}
    present: set[str] = set()
    index = 0

    while index < len(raw):
        token = raw[index]

        if not token.startswith("-"):
            raise ArgError(
                UNEXPECTED_ARGUMENT,
                f"argumento inesperado: {token}",
                argument=token,
            )

        if not token.startswith("--"):
            raise ArgError(
                UNKNOWN_OPTION,
                f"opção desconhecida: {token}",
                option=token,
            )

        body = token[2:]
        name, equals, inline = body.partition("=")

        negative = False
        if name.startswith("no-") and name[3:] in by_name:
            candidate = by_name[name[3:]]
            if candidate.type == "bool":
                name = name[3:]
                negative = True

        option = by_name.get(name)
        if option is None:
            raise ArgError(
                UNKNOWN_OPTION,
                f"opção desconhecida: --{name}",
                option=f"--{name}",
            )

        if equals:
            value: Any = inline
        elif option.type == "bool":
            nxt = raw[index + 1] if index + 1 < len(raw) else None
            if nxt is not None and nxt.strip().lower() in _BOOL_TRUE | _BOOL_FALSE:
                index += 1
                value = nxt
            else:
                value = not negative
        else:
            if index + 1 >= len(raw) or raw[index + 1].startswith("--"):
                raise ArgError(
                    MISSING_VALUE,
                    f"valor ausente para --{option.name}",
                    option=f"--{option.name}",
                )
            index += 1
            value = raw[index]

        coerced = _coerce(option, value)

        if option.repeatable:
            values.setdefault(option.key, []).extend(coerced)
        else:
            values[option.key] = coerced
        present.add(option.key)
        index += 1

    missing = [o.name for o in options if o.required and o.key not in present]
    if missing:
        flags = ", ".join(f"--{name}" for name in missing)
        raise ArgError(
            MISSING_REQUIRED,
            f"parâmetros obrigatórios ausentes: {flags}",
            missing=missing,
        )

    for option in options:
        if option.key in values or option.required:
            continue
        if option.default is not _MISSING:
            default = option.default
            values[option.key] = list(default) if isinstance(default, list) else default
        elif option.type == "bool":
            values[option.key] = False
        elif option.type == "list":
            values[option.key] = []
        else:
            values[option.key] = None

    return Args(action, values, original)


def usage_line(pack: str, sub: str, spec, action: str | None = None) -> str:
    """Linha de uso de uma ação (ou do subcomando sem ações).

    A ação padrão é omitida do texto: ``/dev run --task x`` em vez de
    ``/dev run run --task x``.
    """
    parts = [f"/{pack}", sub]
    default = getattr(spec, "default_action", None)
    if action and action != default:
        parts.append(action)
    for option in _effective_options(spec, action):
        parts.append(option.render())
    return " ".join(parts)


def usage_lines(pack: str, sub: str, spec) -> list[str]:
    """Uma linha por ação; ``usage`` livre do manifesto é respeitado."""
    usage = getattr(spec, "usage", "") or ""
    if usage:
        return [f"/{pack} {sub} {usage}".rstrip()]

    actions = tuple(getattr(spec, "actions", ()) or ())
    if not actions:
        return [usage_line(pack, sub, spec)]

    return [usage_line(pack, sub, spec, item.name) for item in actions]
