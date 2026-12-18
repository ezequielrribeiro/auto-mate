from __future__ import annotations

import typing
from pathlib import Path

from automate.run.globs import resolve_base, resolve_files
from automate.run.pipeline import PipeStream
from automate.run.vinyl import VinylFile

_UTF8_BOM = b"\xef\xbb\xbf"


def src(
    patterns: typing.Union[str, list[str]],
    base: str | Path | None = None,
    *,
    cwd: str | Path | None = None,
    ignore: str | list[str] | None = None,
    include_hidden: bool = False,
    encoding: str = "utf-8",
    remove_bom: bool = False,
    read: bool = True,
) -> PipeStream:
    """Lê arquivos via glob e devolve um :class:`PipeStream`.

    ``base`` explícito controla o caminho relativo usado por ``dest``. Sem ele,
    o base é o prefixo estável do padrão (``src/**/*.py`` -> ``src``), como no
    ``glob-parent`` do gulp.
    """
    cwd_path = Path(cwd or Path.cwd())

    def _generate():
        files = resolve_files(
            patterns,
            cwd=cwd_path,
            base=base,
            ignore=ignore,
            include_hidden=include_hidden,
        )
        resolved_base = resolve_base(patterns, files, cwd=cwd_path, base=base)

        for filepath in files:
            try:
                contents = filepath.read_bytes() if read else b""
                stat = filepath.stat()
            except OSError:
                continue

            if remove_bom and contents.startswith(_UTF8_BOM):
                contents = contents[len(_UTF8_BOM) :]

            try:
                relative = filepath.resolve().relative_to(resolved_base)
            except ValueError:
                relative = Path(filepath.name)

            yield VinylFile(
                path=filepath,
                relative=relative,
                base=resolved_base,
                contents=contents,
                cwd=cwd_path,
                stat=stat,
                encoding=encoding,
                is_symlink=filepath.is_symlink(),
            )

    return PipeStream(_generate())
