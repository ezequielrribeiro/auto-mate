"""Globs previsíveis para ``src`` e para o watcher.

O ``pathlib.Path.glob`` não cobre negação, braces nem um ``base`` estável.
Este módulo resolve os padrões com ``glob`` e aplica os filtros com uma
conversão pequena de glob para regex, no estilo ``glob-stream``.
"""

from __future__ import annotations

import glob as _glob
import os
import re
from pathlib import Path
from typing import Iterable

_MAGIC = set("*?[{")


def as_patterns(patterns: str | Iterable[str]) -> list[str]:
    if isinstance(patterns, str):
        return [patterns]
    return [str(item) for item in patterns]


def split_patterns(patterns: str | Iterable[str]) -> tuple[list[str], list[str]]:
    positives: list[str] = []
    negatives: list[str] = []
    for pattern in as_patterns(patterns):
        if pattern.startswith("!"):
            negatives.append(pattern[1:])
        else:
            positives.append(pattern)
    return positives, negatives


def expand_braces(pattern: str) -> list[str]:
    """Expande ``{a,b}`` simples (inclusive aninhado)."""
    start = pattern.find("{")
    if start < 0:
        return [pattern]
    depth = 0
    end = -1
    for index in range(start, len(pattern)):
        char = pattern[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = index
                break
    if end < 0:
        return [pattern]

    prefix = pattern[:start]
    suffix = pattern[end + 1 :]
    body = pattern[start + 1 : end]
    parts: list[str] = []
    depth = 0
    current = ""
    for char in body:
        if char == "," and depth == 0:
            parts.append(current)
            current = ""
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
        current += char
    parts.append(current)

    expanded: list[str] = []
    for part in parts:
        for item in expand_braces(prefix + part + suffix):
            expanded.append(item)
    return expanded


def glob_parent(pattern: str) -> str:
    """Prefixo estável antes do primeiro metacaractere (glob-parent)."""
    pattern = pattern.replace("\\", "/")
    index = len(pattern)
    for position, char in enumerate(pattern):
        if char in _MAGIC:
            index = position
            break
    prefix = pattern[:index]
    if not prefix:
        return "."
    if prefix.endswith("/"):
        return prefix.rstrip("/") or "."
    return str(Path(prefix).parent).replace("\\", "/")


def _glob_regex(pattern: str) -> re.Pattern[str]:
    pattern = pattern.replace("\\", "/")
    index = 0
    output = ["^"]
    while index < len(pattern):
        char = pattern[index]
        if char == "*":
            if index + 1 < len(pattern) and pattern[index + 1] == "*":
                index += 2
                if index < len(pattern) and pattern[index] == "/":
                    index += 1
                    output.append("(?:.*/)?")
                else:
                    output.append(".*")
                continue
            output.append("[^/]*")
        elif char == "?":
            output.append("[^/]")
        elif char == "[":
            end = pattern.find("]", index + 1)
            if end < 0:
                output.append(r"\[")
            else:
                body = pattern[index + 1 : end]
                if body.startswith("!"):
                    body = "^" + body[1:]
                output.append("[" + body + "]")
                index = end
        else:
            output.append(re.escape(char))
        index += 1
    output.append("$")
    return re.compile("".join(output))


def _relative(path: str | Path, cwd: Path) -> str:
    candidate = Path(path)
    try:
        if candidate.is_absolute():
            candidate = candidate.relative_to(cwd)
    except ValueError:
        pass
    return candidate.as_posix()


def match_one(path: str, pattern: str, cwd: Path) -> bool:
    text = _relative(path, cwd)
    target = pattern.replace("\\", "/")
    if os.name == "nt":
        text = text.lower()
        target = target.lower()
    if _glob_regex(target).match(text):
        return True
    # Padrões sem barra também casam com o nome do arquivo (estilo .gitignore).
    if "/" not in target and _glob_regex(target).match(Path(text).name):
        return True
    return False


def matches(path: str | Path, patterns: str | Iterable[str], cwd: Path | None = None) -> bool:
    # `cwd` sempre absoluto/resolvido: senão `relative_to` falha com cwd relativo
    # (ex.: cwd=".") e as negações/ignore deixam de casar.
    cwd = Path(cwd or Path.cwd()).resolve()
    positives, negatives = split_patterns(patterns)
    if not positives:
        return False
    for item in positives:
        for expanded in expand_braces(item):
            if match_one(str(path), expanded, cwd):
                break
        else:
            continue
        break
    else:
        return False

    for item in negatives:
        for expanded in expand_braces(item):
            if match_one(str(path), expanded, cwd):
                return False
    return True


def _glob_absolute(pattern: str, cwd: Path, include_hidden: bool) -> list[Path]:
    raw = pattern.replace("\\", "/")
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = cwd / candidate
    text = str(candidate)
    try:
        found = _glob.glob(text, recursive=True, include_hidden=include_hidden)
    except TypeError:  # Python < 3.11
        found = _glob.glob(text, recursive=True)
    return [Path(item) for item in found]


def resolve_files(
    patterns: str | Iterable[str],
    *,
    cwd: Path | str | None = None,
    base: Path | str | None = None,
    ignore: str | Iterable[str] | None = None,
    include_hidden: bool = False,
    include_dirs: bool = False,
) -> list[Path]:
    cwd = Path(cwd or Path.cwd()).resolve()
    positives, negatives = split_patterns(patterns)
    ignore_patterns = as_patterns(ignore) if ignore else []

    found: list[Path] = []
    seen: set[str] = set()
    for pattern in positives:
        for expanded in expand_braces(pattern):
            for path in sorted(_glob_absolute(expanded, cwd, include_hidden)):
                if not include_dirs and not path.is_file():
                    continue
                absolute = path.resolve()
                key = os.path.normcase(str(absolute))
                if key in seen:
                    continue
                if negatives and matches(absolute, negatives, cwd):
                    continue
                if ignore_patterns and matches(absolute, ignore_patterns, cwd):
                    continue
                seen.add(key)
                # Mantém o caminho original (não resolvido) para preservar
                # `is_symlink()` em `src(..., resolve_symlinks=False)`.
                found.append(path)
    return found


def resolve_base(
    patterns: str | Iterable[str],
    files: list[Path],
    *,
    cwd: Path | str | None = None,
    base: Path | str | None = None,
) -> Path:
    cwd = Path(cwd or Path.cwd()).resolve()
    if base is not None:
        return Path(base).resolve()

    positives, _ = split_patterns(patterns)
    parents: list[Path] = []
    for pattern in positives:
        for expanded in expand_braces(pattern):
            parent = Path(glob_parent(expanded))
            if not parent.is_absolute():
                parent = cwd / parent
            try:
                parent = parent.resolve()
            except OSError:
                parent = cwd
            if parent not in parents:
                parents.append(parent)

    if not parents:
        return cwd
    if len(parents) == 1:
        return parents[0]

    try:
        common = os.path.commonpath([str(item) for item in parents])
        return Path(common)
    except ValueError:
        return cwd
