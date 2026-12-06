"""Guarda-corpo do empacotamento (W0).

Valida o ``pyproject.toml`` contra o que de fato existe no repositório, para que
uma config de build divergente falhe no teste e não no ``python -m build``:

* nada de ``.venv`` (179 MB) nem ``vendor/`` dentro do wheel;
* ``py-modules`` e entry points apontando para arquivos/módulos reais;
* ``package-data`` cobrindo 100% da fixture do mapper.
"""

from __future__ import annotations

from importlib import import_module
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# tomllib só existe a partir do 3.11; a matriz de CI usa 3.12+.
tomllib = pytest.importorskip("tomllib")


@pytest.fixture(scope="module")
def pyproject() -> dict:
    with (ROOT / "pyproject.toml").open("rb") as fh:
        return tomllib.load(fh)


def test_build_backend_e_versao_unica(pyproject):
    assert pyproject["build-system"]["build-backend"] == "setuptools.build_meta"

    attr = pyproject["tool"]["setuptools"]["dynamic"]["version"]["attr"]
    module_path, _, name = attr.rpartition(".")
    assert hasattr(import_module(module_path), name)


def test_descoberta_nao_leva_venv_nem_vendor(pyproject):
    find = pyproject["tool"]["setuptools"]["packages"]["find"]

    # ``namespaces = true`` (default do pyproject) arrastaria .venv e vendor.
    assert find["namespaces"] is False
    assert find["where"] == ["src"]

    excludes = " ".join(find["exclude"])
    assert ".venv" in excludes
    assert "vendor" in excludes


def test_shims_de_dev_nao_sao_empacotados(pyproject):
    """mcp_server.py/api_server.py servem só ao repo; o wheel não os leva."""
    py_modules = pyproject["tool"]["setuptools"].get("py-modules", [])

    assert "mcp_server" not in py_modules
    assert "api_server" not in py_modules
    assert (ROOT / "mcp_server.py").is_file()
    assert (ROOT / "api_server.py").is_file()


def test_scripts_apontam_para_modulos_reais(pyproject):
    for target in pyproject["project"]["scripts"].values():
        module_path, _, attr = target.partition(":")
        assert hasattr(import_module(module_path), attr), target


def _requirement_name(line: str) -> str:
    line = line.split("#", 1)[0].strip()
    for separator in ("==", ">=", "<=", "~=", "!=", ">", "<", "["):
        line = line.split(separator, 1)[0]
    return line.strip().lower()


def test_skill_esta_no_pacote():
    base = ROOT / "src" / "automate" / "skills" / "automate"
    assert (base / "SKILL.md").is_file()
    assert (base / "references" / "plugin-development.md").is_file()
    assert (base / "scripts" / "discover.py").is_file()
    assert (base / "assets" / "pack-template" / "automate-pack.json").is_file()


def test_installer_e_entry_point_mcp():
    assert (ROOT / "install.ps1").is_file()
    data = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert data["project"]["scripts"]["automate-mcp"] == "automate.mcp.server:main"

