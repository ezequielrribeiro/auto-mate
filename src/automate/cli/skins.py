"""Carregamento e renderização das skins da TUI.

Uma skin é um JSON com título, arte e textos da tela inicial. As skins
embutidas ficam em ``automate/skins``; skins do usuário podem ser colocadas em
``<state_dir>/skins`` ou em diretórios informados por ``--skin-dir`` /
``AUTOMATE_SKINS``.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

from rich.text import Text

from automate import paths

DEFAULT_SKIN = "auto-mate"
BUILTIN_DIR = Path(__file__).resolve().parents[1] / "skins"
ENV_DIRS = "AUTOMATE_SKINS"
ENV_SKIN = "AUTOMATE_SKIN"


class SkinError(ValueError):
    """Skin inexistente, inválida ou incompleta."""


@dataclass(frozen=True)
class Skin:
    id: str
    title: str
    art: str
    compact_art: str
    welcome: str = "digite /help para começar"
    art_style: str = "bold cyan"
    title_style: str = "bold"
    welcome_style: str = "dim"
    compact_breakpoint: int = 60
    source: str = ""


def _extra_dirs(extra_dirs: list[str] | tuple[str, ...] | None = None) -> list[Path]:
    result: list[Path] = []
    for item in extra_dirs or ():
        if item:
            result.append(Path(item).expanduser())
    env = os.environ.get(ENV_DIRS)
    if env:
        result.extend(
            Path(item).expanduser() for item in env.split(os.pathsep) if item
        )
    result.append(paths.state_dir() / "skins")
    return result


def _candidate(name: str, folder: Path) -> Path | None:
    for candidate in (folder / f"{name}.json", folder / name / "skin.json"):
        if candidate.is_file():
            return candidate
    return None


def _load_file(path: Path, *, name: str = "") -> Skin:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SkinError(f"skin inválida em {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SkinError(f"skin inválida em {path}: esperado um objeto JSON")

    title = str(data.get("title") or "").strip()
    art = data.get("art")
    if not title:
        raise SkinError(f"skin inválida em {path}: campo 'title' obrigatório")
    if not isinstance(art, str) or not art.strip():
        raise SkinError(f"skin inválida em {path}: campo 'art' obrigatório")

    compact = data.get("compact_art")
    compact_art = compact if isinstance(compact, str) and compact.strip() else art
    try:
        breakpoint = int(data.get("compact_breakpoint", 60))
    except (TypeError, ValueError):
        breakpoint = 60
    if breakpoint <= 0:
        breakpoint = 60

    return Skin(
        id=str(data.get("id") or name or path.stem),
        title=title,
        art=art,
        compact_art=compact_art,
        welcome=str(data.get("welcome") or "digite /help para começar"),
        art_style=str(data.get("art_style") or "bold cyan"),
        title_style=str(data.get("title_style") or "bold"),
        welcome_style=str(data.get("welcome_style") or "dim"),
        compact_breakpoint=breakpoint,
        source=str(path),
    )


def _config_skin() -> str | None:
    """Skin padrão do usuário (``ui.skin`` do ``automate.json``)."""
    from automate.packs.config import load_config

    ui = load_config().get("ui")
    value = ui.get("skin") if isinstance(ui, dict) else None
    return value if isinstance(value, str) and value.strip() else None


_SKIN_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def load_skin(
    name: str | None = None,
    *,
    extra_dirs: list[str] | tuple[str, ...] | None = None,
) -> Skin:
    """Carrega a skin pedida; diretórios do usuário vencem as embutidas."""
    selected = (
        name or os.environ.get(ENV_SKIN) or _config_skin() or DEFAULT_SKIN
    ).strip()
    if not selected:
        selected = DEFAULT_SKIN
    if not _SKIN_ID_RE.match(selected):
        raise SkinError(
            f"nome de skin inválido: {selected!r} (use letras minúsculas, "
            "dígitos, '-' e '_')"
        )

    for folder in _extra_dirs(extra_dirs):
        candidate = _candidate(selected, folder)
        if candidate is not None:
            return _load_file(candidate, name=selected)

    candidate = _candidate(selected, BUILTIN_DIR)
    if candidate is not None:
        return _load_file(candidate, name=selected)

    available = ", ".join(skin.id for skin in list_skins(extra_dirs=extra_dirs))
    raise SkinError(f"skin desconhecida: {selected} (disponíveis: {available})")


def list_skins(
    *, extra_dirs: list[str] | tuple[str, ...] | None = None
) -> list[Skin]:
    """Lista skins disponíveis; a última ocorrência do mesmo id vence."""
    found: dict[str, Skin] = {}
    for folder in reversed(_extra_dirs(extra_dirs)):
        if not folder.is_dir():
            continue
        for path in sorted(folder.glob("*.json")):
            try:
                skin = _load_file(path)
            except SkinError:
                continue
            found[skin.id] = skin
        for path in sorted(folder.glob("*/skin.json")):
            try:
                skin = _load_file(path, name=path.parent.name)
            except SkinError:
                continue
            found[skin.id] = skin
    if BUILTIN_DIR.is_dir():
        for path in sorted(BUILTIN_DIR.glob("*.json")):
            try:
                skin = _load_file(path)
            except SkinError:
                continue
            found.setdefault(skin.id, skin)
    return sorted(found.values(), key=lambda item: item.id)


def banner(skin: Skin, *, compact: bool = False) -> Text:
    """Arte + dica, para ser escrita no log ao iniciar."""
    text = Text()
    text.append(skin.compact_art if compact else skin.art, style=skin.art_style)
    text.append("\n\n")
    if compact:
        text.append(f" {skin.title}\n", style=skin.title_style)
    text.append(f" {skin.welcome}", style=skin.welcome_style)
    return text


__all__ = [
    "BUILTIN_DIR",
    "DEFAULT_SKIN",
    "ENV_DIRS",
    "ENV_SKIN",
    "Skin",
    "SkinError",
    "banner",
    "list_skins",
    "load_skin",
]
