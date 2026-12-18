"""Opções declaradas por uma task (``@task(options=...)``)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

_MISSING = object()

_TYPES = ("str", "int", "float", "bool", "path", "list")


@dataclass(frozen=True)
class TaskOption:
    name: str
    type: str = "str"
    default: Any = _MISSING
    required: bool = False
    choices: tuple[str, ...] = ()
    help: str = ""

    def __post_init__(self) -> None:
        if not self.name or self.name.startswith("-") or " " in self.name:
            raise ValueError(f"opção de task inválida: {self.name!r}")
        if self.type not in _TYPES:
            raise ValueError(f"tipo inválido para --{self.name}: {self.type!r}")

    @property
    def has_default(self) -> bool:
        return self.default is not _MISSING

    def default_value(self) -> Any:
        return None if self.default is _MISSING else self.default

    def coerce(self, value: Any) -> Any:
        result = self._coerce_raw(value)
        if self.choices:
            items = result if isinstance(result, list) else [result]
            for item in items:
                if str(item) not in self.choices:
                    raise ValueError(
                        f"valor inválido para --{self.name}: {item!r} "
                        f"(use {', '.join(self.choices)})"
                    )
        return result

    def _coerce_raw(self, value: Any) -> Any:
        if self.type == "bool":
            if isinstance(value, bool):
                return value
            text = str(value).strip().lower()
            if text in ("true", "1", "yes", "on", "y"):
                return True
            if text in ("false", "0", "no", "off", "n"):
                return False
            raise ValueError(f"valor booleano inválido para --{self.name}: {value!r}")
        if self.type == "int":
            try:
                return int(str(value).strip())
            except (TypeError, ValueError):
                raise ValueError(f"inteiro esperado para --{self.name}: {value!r}") from None
        if self.type == "float":
            try:
                return float(str(value).strip())
            except (TypeError, ValueError):
                raise ValueError(f"número esperado para --{self.name}: {value!r}") from None
        if self.type == "list":
            if isinstance(value, (list, tuple)):
                return [str(item) for item in value]
            return [part for part in str(value).split(",") if part != ""]
        return str(value)


def _infer(value: Any) -> tuple[str, Any]:
    if isinstance(value, bool):
        return "bool", value
    if isinstance(value, int):
        return "int", value
    if isinstance(value, float):
        return "float", value
    if isinstance(value, (list, tuple)):
        return "list", list(value)
    return "str", value


def normalize_options(raw) -> dict[str, TaskOption]:
    """Aceita ``{"env": "dev"}``, ``{"env": TaskOption(...)}`` ou lista."""
    if not raw:
        return {}
    if isinstance(raw, dict):
        items: Iterable = raw.items()
    else:
        items = ((item.name, item) for item in raw)

    result: dict[str, TaskOption] = {}
    for name, value in items:
        if isinstance(value, TaskOption):
            option = value if value.name == name else TaskOption(
                name,
                type=value.type,
                default=value.default,
                required=value.required,
                choices=value.choices,
                help=value.help,
            )
        elif isinstance(value, dict):
            option = TaskOption(
                name,
                type=value.get("type", "str"),
                default=value.get("default", _MISSING),
                required=bool(value.get("required", False)),
                choices=tuple(value.get("choices", ())),
                help=value.get("help", ""),
            )
        else:
            kind, default = _infer(value)
            option = TaskOption(name, type=kind, default=default)
        result[name] = option
    return result


def coerce_options(
    raw: dict[str, Any], specs: dict[str, TaskOption]
) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for name, value in raw.items():
        spec = specs.get(name)
        if spec is None:
            values[name] = value
            continue
        try:
            values[name] = spec.coerce(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from None

    for name, spec in specs.items():
        if name in values:
            continue
        if spec.has_default:
            values[name] = spec.default_value()
        elif spec.required:
            raise ValueError(f"parâmetro obrigatório ausente: --{name}")

    return values
