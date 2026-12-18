"""Descoberta de packs: store, entry points, diretórios extras e duplicidade."""

from __future__ import annotations

import json
import textwrap

import pytest

from automate import paths
from automate.packs.args import Option
from automate.packs.manifest import PackManifest, SubCommand
from automate.plugins import PackLoadError, check_duplicates, discover_packs
from automate.plugins import discovery


def write_store_pack(root, folder, command, package):
    base = root / folder
    pkg = base / package
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "pack.py").write_text(
        textwrap.dedent(
            f'''
            from automate.packs.args import Option
            from automate.packs.manifest import PackManifest, SubCommand

            PACK = PackManifest(
                COMMAND="{command}",
                DESCRIPTION="pack de teste",
                SUBS={{
                    "run": SubCommand(
                        "", "{package}.handlers:run", options=(Option("x"),)
                    )
                }},
            )
            '''
        ),
        encoding="utf-8",
    )
    (pkg / "handlers.py").write_text(
        "def run(pack, parsed):\n    return True, {'args': dict(parsed)}\n",
        encoding="utf-8",
    )
    (base / "pack.json").write_text(
        json.dumps(
            {
                "command": command,
                "package": package,
                "entry": f"{package}.pack:PACK",
                "api": ">=2,<3",
                "version": "0.1.0",
                "source_root": "",
            }
        ),
        encoding="utf-8",
    )
    return base


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path))
    monkeypatch.delenv("AUTOMATE_PACKS", raising=False)
    yield tmp_path
    _cleanup(tmp_path)


def _cleanup(root):
    import importlib
    import sys

    for name in list(sys.modules):
        if name.startswith("automate_"):
            del sys.modules[name]
    prefix = str(root)
    sys.path[:] = [item for item in sys.path if not item.startswith(prefix)]
    importlib.invalidate_caches()


def test_store_pack_is_discovered(home):
    write_store_pack(paths.packs_store_dir(), "demo", "demo", "automate_demo")

    entries = discover_packs(
        include_builtins=False, include_entrypoints=False
    )

    assert [entry.command for entry in entries] == ["demo"]
    assert entries[0].origin == "store"
    assert entries[0].version == "0.1.0"
    assert entries[0].meta.entry == "automate_demo.pack:PACK"


def test_extra_dir_uses_the_same_store_layout(home, tmp_path):
    extra = tmp_path / "extras"
    write_store_pack(extra, "demo", "demo", "automate_demo")

    entries = discover_packs(
        include_builtins=False,
        include_entrypoints=False,
        include_store=False,
        extra_dirs=[str(extra)],
    )

    assert [(entry.command, entry.origin) for entry in entries] == [
        ("demo", "path")
    ]


def test_env_pack_dir_is_honored(home, tmp_path, monkeypatch):
    extra = tmp_path / "extras"
    write_store_pack(extra, "demo", "demo", "automate_demo")
    monkeypatch.setenv("AUTOMATE_PACKS", str(extra))

    entries = discover_packs(
        include_builtins=False,
        include_entrypoints=False,
        include_store=False,
    )

    assert [entry.command for entry in entries] == ["demo"]


def test_entry_point_is_discovered(home, monkeypatch):
    manifest = PackManifest(
        COMMAND="demo",
        DESCRIPTION="entry point",
        SUBS={"run": SubCommand("", "automate_demo.handlers:run", options=(Option("x"),))},
    )

    class FakeEntryPoint:
        name = "demo"
        value = "automate_demo.pack:PACK"
        dist = None

        def load(self):
            return manifest

    monkeypatch.setattr(
        discovery.importlib.metadata,
        "entry_points",
        lambda group=None: [FakeEntryPoint()],
    )

    entries = discover_packs(
        include_builtins=False, include_store=False
    )

    assert [entry.command for entry in entries] == ["demo"]
    assert entries[0].origin == "entrypoint"


def test_entry_point_without_manifest_fails(home, monkeypatch):
    class FakeEntryPoint:
        name = "demo"
        value = "automate_demo.pack:PACK"
        dist = None

        def load(self):
            return {}

    monkeypatch.setattr(
        discovery.importlib.metadata,
        "entry_points",
        lambda group=None: [FakeEntryPoint()],
    )

    with pytest.raises(PackLoadError):
        discover_packs(include_store=False)


def test_duplicate_command_cites_both_origins(home):
    write_store_pack(paths.packs_store_dir(), "a", "demo", "automate_a")
    write_store_pack(paths.packs_store_dir(), "b", "demo", "automate_b")

    entries = discover_packs(include_entrypoints=False)

    with pytest.raises(ValueError, match="store:a e store:b"):
        check_duplicates(entries)


def test_broken_store_pack_is_an_actionable_error(home):
    base = paths.packs_store_dir() / "demo"
    base.mkdir(parents=True)
    (base / "pack.json").write_text(
        json.dumps({"command": "demo", "entry": "nao_existe.pack:PACK"}),
        encoding="utf-8",
    )

    with pytest.raises(PackLoadError, match="nao_existe"):
        discover_packs(include_entrypoints=False)


def test_store_pack_with_runtime_error_on_import_is_pack_load_error(home):
    base = paths.packs_store_dir() / "quebrado"
    pkg = base / "quebrado_pkg"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    (pkg / "pack.py").write_text("raise RuntimeError('boom no import')\n", encoding="utf-8")
    (base / "pack.json").write_text(
        json.dumps({"command": "quebrado", "entry": "quebrado_pkg.pack:PACK"}),
        encoding="utf-8",
    )

    with pytest.raises(PackLoadError, match="boom no import"):
        discover_packs(include_entrypoints=False)
