"""``/pack``: instalar, listar, remover, diagnosticar e classificar no MCP."""

from __future__ import annotations

import json
import textwrap
import zipfile

import pytest

from automate import paths
from automate.commands import pack_handlers as handlers


def test_rmtree_handles_readonly_files(tmp_path):
    import os
    import stat

    target = tmp_path / "vendor" / ".git" / "objects"
    target.mkdir(parents=True)
    file = target / "pack.idx"
    file.write_text("x", encoding="utf-8")
    os.chmod(file, stat.S_IREAD)

    handlers._rmtree(tmp_path / "vendor")

    assert not (tmp_path / "vendor").exists()
from automate.mcp.policy import classify
from automate.plugins import discover_packs

PACK_SOURCE = textwrap.dedent(
    '''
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
)


def build_archive(
    tmp_path,
    command="demo",
    package="automate_demo",
    api=">=3,<4",
    runtime="",
    version="0.1.0",
):
    path = tmp_path / f"{command}-{version}.matepack"
    meta = {
        "command": command,
        "package": package,
        "entry": f"{package}.pack:PACK",
        "api": api,
        "version": version,
        "description": "pack de teste",
    }
    if runtime:
        meta["runtime"] = runtime
        meta["requirements"] = "requirements.txt"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("pack.json", json.dumps(meta))
        archive.writestr(f"{package}/__init__.py", "")
        archive.writestr(
            f"{package}/pack.py",
            PACK_SOURCE.format(command=command, package=package),
        )
        archive.writestr(
            f"{package}/handlers.py",
            "def run(pack, parsed):\n    return True, {'args': dict(parsed)}\n",
        )
        if runtime:
            archive.writestr("requirements.txt", "pyperclip\n")
    return path


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTOMATE_HOME", str(tmp_path))
    monkeypatch.delenv("AUTOMATE_PACKS", raising=False)
    yield tmp_path
    _cleanup(tmp_path)

def _cleanup(root):
    import importlib
    import sys

    # Só os packs criados por estes testes; apagar outros automate_pack_*
    # invalidaria módulos já importados por outros arquivos de teste.
    for name in list(sys.modules):
        if name.startswith("automate_demo") or name.startswith("automate_pack_demo"):
            del sys.modules[name]
    prefix = str(root)
    sys.path[:] = [item for item in sys.path if not item.startswith(prefix)]
    importlib.invalidate_caches()


def installed_commands():
    return [
        entry.command
        for entry in discover_packs(
            include_builtins=False, include_entrypoints=False
        )
    ]


def test_install_archive_and_list(home, tmp_path, capsys):
    archive = build_archive(tmp_path)

    ok, data = handlers.install(None, {"ref": str(archive)})

    assert ok is True
    assert data["command"] == "demo"
    assert data["origin"] == "store"
    assert (paths.packs_store_dir() / "demo" / "pack.json").is_file()
    assert installed_commands() == ["demo"]

    capsys.readouterr()  # descarta a saída do install
    ok, listed = handlers.list_(None, {"json": True})
    payload = json.loads(capsys.readouterr().out)

    assert ok is True and listed["count"] >= 1
    assert any(item["command"] == "demo" for item in payload)


def test_install_requires_force_to_replace(home, tmp_path):
    archive = build_archive(tmp_path)

    assert handlers.install(None, {"ref": str(archive)})[0] is True
    ok, data = handlers.install(None, {"ref": str(archive)})
    assert ok is False and "já instalado" in data["error"]

    ok, _ = handlers.install(None, {"ref": str(archive), "force": True})
    assert ok is True


def test_install_rejects_unknown_reference(home):
    ok, data = handlers.install(None, {"ref": "nao-existe.xyz"})

    assert ok is False
    assert "não reconhecida" in data["error"]


def test_install_runs_the_pack_handlers(home, tmp_path):
    from automate.packs.dispatch import PackCommand

    archive = build_archive(tmp_path)
    assert handlers.install(None, {"ref": str(archive)})[0] is True

    entry = next(
        entry for entry in discover_packs() if entry.command == "demo"
    )
    ok, data = PackCommand(entry.manifest).execute(["run", "--x", "valor"])

    assert ok is True
    assert data == {"args": {"x": "valor"}}


def test_remove_and_purge_state(home, tmp_path):
    archive = build_archive(tmp_path)
    assert handlers.install(None, {"ref": str(archive)})[0] is True

    state = paths.pack_state_dir("demo")
    state.mkdir(parents=True)
    (state / "knowledge.txt").write_text("x", encoding="utf-8")

    ok, data = handlers.remove(None, {"name": "demo", "purge": True})

    assert ok is True and data["origin"] == "store"
    assert not (paths.packs_store_dir() / "demo").exists()
    assert not state.exists()
    assert installed_commands() == []


def test_remove_unknown_pack_fails(home):
    ok, data = handlers.remove(None, {"name": "fantasma"})

    assert ok is False
    assert "não encontrado" in data["error"]


def test_doctor_reports_api_mismatch(home, tmp_path, capsys):
    archive = build_archive(tmp_path, api=">=99")
    assert handlers.install(None, {"ref": str(archive)})[0] is True

    ok, data = handlers.doctor(None, {})

    assert ok is False
    assert any("api" in problem for problem in data["problems"])


def test_doctor_ignores_empty_template_sections(home):
    (home / "automate.json").write_text(
        json.dumps(
            {
                "version": 1,
                "docker": {"environments": {}},
                "desktop": {"workspaces": {}},
                "rag": {"sources": {}},
                "watcher": {"sources": {}},
            }
        ),
        encoding="utf-8",
    )

    ok, data = handlers.doctor(None, {})

    assert ok is True, data["problems"]


def test_doctor_is_clean_for_a_valid_pack(home, tmp_path):
    archive = build_archive(tmp_path)
    assert handlers.install(None, {"ref": str(archive)})[0] is True

    ok, data = handlers.doctor(None, {"rebuild": True})

    assert ok is True, data["problems"]
    assert (paths.packs_store_dir() / "index.json").is_file()


def test_executor_exposes_pack_command():
    from automate.factory import build_executor

    executor = build_executor()

    assert executor.registry.get("/pack") is not None
    output = executor.execute("/pack list")
    assert "Packs descobertos" in output


@pytest.mark.parametrize(
    "args, intent",
    [
        (["list"], "read"),
        (["doctor"], "read"),
        (["install"], "write"),
        (["remove"], "destructive"),
    ],
)
def test_mcp_classifies_pack(args, intent):
    assert classify("/pack", args, {}).intent == intent


def test_install_from_source_copies_root_support_files(home, tmp_path, monkeypatch):
    from automate.packs import runtime as pack_runtime

    pack = tmp_path / "packsrc"
    package = pack / "src" / "automate_demo"
    package.mkdir(parents=True)
    meta = {
        "command": "demo",
        "package": "automate_demo",
        "entry": "automate_demo.pack:PACK",
        "api": ">=3,<4",
        "version": "0.1.0",
        "description": "pack de teste",
        "source_root": "src",
        "runtime": "uv",
        "requirements": "requirements.txt",
    }
    (pack / "automate-pack.json").write_text(json.dumps(meta), encoding="utf-8")
    (pack / "requirements.txt").write_text("pyperclip\n", encoding="utf-8")
    (pack / "README.md").write_text("demo\n", encoding="utf-8")
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "pack.py").write_text(
        PACK_SOURCE.format(command="demo", package="automate_demo"),
        encoding="utf-8",
    )
    (package / "handlers.py").write_text(
        "def run(pack, parsed):\n    return True, {}\n", encoding="utf-8"
    )

    def fake_ensure(command, requirements, **kwargs):
        assert str(requirements).endswith("requirements.txt")
        return paths.packs_store_dir() / command

    monkeypatch.setattr(pack_runtime, "ensure_deps", fake_ensure)

    ok, data = handlers.install(None, {"ref": str(pack)})

    assert ok is True, data
    store = paths.packs_store_dir() / "demo"
    assert (store / "requirements.txt").is_file()
    assert (store / "README.md").is_file()
    assert (store / "pack.json").is_file()
    assert installed_commands() == ["demo"]


def test_pack_update_uses_release_manifest_and_prepares_runtime(
    home, tmp_path, monkeypatch, capsys
):
    import hashlib

    from automate import update as update_cmd
    from automate.packs import runtime as pack_runtime
    from automate import integration

    old = build_archive(tmp_path, runtime="uv", version="0.1.0")
    assert handlers.install(None, {"ref": str(old)})[0] is True

    new = build_archive(tmp_path, runtime="uv", version="0.2.0")
    sha = hashlib.sha256(new.read_bytes()).hexdigest()
    manifest = {
        "packs": {
            "demo": {"version": "0.2.0", "file": new.name, "sha256": sha}
        }
    }
    monkeypatch.setattr(
        update_cmd, "load_packs_manifest", lambda *a, **k: (manifest, str(tmp_path))
    )

    deps_calls = []
    monkeypatch.setattr(
        pack_runtime,
        "ensure_deps",
        lambda command, requirements, **kwargs: deps_calls.append(command)
        or paths.packs_store_dir() / command,
    )
    synced = []
    monkeypatch.setattr(
        integration.skills,
        "sync_pack_skills",
        lambda: synced.append(True) or [],
    )
    capsys.readouterr()

    ok, data = handlers.update(None, {"name": "demo"})

    assert ok is True, data
    assert data["updated"] == ["demo"]
    assert (paths.packs_store_dir() / "demo" / "pack.json").is_file()
    assert json.loads(
        (paths.packs_store_dir() / "demo" / "pack.json").read_text(encoding="utf-8")
    )["version"] == "0.2.0"
    assert deps_calls and deps_calls[0] == "demo"
    assert synced == [True]
    index = json.loads(
        (paths.packs_store_dir() / "index.json").read_text(encoding="utf-8")
    )
    assert index["demo"]["install_ref"] == "release:demo"
    assert index["demo"]["version"] == "0.2.0"


def test_install_prepara_deps_do_pack(home, tmp_path, monkeypatch):
    from automate.packs import runtime as pack_runtime

    archive = build_archive(tmp_path, runtime="uv")
    calls = {}

    def fake(command, requirements, **kwargs):
        calls.update(
            command=command, requirements=str(requirements), **kwargs
        )
        return paths.packs_store_dir() / command

    monkeypatch.setattr(pack_runtime, "ensure_deps", fake)

    ok, data = handlers.install(None, {"ref": str(archive)})

    assert ok is True, data
    assert calls["command"] == "demo"
    assert calls["requirements"].endswith("requirements.txt")
    assert (paths.packs_store_dir() / "demo" / "requirements.txt").is_file()


def test_install_falha_e_remove_store_quando_deps_falha(home, tmp_path, monkeypatch):
    from automate.bootstrap import BootstrapError
    from automate.packs import runtime as pack_runtime

    archive = build_archive(tmp_path, runtime="uv")

    def boom(*args, **kwargs):
        raise BootstrapError("sem rede")

    monkeypatch.setattr(pack_runtime, "ensure_deps", boom)

    ok, data = handlers.install(None, {"ref": str(archive)})

    assert ok is False
    assert "sem rede" in data["error"]
    assert not (paths.packs_store_dir() / "demo").exists()


def test_force_install_failure_restores_previous_pack(home, tmp_path, monkeypatch):
    from automate.bootstrap import BootstrapError
    from automate.packs import runtime as pack_runtime

    old = build_archive(tmp_path, version="0.1.0")
    assert handlers.install(None, {"ref": str(old)})[0] is True

    new = build_archive(tmp_path, runtime="uv", version="0.2.0")

    def boom(*args, **kwargs):
        raise BootstrapError("sem rede")

    monkeypatch.setattr(pack_runtime, "ensure_deps", boom)

    ok, data = handlers.install(None, {"ref": str(new), "force": True})

    assert ok is False
    assert "sem rede" in data["error"]
    store = paths.packs_store_dir() / "demo"
    version = json.loads((store / "pack.json").read_text(encoding="utf-8"))["version"]
    assert version == "0.1.0"
    assert installed_commands() == ["demo"]


def test_pack_update_failure_restores_previous_pack(home, tmp_path, monkeypatch):
    import hashlib

    from automate import update as update_cmd
    from automate.bootstrap import BootstrapError
    from automate.packs import runtime as pack_runtime

    old = build_archive(tmp_path, version="0.1.0")
    assert handlers.install(None, {"ref": str(old)})[0] is True
    new = build_archive(tmp_path, runtime="uv", version="0.2.0")
    manifest = {
        "packs": {
            "demo": {
                "version": "0.2.0",
                "file": new.name,
                "sha256": hashlib.sha256(new.read_bytes()).hexdigest(),
            }
        }
    }
    monkeypatch.setattr(
        update_cmd, "load_packs_manifest", lambda *a, **k: (manifest, str(tmp_path))
    )

    def boom(*args, **kwargs):
        raise BootstrapError("sem rede")

    monkeypatch.setattr(pack_runtime, "ensure_deps", boom)

    ok, data = handlers.update(None, {"name": "demo"})

    assert ok is False
    assert data["updated"] == []
    store = paths.packs_store_dir() / "demo"
    version = json.loads((store / "pack.json").read_text(encoding="utf-8"))["version"]
    assert version == "0.1.0"
    assert installed_commands() == ["demo"]


def _fake_entrypoint():
    from automate.packs.args import Option
    from automate.packs.manifest import PackManifest, SubCommand
    from automate.plugins import PackEntry, PackMeta

    manifest = PackManifest(
        COMMAND="demo",
        DESCRIPTION="x",
        SUBS={
            "run": SubCommand(
                "", "automate_demo.handlers:run", options=(Option("x"),)
            )
        },
    )
    return PackEntry(
        id="demo",
        manifest=manifest,
        origin="entrypoint",
        source="automate-demo==0.1.0",
        version="0.1.0",
        meta=PackMeta(
            command="demo",
            package="automate_demo",
            entry="automate_demo.pack:PACK",
            api=">=3,<4",
            version="0.1.0",
        ),
    )


def test_entrypoint_update_failure_restores_old_pack(home, tmp_path, monkeypatch):
    import hashlib
    import shutil

    from automate import update as update_cmd
    from automate.bootstrap import BootstrapError
    from automate.plugins import PackEntry, PackMeta

    old = _fake_entrypoint()
    new = build_archive(tmp_path, runtime="uv", version="0.2.0")
    manifest = {
        "packs": {
            "demo": {
                "version": "0.2.0",
                "file": new.name,
                "sha256": hashlib.sha256(new.read_bytes()).hexdigest(),
            }
        }
    }
    monkeypatch.setattr(
        update_cmd, "load_packs_manifest", lambda *a, **k: (manifest, str(tmp_path))
    )
    monkeypatch.setattr(
        handlers, "_read_index", lambda: {"demo": {"install_ref": "C:/old/demo-0.1.0.whl"}}
    )
    monkeypatch.setattr(handlers, "_find", lambda name: [old] if name == "demo" else [])
    events = {}
    monkeypatch.setattr(
        handlers, "_uninstall_entrypoint", lambda entry: events.setdefault("uninstall", entry.command)
    )
    store = paths.packs_store_dir() / "demo"

    def fake_install_ref(ref, **kwargs):
        store.mkdir(parents=True, exist_ok=True)
        (store / "pack.json").write_text('{"version": "0.2.0"}', encoding="utf-8")
        new_entry = PackEntry(
            id="demo",
            manifest=old.manifest,
            origin="store",
            source=str(store),
            version="0.2.0",
            meta=PackMeta(command="demo", package="automate_demo", version="0.2.0"),
        )
        return new_entry, None

    monkeypatch.setattr(handlers, "_install_ref", fake_install_ref)

    def boom(*args, **kwargs):
        raise BootstrapError("sem rede")

    monkeypatch.setattr(handlers, "_prepare_runtime", boom)
    restored = []

    def fake_restore(entry, recorded):
        restored.append((entry.command, recorded))
        shutil.rmtree(store, ignore_errors=True)
        return True, ""

    monkeypatch.setattr(handlers, "_restore_entrypoint", fake_restore)

    ok, data = handlers.update(None, {"name": "demo"})

    assert ok is False
    assert data["updated"] == []
    assert "sem rede" in data["failures"][0]["error"]
    assert events["uninstall"] == "demo"
    assert restored == [("demo", "C:/old/demo-0.1.0.whl")]
    assert not store.exists()


def test_restore_entrypoint_cleans_store_and_reinstalls_recorded(home, tmp_path, monkeypatch):
    old = _fake_entrypoint()
    store = paths.packs_store_dir() / "demo"
    store.mkdir(parents=True)
    (store / "pack.json").write_text("{}", encoding="utf-8")
    wheel = tmp_path / "old.whl"
    wheel.write_bytes(b"wheel")
    calls = []
    monkeypatch.setattr(
        handlers,
        "_install_ref",
        lambda ref, **kwargs: calls.append((ref, kwargs)) or (old, None),
    )

    ok, detail = handlers._restore_entrypoint(old, str(wheel))

    assert ok is True and detail == ""
    assert not store.exists()
    assert calls[0][0] == str(wheel)
    assert calls[0][1]["expected"] == "demo"


def test_restore_entrypoint_falls_back_to_dist_when_recorded_fails(home, monkeypatch):
    from automate.plugins import PackMetaError

    old = _fake_entrypoint()

    def fail_ref(*args, **kwargs):
        raise PackMetaError("origem sumiu")

    monkeypatch.setattr(handlers, "_install_ref", fail_ref)
    calls = []
    monkeypatch.setattr(
        handlers,
        "_uv_install",
        lambda ref, **kwargs: calls.append((ref, kwargs)) or old,
    )

    ok, detail = handlers._restore_entrypoint(
        old, "git+https://exemplo.invalid/demo.git"
    )

    assert ok is True and detail == ""
    assert calls[0][0] == "automate-demo==0.1.0"
    assert calls[0][1]["expected"] == "demo"


def test_install_archive_with_invalid_pack_json_is_a_handled_error(home, tmp_path, capsys):
    import zipfile

    bad = tmp_path / "quebrado.matepack"
    with zipfile.ZipFile(bad, "w") as zipped:
        zipped.writestr("pack.json", "{nao e json")

    ok, data = handlers.install(None, {"ref": str(bad)})

    assert ok is False
    assert "pack.json inválido" in data["error"]
    assert not (paths.packs_store_dir() / "quebrado").exists()


def test_uv_install_update_returns_existing_pack_for_expected(home, tmp_path, monkeypatch):
    archive = build_archive(tmp_path)
    assert handlers.install(None, {"ref": str(archive)})[0] is True

    monkeypatch.setattr(handlers.uv, "pip_install", lambda *a, **k: None)

    entry = handlers._uv_install(
        "git+https://example.com/demo.git",
        no_deps=True,
        offline=False,
        expected="demo",
        force=True,
    )

    assert entry.command == "demo"


def test_uninstall_entrypoint_removes_the_pip_dist(home, monkeypatch):
    from automate.packs.manifest import PackManifest, SubCommand
    from automate.plugins import PackEntry, PackMeta

    calls = []
    monkeypatch.setattr(
        handlers.uv, "pip_uninstall", lambda python, dist: calls.append(dist)
    )
    manifest = PackManifest(
        COMMAND="demo",
        DESCRIPTION="x",
        SUBS={"run": SubCommand("[x]", "modulo:funcao", passthrough=True)},
    )
    entry = PackEntry(
        id="demo",
        manifest=manifest,
        origin="entrypoint",
        source="demo-dist==1.0.0",
        version="1.0.0",
        meta=PackMeta(command="demo", package="demo_pkg"),
    )

    handlers._uninstall_entrypoint(entry)

    assert calls == ["demo-dist"]
