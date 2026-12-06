from __future__ import annotations

import typing
from pathlib import Path

from automate.run.pipeline import PipeStream, StreamTransform
from automate.run.vinyl import VinylFile


def rename(fn: typing.Callable[[VinylFile], typing.Any]) -> typing.Callable[[VinylFile], VinylFile]:
    """Renomeia arquivos.

    ``fn`` pode devolver um caminho (``str``/``Path``) ou um dicionário com
    ``dirname``, ``basename`` e ``extname`` (estilo gulp).
    """

    def _transform(vinyl: VinylFile) -> VinylFile:
        value = fn(vinyl)
        if isinstance(value, dict):
            dirname = value.get("dirname")
            basename = value.get("basename")
            extname = value.get("extname")
            current = Path(vinyl.relative)
            parent = Path(dirname) if dirname is not None else current.parent
            stem = basename if basename is not None else current.stem
            ext = extname if extname is not None else current.suffix
            new_rel = parent / f"{stem}{ext}"
        else:
            new_rel = Path(value)
        return VinylFile(
            path=(vinyl.base / new_rel).absolute(),
            relative=new_rel,
            base=vinyl.base,
            contents=vinyl.contents,
            cwd=vinyl.cwd,
            stat=vinyl.stat,
            encoding=vinyl.encoding,
            is_symlink=vinyl.is_symlink,
        )

    return _transform


def replace(
    search: str | bytes,
    replacement: str | bytes,
    *,
    encoding: str = "utf-8",
    errors: str = "strict",
) -> typing.Callable[[VinylFile], VinylFile]:
    """Substitui texto (ou bytes) preservando o encoding configurado."""

    def _transform(vinyl: VinylFile) -> VinylFile:
        contents = vinyl.contents if vinyl.contents is not None else b""
        if isinstance(search, bytes) or isinstance(replacement, bytes):
            if not isinstance(search, bytes) or not isinstance(replacement, bytes):
                raise TypeError("search e replacement devem ser ambos bytes ou ambos str")
            return vinyl.with_contents(contents.replace(search, replacement))

        text = contents.decode(encoding, errors=errors)
        text = text.replace(search, replacement)
        return vinyl.with_contents(text.encode(encoding, errors=errors))

    return _transform


def filter(predicate: typing.Callable[[VinylFile], bool]) -> typing.Callable[[VinylFile], VinylFile | None]:
    def _transform(vinyl: VinylFile) -> VinylFile | None:
        return vinyl if predicate(vinyl) else None

    return _transform


def through(fn: typing.Callable[[VinylFile], VinylFile]) -> typing.Callable[[VinylFile], VinylFile]:
    return fn


class _Concat(StreamTransform):
    def __init__(self, filename: str, encoding: str = "utf-8"):
        self.filename = filename
        self.encoding = encoding

    def apply(self, stream: PipeStream) -> PipeStream:
        def _generate():
            first = None
            parts: list[bytes] = []
            for vinyl in stream:
                if first is None:
                    first = vinyl
                parts.append(vinyl.contents or b"")
            if first is None:
                return
            merged = b"\n".join(parts)
            yield VinylFile(
                path=(first.base / self.filename),
                relative=Path(self.filename),
                base=first.base,
                contents=merged,
                cwd=first.cwd,
                encoding=self.encoding,
            )

        return PipeStream(_generate())


def concat(filename: str, *, encoding: str = "utf-8") -> StreamTransform:
    """Concatena o stream em um único arquivo (use com ``.pipe``)."""
    return _Concat(filename, encoding=encoding)
