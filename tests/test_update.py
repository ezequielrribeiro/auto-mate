"""Update: manifesto local, hash e check."""

from __future__ import annotations

import hashlib
import json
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
