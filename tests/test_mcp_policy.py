"""Testes da política global do MCP (`core.mcp.policy`)."""

from automate.mcp.policy import classify, describe, deny_reason, settings


def _cfg(**node):
    return {"mcp": node}


def test_builtin_reads_and_writes():
    assert classify("/help", [], {}).intent == "read"
    assert classify("/docker", ["env", "list"], {}).intent == "read"
    assert classify("/docker", ["env", "start", "dev"], {}).intent == "write"
    assert classify("/docker", ["logs", "php"], {}).intent == "read"
    assert classify("/mapper", ["run", "code:search"], {}).intent == "read"
    assert classify("/mapper", ["run", "code:skeleton"], {}).intent == "read"
    assert classify("/mapper", ["run", "db:links"], {}).intent == "read"
    assert classify("/mapper", ["install"], {}).intent == "write"
    assert classify("/mapper", ["prepare"], {}).intent == "write"
    assert classify("/mapper", ["run", "audit:removal"], {}).intent == "write"
    assert classify("/mapper", ["run", "code:brief"], {}).intent == "read"
    assert classify("/mapper", ["run", "code:recall"], {}).intent == "read"
    assert classify("/mapper", ["run", "code:callers"], {}).intent == "read"
    assert classify("/mapper", ["run", "code:blast"], {}).intent == "read"
    assert classify("/mapper", ["run", "code:notes"], {}).intent == "read"
    assert classify("/mapper", ["run", "knowledge:evals"], {}).intent == "read"
    assert classify("/mapper", ["run", "graph:viz"], {}).intent == "write"
    assert classify("/mapper", ["projects"], {}).intent == "read"
    assert classify("/mapper", ["config", "--project", "cli"], {}).intent == "read"
    assert classify("/mapper", ["config"], {}).intent == "read"
    assert classify("/mapper", ["config", "--set", "chave", "valor"], {}).intent == "destructive"
    assert classify("/rag", ["list"], {}).intent == "read"
    assert classify("/rag", ["search", "--query", "x"], {}).intent == "read"
    assert classify("/rag", ["ingest"], {}).intent == "write"
    assert classify("/rag", ["import", "--path", "x"], {}).intent == "write"
    assert classify("/rag", ["reset", "--yes"], {}).intent == "destructive"


def test_mapper_config_option_never_stays_read():
    args = ["run", "code:read", "--file", "secret.txt", "--config", "cfg.json"]
    assert classify("/mapper", args, {}).intent == "destructive"
    assert classify("/mapper", ["--config", "cfg.json"], {}).intent == "destructive"
    assert classify("/mapper", ["config", "--config", "cfg.json"], {}).intent == "destructive"


def test_playwright_reads_writes_and_destructive():
    assert classify("/playwright", ["list"], {}).intent == "read"
    assert classify("/playwright", ["snapshot", "--depth=4"], {}).intent == "read"
    assert classify("/playwright", ["find", "login"], {}).intent == "read"
    assert classify("/playwright", ["console"], {}).intent == "read"
    assert classify("/playwright", ["doctor"], {}).intent == "read"
    assert classify("/playwright", ["version"], {}).intent == "read"
    assert classify("/playwright", ["commands"], {}).intent == "read"
    assert classify("/playwright", ["help-command", "click"], {}).intent == "read"
    assert classify("/playwright", ["eval", "document.title"], {}).intent == "destructive"
    for sub in (
        "request",
        "request-headers",
        "request-body",
        "response-headers",
        "response-body",
        "cookie-list",
        "cookie-get",
        "localstorage-list",
        "localstorage-get",
        "sessionstorage-list",
        "sessionstorage-get",
    ):
        assert classify("/playwright", [sub], {}).intent == "denied", sub
    # can be released explicitly via mcp.commands
    config = _cfg(commands={"/playwright": {"default": "write", "read_when": ["cookie-list"]}})
    assert classify("/playwright", ["cookie-list"], config).intent == "read"
    assert classify("/playwright", ["open", "https://example.com"], {}).intent == "write"
    assert classify("/playwright", ["click", "e5"], {}).intent == "write"
    assert classify("/playwright", ["run", "goto", "https://example.com"], {}).intent == "write"
    assert classify("/playwright", ["delete-data"], {}).intent == "destructive"
    assert classify("/playwright", ["close-all"], {}).intent == "destructive"
    assert classify("/playwright", ["kill-all"], {}).intent == "destructive"
    assert classify("/playwright", ["install"], {}).intent == "destructive"
    assert classify("/playwright", ["install-browser", "chromium"], {}).intent == "destructive"


def test_builtin_denied_and_destructive():
    assert classify("/desktop", [], {}).intent == "denied"
    assert classify("/pack", ["remove", "--name", "x"], {}).intent == "destructive"


def test_brain_reads_and_writes():
    assert classify("/brain", ["resume"], {}).intent == "read"
    assert classify("/brain", ["search", "--query", "x"], {}).intent == "read"
    assert classify("/brain", ["note", "list"], {}).intent == "read"
    assert classify("/brain", ["note", "show", "--id", "kn-0001"], {}).intent == "read"
    assert classify("/brain", ["links", "--id", "kn-0001"], {}).intent == "read"
    assert classify("/brain", ["verify"], {}).intent == "read"
    assert classify("/brain", ["projects"], {}).intent == "read"
    assert classify("/brain", ["checkpoint", "--summary", "x"], {}).intent == "write"
    assert classify("/brain", ["note", "new", "--title", "x"], {}).intent == "write"
    assert classify("/brain", ["note", "edit", "--id", "kn-0001", "--title", "x"], {}).intent == "write"
    assert (
        classify("/brain", ["note", "delete", "--id", "kn-0001", "--yes"], {}).intent
        == "destructive"
    )
    assert classify("/brain", ["init"], {}).intent == "write"


def test_watcher_reads_and_writes():
    assert classify("/watcher", ["list"], {}).intent == "read"
    assert classify("/watcher", ["clip", "status"], {}).intent == "read"
    assert classify("/watcher", ["folder", "status"], {}).intent == "read"
    assert classify("/watcher", ["clip", "stop"], {}).intent == "write"
    assert classify("/watcher", ["folder", "stop"], {}).intent == "write"


def test_watcher_start_and_run_are_fixed_denials():
    config = _cfg(commands={"/watcher": "read"}, allow_write=True)
    assert classify("/watcher", ["clip", "start"], config).intent == "denied"
    assert classify("/watcher", ["folder", "start"], config).intent == "denied"
    assert classify("/watcher", ["run", "--text", "x"], config).intent == "denied"
    assert classify("/watcher", ["list"], config).intent == "read"


def test_fixed_denials_cannot_be_released_by_config():
    config = _cfg(commands={"/docker": "read", "/dev": "read"})
    assert classify("/docker", ["shell", "php"], config).intent == "denied"
    assert classify("/dev", ["run", "watch", "default"], config).intent == "denied"
    assert classify("/dev", ["run", "--watch", "--task", "x"], config).intent == "denied"
    assert classify("/dev", ["run", "--watch-background", "--task", "x"], config).intent == "denied"
    # Formas com `=valor` (aceitas pelo parser do /dev) também são bloqueadas.
    assert classify("/dev", ["run", "--watch=true"], config).intent == "denied"
    assert classify("/dev", ["run", "--watch=1", "--task", "x"], config).intent == "denied"
    assert classify("/dev", ["run", "--no-watch=true"], config).intent == "denied"
    assert classify("/dev", ["run", "--watch-background=true"], config).intent == "denied"
    # Desligar explicitamente o watch não é bloqueio fixo (cai na classificação normal).
    assert classify("/dev", ["run", "--watch=false", "--task", "x"], config).intent == "read"
    assert classify("/dev", ["run", "--watch=false", "--task", "x"], {}).intent == "write"
    assert classify("/dev", ["run", "--no-watch", "--task", "x"], {}).intent == "write"


def test_dev_run_is_never_read():
    # `run list` executa o runfile.py e `run --tasks` cai na task `default`.
    assert classify("/dev", ["run", "list"], {}).intent == "write"
    assert classify("/dev", ["run", "list", "--runfile", "x.py"], {}).intent == "write"
    assert classify("/dev", ["run", "--tasks"], {}).intent == "write"
    assert classify("/dev", ["run", "--task", "build"], {}).intent == "write"


def test_playwright_run_and_global_options_resolve_effective_command():
    # `run` e opções globais não podem esconder o comando efetivo da política.
    assert classify("/playwright", ["run", "eval", "1"], {}).intent == "destructive"
    assert classify("/playwright", ["run", "delete-data"], {}).intent == "destructive"
    assert classify("/playwright", ["run", "cookie-list"], {}).intent == "denied"
    assert classify("/playwright", ["run", "request", "0"], {}).intent == "denied"
    assert classify("/playwright", ["run", "state-save"], {}).intent == "denied"
    assert classify("/playwright", ["run", "run-code", "x"], {}).intent == "denied"
    assert classify("/playwright", ["-s", "demo", "request", "0"], {}).intent == "denied"
    assert classify("/playwright", ["-s", "demo", "run", "cookie-list"], {}).intent == "denied"
    assert classify("/playwright", ["run", "goto", "https://example.com"], {}).intent == "write"
    assert classify("/playwright", ["run", "snapshot"], {}).intent == "read"
    assert classify("/playwright", ["run-code", "x"], {}).intent == "denied"
    assert classify("/playwright", ["cookie-set", "a", "b"], {}).intent == "destructive"
    assert classify("/playwright", ["route", "**/api"], {}).intent == "destructive"
    # `--filename` grava arquivo: comando "read" vira write.
    assert classify("/playwright", ["snapshot", "--filename", "x.yml"], {}).intent == "write"
    assert classify("/playwright", ["find", "x", "--filename=y.txt"], {}).intent == "write"
    assert classify("/playwright", ["run", "snapshot", "--filename=x.yml"], {}).intent == "write"
    # Config explícita continua podendo liberar o comando efetivo.
    config = _cfg(commands={"/playwright": {"default": "write", "read_when": ["cookie-list"]}})
    assert classify("/playwright", ["run", "cookie-list"], config).intent == "read"


def test_config_commands_override_builtin():
    assert classify("/help", [], _cfg(commands={"/help": "write"})).intent == "write"
    assert classify("/desktop", ["metrics"], {}).intent == "denied"
    assert classify("/desktop", ["metrics"], _cfg(commands={"/desktop": "read"})).intent == "read"


def test_unknown_command_is_never_read():
    assert classify("/meu", [], {}).intent == "write"
    assert classify("/meu", [], _cfg(default_intent="read")).intent == "write"
    assert classify("/meu", [], _cfg(default_intent="destructive")).intent == "destructive"
    assert classify("/meu", [], _cfg(default_intent="denied")).intent == "denied"


def test_rules_match_flags_and_pairs():
    config = _cfg(
        commands={
            "/meu": {
                "default": "write",
                "read_when": ["--tasks"],
                "destructive_when": ["--apagar"],
                "denied_when": ["perigo"],
            }
        }
    )
    assert classify("/meu", ["--tasks=3"], config).intent == "read"
    assert classify("/meu", ["--apagar"], config).intent == "destructive"
    assert classify("/meu", ["perigo"], config).intent == "denied"
    assert classify("/meu", ["list"], config).intent == "write"


def test_describe_shows_rules():
    label, _note = describe("/docker", {})
    assert "read: env list, logs" in label


def test_settings_defaults_and_env_overrides(monkeypatch):
    monkeypatch.delenv("AUTOMATE_ALLOW_WRITE", raising=False)
    monkeypatch.delenv("AUTOMATE_ALLOW_DESTRUCTIVE", raising=False)

    defaults = settings({})
    assert defaults["allow_write"] is False
    assert defaults["allow_destructive"] is False
    assert defaults["default_intent"] == "write"
    assert defaults["timeout"] == 900

    monkeypatch.setenv("AUTOMATE_ALLOW_WRITE", "1")
    monkeypatch.setenv("AUTOMATE_ALLOW_DESTRUCTIVE", "1")
    assert settings({})["allow_write"] is True
    assert settings({})["allow_destructive"] is True


def test_settings_caps_timeout():
    config = _cfg(timeout=5000, max_timeout=1200)
    assert settings(config)["timeout"] == 1200


def test_deny_reason_uses_patterns():
    config = _cfg(deny_patterns=[r"git\s+push"])
    assert deny_reason('/docker exec --container app --command "git push origin main"', config)
    assert deny_reason("/docker env list", config) is None
