"""Servidor MCP (stdio) nativo do Auto-Mate.

Fala JSON-RPC 2.0 / MCP em stdin/stdout (uma mensagem JSON por linha) e expõe
os comandos do CLI. O modo **lite** (padrão) traz ``help`` e ``execute``; o modo
**full** acrescenta ``commands`` e atalhos:

* ``automate_help``     — ajuda detalhada de um comando;
* ``automate_execute``  — executa uma linha de comando do CLI;
* ``automate_commands`` — catálogo (somente ``--full``).

As restrições são globais (seção ``mcp`` do ``automate.json``): intents
``read``/``write``/``destructive``/``denied``, ``allow_write``,
``allow_destructive``, ``deny_patterns``, ``allowed_roots``, timeout, limite de
saída, redact e log opcional. O servidor não importa o pack de mapeamento no
boot; o catálogo vem do registry dos packs.

MCP é opcional: a integração padrão dos agentes é CLI + skill. Quando habilitado
(``auto-mate mcp config``), a configuração no OpenCode
(``.opencode/opencode.jsonc``) fica::

    {
      "mcp": {
        "servers": {
          "automate": {
            "type": "local",
            "command": ["C:/Users/<voce>/.local/bin/automate-mcp.exe", "--lite"]
          }
        }
      }
    }

Variáveis de ambiente (opcionais, sobrescrevem a config):
``AUTOMATE_PYTHON``, ``AUTOMATE_CLI``, ``AUTOMATE_CWD``,
``AUTOMATE_ALLOW_WRITE``, ``AUTOMATE_ALLOW_DESTRUCTIVE``,
``AUTOMATE_TIMEOUT``, ``AUTOMATE_MAX_CHARS``, ``AUTOMATE_MCP_DEBUG``.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import sys
from datetime import datetime, timezone

from automate.mcp import catalog, policy, runner
from automate.parser import CommandParser

SERVER_NAME = "automate"
SERVER_VERSION = "2.1.0"
PROTOCOL_VERSION = "2025-06-18"
# "lite" expõe execute/help; "full" acrescenta o catálogo commands.
ACTIVE_MODE = "lite"

DEBUG = os.environ.get("AUTOMATE_MCP_DEBUG", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}

INSTRUCTIONS = """O servidor `automate` expõe a CLI do Auto-Mate.

Modo lite (padrão):
1. `automate_help` — ajuda de um comando (ex.: `/docker env list`).
2. `automate_execute` — executa uma linha (`/mapper run code:search --pattern=x`)
   ou a forma estruturada `{command, args, params, yes, dry_run, timeout}`.

Modo full acrescenta `automate_commands` (catálogo completo). Para economizar
contexto, use `commands` com `summary=true`.

Leituras rodam direto. Escritas dependem de `mcp.allow_write`; comandos
destrutivos de `mcp.allow_destructive`; `denied` nunca executam. A saída pode
passar por redact (LGPD). Prefira parâmetros específicos para reduzir a saída.
"""

_TOOL_SPECS = (
    {
        "name": "commands",
        "description": (
            "Lista todos os comandos do Auto-Mate (packs, subcomandos, ações, "
            "opções) com o intent efetivo."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {
                    "type": "boolean",
                    "description": "Uma linha por comando, sem subcomandos (economiza tokens).",
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "help",
        "description": "Mostra a ajuda de um comando ou subcomando (ex.: '/docker env list').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Comando com ou sem '/' (ex.: '/docker env list').",
                }
            },
            "required": ["command"],
            "additionalProperties": False,
        },
    },
    {
        "name": "execute",
        "description": (
            "Executa um comando do Auto-Mate. Aceita uma linha completa ou "
            "{command, args, params}; aplica a política global (mcp)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Linha do comando (ex.: '/mapper run code:search --pattern=x').",
                },
                "args": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Argumentos adicionais (subcomando, flags, valores).",
                },
                "params": {
                    "type": "object",
                    "description": "Opções nomeadas; viram --chave=valor.",
                    "additionalProperties": True,
                },
                "yes": {
                    "type": "boolean",
                    "description": "Aprova a escrita (só vale com mcp.allow_write).",
                },
                "dry_run": {"type": "boolean", "description": "Valida sem executar."},
                "timeout": {"type": "number", "description": "Segundos (limitado por mcp.max_timeout)."},
            },
            "required": ["command"],
            "additionalProperties": False,
        },
    },
)

_CONFIG: dict | None = None


def _config() -> dict:
    """Configuração efetiva (``automate.json`` + overlay local)."""
    global _CONFIG
    if _CONFIG is None:
        try:
            from automate.packs.config import load_config

            _CONFIG = load_config()
        except Exception as exc:  # noqa: BLE001 - servidor continua com padrões
            _log(f"config indisponível: {exc!r}")
            _CONFIG = {}
    return _CONFIG


def _reset_config() -> None:
    """Limpa o cache (testes e recarregamento manual)."""
    global _CONFIG
    _CONFIG = None


def _log(message: str) -> None:
    if DEBUG:
        print(f"[automate-mcp] {message}", file=sys.stderr, flush=True)


def _stringify(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ",".join(_stringify(item) for item in value)
    return str(value)


def _param_tokens(params: dict | None) -> list[str]:
    tokens: list[str] = []
    for key, value in (params or {}).items():
        if value is None:
            continue
        flag = "--" + str(key).replace("_", "-")
        tokens.append(f"{flag}={_stringify(value)}")
    return tokens


def _parse_command(command: str) -> tuple[str, list[str]]:
    name, argv = CommandParser.parse(str(command or ""))
    if not name:
        raise ValueError("informe um comando")
    return "/" + name.lstrip("/").lower(), list(argv)


def _subcommand_of(argv: list[str]) -> str | None:
    for token in argv:
        if not token.startswith("-"):
            return token.lower()
    return None


def _known_subcommands(manifest) -> list[str]:
    return sorted(manifest.SUBS)


def _loose_commands() -> list[tuple[str, object]]:
    """Plugins soltos (``commands/*.py``) fora dos packs."""
    try:
        from automate.factory import build_executor

        executor = build_executor()
    except Exception as exc:  # noqa: BLE001 - catálogo é best-effort
        _log(f"plugins soltos indisponíveis: {exc!r}")
        return []

    pack_names = {manifest.COMMAND for _folder, manifest in catalog.manifests()}
    result = []
    for name, command in executor.registry.all().items():
        if name.lstrip("/").lower() in pack_names:
            continue
        result.append((name, command))
    return result


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
def tool_commands(arguments: dict | None = None) -> tuple[str, bool]:
    arguments = arguments or {}
    summary = bool(arguments.get("summary"))
    config = _config()
    lines = ["Comandos do Auto-Mate:", ""]
    count = 0
    for entry in catalog.commands(config):
        count += 1
        note = f" — {entry['note']}" if entry.get("note") else ""
        lines.append(
            f"## {entry['command']} [{entry['intent']}] — {entry['description']}{note}"
        )
        if not summary:
            for sub in entry["subcommands"]:
                usage = (sub.get("usage") or [f"/{entry['command']} {sub['name']}"])[0]
                suffix = f" — {sub['description']}" if sub["description"] else ""
                lines.append(f"- `{usage}` [{sub['intent']}]{suffix}")
            lines.append("")

    for name, command in _loose_commands():
        count += 1
        lines.append(
            f"## /{name.lstrip('/')} [read] — {command.description or 'plugin solto'}"
        )
        lines.append("")

    shortcuts = policy.settings(config)["shortcuts"]
    if shortcuts:
        lines.append("## Atalhos MCP")
        for name in shortcuts:
            lines.append(f"- `automate_{_tool_suffix(name)}`")
        lines.append("")

    lines.append(f"Total: {count} comando(s).")
    return "\n".join(lines).rstrip(), False


def tool_help(arguments: dict) -> tuple[str, bool]:
    raw = str(arguments.get("command") or "").strip()
    if not raw:
        return "parâmetro obrigatório: command (ex.: '/docker env list').", True

    try:
        name, argv = _parse_command(raw)
    except ValueError as exc:
        return str(exc), True

    config = _config()
    manifest = catalog.find(name, config)
    if manifest is None:
        for loose_name, command in _loose_commands():
            if loose_name.lstrip("/").lower() == name.lstrip("/"):
                return command.get_usage(), False
        return f"comando desconhecido: {name}. Use `automate_commands`.", True

    sub = _subcommand_of(argv)
    if sub:
        spec = catalog.find_subcommand(manifest, sub)
        if spec is None:
            return (
                f"subcomando desconhecido: {sub}. Disponíveis: "
                f"{', '.join(_known_subcommands(manifest))}."
            ), True
        lines = [f"/{manifest.COMMAND} {sub} — {spec.description}", "", "Uso:"]
        if spec.usage:
            lines.append(f"  /{manifest.COMMAND} {sub} {spec.usage}".rstrip())
        else:
            from automate.packs.args import usage_lines

            lines.extend(
                f"  {line}" for line in usage_lines(manifest.COMMAND, sub, spec)
            )
        if spec.passthrough:
            lines.append("  (subcomando passthrough: parâmetros livres)")
        for action in spec.actions:
            lines.append(f"  ação {action.name}: {action.description}")
        for option in spec.options:
            required = " (obrigatória)" if option.required else ""
            lines.append(f"  --{option.name} <{option.metavar}>{required} {option.help}")
        decision = policy.classify(name, argv, config)
        lines.extend(["", f"Intent efetivo: {decision.intent} ({decision.source})."])
        return "\n".join(lines), False

    from automate.packs.args import usage_lines

    lines = [f"/{manifest.COMMAND} — {manifest.DESCRIPTION}", "", "Uso:"]
    for sub_name, spec in manifest.SUBS.items():
        lines.extend(f"  {line}" for line in usage_lines(manifest.COMMAND, sub_name, spec))
    return "\n".join(lines), False


def _resolve_cwd(settings: dict) -> tuple[str | None, str | None]:
    """Diretório de trabalho dentro de ``allowed_roots`` (ou erro)."""
    root = runner.ROOT
    cwd = settings["cwd"]
    cwd = cwd if os.path.isabs(cwd) else os.path.join(root, cwd)
    cwd = os.path.abspath(cwd)

    roots = []
    for item in settings["allowed_roots"]:
        item = item if os.path.isabs(item) else os.path.join(root, item)
        roots.append(os.path.abspath(item))

    def inside(path: str, base: str) -> bool:
        try:
            return os.path.commonpath([path, base]) == base
        except ValueError:
            return False

    if not any(inside(cwd, base) for base in roots):
        return None, (
            f"cwd fora de mcp.allowed_roots: {cwd} "
            f"(permitidos: {', '.join(roots)})"
        )
    if not os.path.isdir(cwd):
        return None, f"cwd não encontrado: {cwd}"
    return cwd, None


def _apply_redact(text: str, config: dict) -> str:
    try:
        from automate.security import redact
    except Exception as exc:  # noqa: BLE001 - sem redact, não vaza a saída
        _log(f"redact indisponível: {exc!r}")
        return "[saída omitida: módulo de redact indisponível]"
    try:
        policy_node = redact.get_policy(config)
    except Exception as exc:  # noqa: BLE001 - config inválida: aplica padrão
        _log(f"política de redact inválida: {exc!r}")
        policy_node = redact.RedactPolicy()
    try:
        if not redact.applies(policy_node, "mcp"):
            return text
        safe, stats = redact.redact_text(text, policy_node)
        if stats:
            safe += f"\n\n[redact: {redact.format_stats(stats)}]"
        return safe
    except Exception as exc:  # noqa: BLE001 - falha fechada: nunca devolve cru
        _log(f"redact falhou: {exc!r}")
        try:
            safe, _stats = redact.redact_text(text, redact.RedactPolicy())
            return safe + "\n\n[redact: política padrão aplicada após erro]"
        except Exception:  # noqa: BLE001
            return "[saída omitida: falha ao aplicar redact]"


def _log_call(config: dict, line: str, intent: str, is_error: bool, size: int) -> None:
    path = policy.settings(config)["log"]
    if not path:
        return
    path = path if os.path.isabs(path) else os.path.join(runner.ROOT, path)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "command": line,
            "intent": intent,
            "error": bool(is_error),
            "chars": size,
        }
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError as exc:
        _log(f"não foi possível gravar mcp.log: {exc}")


def execute_argv(
    name: str,
    argv: list[str],
    *,
    yes: bool = True,
    dry_run: bool = False,
    timeout: float | None = None,
    config: dict | None = None,
) -> tuple[str, bool]:
    """Aplica a política global e executa ``name`` com ``argv``."""
    config = _config() if config is None else config
    settings = policy.settings(config)
    if not settings["enabled"]:
        return "servidor MCP desabilitado em mcp.enabled=false.", True

    manifest = catalog.find(name, config)
    sub = _subcommand_of(argv)
    if manifest is not None and sub and catalog.find_subcommand(manifest, sub) is None:
        close = difflib.get_close_matches(sub, _known_subcommands(manifest), n=5)
        hint = f" Próximos: {', '.join(close)}." if close else ""
        return (
            f"subcomando desconhecido: {sub}. Disponíveis: "
            f"{', '.join(_known_subcommands(manifest))}.{hint}"
        ), True

    decision = policy.classify(name, argv, config)
    if decision.intent == "denied":
        return f"comando negado: {name} ({decision.reason}).", True
    if decision.intent == "destructive" and not settings["allow_destructive"]:
        return (
            f"`{name}` é destrutivo e está bloqueado. Habilite "
            "`mcp.allow_destructive` ou `AUTOMATE_ALLOW_DESTRUCTIVE=1`.",
            True,
        )
    if decision.intent in ("write", "destructive") and not settings["allow_write"]:
        return (
            f"`{name}` é de escrita e está bloqueado. Habilite `mcp.allow_write` "
            "ou `AUTOMATE_ALLOW_WRITE=1` e reinicie o MCP.",
            True,
        )

    if manifest is None:
        # Plugin solto: sem schema declarado, não injeta flags.
        supports_yes = supports_dry = supports_clip = False
    else:
        supports_yes = catalog.supports(manifest, sub, "yes")
        supports_dry = catalog.supports(manifest, sub, "dry-run")
        supports_clip = catalog.supports(manifest, sub, "no-clipboard")

    if dry_run:
        if not supports_dry:
            return f"`{name} {sub or ''}` não suporta --dry-run.".strip(), True
        argv = [*argv, "--dry-run"]
    if decision.intent != "read" and yes and supports_yes:
        argv = [*argv, "--yes"]
    if supports_clip:
        argv = [*argv, "--no-clipboard"]

    line = " ".join([name, *argv]).strip()
    denied = policy.deny_reason(line, config)
    if denied:
        return f"comando negado: {denied}.", True

    cwd, cwd_error = _resolve_cwd(settings)
    if cwd_error:
        return cwd_error, True

    limit = settings["max_timeout"]
    effective = min(float(timeout or settings["timeout"]), limit)
    text, is_error = runner.invoke(
        [name.lstrip("/"), *argv],
        timeout=effective,
        max_chars=settings["max_chars"],
        cwd=cwd,
    )
    text = _apply_redact(text, config)
    _log_call(config, line, decision.intent, is_error, len(text))
    return text, is_error


def tool_execute(arguments: dict) -> tuple[str, bool]:
    raw = arguments.get("command")
    if isinstance(raw, dict):
        name = str(raw.get("command") or "").strip()
        argv = [str(item) for item in (raw.get("args") or [])]
        if not name:
            return "parâmetro obrigatório: command.", True
        name = "/" + name.lstrip("/").lower()
    else:
        if not str(raw or "").strip():
            return "parâmetro obrigatório: command.", True
        try:
            name, argv = _parse_command(str(raw))
        except ValueError as exc:
            return str(exc), True

    extra = arguments.get("args")
    if isinstance(extra, list):
        argv.extend(str(item) for item in extra)
    params = arguments.get("params")
    if params is not None:
        if not isinstance(params, dict):
            return "params deve ser um objeto {nome: valor}.", True
        argv.extend(_param_tokens(params))

    timeout = arguments.get("timeout")
    return execute_argv(
        name,
        argv,
        yes=bool(arguments.get("yes", True)),
        dry_run=bool(arguments.get("dry_run", False)),
        timeout=timeout,
        config=_config(),
    )


# ---------------------------------------------------------------------------
# Atalhos declarativos (mcp.shortcuts)
# ---------------------------------------------------------------------------
def _tool_suffix(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", str(name))


def _shortcut_schema(spec: dict) -> dict:
    types = {"str": "string", "int": "integer", "float": "number", "bool": "boolean"}
    declared = spec.get("params") or {}
    properties = {
        str(name): {"type": types.get(str(kind), "string")}
        for name, kind in declared.items()
    }
    required = [str(item) for item in (spec.get("required") or []) if item in properties]
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def _shortcut_handler(spec: dict):
    def handler(arguments: dict) -> tuple[str, bool]:
        line = str(spec.get("command") or "").strip()
        if not line:
            return "atalho sem comando.", True
        try:
            name, argv = _parse_command(line)
        except ValueError as exc:
            return str(exc), True
        argv.extend(_param_tokens(arguments))
        return execute_argv(
            name,
            argv,
            yes=bool(spec.get("yes", True)),
            dry_run=bool(spec.get("dry_run", False)),
            timeout=spec.get("timeout"),
            config=_config(),
        )

    return handler


def _shortcut_defs(config: dict) -> list[tuple[str, dict, callable]]:
    defs = []
    for key, raw in policy.settings(config)["shortcuts"].items():
        spec = {"command": raw} if isinstance(raw, str) else dict(raw or {})
        tool_name = f"automate_{_tool_suffix(key)}"
        schema = {
            "name": tool_name,
            "description": str(spec.get("description") or f"Atalho para {spec.get('command')}"),
            "inputSchema": _shortcut_schema(spec),
        }
        defs.append((tool_name, schema, _shortcut_handler(spec)))
    return defs


def _tools(config: dict | None = None, mode: str | None = None) -> list[dict]:
    config = _config() if config is None else config
    active = mode or "full"
    specs = [
        spec
        for spec in _TOOL_SPECS
        if active == "full" or spec["name"] != "commands"
    ]
    tools = [
        {"name": f"automate_{spec['name']}", **{k: v for k, v in spec.items() if k != "name"}}
        for spec in specs
    ]
    if active == "full":
        tools.extend(schema for _name, schema, _handler in _shortcut_defs(config))
    return tools


def _handlers(config: dict | None = None, mode: str | None = None) -> dict:
    active = mode or "full"
    base = {
        "automate_help": tool_help,
        "automate_execute": tool_execute,
    }
    if active == "full":
        base["automate_commands"] = tool_commands
        for name, _schema, handler in _shortcut_defs(
            _config() if config is None else config
        ):
            base[name] = handler
    return base


# ---------------------------------------------------------------------------
# JSON-RPC / MCP
# ---------------------------------------------------------------------------
def _response(message_id, result) -> dict:
    return {"jsonrpc": "2.0", "id": message_id, "result": result}


def _error(message_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": message_id, "error": {"code": code, "message": message}}


def _initialize(message: dict) -> dict:
    params = message.get("params") or {}
    requested = params.get("protocolVersion")
    version = requested if isinstance(requested, str) and requested else PROTOCOL_VERSION
    return _response(
        message.get("id"),
        {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            "instructions": INSTRUCTIONS,
        },
    )


def handle(message) -> list[dict]:
    """Processa uma mensagem e devolve as respostas (lista vazia = notificação)."""
    if isinstance(message, list):  # JSON-RPC batch
        responses = []
        for item in message:
            responses.extend(handle(item))
        return responses
    if not isinstance(message, dict):
        return [_error(None, -32600, "requisição inválida")]

    method = message.get("method")
    message_id = message.get("id")
    is_notification = "id" not in message
    config = _config()

    if method == "initialize":
        return [_initialize(message)]
    if method in ("notifications/initialized", "initialized"):
        return []
    if method == "ping":
        return [] if is_notification else [_response(message_id, {})]
    if method in ("tools/list", "tools/listChanged"):
        return [] if is_notification else [
            _response(message_id, {"tools": _tools(config, ACTIVE_MODE)})
        ]
    if method == "tools/call":
        params = message.get("params") or {}
        name = params.get("name")
        arguments = params.get("arguments") or {}
        handler = _handlers(config, ACTIVE_MODE).get(name)
        if handler is None:
            return [_error(message_id, -32602, f"ferramenta desconhecida: {name}")]
        try:
            text, is_error = handler(arguments if isinstance(arguments, dict) else {})
        except Exception as exc:  # noqa: BLE001 - erro vira resultado da tool
            _log(f"erro em {name}: {exc!r}")
            text, is_error = f"erro interno em {name}: {exc}", True
        return [
            _response(
                message_id,
                {"content": [{"type": "text", "text": text}], "isError": bool(is_error)},
            )
        ]
    if method in ("resources/list", "resources/templates/list"):
        key = "resources" if method == "resources/list" else "resourceTemplates"
        return [] if is_notification else [_response(message_id, {key: []})]
    if method == "prompts/list":
        return [] if is_notification else [_response(message_id, {"prompts": []})]

    if is_notification:
        return []
    return [_error(message_id, -32601, f"método não suportado: {method}")]


def _send(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def serve() -> None:
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    settings = policy.settings(_config())
    _log(
        f"iniciado (cli={runner.CLI}, cwd={runner.CWD}, "
        f"allow_write={settings['allow_write']})"
    )
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            _send(_error(None, -32700, f"JSON inválido: {exc}"))
            continue
        for payload in handle(message):
            _send(payload)


def selftest() -> int:
    """Imprime o handshake e as ferramentas (para testar sem um cliente MCP)."""
    print(json.dumps(_initialize({"id": 1, "params": {}}), ensure_ascii=False, indent=2))
    print(
        json.dumps(
            _response(2, {"tools": _tools(mode=ACTIVE_MODE)}),
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    global ACTIVE_MODE
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--full" in argv:
        ACTIVE_MODE = "full"
    elif "--lite" in argv:
        ACTIVE_MODE = "lite"
    env_mode = os.environ.get("AUTOMATE_MCP_MODE", "").strip().lower()
    if env_mode in ("lite", "full") and "--full" not in argv and "--lite" not in argv:
        ACTIVE_MODE = env_mode
    if "--selftest" in argv:
        return selftest()
    try:
        serve()
    except KeyboardInterrupt:
        return 0
    return 0
