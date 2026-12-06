from __future__ import annotations

import typing
from collections.abc import Iterable

from automate.run.vinyl import VinylFile


class StreamTransform:
    """Transformação que opera no stream inteiro (ex.: ``concat``)."""

    def apply(self, stream: "PipeStream") -> "PipeStream":  # pragma: no cover
        raise NotImplementedError


class PipeStream:
    """Stream preguiçoso de :class:`VinylFile`.

    Uma transformação pode devolver ``VinylFile``, ``None`` (filtra) ou um
    iterável de ``VinylFile``. ``StreamTransform`` recebe o stream completo.
    """

    def __init__(self, generator: typing.Generator[VinylFile, None, None]):
        self._generator = generator

    def pipe(self, *transforms: typing.Any) -> "PipeStream":
        from automate.run.plugins import resolve_transform

        stream: PipeStream = self
        for transform in transforms:
            if isinstance(transform, str):
                transform = resolve_transform(transform)
            if isinstance(transform, StreamTransform):
                stream = transform.apply(stream)
            elif callable(transform):
                stream = stream._map(transform)
            else:
                raise TypeError(f"transformação inválida: {transform!r}")
        return stream

    def through(self, *transforms: typing.Any) -> "PipeStream":
        return self.pipe(*transforms)

    def _map(self, transform: typing.Callable) -> "PipeStream":
        def _chain():
            for vinyl in self._generator:
                result = transform(vinyl)
                if result is None:
                    continue
                if isinstance(result, VinylFile):
                    yield result
                    continue
                if isinstance(result, Iterable) and not isinstance(
                    result, (bytes, bytearray, str, dict)
                ):
                    for item in result:
                        if item is not None:
                            if not isinstance(item, VinylFile):
                                raise TypeError(
                                    f"transformação devolveu {type(item).__name__}, "
                                    "esperado VinylFile"
                                )
                            yield item
                    continue
                raise TypeError(
                    f"transformação devolveu {type(result).__name__}, "
                    "esperado VinylFile, iterável ou None"
                )

        return PipeStream(_chain())

    def dest(self, directory: typing.Any, **options) -> "PipeStream":
        from automate.run.dest import dest

        return self.pipe(dest(directory, **options))

    def write(self, directory: typing.Any, **options) -> list[VinylFile]:
        from automate.run.dest import _write_file

        written: list[VinylFile] = []
        for vinyl in self:
            _write_file(vinyl, directory, **options)
            written.append(vinyl)
        return written

    def collect(self) -> list[VinylFile]:
        return list(self)

    def concat(self, filename: str, *, encoding: str = "utf-8") -> "PipeStream":
        from automate.run.transforms import concat

        return self.pipe(concat(filename, encoding=encoding))

    def __iter__(self):
        return self._generator

    def __next__(self):
        return next(self._generator)
