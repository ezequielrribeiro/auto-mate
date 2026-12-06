"""Comandos ``setup``/``skill`` do núcleo."""

from __future__ import annotations

from automate.integration import setup_cmd


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path / "state"))
    return tmp_path


def test_setup_installs_skill_without_mcp(tmp_path, monkeypatch, capsys):
    home = _home(tmp_path, monkeypatch)
    assert setup_cmd.setup(["--agents", "opencode", "--mcp", "off"]) == 0
    assert (
        home / ".config" / "opencode" / "skills" / "automate" / "SKILL.md"
    ).is_file()
    assert not (home / ".config" / "opencode" / "opencode.json").exists()
    output = capsys.readouterr().out
    assert "skill opencode: install" in output


def test_setup_defaults_to_cli_only(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    assert setup_cmd.setup(["--agents", "opencode"]) == 0
    assert (
        home / ".config" / "opencode" / "skills" / "automate" / "SKILL.md"
    ).is_file()
    assert not (home / ".config" / "opencode" / "opencode.json").exists()


def test_setup_dry_run_does_not_write(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    assert (
        setup_cmd.setup(
            ["--agents", "claude", "--mcp", "lite", "--dry-run"]
        )
        == 0
    )
    assert not (home / ".claude" / "skills" / "automate").exists()
    assert not (home / ".claude.json").exists()


def test_skill_install_and_list(tmp_path, monkeypatch, capsys):
    home = _home(tmp_path, monkeypatch)
    assert setup_cmd.skill(["install", "--agent", "codex"]) == 0
    assert (home / ".agents" / "skills" / "automate" / "SKILL.md").is_file()

    assert setup_cmd.skill(["list", "--json"]) == 0
    output = capsys.readouterr().out
    assert "automate" in output
    assert "codex" in output
