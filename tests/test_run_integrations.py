"""Testes dos helpers de integração com o mapper."""

from __future__ import annotations

from automate.run.integrations import mapper_brief, mapper_run


def test_mapper_run_builds_cli_command(monkeypatch):
    captured = {}

    def fake_cmd(line, check=True):
        captured["line"] = line
        captured["check"] = check
        return {"success": True}

    monkeypatch.setattr("automate.run.integrations.cmd", fake_cmd)

    mapper_run(
        "code:brief",
        project="cli",
        path="src/automate",
        budget=1200,
        check=False,
    )

    assert captured["line"] == (
        "/mapper run code:brief --project cli --path src/automate --budget 1200"
    )
    assert captured["check"] is False


def test_mapper_brief_omits_none(monkeypatch):
    captured = {}

    def fake_cmd(line, check=True):
        captured["line"] = line
        return {"success": True}

    monkeypatch.setattr("automate.run.integrations.cmd", fake_cmd)

    mapper_brief(project="cli", symbol="PipeStream")

    assert captured["line"] == (
        "/mapper run code:brief --project cli --symbol PipeStream"
    )
