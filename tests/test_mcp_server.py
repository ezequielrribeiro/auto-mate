"""Testes do servidor MCP nativo (`core.mcp.server`) — sem dependências externas."""

import json

import automate.mcp.server as mcp_server
from automate.mcp import policy


def _config(**node):
    return {"mcp": node}


def _call(method, params=None, message_id=1):
    message = {"jsonrpc": "2.0", "id": message_id, "method": method}
    if params is not None:
        message["params"] = params
    return mcp_server.handle(message)


def test_initialize_echoes_protocol_and_includes_instructions(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())

    response = _call("initialize", {"protocolVersion": "2024-11-05"})[0]

    result = response["result"]
    assert result["protocolVersion"] == "2024-11-05"
    assert result["capabilities"]["tools"] == {"listChanged": False}
    assert result["serverInfo"]["name"] == "automate"
    assert "automate_execute" in result["instructions"]


def test_tools_list_exposes_generic_tools(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())
    monkeypatch.setattr(mcp_server, "ACTIVE_MODE", "full")

    response = _call("tools/list")[0]

    names = {tool["name"] for tool in response["result"]["tools"]}
    assert {"automate_commands", "automate_help", "automate_execute"} <= names


def test_tools_list_lite_hides_catalog(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())
    monkeypatch.setattr(mcp_server, "ACTIVE_MODE", "lite")

    response = _call("tools/list")[0]

    names = {tool["name"] for tool in response["result"]["tools"]}
    assert "automate_commands" not in names
    assert {"automate_help", "automate_execute"} <= names


def test_commands_summary_is_smaller(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())

    full, _ = mcp_server.tool_commands({})
    summary, _ = mcp_server.tool_commands({"summary": True})

    assert len(summary) < len(full)
    assert "/pack" in summary


def test_notifications_have_no_response():
    assert mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) == []


def test_unknown_tool_returns_jsonrpc_error(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())

    response = _call("tools/call", {"name": "nao-existe", "arguments": {}})[0]

    assert response["error"]["code"] == -32602


def test_tool_schemas_are_json_schemas(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())

    for tool in mcp_server._tools():
        assert tool["inputSchema"]["type"] == "object"
        assert isinstance(tool["description"], str) and tool["description"]


def test_commands_lists_packs_with_subcommands(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())

    text, is_error = mcp_server.tool_commands({})

    assert is_error is False
    assert "/pack" in text
    assert "/help" in text
    assert "install" in text


def test_help_returns_usage_for_a_subcommand(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())

    text, is_error = mcp_server.tool_help({"command": "/pack install"})

    assert is_error is False
    assert "/pack install" in text


def test_help_rejects_unknown_command(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())

    text, is_error = mcp_server.tool_help({"command": "/nao-existe"})

    assert is_error is True
    assert "desconhecido" in text


def test_execute_blocks_write_by_default(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())
    monkeypatch.setattr(mcp_server.runner, "invoke", lambda *a, **k: ("ok", False))

    text, is_error = mcp_server.tool_execute({"command": "/docker env start --env dev"})

    assert is_error is True
    assert "escrita" in text
    assert policy.classify("/docker", ["env", "start"], {}).intent == "write"


def test_execute_destructive_requires_allow_destructive(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config(allow_write=True))
    monkeypatch.setattr(mcp_server.runner, "invoke", lambda *a, **k: ("ok", False))

    text, is_error = mcp_server.tool_execute(
        {"command": "/db tools --install dump.sql"}
    )

    assert is_error is True
    assert "destrutivo" in text


def test_execute_denies_interactive_commands(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config(allow_write=True))

    text, is_error = mcp_server.tool_execute({"command": "/docker shell php"})

    assert is_error is True
    assert "negado" in text


def test_execute_applies_deny_patterns(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config(deny_patterns=[r"--force"]))

    text, is_error = mcp_server.tool_execute(
        {"command": "/mapper run code:search --pattern=--force"}
    )

    assert is_error is True
    assert "padrão proibido" in text


def test_execute_does_not_inject_no_clipboard_when_unsupported(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())
    captured = {}

    def fake_invoke(argv, **kwargs):
        captured["argv"] = argv
        return "ok", False

    monkeypatch.setattr(mcp_server.runner, "invoke", fake_invoke)

    mcp_server.tool_execute({"command": "/docker env list"})

    assert captured["argv"] == ["docker", "env", "list"]


def test_execute_respects_max_timeout(monkeypatch):
    monkeypatch.setattr(
        mcp_server, "_config", lambda: _config(timeout=30, max_timeout=45)
    )
    captured = {}

    def fake_invoke(argv, **kwargs):
        captured["kwargs"] = kwargs
        return "ok", False

    monkeypatch.setattr(mcp_server.runner, "invoke", fake_invoke)

    mcp_server.tool_execute({"command": "/docker env list", "timeout": 900})

    assert captured["kwargs"]["timeout"] == 45


def test_execute_rejects_cwd_outside_allowed_roots(monkeypatch, tmp_path):
    monkeypatch.setattr(
        mcp_server,
        "_config",
        lambda: _config(cwd=str(tmp_path), allowed_roots=["."]),
    )

    text, is_error = mcp_server.tool_execute({"command": "/docker env list"})

    assert is_error is True
    assert "allowed_roots" in text


def test_parameter_object_is_converted_to_flags(monkeypatch):
    monkeypatch.setattr(mcp_server, "_config", lambda: _config())
    captured = {}

    def fake_invoke(argv, **kwargs):
        captured["argv"] = argv
        return "ok", False

    monkeypatch.setattr(mcp_server.runner, "invoke", fake_invoke)

    mcp_server.tool_execute(
        {
            "command": "/mapper run code:skeleton",
            "params": {"level": "map", "split_map": True},
        }
    )

    assert "--level=map" in captured["argv"]
    assert "--split-map=true" in captured["argv"]


def test_shortcuts_are_exposed_as_tools(monkeypatch):
    config = _config(
        shortcuts={
            "brief": {
                "command": "/mapper run code:brief",
                "params": {"path": "str"},
                "description": "Brief de um path",
            }
        }
    )
    monkeypatch.setattr(mcp_server, "_config", lambda: config)
    captured = {}

    def fake_invoke(argv, **kwargs):
        captured["argv"] = argv
        return "ok", False

    monkeypatch.setattr(mcp_server.runner, "invoke", fake_invoke)

    names = {tool["name"] for tool in mcp_server._tools()}
    assert "automate_brief" in names

    text, is_error = mcp_server._handlers()["automate_brief"]({"path": "app/x.php"})

    assert (text, is_error) == ("ok", False)
    assert "--path=app/x.php" in captured["argv"]


def test_selftest_does_not_require_an_mcp_client(capsys):
    assert mcp_server.selftest() == 0
    output = capsys.readouterr().out
    assert '"tools"' in output
    assert json.dumps("automate") in output


def test_mcp_shim_is_thin():
    import mcp_server as shim

    assert shim.main is mcp_server.main
