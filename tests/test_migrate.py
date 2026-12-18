"""``auto-mate migrate``: config inicial no state dir e merge do legado."""

import json

from automate import migrate, paths


def test_migrate_copia_o_exemplo_e_cria_workspaces(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path / "home"))
    repo = tmp_path / "repo"
    repo.mkdir()

    assert migrate.run(["--repo", str(repo), "--quiet"]) == 0

    target = tmp_path / "home" / "automate.json"
    assert target.is_file()
    assert json.loads(target.read_text(encoding="utf-8"))["version"] == 1
    assert (tmp_path / "home" / "workspace" / "mapper").is_dir()


def test_migrate_mescla_config_antiga_e_overlay(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("AUTOMATE_HOME", str(home))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "automate.json").write_text(
        json.dumps({"docker": {"environments": {"dev": "C:/dev.yml"}}}),
        encoding="utf-8",
    )
    (repo / "automate.local.json").write_text(
        json.dumps({"desktop": {"apps": {"x": "x.exe"}}}),
        encoding="utf-8",
    )

    assert migrate.run(["--repo", str(repo), "--quiet"]) == 0

    config = json.loads((home / "automate.json").read_text(encoding="utf-8"))
    assert config["docker"]["environments"] == {"dev": "C:/dev.yml"}
    overlay = json.loads((home / "automate.local.json").read_text(encoding="utf-8"))
    assert overlay["desktop"]["apps"] == {"x": "x.exe"}


def test_migrate_move_workspace_legado(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path / "home"))
    repo = tmp_path / "repo"
    legacy = repo / "src" / "commands" / "complements" / "mapper" / "workspace"
    legacy.mkdir(parents=True)
    (legacy / "mapper.yaml").write_text("mapper_version: 1\n", encoding="utf-8")

    assert migrate.run(["--repo", str(repo), "--quiet"]) == 0

    moved = paths.pack_state_dir("mapper") / "mapper.yaml"
    assert moved.is_file()
    assert not legacy.exists()


def test_migrate_dry_run_nao_escreve(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("AUTOMATE_HOME", str(home))
    repo = tmp_path / "repo"
    repo.mkdir()

    assert migrate.run(["--repo", str(repo), "--dry-run", "--quiet"]) == 0

    assert not (home / "automate.json").exists()


def test_migrate_nao_sobrescreve_estado_atual_com_legado(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("AUTOMATE_HOME", str(home))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "automate.json").write_text(
        json.dumps(
            {
                "ui": {"skin": "legado"},
                "docker": {"environments": {"dev": "C:/dev.yml"}},
            }
        ),
        encoding="utf-8",
    )
    assert migrate.run(["--repo", str(repo), "--quiet"]) == 0

    target = home / "automate.json"
    data = json.loads(target.read_text(encoding="utf-8"))
    data["ui"] = {"skin": "atual"}
    target.write_text(json.dumps(data), encoding="utf-8")

    assert migrate.run(["--repo", str(repo), "--quiet"]) == 0

    again = json.loads(target.read_text(encoding="utf-8"))
    assert again["ui"]["skin"] == "atual"
    assert again["docker"]["environments"] == {"dev": "C:/dev.yml"}
