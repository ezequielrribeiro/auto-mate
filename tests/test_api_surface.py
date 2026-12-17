"""Contrato público do SDK: nomes exportados e ausência de deps pesadas."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_api_exporta_o_contrato():
    from automate import api

    for name in api.__all__:
        assert getattr(api, name, None) is not None, name


def test_api_nao_puxa_deps_pesadas():
    code = (
        "import sys; import automate.api; "
        "heavy = [m for m in ('yaml', 'sqlglot', 'pyperclip') if m in sys.modules]; "
        "assert not heavy, heavy"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    subprocess.run([sys.executable, "-c", code], check=True, env=env, cwd=ROOT)


def test_pack_config_le_secao(tmp_path, monkeypatch):
    import json

    from automate import api

    home = tmp_path / "home"
    home.mkdir()
    (home / "automate.json").write_text(
        json.dumps({"minha": {"chave": "valor"}}), encoding="utf-8"
    )
    monkeypatch.setenv("AUTOMATE_HOME", str(home))

    assert api.pack_config()["minha"] == {"chave": "valor"}
    assert api.pack_config("minha") == {"chave": "valor"}
    assert api.pack_config("ausente") == {}


def test_run_command_executa_e_devolve_saida():
    from automate import api

    ok, data, output = api.run_command(["/help"])
    assert ok is True
    assert isinstance(data, dict)
    assert "automate-result" in output
