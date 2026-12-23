"""Regressões de hardening: opções, skills, quoting, skins e api_server."""

from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

import pytest

from automate.cli.skins import SkinError, load_skin
from automate.plugins.schema import PackMeta, PackMetaError
from automate.run import integrations
from automate.run.options import TaskOption


def test_task_option_choices_validadas_em_todos_os_tipos():
    assert TaskOption("n", type="int", choices=("1", "2")).coerce(1) == 1
    with pytest.raises(ValueError):
        TaskOption("n", type="int", choices=("1", "2")).coerce(99)
    with pytest.raises(ValueError):
        TaskOption("f", type="float", choices=("1.5",)).coerce(2.5)
    with pytest.raises(ValueError):
        TaskOption("b", type="bool", choices=("True",)).coerce(False)
    assert TaskOption("l", type="list", choices=("a", "b")).coerce("a,b") == ["a", "b"]
    with pytest.raises(ValueError):
        TaskOption("l", type="list", choices=("a", "b")).coerce("a,c")


def test_pack_skill_exige_prefixo_automate():
    with pytest.raises(PackMetaError):
        PackMeta(command="demo", skills=("helper",))
    assert PackMeta(command="demo", skills=("automate-demo",)).skills == ("automate-demo",)


def test_quote_do_mapper_no_windows():
    if sys.platform != "win32":
        pytest.skip("regra do lexer não-posix do Windows")
    assert integrations._quote("a b") == '"a b"'
    assert integrations._quote("simples") == "simples"
    with pytest.raises(ValueError):
        integrations._quote('a" --dry-run "')


def test_load_skin_rejeita_nome_com_caminho():
    with pytest.raises(SkinError):
        load_skin("../../qualquer/arquivo")


def _load_api_server():
    path = Path(__file__).resolve().parents[1] / "api_server.py"
    spec = importlib.util.spec_from_file_location("api_server_under_test", path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # fastapi/uvicorn ausentes
        pytest.skip(f"api_server indisponível: {exc}")
    return module


def test_api_server_aplica_politica(monkeypatch):
    api = _load_api_server()
    monkeypatch.delenv("AUTOMATE_ALLOW_WRITE", raising=False)
    monkeypatch.delenv("AUTOMATE_ALLOW_DESTRUCTIVE", raising=False)

    assert api._check_policy("/help")[0] is True

    allowed, reason, meta = api._check_policy("/docker env start --env dev")
    assert allowed is False
    assert "escrita" in reason
    assert meta["intent"] == "write"

    allowed, reason, meta = api._check_policy("/playwright eval 1")
    assert allowed is False
    assert meta["intent"] == "destructive"


def test_api_server_exige_token_quando_configurado(monkeypatch):
    api = _load_api_server()
    monkeypatch.setenv(api.API_TOKEN_ENV, "segredo")
    assert api._auth_error(None)
    assert api._auth_error("Bearer errado")
    assert api._auth_error("Bearer segredo") is None
    monkeypatch.delenv(api.API_TOKEN_ENV, raising=False)
    assert api._auth_error(None) is None


def test_api_server_executa_comando_em_subprocesso():
    api = _load_api_server()
    timed_out, result = api._execute_subprocess("/help", 30)

    assert timed_out is None
    assert isinstance(result, dict)
    assert result["success"] is True
    assert result["output"]
    assert isinstance(result["data"], dict)


def test_api_server_timeout_mata_worker():
    api = _load_api_server()
    started = time.monotonic()
    timed_out, result = api._execute_subprocess("/help", 0.001)
    elapsed = time.monotonic() - started

    assert timed_out is api._TIMEOUT_SENTINEL
    assert result is None
    assert elapsed < 5


def test_api_server_mata_arvore_de_processos(tmp_path):
    import os
    import subprocess
    import sys

    api = _load_api_server()
    marker = tmp_path / "nao-devia-existir.txt"
    script = (
        "import sys, time\n"
        "from pathlib import Path\n"
        "time.sleep(0.5)\n"
        "Path(sys.argv[1]).write_text('x', encoding='utf-8')\n"
    )
    kwargs = {"start_new_session": True} if os.name != "nt" else {}
    proc = subprocess.Popen([sys.executable, "-c", script, str(marker)], **kwargs)

    api._kill_process_tree(proc)
    proc.wait(timeout=10)
    time.sleep(0.7)

    assert not marker.exists()
