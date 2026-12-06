"""Entrypoint: ``--version`` sem depender do bootstrap/TUI."""

import io

import pytest

from automate.cli import run as cli
from automate.version import __version__


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version_flag(flag, capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli.main([flag])

    assert excinfo.value.code == 0
    assert f"auto-mate {__version__}" in capsys.readouterr().out


def test_piped_output_disables_clipboard(monkeypatch):
    class Pipe(io.StringIO):
        def isatty(self):
            return False

    monkeypatch.setattr(cli.sys, "stdout", Pipe())

    assert cli._clipboard_disabled_for_output() is True
