from __future__ import annotations

import os
import shutil
import stat
from dataclasses import replace
from pathlib import Path
from typing import Union

from automate.run.vinyl import VinylFile


def dest(
    directory: Union[str, Path],
    *,
    flatten: bool = False,
    preserve_mode: bool = True,
    preserve_mtime: bool = True,
    resolve_symlinks: bool = True,
    encoding: str | None = None,
) -> callable:
    """Cria um transform que escreve cada ``VinylFile`` em ``directory``."""

    def _write(vinyl: VinylFile) -> VinylFile:
        return _write_file(
            vinyl,
            directory,
            flatten=flatten,
            preserve_mode=preserve_mode,
            preserve_mtime=preserve_mtime,
            resolve_symlinks=resolve_symlinks,
            encoding=encoding,
        )

    return _write


def _output_path(vinyl: VinylFile, dest_path: Path, flatten: bool) -> Path:
    relative = Path(vinyl.path.name) if flatten else Path(vinyl.relative)
    output = dest_path / relative
    # Evita que ``..`` no nome relativo escape do diretório de destino.
    try:
        output.resolve().relative_to(dest_path.resolve())
    except ValueError:
        output = dest_path / Path(relative).name
    return output


def _write_file(
    vinyl: VinylFile,
    dest_path: Union[str, Path],
    *,
    flatten: bool = False,
    preserve_mode: bool = True,
    preserve_mtime: bool = True,
    resolve_symlinks: bool = True,
    encoding: str | None = None,
) -> VinylFile:
    dest_path = Path(dest_path).absolute()
    output = _output_path(vinyl, dest_path, flatten)
    output.parent.mkdir(parents=True, exist_ok=True)

    if vinyl.is_symlink and not resolve_symlinks:
        if output.exists() or output.is_symlink():
            output.unlink()
        os.symlink(vinyl.path, output, target_is_directory=vinyl.path.is_dir())
    else:
        contents = vinyl.contents if vinyl.contents is not None else b""
        if encoding is not None and vinyl.contents is not None:
            contents = vinyl.contents.decode(vinyl.encoding).encode(encoding)
        output.write_bytes(contents)

        if preserve_mode and vinyl.stat is not None:
            try:
                os.chmod(output, stat.S_IMODE(vinyl.stat.st_mode))
            except OSError:
                pass
        if preserve_mtime and vinyl.stat is not None:
            try:
                os.utime(output, (vinyl.stat.st_atime, vinyl.stat.st_mtime))
            except OSError:
                pass

    return replace(vinyl, path=output, base=dest_path)


def copy_file(vinyl: VinylFile, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    if vinyl.contents is not None:
        output.write_bytes(vinyl.contents)
    else:
        shutil.copy2(vinyl.path, output)
