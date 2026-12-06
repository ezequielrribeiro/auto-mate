"""Testes de glob, pipeline e transforms do task runner."""

from __future__ import annotations

from pathlib import Path

import pytest

from automate.run.pipeline import PipeStream
from automate.run.plugins import register_transform, unregister_transform
from automate.run.src import src
from automate.run.transforms import concat, replace


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_src_uses_glob_parent_as_base(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "src" / "a.txt", "a")
    _write(tmp_path / "src" / "sub" / "b.txt", "b")

    files = list(src("src/**/*.txt"))

    assert {vinyl.relative.as_posix() for vinyl in files} == {"a.txt", "sub/b.txt"}
    assert {vinyl.base.name for vinyl in files} == {"src"}


def test_src_supports_negation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "src" / "a.txt", "a")
    _write(tmp_path / "src" / "vendor" / "b.txt", "b")

    files = list(src(["src/**/*.txt", "!src/vendor/**"]))

    assert [vinyl.relative.as_posix() for vinyl in files] == ["a.txt"]


def test_src_supports_braces(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "src" / "a.txt", "a")
    _write(tmp_path / "src" / "b.txt", "b")
    _write(tmp_path / "src" / "c.txt", "c")

    files = list(src("src/{a,b}.txt"))

    assert {vinyl.relative.name for vinyl in files} == {"a.txt", "b.txt"}


def test_src_deduplicates_patterns(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "src" / "a.txt", "a")

    files = list(src(["src/*.txt", "src/a.txt"]))

    assert len(files) == 1


def test_concat_stream_transform(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "src" / "a.txt", "a")
    _write(tmp_path / "src" / "b.txt", "b")

    merged = list(src("src/*.txt").pipe(concat("all.txt")))

    assert len(merged) == 1
    assert merged[0].relative.as_posix() == "all.txt"
    assert merged[0].text == "a\nb"


def test_replace_bytes_and_encoding(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "src" / "a.txt", "café")

    by_text = list(src("src/*.txt").pipe(replace("café", "cafe")))
    assert by_text[0].text == "cafe"

    by_bytes = list(src("src/*.txt").pipe(replace(b"caf\xc3\xa9", b"cafe")))
    assert by_bytes[0].text == "cafe"


def test_dest_returns_pipe_stream(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "src" / "a.txt", "a")

    stream = src("src/*.txt").dest(tmp_path / "out")

    assert isinstance(stream, PipeStream)
    stream.collect()
    assert (tmp_path / "out" / "a.txt").read_text(encoding="utf-8") == "a"


def test_named_transform_plugin(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "src" / "a.txt", "abc")

    register_transform("upper", lambda vinyl: vinyl.with_contents(vinyl.text.upper()))
    try:
        files = list(src("src/*.txt").pipe("upper"))
    finally:
        unregister_transform("upper")

    assert files[0].text == "ABC"


def test_transform_rejects_invalid_result(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _write(tmp_path / "src" / "a.txt", "a")

    with pytest.raises(TypeError):
        list(src("src/*.txt").pipe(lambda vinyl: 42))
