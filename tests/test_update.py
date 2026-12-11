"""Update: manifesto local, hash e check."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import time
import types
from pathlib import Path

import pytest

from automate import update
from automate.version import __version__


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _manifest(tmp_path: Path, version: str = "9.9.9") -> Path:
    wheel = tmp_path / f"automate-{version}-py3-none-any.whl"
    wheel.write_bytes(b"wheel")
    pack = tmp_path / "demo-1.0.0.matepack"
    pack.write_bytes(b"pack")
    data = {
        "schema": 1,
        "version": version,
        "python": "3.12",
        "installer": "install.ps1",
        "core": {"wheel": wheel.name, "sha256": _sha(wheel)},
        "packs": {
            "demo": {
                "version": "1.0.0",
                "file": pack.name,
                "sha256": _sha(pack),
            }
        },
    }
    (tmp_path / "release.json").write_text(
        json.dumps(data), encoding="utf-8"
    )
    return tmp_path / "release.json"


def test_load_manifest_local(tmp_path):
    manifest = _manifest(tmp_path)
    data, base = update.load_manifest(str(manifest))
    assert data["version"] == "9.9.9"
    assert base == str(tmp_path)


def test_check_reports_update_available(tmp_path, capsys):
    manifest = _manifest(tmp_path)
    code = update.run(["--check", "--from", str(manifest)])
    assert code == 2
    assert "disponível: 9.9.9" in capsys.readouterr().out


def test_download_version_verifies_hash(tmp_path):
    manifest = _manifest(tmp_path)
    data, base = update.load_manifest(str(manifest))
    folder, wheel, packs = update._download_version(data, base)
    assert wheel.is_file()
    assert packs[0].is_file()
    assert (folder / "release.json").is_file()


def test_download_rejects_bad_hash(tmp_path):
    manifest = _manifest(tmp_path)
    data, base = update.load_manifest(str(manifest))
    data["core"]["sha256"] = "0" * 64
    with pytest.raises(update.UpdateError, match="hash inválido"):
        update._download_version(data, base)


def test_current_version_is_semver():
    assert __version__.count(".") == 2


# ---------------------------------------------------------------------------
# Delegação no Windows (update --core em processo separado)
# ---------------------------------------------------------------------------
def test_delegate_command_carries_scope(tmp_path):
    installer = tmp_path / "install.ps1"
    folder = tmp_path / "upd"

    core_only = update._delegate_command(installer, folder, core=True, packs=False)
    assert core_only[:2] == ["powershell", "-NoProfile"]
    assert "-NoPacks" in core_only and "-NoCore" not in core_only
    assert core_only[core_only.index("-From") + 1] == str(folder)

    packs_only = update._delegate_command(installer, folder, core=False, packs=True)
    assert "-NoCore" in packs_only and "-NoPacks" not in packs_only

    both = update._delegate_command(installer, folder, core=True, packs=True)
    assert "-NoCore" not in both and "-NoPacks" not in both

    versioned = update._delegate_command(
        installer, folder, core=True, packs=True, version="1.2.3"
    )
    assert versioned[-2:] == ["-Version", "1.2.3"]


def test_windows_delegate_only_when_core_changes():
    assert update._needs_windows_delegate(core=True, dry_run=False, nt=True) is True
    assert update._needs_windows_delegate(core=False, dry_run=False, nt=True) is False
    assert update._needs_windows_delegate(core=True, dry_run=True, nt=True) is False
    assert update._needs_windows_delegate(core=True, dry_run=False, nt=False) is False


@pytest.mark.skipif(os.name != "nt", reason="flags do Windows")
def test_spawn_flags_avoid_detached_process():
    flags = update._spawn_flags()
    assert flags == getattr(subprocess, "CREATE_NO_WINDOW", 0)
    assert not flags & getattr(subprocess, "DETACHED_PROCESS", 0)


def test_windows_delegate_reports_early_exit(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "upd"
    folder.mkdir()
    installer = folder / "install.ps1"
    installer.write_text("# probe", encoding="utf-8")

    monkeypatch.setattr(
        update, "_download_core", lambda manifest, base: (folder, folder / "x.whl")
    )
    monkeypatch.setattr(update, "_download", lambda name, base, dest: installer)
    monkeypatch.setattr(update.paths, "state_dir", lambda: tmp_path)

    captured = {}

    class FakeProcess:
        pid = 4242

        def poll(self):
            return 3

    def fake_popen(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return FakeProcess()

    monkeypatch.setattr(update.subprocess, "Popen", fake_popen)

    code = update._windows_delegate(
        {"version": "9.9.9", "installer": "install.ps1"},
        str(tmp_path),
        core=True,
        packs=False,
    )

    assert code == 1
    assert captured["kwargs"]["stdin"] is subprocess.DEVNULL
    assert captured["kwargs"]["creationflags"] == update._spawn_flags()
    assert "-NoPacks" in captured["command"]
    assert "-NoCore" not in captured["command"]
    pid_file = tmp_path / "updates" / "update-9.9.9.pid"
    assert pid_file.read_text(encoding="utf-8") == "4242"
    assert "sem concluir" in capsys.readouterr().out


def test_apply_packs_only_skips_core(tmp_path, monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(update.paths, "state_dir", lambda: tmp_path)
    monkeypatch.setattr(
        update, "_download_core", lambda *a, **k: pytest.fail("núcleo baixado")
    )
    monkeypatch.setattr(
        update, "load_packs_manifest", lambda manifest: ({"packs": {}}, str(tmp_path))
    )
    monkeypatch.setattr(update, "_download_packs", lambda *a, **k: [])
    monkeypatch.setattr(update, "_install_packs", lambda packs: calls.append("packs"))
    monkeypatch.setattr(update, "_save_previous", lambda folder: calls.append("previous"))
    monkeypatch.setattr(update, "_cli", lambda: "auto-mate")
    monkeypatch.setattr(
        update.subprocess, "run", lambda *a, **k: types.SimpleNamespace(returncode=0)
    )

    manifest = {"version": "9.9.9", "core": {}, "packs": {}}
    code = update._apply(
        manifest, str(tmp_path), core=False, packs=True, dry_run=False
    )

    assert code == 0
    assert calls == ["packs"]


@pytest.mark.skipif(os.name != "nt", reason="executa PowerShell")
def test_create_no_window_child_executes(tmp_path):
    marker = tmp_path / "ran.txt"
    script = tmp_path / "probe.ps1"
    script.write_text(
        f'Add-Content -LiteralPath "{marker.as_posix()}" -Value "ok"\n',
        encoding="utf-8",
    )
    log_path = tmp_path / "probe.log"
    with log_path.open("w", encoding="utf-8") as handle:
        subprocess.Popen(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
            ],
            stdin=subprocess.DEVNULL,
            stdout=handle,
            stderr=subprocess.STDOUT,
            creationflags=update._spawn_flags(),
            close_fds=True,
        )

    deadline = time.monotonic() + 30
    while time.monotonic() < deadline and not marker.exists():
        time.sleep(0.2)
    assert marker.exists(), log_path.read_text(encoding="utf-8", errors="replace")
