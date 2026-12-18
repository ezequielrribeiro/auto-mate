"""Descoberta de packs: builtins, diretórios, entry points e store.

Precedência (a primeira origem que registrar o comando vence; duplicidade é
erro): builtin → ``--pack-dir`` → entry point → store (``state/packs``).
"""

from __future__ import annotations

import importlib
import importlib.metadata
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from automate import paths
from automate.packs.dispatch import PackCommand
from automate.packs.manifest import PackManifest
from automate.plugins.schema import PackMeta, PackMetaError

ENTRY_POINT_GROUP = "automate.packs"
META_FILE = "automate-pack.json"
STORE_FILE = "pack.json"


class PackLoadError(ValueError):
    """Um pack foi encontrado mas não pôde ser carregado."""


@dataclass(frozen=True)
class PackEntry:
    """Um pack descoberto, com a origem de onde veio."""

    id: str
    manifest: PackManifest
    origin: str  # builtin | legacy | path | entrypoint | store
    source: str = ""
    version: str = ""
    meta: PackMeta | None = None

    @property
    def command(self) -> str:
        return self.manifest.COMMAND

    def describe(self) -> str:
        parts = [self.origin]
        if self.version:
            parts.append(self.version)
        if self.source:
            parts.append(self.source)
        return " ".join(parts)


def _meta_from_manifest(manifest: PackManifest, version: str = "") -> PackMeta:
    try:
        return PackMeta(
            command=manifest.COMMAND,
            version=version or "0.0.0",
            description=manifest.DESCRIPTION,
            platform=manifest.PLATFORM or "",
            config_section=manifest.CONFIG_SECTION,
        )
    except PackMetaError:
        return PackMeta(command=manifest.COMMAND)


def _builtin_entries() -> list[PackEntry]:
    from automate.commands import BUILTIN_PACKS

    return [
        PackEntry(
            id=name,
            manifest=manifest,
            origin="builtin",
            source="automate",
            version="",
            meta=_meta_from_manifest(manifest),
        )
        for name, manifest in BUILTIN_PACKS
    ]


def _check_manifest(module_path: str, manifest) -> PackManifest:
    if not isinstance(manifest, PackManifest):
        raise PackLoadError(
            f"{module_path} deve expor um PackManifest (recebido {type(manifest)!r})"
        )
    return manifest


def _load_store_meta(folder: Path, origin: str) -> PackEntry | None:
    meta_file = folder / STORE_FILE
    if not meta_file.is_file():
        # Checkout de código-fonte: ``automate-pack.json`` + ``source_root``.
        meta_file = folder / META_FILE
    if not folder.is_dir() or not meta_file.is_file():
        return None
    try:
        meta = PackMeta.from_file(meta_file)
        root = folder / meta.source_root if meta.source_root else folder
        if not root.is_dir():
            raise PackMetaError(f"source_root não existe: {root}")
        root_s = str(root)
        if root_s not in sys.path:
            sys.path.insert(0, root_s)
        module_path, _, attr = meta.entry.partition(":")
        if not module_path or not attr:
            raise PackMetaError("pack.json sem 'entry' (modulo:ATTR)")
        module = importlib.import_module(module_path)
        manifest = _check_manifest(module_path, getattr(module, attr, None))
    except Exception as exc:  # noqa: BLE001 - pack quebrado vira erro tratado
        raise PackLoadError(f"{origin} {folder.name}: {exc}") from exc
    return PackEntry(
        id=folder.name,
        manifest=manifest,
        origin=origin,
        source=str(folder),
        version=meta.version,
        meta=meta,
    )


def _scan_store(root: Path, origin: str) -> list[PackEntry]:
    if not root.is_dir():
        return []
    entries: list[PackEntry] = []
    for child in sorted(root.iterdir()):
        entry = _load_store_meta(child, origin)
        if entry is not None:
            entries.append(entry)
    return entries


def _entrypoint_entries() -> list[PackEntry]:
    try:
        found = importlib.metadata.entry_points(group=ENTRY_POINT_GROUP)
    except TypeError:  # pragma: no cover - Python < 3.10
        found = importlib.metadata.entry_points().get(ENTRY_POINT_GROUP, [])

    entries: list[PackEntry] = []
    for ep in found:
        try:
            manifest = ep.load()
        except Exception as exc:  # noqa: BLE001
            raise PackLoadError(f"entry point {ep.name}: {exc}") from exc

        manifest = _check_manifest(ep.value, manifest)
        dist = getattr(ep, "dist", None)
        version = getattr(dist, "version", "") or ""
        source = ""
        if dist is not None:
            name = dist.metadata["Name"] if dist.metadata else ep.name
            source = f"{name}=={version}" if version else str(name)
        else:
            source = ep.value

        entries.append(
            PackEntry(
                id=ep.name,
                manifest=manifest,
                origin="entrypoint",
                source=source,
                version=version,
                meta=_meta_from_manifest(manifest, version),
            )
        )
    return entries


def discover_packs(
    *,
    extra_dirs: list[str] | tuple[str, ...] = (),
    include_builtins: bool = True,
    include_entrypoints: bool = True,
    include_store: bool = True,
) -> list[PackEntry]:
    """Packs de todas as origens, em ordem estável."""
    entries: list[PackEntry] = []

    if include_builtins:
        entries.extend(_builtin_entries())

    dirs = list(extra_dirs)
    env = os.environ.get("AUTOMATE_PACKS")
    if env:
        dirs.extend(item for item in env.split(os.pathsep) if item)
    for item in dirs:
        entries.extend(_scan_store(Path(item).expanduser(), "path"))

    if include_entrypoints:
        entries.extend(_entrypoint_entries())
    if include_store:
        entries.extend(_scan_store(paths.packs_store_dir(), "store"))

    return entries


def check_duplicates(entries: list[PackEntry]) -> None:
    """Falha se dois packs registrarem o mesmo comando (cita as origens)."""
    seen: dict[str, PackEntry] = {}
    for entry in entries:
        if entry.command in seen:
            first = seen[entry.command]
            raise ValueError(
                f"comando duplicado: /{entry.command} "
                f"({first.origin}:{first.id} e {entry.origin}:{entry.id})"
            )
        seen[entry.command] = entry


def load_packs(
    registry,
    context=None,
    **kwargs,
) -> list[str]:
    """Registra um ``Command`` por pack descoberto. Devolve os nomes."""
    entries = discover_packs(**kwargs)
    check_duplicates(entries)

    registered: list[str] = []
    for entry in entries:
        command = PackCommand(entry.manifest)
        command.context = context
        command.pack_entry = entry
        registry.register(f"/{entry.manifest.COMMAND}", command)
        registered.append(entry.manifest.COMMAND)
    return registered


def read_store_meta(folder: str | Path) -> PackMeta:
    """Lê ``pack.json`` de um diretório de store (usado pelo ``/pack``)."""
    return PackMeta.from_file(Path(folder) / STORE_FILE)


__all__ = [
    "ENTRY_POINT_GROUP",
    "META_FILE",
    "STORE_FILE",
    "PackEntry",
    "PackLoadError",
    "check_duplicates",
    "discover_packs",
    "load_packs",
    "read_store_meta",
]
