"""Integração: registro de agentes, skill e config MCP."""

from __future__ import annotations

import json
from pathlib import Path

from automate.integration import mcp_config
from automate.integration.agents import get_agent, registry, resolve_agents
from automate.integration.skills import (
    install_skill,
    list_skills,
    remove_skill,
    skill_source,
)


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path / "state"))
    return tmp_path


def test_registry_has_exactly_four_agents():
    assert sorted(registry()) == ["claude", "codex", "omp", "opencode"]


def test_resolve_agents_rejects_unknown():
    try:
        resolve_agents("gemini")
    except ValueError as exc:
        assert "desconhecido" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("deveria falhar")


def test_install_and_remove_skill(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    agent = get_agent("opencode")

    result = install_skill(agent, scope="user")
    dest = home / ".config" / "opencode" / "skills" / "automate"
    assert result["action"] == "install"
    assert (dest / "SKILL.md").is_file()
    assert (dest / "references" / "pack-development.md").is_file()

    again = install_skill(agent, scope="user")
    assert again["action"] == "skip"

    listed = list_skills()
    assert listed[0]["id"] == "opencode"
    assert listed[0]["exists"] is True

    remove_skill(agent, scope="user")
    assert not dest.exists()
    assert list_skills() == []


def test_install_project_scope_and_dry_run(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    agent = get_agent("claude")
    result = install_skill(agent, scope="project", root=home, dry_run=True)
    assert result["dry_run"] is True
    assert not (home / ".claude" / "skills" / "automate").exists()

    install_skill(agent, scope="project", root=home)
    assert (home / ".claude" / "skills" / "automate" / "SKILL.md").is_file()


def test_mcp_config_writes_opencode_json(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    result = mcp_config.configure("opencode", mode="lite", scope="user")
    path = Path(result["path"])
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["mcp"]["servers"]["automate"]["enabled"] is True
    assert data["mcp"]["servers"]["automate"]["command"]


def test_mcp_config_codex_toml(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    result = mcp_config.configure("codex", mode="lite", scope="user")
    text = Path(result["path"]).read_text(encoding="utf-8")
    assert "[mcp_servers.automate]" in text
    assert "automate" in text


def test_mcp_remove_deletes_the_server(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    mcp_config.configure("opencode", mode="lite", scope="user")
    result = mcp_config.remove("opencode", scope="user")
    assert result["action"] == "remove"
    data = json.loads((home / ".config" / "opencode" / "opencode.json").read_text(encoding="utf-8"))
    assert "automate" not in (data.get("mcp") or {}).get("servers", {})


def test_install_skill_attaches_pack_skills(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    packs = tmp_path / "packs"
    pack = packs / "demo"
    (pack / "skills" / "automate-demo").mkdir(parents=True)
    (pack / "automate-pack.json").write_text(
        json.dumps(
            {
                "command": "demo",
                "skills": ["automate-demo"],
            }
        ),
        encoding="utf-8",
    )
    (pack / "skills" / "automate-demo" / "SKILL.md").write_text(
        "---\nname: automate-demo\ndescription: demo\n---\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("AUTOMATE_PACKS", str(packs))

    result = install_skill("opencode", scope="user")
    dest = home / ".config" / "opencode" / "skills"

    assert result["extras"] == ["automate-demo"]
    assert (dest / "automate" / "SKILL.md").is_file()
    assert (dest / "automate-demo" / "SKILL.md").is_file()

    remove_skill("opencode", scope="user")
    assert not (dest / "automate-demo").exists()


def test_skill_source_has_pack_reference():
    source = skill_source()
    assert (source / "SKILL.md").is_file()
    assert (source / "references" / "pack-development.md").is_file()


def test_mcp_config_preserves_jsonc_comments_and_trailing_commas(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    cfg_dir = home / ".config" / "opencode"
    cfg_dir.mkdir(parents=True)
    path = cfg_dir / "opencode.jsonc"
    path.write_text(
        '{\n'
        '  // comentario do usuario\n'
        '  "model": "x/y",\n'
        '  "mcp": {"servers": {"outro": {"type": "local",},},},\n'
        '}\n',
        encoding="utf-8",
    )

    result = mcp_config.configure("opencode", mode="lite", scope="user")

    assert result["action"] == "write"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["model"] == "x/y"
    assert "outro" in data["mcp"]["servers"]
    assert "automate" in data["mcp"]["servers"]


def test_mcp_config_does_not_clobber_invalid_json(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    cfg_dir = home / ".config" / "opencode"
    cfg_dir.mkdir(parents=True)
    path = cfg_dir / "opencode.jsonc"
    broken = '{"model": "x", '
    path.write_text(broken, encoding="utf-8")

    try:
        mcp_config.configure("opencode", mode="lite", scope="user")
    except mcp_config.JsoncError:
        pass
    else:  # pragma: no cover
        raise AssertionError("deveria falhar sem alterar o arquivo")

    assert path.read_text(encoding="utf-8") == broken


def test_mcp_config_repairs_non_dict_nodes(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    cfg_dir = home / ".config" / "opencode"
    cfg_dir.mkdir(parents=True)
    path = cfg_dir / "opencode.jsonc"
    path.write_text('{"mcp": null, "theme": "dark"}', encoding="utf-8")

    mcp_config.configure("opencode", mode="lite", scope="user")

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["theme"] == "dark"
    assert "automate" in data["mcp"]["servers"]
