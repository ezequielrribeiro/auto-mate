from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any


@dataclass
class VinylFile:
    """Arquivo virtual que atravessa o pipeline."""

    path: Path
    relative: Path
    base: Path
    contents: bytes | None
    cwd: Path = field(default_factory=Path.cwd)
    stat: os.stat_result | None = None
    encoding: str = "utf-8"
    is_symlink: bool = False

    def clone(self) -> "VinylFile":
        return replace(self)

    def with_contents(self, data: bytes | str) -> "VinylFile":
        if isinstance(data, str):
            data = data.encode(self.encoding)
        return replace(self, contents=data)

    def with_path(self, relative: str | Path) -> "VinylFile":
        rel = Path(relative)
        return replace(self, path=(self.base / rel), relative=rel)

    @property
    def stem(self) -> str:
        return self.path.stem

    @property
    def ext(self) -> str:
        return self.path.suffix

    @property
    def text(self) -> str:
        if self.contents is None:
            return ""
        return self.contents.decode(self.encoding)

    def with_meta(self, **values: Any) -> "VinylFile":
        return replace(self, **values)
