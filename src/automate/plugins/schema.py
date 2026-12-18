"""Metadados de um pacote de plugin (``automate-pack.json`` / ``[tool.automate]``)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

COMMAND_RE = re.compile(r"^[a-z][a-z0-9-]*$")
# Skills extras de packs vivem ao lado da skill principal e precisam do prefixo
# `automate-` para serem removidas junto com o pack (remove_pack_skills).
SKILL_RE = re.compile(r"^automate-[a-z0-9][a-z0-9-]*$")
PLATFORMS = ("", "win32", "linux", "darwin", "freebsd")

_OPS = (">=", "<=", "==", ">", "<")


class PackMetaError(ValueError):
    """Metadados de pacote inválidos ou incompatíveis."""


def _parse_spec(spec: str) -> list[tuple[str, int]]:
    spec = (spec or "").strip()
    if spec in ("", "*"):
        return []
    parsed: list[tuple[str, int]] = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            raise PackMetaError(f"api inválida: {spec!r}")
        op = next((item for item in _OPS if part.startswith(item)), None)
        if op is None:
            raise PackMetaError(f"api inválida: {part!r} (use >=, <=, ==, >, <)")
        raw = part[len(op) :].strip()
        if not raw.isdigit():
            raise PackMetaError(f"api inválida: {part!r} (esperado inteiro)")
        parsed.append((op, int(raw)))
    return parsed


def validate_spec(spec: str | None) -> None:
    """Valida a sintaxe da faixa (não avalia)."""
    _parse_spec(spec or "")


def satisfies(api: int, spec: str | None) -> bool:
    """``True`` quando ``api`` cai na faixa (``""``/``*`` = qualquer)."""
    checks = {
        ">=": lambda value: api >= value,
        "<=": lambda value: api <= value,
        "==": lambda value: api == value,
        ">": lambda value: api > value,
        "<": lambda value: api < value,
    }
    return all(checks[op](value) for op, value in _parse_spec(spec or ""))


@dataclass(frozen=True)
class PackMeta:
    """Contrato ``automate-pack.json`` (idêntico ao ``[tool.automate]``)."""

    command: str
    package: str = ""
    entry: str = ""
    api: str = ""
    version: str = "0.0.0"
    description: str = ""
    platform: str = ""
    config_section: str | None = None
    state: str = ""
    resources: str = ""
    # "uv": as dependências do pack são instaladas no interpretador do CLI.
    runtime: str = ""
    requirements: str = "requirements.txt"
    # Skills extras do pack (diretórios em ``skills/``), instaladas junto da
    # skill principal do Auto-Mate nos agentes.
    skills: tuple[str, ...] = ()
    # Só para instalação a partir do código-fonte: raiz que contém a package.
    source_root: str = ""

    def __post_init__(self) -> None:
        if not COMMAND_RE.match(self.command or ""):
            raise PackMetaError(
                f"command inválido: {self.command!r} (use [a-z][a-z0-9-]*)"
            )
        if self.platform not in PLATFORMS:
            raise PackMetaError(f"platform inválida: {self.platform!r}")
        if self.entry and ":" not in self.entry:
            raise PackMetaError(
                f"entry inválido: {self.entry!r} (use 'modulo:ATTR')"
            )
        if self.runtime not in ("", "uv"):
            raise PackMetaError(
                f"runtime inválido: {self.runtime!r} (use '' ou 'uv')"
            )
        if self.runtime == "uv" and not self.requirements:
            raise PackMetaError("runtime='uv' exige 'requirements'")
        for skill in self.skills:
            if not SKILL_RE.match(skill or ""):
                raise PackMetaError(
                    f"skill inválida: {skill!r} (use [a-z][a-z0-9-]*)"
                )
        validate_spec(self.api)

    @classmethod
    def from_mapping(cls, data: dict) -> "PackMeta":
        if not isinstance(data, dict):
            raise PackMetaError("metadados devem ser um objeto JSON")
        command = str(data.get("command") or "").strip()
        if not command:
            raise PackMetaError("metadados sem 'command'")
        raw_skills = data.get("skills") or ()
        if isinstance(raw_skills, str):
            raw_skills = [raw_skills]
        return cls(
            command=command,
            package=str(data.get("package") or ""),
            entry=str(data.get("entry") or ""),
            api=str(data.get("api") or ""),
            version=str(data.get("version") or "0.0.0"),
            description=str(data.get("description") or ""),
            platform=str(data.get("platform") or ""),
            config_section=data.get("config_section") or None,
            state=str(data.get("state") or ""),
            resources=str(data.get("resources") or ""),
            runtime=str(data.get("runtime") or ""),
            requirements=str(data.get("requirements") or "requirements.txt"),
            skills=tuple(str(item) for item in raw_skills if str(item).strip()),
            source_root=str(data.get("source_root") or ""),
        )

    @classmethod
    def from_file(cls, path: str | Path) -> "PackMeta":
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise PackMetaError(f"não foi possível ler {path}: {exc}") from exc
        return cls.from_mapping(data)

    def to_dict(self) -> dict:
        return {
            "command": self.command,
            "package": self.package,
            "entry": self.entry,
            "api": self.api,
            "version": self.version,
            "description": self.description,
            "platform": self.platform,
            "config_section": self.config_section,
            "state": self.state,
            "resources": self.resources,
            "runtime": self.runtime,
            "requirements": self.requirements,
            "skills": list(self.skills),
            "source_root": self.source_root,
        }
