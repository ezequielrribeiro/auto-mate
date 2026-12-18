"""Formato ``.matepack``: montar e instalar sem pip."""

from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

import pytest

from automate import matepack

def _write_pack(folder: Path, name: str = "demo") -> Path:
    pack = folder / name
    package = pack / "src" / f"automate_pack_{name}"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "pack.py").write_text(
        "from automate.packs.args import Option\n"
        "from automate.packs.manifest import PackManifest, SubCommand\n\n"
        f"PACK = PackManifest(COMMAND='{name}', DESCRIPTION='teste', "
        f"SUBS={{'run': SubCommand('', 'automate_pack_{name}.handlers:run', "
        f"options=(Option('x'),))}})\n",
        encoding="utf-8",
    )
    (pack / "automate-pack.json").write_text(
        json.dumps(
            {
                "command": name,
                "package": f"automate_pack_{name}",
                "entry": f"automate_pack_{name}.pack:PACK",
                "source_root": "src",
            }
        ),
        encoding="utf-8",
    )
    return pack


def test_build_archive_has_store_layout(tmp_path):
    pack = _write_pack(tmp_path, "llm")
    archive = matepack.build(pack, tmp_path / "llm.matepack")

    with zipfile.ZipFile(archive) as zipped:
        meta = json.loads(zipped.read("pack.json"))
        names = zipped.namelist()

    assert meta["command"] == "llm"
    assert meta["source_root"] == ""
    assert "automate_pack_llm/pack.py" in names
    assert not any("__pycache__" in name for name in names)


def test_build_inside_path_with_build_dist_vendor(tmp_path):
    base = tmp_path / "build" / "dist" / "vendor"
    base.mkdir(parents=True)
    pack = _write_pack(base, "demo2")

    archive = matepack.build(pack, tmp_path / "demo2.matepack")

    with zipfile.ZipFile(archive) as zipped:
        names = zipped.namelist()
    assert "automate_pack_demo2/pack.py" in names
    assert "automate_pack_demo2/__init__.py" in names


def test_archive_installs_into_the_store(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("AUTOMATE_PACKS", raising=False)
    pack = _write_pack(tmp_path, "llm")
    archive = matepack.build(pack, tmp_path / "llm.matepack")

    from automate.commands import pack_handlers as handlers
    from automate.plugins import discover_packs

    try:
        ok, data = handlers.install(None, {"ref": str(archive)})
        assert ok is True, data
        assert data["command"] == "llm"

        commands = [
            entry.command
            for entry in discover_packs(
                include_builtins=False, include_entrypoints=False
            )
        ]
        assert "llm" in commands
    finally:
        for name in list(sys.modules):
            if name == "automate_pack_llm" or name.startswith("automate_pack_llm."):
                del sys.modules[name]


def test_missing_metadata_fails(tmp_path):
    with pytest.raises(ValueError):
        matepack.build(tmp_path, tmp_path / "x.matepack")


def test_build_skips_egg_info(tmp_path):
    pack = tmp_path / "demo"
    package = pack / "src" / "demo_pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    egg = pack / "src" / "demo_pkg.egg-info"
    egg.mkdir()
    (egg / "entry_points.txt").write_text("[automate.packs]\n", encoding="utf-8")
    (pack / "automate-pack.json").write_text(
        json.dumps(
            {
                "command": "demo",
                "package": "demo_pkg",
                "entry": "demo_pkg.pack:PACK",
                "source_root": "src",
            }
        ),
        encoding="utf-8",
    )

    archive = matepack.build(pack, tmp_path / "demo.matepack")

    with zipfile.ZipFile(archive) as zipped:
        names = zipped.namelist()

    assert "demo_pkg/__init__.py" in names
    assert not any("egg-info" in name for name in names)


def test_build_inclui_skills_extras(tmp_path):
    pack = tmp_path / "demo"
    package = pack / "src" / "demo_pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (pack / "automate-pack.json").write_text(
        json.dumps(
            {
                "command": "demo",
                "package": "demo_pkg",
                "entry": "demo_pkg.pack:PACK",
                "skills": ["automate-demo"],
                "source_root": "src",
            }
        ),
        encoding="utf-8",
    )
    skill = pack / "skills" / "automate-demo"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: automate-demo\ndescription: demo\n---\n",
        encoding="utf-8",
    )

    archive = matepack.build(pack, tmp_path / "demo.matepack")

    with zipfile.ZipFile(archive) as zipped:
        names = zipped.namelist()
        meta = json.loads(zipped.read("pack.json"))

    assert meta["skills"] == ["automate-demo"]
    assert "skills/automate-demo/SKILL.md" in names


def test_build_inclui_arquivos_de_apoio_da_raiz(tmp_path):
    pack = tmp_path / "demo"
    package = pack / "src" / "demo_pkg"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (pack / "automate-pack.json").write_text(
        json.dumps(
            {
                "command": "demo",
                "package": "demo_pkg",
                "entry": "demo_pkg.pack:PACK",
                "runtime": "venv",
                "source_root": "src",
            }
        ),
        encoding="utf-8",
    )
    (pack / "requirements.txt").write_text("pyperclip\n", encoding="utf-8")
    (pack / "install.ps1").write_text("# setup\n", encoding="utf-8")

    archive = matepack.build(pack, tmp_path / "demo.matepack")

    with zipfile.ZipFile(archive) as zipped:
        names = zipped.namelist()

    assert "pack.json" in names
    assert "requirements.txt" in names
    assert "install.ps1" in names
    assert "demo_pkg/__init__.py" in names
