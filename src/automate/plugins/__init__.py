"""Descoberta de packs (entry points, store e layout legado) e seu contrato."""

from automate.plugins.discovery import (
    ENTRY_POINT_GROUP,
    META_FILE,
    STORE_FILE,
    PackEntry,
    PackLoadError,
    check_duplicates,
    discover_packs,
    load_packs,
    read_store_meta,
)
from automate.plugins.schema import (
    PackMeta,
    PackMetaError,
    satisfies,
    validate_spec,
)

__all__ = [
    "ENTRY_POINT_GROUP",
    "META_FILE",
    "STORE_FILE",
    "PackEntry",
    "PackLoadError",
    "PackMeta",
    "PackMetaError",
    "check_duplicates",
    "discover_packs",
    "load_packs",
    "read_store_meta",
    "satisfies",
    "validate_spec",
]
